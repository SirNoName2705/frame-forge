"""Keep live capture, route verification and the permission to send separate."""

from __future__ import annotations

import os
import subprocess
import time
from collections import deque
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass, replace
from select import select
from threading import Condition, Thread
from uuid import uuid4

from frame_forge.afx_settings import AfxSettings
from frame_forge.config import RuntimeConfig
from frame_forge.devices.live_audio_processing import LiveDenoiser, local_monitor
from frame_forge.devices.sample_microphone import (
    Microphone,
    _pulse_list,
    default_microphone_name,
    list_sample_microphones,
)
from frame_forge.devices.virtual_microphone import (
    BLOCK_BYTES,
    SAMPLE_RATE,
    SOURCE_NAME,
    VirtualMicrophone,
)
from frame_forge.effects.afx_denoiser import AfxDenoiserError

ROUTE_CHECK_INTERVAL = 0.2
CAPTURE_TIMEOUT = 0.5


def _resolve_source(selection: str) -> Microphone:
    name = selection or default_microphone_name()
    if name == SOURCE_NAME or name.endswith(".monitor"):
        raise RuntimeError("The selected source would feed audio back into Frame Forge Mic")
    for microphone in list_sample_microphones():
        if microphone.name == name:
            return microphone
    raise RuntimeError("The selected microphone is unavailable or is not a hardware input")


@contextmanager
def _capture(source: Microphone, stream_name: str):
    process = subprocess.Popen(
        [
            "parec", f"--device={source.name}", f"--stream-name={stream_name}",
            "--latency-msec=10", "--process-time-msec=10",
            "--format=s16le", f"--rate={SAMPLE_RATE}", "--channels=1", "--raw",
            "--property=node.dont-fallback=true", "--property=node.dont-reconnect=true",
            "--property=node.dont-move=true",
        ],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0, pipesize=4096,
    )
    try:
        assert process.stdout is not None
        fd = process.stdout.fileno()
        os.set_blocking(fd, False)
        yield fd
    finally:
        if process.poll() is None:
            process.kill()
        process.wait()
        process.stdout.close()


def _route_matches(stream_name: str, source: Microphone) -> bool:
    return any(
        stream.get("properties", {}).get("media.name") == stream_name
        and stream["source"] == source.index
        for stream in _pulse_list("source-outputs")
    )


@dataclass(frozen=True)
class LiveMicrophoneStatus:
    sending: bool = False
    reason: str = ""
    monitoring: bool = False
    monitor_error: str = ""


@dataclass(frozen=True)
class _LiveRequest:
    send: bool
    monitor: bool
    processing: AfxSettings
    raw_fallback: bool


