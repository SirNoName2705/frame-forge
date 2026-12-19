"""Run one local AFX listening demo, with optional sync to the sample preview."""

import os
from collections.abc import Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path
from tempfile import SpooledTemporaryFile
from threading import Event, Lock, Thread
from typing import BinaryIO

import av
import numpy as np
from numpy.typing import NDArray

from frame_forge.afx_playback import play_afx_blocks
from frame_forge.afx_sample import AfxSampleError, open_afx_sample
from frame_forge.afx_settings import AfxSettings
from frame_forge.afx_sync_output import play_synchronized_blocks
from frame_forge.afx_wav import open_afx_wav
from frame_forge.config import RuntimeConfig
from frame_forge.effects.afx_pipeline import AfxPipelineSession
from frame_forge.sample_timing import MIC_LEVEL_SAMPLES, SAMPLE_RATE, SampleAudioLink, clip_duration

_PCM_CACHE_MEMORY = 16 * 1024**2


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
        self._strength = 100

    @property
    def status(self) -> AfxDemoStatus:
        """Return a consistent snapshot, including the diagnostic on failure."""
        with self._lock:
            return self._status

    def set_strength(self, strength: int) -> None:
        with self._lock:
            self._strength = strength

    def _current_strength(self) -> int:
        with self._lock:
            return self._strength

    @contextmanager
    def _processing_session(self, settings: AfxSettings) -> Iterator[AfxPipelineSession]:
        with AfxPipelineSession(self._config, settings) as session:
            session.strength_provider = self._current_strength
            yield session

    def start(
        self, path: str | os.PathLike[str], *, bypass: bool = True, library_sample: bool = False,
        settings: AfxSettings | None = None,
        link: SampleAudioLink | None = None,
    ) -> bool:
        """Launch processing and playback of a WAV file or a library sample on a worker.

        Return False if a demo is active or the thread could not be started.
        For an accepted start, observe status for the eventual result.
        """
        processing = settings if settings is not None else AfxSettings(noise_removal=not bypass)
        with self._lock:
            if self._status.active:
                return False
            self._strength = processing.strength
            stop_event = link.stop if link is not None else Event()
            worker = Thread(
                target=self._run, args=(path, processing, library_sample, stop_event, link),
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
        self, path: str | os.PathLike[str], processing: AfxSettings, library_sample: bool, stop_event: Event,
        link: SampleAudioLink | None,
    ) -> None:
        try:
            if link is None:
                completed = self._play(
                    path, processing=processing, library_sample=library_sample, stop_event=stop_event,
                )
            else:
                completed = self._play_linked(link, processing=processing)
        # Publish a terminal state even if the worker hits an unexpected error.
        except Exception as exc:  # noqa: BLE001
            status = AfxDemoStatus(AfxDemoState.FAILED, str(exc) or type(exc).__name__)
        else:
            status = AfxDemoStatus(AfxDemoState.COMPLETED if completed else AfxDemoState.STOPPED)
        if link is not None and not stop_event.is_set():
            link.clock.use_video_clock()
        with self._lock:
            self._status = status

    def _play_linked(self, link: SampleAudioLink, *, processing: AfxSettings) -> bool:
        # Cache decoded source samples so repeat playback keeps the media timeline.
        # Process while playing so strength changes take effect in the open session.
        lengths = []
        audio_paths = set()
        for path in link.playlist:
            if link.stop.is_set():
                return False
            if not path.is_file():
                raise AfxSampleError(f"Sample video not found: {path}")
            with av.open(str(path)) as clip:
                length = round(clip_duration(clip) * SAMPLE_RATE)
                lengths.append(length if clip.streams.video else 0)
                if path == link.audio_path or (
                    link.audio_path is None and path.suffix.lower() == ".mkv" and clip.streams.audio
                ):
                    audio_paths.add(path)
        if not audio_paths:
            return True

        with SpooledTemporaryFile(max_size=_PCM_CACHE_MEMORY) as pcm:
            sample_bytes = np.dtype(np.float32).itemsize
            samples_to_cache = sum(
                length for path, length in zip(link.playlist, lengths, strict=True) if path in audio_paths
            )
            if samples_to_cache * sample_bytes > _PCM_CACHE_MEMORY:
                # Bound the total memory even when the playlist contains many recordings.
                pcm.rollover()
            offsets = {}
            mic_levels = {}
            for path, length in zip(link.playlist, lengths, strict=True):
                if not length:
                    raise AfxSampleError(f"Sample has no video timeline: {path.name}")
                if path in audio_paths and path not in offsets:
                    offsets[path] = pcm.tell()
                    self._prepare_track(path, length, pcm, stop_event=link.stop)
                    if not link.stop.is_set():
                        pcm.seek(offsets[path])
                        mic_levels[path] = _read_mic_levels(pcm, length, link.stop)
                if link.stop.is_set():
                    return False
            if link.stop.is_set():
                return False
            link.mic_levels = mic_levels
            with (
                self._processing_session(processing) as session,
                closing(session.process_blocks(_loop_pcm(link, lengths, pcm, offsets))) as processed,
            ):
                play_synchronized_blocks(processed, clock=link.clock, stop_event=link.stop)
        return False

    def _prepare_track(
        self, path: Path, length: int, pcm: BinaryIO, *, stop_event: Event,
    ) -> None:
        end = pcm.tell() + length * np.dtype(np.float32).itemsize
        with open_afx_sample(path, stop_event=stop_event, align_pts=True) as chunks:
            if stop_event.is_set():
                return
            remaining = length
            for block in chunks:
                count = min(remaining, block.size)
                pcm.write(block[:count].tobytes())
                remaining -= count
                if stop_event.is_set() or not remaining:
                    break
        if not stop_event.is_set() and pcm.tell() < end:
            pcm.seek(end - 1)
            pcm.write(b"\0")

    def _play(
        self, path: str | os.PathLike[str], *, processing: AfxSettings, library_sample: bool, stop_event: Event,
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
                self._processing_session(processing) as session,
                closing(session.process_blocks(chunks)) as processed,
            ):
                return play_afx_blocks(processed, stop_event=stop_event)


def _read_mic_levels(pcm: BinaryIO, length: int, stop: Event) -> tuple[float, ...]:
    """Measure the cached source PCM before AFX or local output mute."""
    levels = []
    for offset in range(0, length, MIC_LEVEL_SAMPLES):
        if stop.is_set():
            break
        count = min(MIC_LEVEL_SAMPLES, length - offset)
        samples = np.frombuffer(pcm.read(count * np.dtype(np.float32).itemsize), dtype=np.float32)
        rms = float(np.sqrt(np.mean(np.square(samples))))
        levels.append(float(20.0 * np.log10(max(rms, 1e-6))))
    return tuple(levels)


def _loop_pcm(
    link: SampleAudioLink, lengths: list[int], pcm: BinaryIO, offsets: dict[Path, int],
) -> Iterator[NDArray[np.float32]]:
    silence = np.zeros(SAMPLE_RATE // 100, dtype=np.float32)
    while not link.stop.is_set():
        for path, length in zip(link.playlist, lengths, strict=True):
            track_offset = offsets.get(path)
            if track_offset is not None:
                pcm.seek(track_offset)
            for offset in range(0, length, silence.size):
                if link.stop.is_set():
                    return
                count = min(silence.size, length - offset)
                if track_offset is not None:
                    yield np.frombuffer(pcm.read(count * silence.itemsize), dtype=np.float32)
                else:
                    yield silence[:count]
