"""Run one local AFX listening demo independently of the video pipeline."""

import os
from contextlib import closing
from dataclasses import dataclass
from enum import Enum, auto
from threading import Event, Lock, Thread

from frame_forge.afx_playback import play_afx_blocks
from frame_forge.afx_sample import open_afx_sample
from frame_forge.afx_wav import open_afx_wav
from frame_forge.config import RuntimeConfig
from frame_forge.effects.afx_denoiser import AfxDenoiserSession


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
    ) -> bool:
        """Launch processing and playback of a WAV file or a library sample on a worker.

        Return False if a demo is active or the thread could not be started.
        For an accepted start, observe status for the eventual result.
        """
        with self._lock:
            if self._status.active:
                return False
            stop_event = Event()
            worker = Thread(
                target=self._run, args=(path, bypass, library_sample, stop_event),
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
    ) -> None:
        try:
            completed = self._play(
                path, bypass=bypass, library_sample=library_sample, stop_event=stop_event,
            )
        # Publish a terminal state even if the worker hits an unexpected error.
        except Exception as exc:  # noqa: BLE001
            status = AfxDemoStatus(AfxDemoState.FAILED, str(exc) or type(exc).__name__)
        else:
            status = AfxDemoStatus(AfxDemoState.COMPLETED if completed else AfxDemoState.STOPPED)
        with self._lock:
            self._status = status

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