class LiveMicrophone:
    """Capture only for live send or local monitoring, with a verified route for both."""

    def __init__(
        self, output: VirtualMicrophone, selection: str = "", config: RuntimeConfig | None = None,
    ) -> None:
        self._output = output
        self._selection = selection
        self._config = config
        self._permission = False
        self._monitor = False
        self._processing = AfxSettings()
        self._raw_fallback = False
        self._send_delay: deque[bytes] | None = None
        self._revision = 0
        self._state = Condition()
        self._status = LiveMicrophoneStatus()
        self._closed = False
        self._worker: Thread | None = None

    @property
    def status(self) -> LiveMicrophoneStatus:
        with self._state:
            return self._status

    def set_source(self, selection: str) -> None:
        with self._state:
            if self._selection != selection:
                self._selection = selection
                self._invalidate()

    def set_enabled(self, enabled: bool) -> None:
        with self._state:
            if self._closed or self._permission == enabled:
                return
            self._permission = enabled
            self._invalidate()
            self._start_worker()

    def set_monitoring(self, enabled: bool) -> None:
        with self._state:
            if self._closed or self._monitor == enabled:
                return
            self._monitor = enabled
            self._invalidate()
            self._start_worker()

    def set_send_delay(self, milliseconds: int) -> None:
        # Capture and AFX both deliver 10 ms PCM blocks.
        capacity = milliseconds // 10 + 1
        with self._state:
            current = self._send_delay.maxlen if self._send_delay is not None else 1
            if capacity != current:
                self._discard_send()
                self._send_delay = deque(maxlen=capacity) if capacity > 1 else None

    def configure_processing(
        self, *, bypass: bool = True, raw_fallback: bool = False, settings: AfxSettings | None = None,
    ) -> None:
        processing = settings if settings is not None else AfxSettings(noise_removal=not bypass)
        with self._state:
            reload = (
                replace(self._processing, strength=processing.strength) != processing
                or self._raw_fallback != raw_fallback
            )
            self._processing = processing
            self._raw_fallback = raw_fallback
            if reload:
                self._invalidate()

    def _start_worker(self) -> None:
        if (self._permission or self._monitor) and self._worker is None:
            self._worker = Thread(target=self._run, name="ff-live-microphone", daemon=True)
            self._worker.start()

    @property
    def stopped(self) -> bool:
        return self._worker is None or not self._worker.is_alive()

    def close(self, *, wait: bool = True) -> None:
        with self._state:
            self._permission = False
            self._monitor = False
            self._closed = True
            self._invalidate()
        if wait and self._worker is not None:
            self._worker.join()

    def _invalidate(self) -> None:
        self._revision += 1
        self._discard_send()
        self._status = LiveMicrophoneStatus()
        self._state.notify_all()

    def _discard_send(self) -> None:
        if self._send_delay is not None:
            self._send_delay.clear()
        self._output.discard()

    def _submit_live(self, pcm: bytes) -> None:
        delay = self._send_delay
        if delay is not None:
            delay.append(pcm)
            if len(delay) < delay.maxlen:
                return  # The virtual microphone supplies silence during warmup.
            pcm = delay.popleft()
        self._output.submit(pcm)

    def _current(self, revision: int) -> bool:
        return (self._permission or self._monitor) and self._revision == revision

    def _run(self) -> None:
        while True:
            with self._state:
                self._state.wait_for(lambda: self._closed or self._permission or self._monitor)
                if self._closed:
                    return
                selection = self._selection
                revision = self._revision
                request = _LiveRequest(self._permission, self._monitor, self._processing, self._raw_fallback)
            try:
                self._stream(selection, revision, request)
            except (OSError, RuntimeError) as exc:
                with self._state:
                    if self._current(revision):
                        self._discard_send()
                        self._status = LiveMicrophoneStatus(reason=str(exc))
                        self._state.wait(timeout=ROUTE_CHECK_INTERVAL)

    def _stream(self, selection: str, revision: int, request: _LiveRequest) -> None:
        if request.send and not request.monitor and not self._output.running:
            raise RuntimeError("Frame Forge Mic is unavailable")
        source = _resolve_source(selection)
        stream_name = f"frame-forge-live-{uuid4().hex}"
        with self._state:
            if not self._current(revision):
                return
        verified = False
        pending = bytearray()
        next_check = 0.0
        with ExitStack() as resources:
            processor = None
            failure = ""
            if not request.processing.bypass:
                try:
                    if self._config is None:
                        raise AfxDenoiserError("AFX runtime configuration is unavailable")
                    processor = LiveDenoiser(self._config, request.processing)
                    resources.callback(processor.close)
                except (AfxDenoiserError, OSError) as exc:
                    failure = str(exc)
            with self._state:
                if not self._current(revision):
                    return
            strength = request.processing.strength
            monitor_fd = None
            monitor_error = ""
            if request.monitor:
                try:
                    monitor_fd = resources.enter_context(local_monitor())
                except OSError as exc:
                    monitor_error = str(exc)
            fd = resources.enter_context(_capture(source, stream_name))
            deadline = time.monotonic() + CAPTURE_TIMEOUT
            while True:
                with self._state:
                    if not self._current(revision):
                        return
                now = time.monotonic()
                if now >= deadline:
                    raise RuntimeError("No audio from the verified microphone route")
                if now >= next_check:
                    if request.send and not request.monitor and not self._output.running:
                        raise RuntimeError("Frame Forge Mic is unavailable")
                    if _resolve_source(selection) != source:
                        raise RuntimeError("The microphone changed")
                    matches = _route_matches(stream_name, source)
                    if verified and not matches:
                        raise RuntimeError("The microphone route was disconnected or changed")
                    if matches and not verified:
                        # Discard data from before the first successful route check.
                        if select([fd], [], [], 0)[0]:
                            os.read(fd, 4096)
                        verified = True
                    next_check = now + (ROUTE_CHECK_INTERVAL if verified else 0.03)
                if not select([fd], [], [], 0.01)[0]:
                    continue
                chunk = os.read(fd, BLOCK_BYTES - len(pending))
                if not chunk:
                    raise RuntimeError("The microphone capture stopped")
                if not verified:
                    continue
                deadline = time.monotonic() + CAPTURE_TIMEOUT
                pending.extend(chunk)
                if len(pending) != BLOCK_BYTES:
                    continue
                pcm = bytes(pending)
                pending.clear()
                if processor is not None:
                    try:
                        with self._state:
                            if not self._current(revision):
                                return
                            updated_strength = self._processing.strength
                        if updated_strength != strength:
                            processor.set_strength(updated_strength)
                            strength = updated_strength
                        pcm = processor.process(pcm)
                    except (AfxDenoiserError, OSError, ValueError) as exc:
                        failure = str(exc)
                        with self._state:
                            if self._current(revision):
                                self._discard_send()
                        processor.close()
                        processor = None
                usable = not failure or request.raw_fallback
                with self._state:
                    if not self._current(revision):
                        return
                    sending = request.send and self._output.running and usable
                    if sending:
                        self._submit_live(pcm)
                    elif self._send_delay is not None:
                        self._send_delay.clear()
                    if monitor_fd is not None and usable:
                        try:
                            os.write(monitor_fd, pcm)
                        except BlockingIOError:
                            pass  # Drop a block if the local playback pipe is full.
                        except OSError as exc:
                            monitor_fd = None
                            monitor_error = str(exc)
                    if failure:
                        reason = f"AFX error ({'raw fallback' if usable else 'muted'}): {failure}"
                    elif request.send and not self._output.running:
                        reason = "Frame Forge Mic is unavailable"
                    else:
                        reason = ""
                    self._status = LiveMicrophoneStatus(
                        sending, reason, monitor_fd is not None and usable, monitor_error,
                    )
