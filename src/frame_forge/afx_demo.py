"""Run one local AFX listening demo, with optional sync to the sample preview."""

import os
from collections.abc import Iterator
from contextlib import closing
from dataclasses import dataclass
from enum import Enum, auto
from tempfile import SpooledTemporaryFile
from threading import Event, Lock, Thread
from typing import BinaryIO

import av
import numpy as np
from numpy.typing import NDArray

from frame_forge.afx_playback import play_afx_blocks
from frame_forge.afx_sample import AfxSampleError, open_afx_sample
from frame_forge.afx_sync_output import play_synchronized_blocks
from frame_forge.afx_wav import open_afx_wav
from frame_forge.config import RuntimeConfig
from frame_forge.effects.afx_denoiser import AfxDenoiserSession
from frame_forge.sample_timing import SAMPLE_RATE, SampleAudioLink, clip_duration


class AfxDemoState(Enum):
    IDLE = auto()
    RUNNING = auto()
    STOPPING = auto()
    COMPLETED = auto()
    STOPPED = auto()
    FAILED = auto()


@dataclass(frozen=True, slots=True)
class AfxDemoStatus:
    state: AfxDemoState
    error: str | None = None

    @property
    def active(self) -> bool:
        return self.state in (AfxDemoState.RUNNING, AfxDemoState.STOPPING)


class AfxDemoController:
    """Own one demo at a time. Poll status from the UI thread without callbacks.

    The worker owns the audio source, AFX session and playback until cleanup completes.
    Stop is cooperative: an in-flight native operation can take until its
    existing timeout. The owner should request stop before shutting down.
    """

    def __init__(self, config: RuntimeConfig) -> None:
        self._config = config
        self._lock = Lock()
        self._status = AfxDemoStatus(AfxDemoState.IDLE)
        self._worker: Thread | None = None
        self._stop_event = Event()

    @property
    def status(self) -> AfxDemoStatus:
        """Return a consistent snapshot, including the diagnostic on failure."""
        with self._lock:
            return self._status

    def start(
        self, path: str | os.PathLike[str], *, bypass: bool, library_sample: bool = False,
        link: SampleAudioLink | None = None,
    ) -> bool:
        """Launch processing and playback of a WAV file or a library sample on a worker.

        Return False if a demo is active or the thread could not be started.
        For an accepted start, observe status for the eventual result.
        """
        with self._lock:
            if self._status.active:
                return False
            stop_event = link.stop if link is not None else Event()
            worker = Thread(
                target=self._run, args=(path, bypass, library_sample, stop_event, link),
                name="afx-demo", daemon=False,
            )
            try:
                worker.start()
            except RuntimeError as exc:
                self._status = AfxDemoStatus(AfxDemoState.FAILED, str(exc))
                return False
            self._stop_event = stop_event
            self._worker = worker
            self._status = AfxDemoStatus(AfxDemoState.RUNNING)
            return True

    def stop(self) -> bool:
        """Request stop without waiting for cleanup. Return whether a run was active."""
        with self._lock:
            if not self._status.active:
                return False
            self._stop_event.set()
            self._status = AfxDemoStatus(AfxDemoState.STOPPING)
            return True

    def wait(self, timeout: float | None = None) -> bool:
        """Wait for the current or most recent worker. Return False on timeout.

        This can block the caller. UI code can poll status.active instead.
        """
        with self._lock:
            worker = self._worker
        if worker is None:
            return True
        worker.join(timeout)
        return not worker.is_alive()

    def _run(
        self, path: str | os.PathLike[str], bypass: bool, library_sample: bool, stop_event: Event,
        link: SampleAudioLink | None,
    ) -> None:
        try:
            if link is None:
                completed = self._play(
                    path, bypass=bypass, library_sample=library_sample, stop_event=stop_event,
                )
            else:
                self._play_linked(link, bypass=bypass)
                completed = False
        # Publish a terminal state even if the worker hits an unexpected error.
        except Exception as exc:  # noqa: BLE001
            status = AfxDemoStatus(AfxDemoState.FAILED, str(exc) or type(exc).__name__)
        else:
            status = AfxDemoStatus(AfxDemoState.COMPLETED if completed else AfxDemoState.STOPPED)
        with self._lock:
            self._status = status

    def _play_linked(self, link: SampleAudioLink, *, bypass: bool) -> None:
        # Prepare fresh PCM at each start, including AFX startup and block-processing latency.
        # The cached waveform restarts at exactly the same sample when the video wraps.
        lengths = []
        for path in link.playlist:
            if link.stop.is_set():
                return
            if not path.is_file():
                raise AfxSampleError(f"Sample video not found: {path}")
            with av.open(str(path)) as clip:
                length = round(clip_duration(clip) * SAMPLE_RATE)
                if not clip.streams.video or length <= 0:
                    raise AfxSampleError(f"Sample has no video timeline: {path.name}")
                lengths.append(length)

        length = lengths[link.playlist.index(link.audio_path)]
        pcm_bytes = length * np.dtype(np.float32).itemsize
        # Recordings of the maximum built-in duration fit in memory. Long imports can spill to disk.
        memory_limit = 16 * 1024**2
        with (
            SpooledTemporaryFile(max_size=memory_limit) as pcm,
            open_afx_sample(link.audio_path, stop_event=link.stop, align_pts=True) as chunks,
        ):
            if link.stop.is_set():
                return
            if pcm_bytes > memory_limit:
                pcm.rollover()
            with (
                AfxDenoiserSession(self._config, bypass=bypass) as session,
                closing(session.process_blocks(chunks)) as processed,
            ):
                remaining = length
                for block in processed:
                    count = min(remaining, block.size)
                    pcm.write(block[:count].tobytes())
                    remaining -= count
                    if link.stop.is_set() or not remaining:
                        break
            if not link.stop.is_set():
                if pcm.tell() < pcm_bytes:
                    pcm.seek(pcm_bytes - 1)
                    pcm.write(b"\0")
                play_synchronized_blocks(
                    _loop_pcm(link, lengths, pcm), clock=link.clock, stop_event=link.stop,
                )

    def _play(
        self, path: str | os.PathLike[str], *, bypass: bool, library_sample: bool, stop_event: Event,
    ) -> bool:
        if stop_event.is_set():
            return False
        source = (
            open_afx_sample(path, stop_event=stop_event) if library_sample else open_afx_wav(path)
        )
        with source as chunks:
            if stop_event.is_set():
                return False
            with (
                AfxDenoiserSession(self._config, bypass=bypass) as session,
                closing(session.process_blocks(chunks)) as processed,
            ):
                return play_afx_blocks(processed, stop_event=stop_event)


def _loop_pcm(
    link: SampleAudioLink, lengths: list[int], pcm: BinaryIO,
) -> Iterator[NDArray[np.float32]]:
    silence = np.zeros(SAMPLE_RATE // 100, dtype=np.float32)
    while not link.stop.is_set():
        for path, length in zip(link.playlist, lengths, strict=True):
            has_audio = path == link.audio_path
            if has_audio:
                pcm.seek(0)
            for offset in range(0, length, silence.size):
                if link.stop.is_set():
                    return
                count = min(silence.size, length - offset)
                if has_audio:
                    yield np.frombuffer(pcm.read(count * silence.itemsize), dtype=np.float32)
                else:
                    yield silence[:count]
