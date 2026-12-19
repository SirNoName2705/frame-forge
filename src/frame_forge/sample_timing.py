"""Shared media time for the video preview and the sample's audible PCM."""

from dataclasses import dataclass, field
from pathlib import Path
from threading import Event, Lock
from time import monotonic

import av

SAMPLE_RATE = 48_000
MIC_LEVEL_SAMPLES = SAMPLE_RATE // 10
# Decode and process the next video frames before their presentation time.
VIDEO_LOOKAHEAD = 0.16


def clip_origin(clip: av.container.InputContainer) -> float:
    return float((clip.start_time or 0) / av.time_base)


def clip_duration(clip: av.container.InputContainer) -> float:
    # Use the same integral sample count for each repeat on both sides.
    samples = round((clip.duration or 0) * SAMPLE_RATE / av.time_base)
    return samples / SAMPLE_RATE


class SampleTransport:
    """Keep local output mute separate from the pause of the media timeline."""

    def __init__(self) -> None:
        self.muted = Event()
        self._lock = Lock()
        self._paused_at: float | None = None
        self._paused_duration = 0.0

    @property
    def paused(self) -> bool:
        with self._lock:
            return self._paused_at is not None

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            if paused and self._paused_at is None:
                self._paused_at = monotonic()
            elif not paused and self._paused_at is not None:
                self._paused_duration += monotonic() - self._paused_at
                self._paused_at = None

    def video_time(self, now: float) -> float:
        with self._lock:
            return min(now, self._paused_at if self._paused_at is not None else now) - self._paused_duration


class SampleClock:
    """Map the common media timeline to the local monotonic clock."""

    def __init__(self, *, audible: bool = False, transport: SampleTransport | None = None) -> None:
        self.video_ready = Event()
        self.transport = transport if transport is not None else SampleTransport()
        self.audible = audible
        self._lock = Lock()
        self._epoch: float | None = None
        self._end = float("inf")

    def prime_video(self) -> None:
        with self._lock:
            if not self.audible and self._epoch is None:
                self._epoch = self.transport.video_time(monotonic())
        self.video_ready.set()

    def use_video_clock(self) -> None:
        """Continue visually if this playlist has no usable local audio output."""
        with self._lock:
            if self.audible:
                now = monotonic()
                position = 0.0 if self._epoch is None else max(0.0, min(now - self._epoch, self._end))
                self._epoch = self.transport.video_time(now) - position if self.video_ready.is_set() else None
                self.audible = False

    def update_audio(self, measured_at: float, position: float, *, submitted: float = float("inf")) -> None:
        with self._lock:
            self._epoch = measured_at - position
            self._end = submitted

    def position(self, now: float) -> float:
        with self._lock:
            if self._epoch is None:
                return float("-inf")
            if self.audible:
                return min(now - self._epoch, self._end)
            return self.transport.video_time(now) - self._epoch


@dataclass(slots=True)
class SampleAudioLink:
    """The current synchronized run. Cancel it when the preview source changes."""

    audio_path: Path | None
    playlist: tuple[Path, ...]
    clock: SampleClock = field(default_factory=lambda: SampleClock(audible=True))
    stop: Event = field(default_factory=Event)
    mic_levels: dict[Path, tuple[float, ...]] | None = None

    def mic_level_at(self, path: Path, clip_time: float) -> float | None:
        if self.mic_levels is None or self.stop.is_set() or not self.clock.audible or self.clock.transport.paused:
            return None
        levels = self.mic_levels.get(path, ())
        index = round(clip_time * SAMPLE_RATE) // MIC_LEVEL_SAMPLES
        return levels[index] if 0 <= index < len(levels) else None
