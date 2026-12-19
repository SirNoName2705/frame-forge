"""Hold paced CPU frames until they are due at the virtual camera."""

from collections import deque
from math import ceil

import numpy as np


class VideoDelay:
    def __init__(self, milliseconds: int) -> None:
        self._seconds = milliseconds / 1000
        self._generation: int | None = None
        self._frames: deque[tuple[float, np.ndarray]] = deque()

    def clear(self) -> None:
        self._frames.clear()

    def advance(self, frame: np.ndarray, now: float, fps: float, generation: int) -> np.ndarray | None:
        if self._generation != generation:
            self.clear()
            self._generation = generation

        due = None
        # If output missed a tick, skip old frames instead of accumulating lag.
        while self._frames and self._frames[0][0] <= now + 1e-9:
            _, due = self._frames.popleft()
        self._frames.append((now + self._seconds, frame.copy()))
        limit = ceil(self._seconds * fps) + 2
        while len(self._frames) > limit:
            self._frames.popleft()
        return due
