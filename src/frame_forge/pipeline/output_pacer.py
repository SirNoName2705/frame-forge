"""Bound the handoff of interpolated frame batches to the live output clock."""

from __future__ import annotations

import threading
from collections import deque
from dataclasses import dataclass

import numpy as np


@dataclass(frozen=True, slots=True)
class OutputFrame:
    raw: np.ndarray
    before: np.ndarray
    processed: np.ndarray


@dataclass(frozen=True, slots=True)
class _FrameBatch:
    frames: tuple[OutputFrame, ...]
    source_interval: float
    captured_at: float
    ready_at: float


class OutputPacer:
    """Hold one active frame batch and one pending batch."""

    def __init__(self) -> None:
        self._condition = threading.Condition()
        self._frames: deque[OutputFrame] = deque()
        self._pending: _FrameBatch | None = None
        self._source_interval = 0.0
        self._captured_at = 0.0
        self._ready_at = 0.0
        self._expiry: float | None = None
        self._generation = 0
        self._fps = 0.0
        self._drop_late = True

    @property
    def generation(self) -> int:
        with self._condition:
            return self._generation

    @property
    def fps(self) -> float:
        with self._condition:
            return self._fps

    def set_drop_late(self, enabled: bool) -> None:
        with self._condition:
            self._drop_late = enabled

    def reset(self, *, keep_rate: bool = False) -> None:
        with self._condition:
            self._generation += 1
            if not keep_rate:
                self._fps = 0.0
            self._frames.clear()
            self._pending = None
            self._condition.notify_all()

    def queue_pair(
        self,
        original: OutputFrame,
        intermediate: tuple[np.ndarray, ...],
        *,
        input_fps: float,
        captured_at: float,
        ready_at: float,
        generation: int,
    ) -> None:
        frames = (original, *(OutputFrame(original.raw, original.before, frame) for frame in intermediate))
        with self._condition:
            self._condition.wait_for(lambda: self._pending is None or generation != self._generation)
            if generation != self._generation:
                return
            self._fps = input_fps * len(frames)
            self._pending = _FrameBatch(frames, 1.0 / input_fps, captured_at, ready_at)

    def take(self, now: float) -> tuple[OutputFrame, int] | None:
        with self._condition:
            while self._frames or self._pending is not None:
                if not self._frames:
                    self._start_pending_batch()
                frame = self._frames.popleft()
                expiry = self._expiry
                if expiry is None:
                    # Align synthetic slots with the original's presentation.
                    # Allow one source period each for processing and handoff.
                    late = (
                        max(0.0, self._ready_at - self._captured_at - self._source_interval)
                        + max(0.0, now - self._ready_at - self._source_interval)
                    )
                    self._expiry = now + 1.5 / self._fps - late
                    return frame, self._generation
                self._expiry = expiry + 1.0 / self._fps
                if not self._drop_late or now < expiry:
                    return frame, self._generation
                # A pending pair can fill this slot after overdue interpolation
                # is discarded, so dropping a frame brings the output up to date.
            return None

    def _start_pending_batch(self) -> None:
        pending = self._pending
        assert pending is not None
        self._frames.extend(pending.frames)
        self._source_interval = pending.source_interval
        self._captured_at, self._ready_at = pending.captured_at, pending.ready_at
        self._expiry = None
        self._pending = None
        self._condition.notify_all()
