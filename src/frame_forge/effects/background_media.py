"""Fit, play and style background media from the local environment library."""

import math
import time
from pathlib import Path

import cv2
import numpy as np

from frame_forge.environments import environment_asset_path

_VIDEO_SUFFIXES = {".mp4", ".webm"}


def style_background(frame: np.ndarray, strength: float, darkness: float = 0.0) -> np.ndarray:
    """Apply depth-of-field blur and dimming to a replacement background."""
    if strength > 0.01:
        height, width = frame.shape[:2]
        small = cv2.resize(frame, (max(1, width // 4), max(1, height // 4)), interpolation=cv2.INTER_AREA)
        kernel = 2 * max(1, round(strength * 28)) + 1
        small = cv2.blur(small, (kernel, kernel), borderType=cv2.BORDER_REPLICATE)
        frame = cv2.resize(small, (width, height), interpolation=cv2.INTER_LINEAR)
    if darkness > 0.01:
        frame = cv2.convertScaleAbs(frame, alpha=1.0 - darkness)
    return frame


def _center_crop(frame: np.ndarray, width: int, height: int) -> np.ndarray:
    source_h, source_w = frame.shape[:2]
    crop_w = min(source_w, max(1, round(source_h * width / height)))
    crop_h = min(source_h, max(1, round(source_w * height / width)))
    x, y = (source_w - crop_w) // 2, (source_h - crop_h) // 2
    return cv2.resize(
        frame[y:y + crop_h, x:x + crop_w],
        (width, height),
        interpolation=cv2.INTER_AREA if crop_w > width else cv2.INTER_LINEAR,
    )


class BackgroundMedia:
    """Keep the selected decoder and last prepared frame on the capture thread."""

    def __init__(self, directory: Path) -> None:
        self._directory = directory
        self._video: cv2.VideoCapture | None = None
        self.close()

    def close(self) -> None:
        if self._video is not None:
            self._video.release()
            self._video = None
        self._file_key: tuple[Path, int, int] | None = None
        self._source: np.ndarray | None = None
        self._prepared: np.ndarray | None = None
        self._style: tuple[int, int, float, float] | None = None
        self._started = 0.0
        self._fps = 30.0
        self._frame_count = 0
        self._frame_index = -1

    def frame(
        self, filename: str, width: int, height: int, strength: float, darkness: float
    ) -> np.ndarray | None:
        path = environment_asset_path(self._directory, filename, hdr=False)
        try:
            if path is None or not path.is_file():
                self.close()
                return None
            info = path.stat()
            key = path, info.st_mtime_ns, info.st_size
            now = time.monotonic()
            if key != self._file_key:
                self.close()
                self._file_key = key
                if path.suffix.lower() in _VIDEO_SUFFIXES:
                    self._video = cv2.VideoCapture(str(path))
                    fps = self._video.get(cv2.CAP_PROP_FPS)
                    self._fps = fps if math.isfinite(fps) and fps > 0 else 30.0
                    count = self._video.get(cv2.CAP_PROP_FRAME_COUNT)
                    self._frame_count = int(count) if math.isfinite(count) and count > 0 else 0
                    self._started = now
                else:
                    self._source = cv2.imread(str(path), cv2.IMREAD_COLOR)
            if self._video is not None:
                self._advance_video(now)
            if self._source is None:
                return None
            style = width, height, strength, darkness
            if self._style != style or self._prepared is None:
                fitted = _center_crop(self._source, width, height)
                self._prepared = style_background(fitted, strength, darkness)
                self._style = style
            return self._prepared
        except (OSError, cv2.error, ValueError):
            self.close()
            return None

    def _advance_video(self, now: float) -> None:
        assert self._video is not None
        index = int((now - self._started) * self._fps)
        if self._frame_count > 0:
            index %= self._frame_count
        if self._frame_index == index:
            return
        if index != self._frame_index + 1:
            self._video.set(cv2.CAP_PROP_POS_FRAMES, index)
        ok, image = self._video.read()
        if not ok:
            # Some WebM files do not report a frame count. Rewind at EOF.
            self._video.set(cv2.CAP_PROP_POS_FRAMES, 0)
            ok, image = self._video.read()
            self._started, index = now, 0
        self._source = image if ok else None
        self._frame_index = index
        self._prepared = None
        if not ok:
            self._video.release()
            self._video = None
