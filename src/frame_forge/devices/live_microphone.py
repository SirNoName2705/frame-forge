"""Keep live capture, route verification and the permission to send separate."""

from __future__ import annotations

import os
import subprocess
import time
from contextlib import contextmanager
from dataclasses import dataclass
from select import select
from threading import Condition, Thread
from uuid import uuid4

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


class LiveMicrophone:
    """Open capture only with permission and publish only from its verified route."""

    def __init__(self, output: VirtualMicrophone, selection: str = "") -> None:
        self._output = output
        self._selection = selection
        self._permission = False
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
            if enabled and self._worker is None:
                self._worker = Thread(target=self._run, name="ff-live-microphone", daemon=True)
                self._worker.start()

    def close(self) -> None:
        with self._state:
            self._permission = False
            self._closed = True
            self._invalidate()
        if self._worker is not None:
            self._worker.join()

    def _invalidate(self) -> None:
        self._revision += 1
        self._output.discard()
        self._status = LiveMicrophoneStatus()
        self._state.notify_all()

    def _current(self, revision: int) -> bool:
        return self._permission and self._revision == revision

    def _run(self) -> None:
        while True:
            with self._state:
                self._state.wait_for(lambda: self._closed or self._permission)
                if self._closed:
                    return
                selection = self._selection
                revision = self._revision
            try:
                self._send(selection, revision)
            except (OSError, RuntimeError) as exc:
                with self._state:
                    if self._current(revision):
                        self._output.discard()
                        self._status = LiveMicrophoneStatus(reason=str(exc))
                        self._state.wait(timeout=ROUTE_CHECK_INTERVAL)

    def _send(self, selection: str, revision: int) -> None:
        if not self._output.running:
            raise RuntimeError("Frame Forge Mic is unavailable")
        source = _resolve_source(selection)
        stream_name = f"frame-forge-live-{uuid4().hex}"
        with self._state:
            if not self._current(revision):
                return
        verified = False
        pending = bytearray()
        next_check = 0.0
        with _capture(source, stream_name) as fd:
            deadline = time.monotonic() + CAPTURE_TIMEOUT
            while True:
                with self._state:
                    if not self._current(revision):
                        return
                now = time.monotonic()
                if now >= deadline:
                    raise RuntimeError("No audio from the verified microphone route")
                if now >= next_check:
                    if not self._output.running:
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
                if len(pending) == BLOCK_BYTES:
                    with self._state:
                        if self._current(revision):
                            self._output.submit(bytes(pending))
                            self._status = LiveMicrophoneStatus(sending=True)
                    pending.clear()
