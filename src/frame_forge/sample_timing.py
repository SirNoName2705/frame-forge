"""Shared media time for the video preview and the sample's audible PCM."""

from dataclasses import dataclass, field
from pathlib import Path
from threading import Event, Lock
from time import monotonic

import av

SAMPLE_RATE = 48_000
# Decode and process the next video frames before their presentation time.
VIDEO_LOOKAHEAD = 0.16


def clip_origin(clip: av.container.InputContainer) -> float:
    return float((clip.start_time or 0) / av.time_base)


def clip_duration(clip: av.container.InputContainer) -> float:
    # Use the same integral sample count for each repeat on both sides.
    samples = round((clip.duration or 0) * SAMPLE_RATE / av.time_base)
    return samples / SAMPLE_RATE


class SampleClock:
    """Map the common media timeline to the local monotonic clock."""

    def __init__(self, *, audible: bool = False) -> None:
        self.video_ready = Event()
        self.audible = audible
        self._lock = Lock()
        self._epoch: float | None = None
        self._end = float("inf")

    def prime_video(self) -> None:
        if not self.audible:
            with self._lock:
                if self._epoch is None:
                    self._epoch = monotonic()
        self.video_ready.set()

    def update_audio(self, measured_at: float, position: float, *, submitted: float = float("inf")) -> None:
        with self._lock:
            self._epoch = measured_at - position
            self._end = submitted

    def position(self, now: float) -> float:
        with self._lock:
            return float("-inf") if self._epoch is None else min(now - self._epoch, self._end)


@dataclass(slots=True)
class SampleAudioLink:
    """The current synchronized run. Cancel it when the preview source changes."""

    audio_path: Path
    playlist: tuple[Path, ...]
    clock: SampleClock = field(default_factory=lambda: SampleClock(audible=True))
    stop: Event = field(default_factory=Event)
