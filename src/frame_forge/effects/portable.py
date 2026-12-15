"""CPU portrait segmentation for the portable background fallback."""

import os
import threading
import time
from pathlib import Path

import cv2
import numpy as np

from frame_forge.effects.blur import composite_background
from frame_forge.logger import get_logger
from frame_forge.portable_model import model_path, valid_model
from frame_forge.presets import DEFAULT_CHROMA_COLOR

log = get_logger("effects.portable")


class PortableBackground:
    def __init__(self, nvidia_dir: Path, gpu_id: int = 0):
        self._lock = threading.Lock()
        self._net = None
        self._alternate = os.environ.get("FRAME_FORGE_MASK_INTERVAL") == "2"
        self._previous = None
        self._previous_shape = None
        self._mask_time = 0.0
        self._reuse_next = False
        try:
            path = model_path(nvidia_dir.parent)
            if valid_model(path):
                net = cv2.dnn.readNetFromONNX(str(path))
                net.setPreferableBackend(cv2.dnn.DNN_BACKEND_OPENCV)
                net.setPreferableTarget(cv2.dnn.DNN_TARGET_CPU)
                self._net = net
        except (OSError, cv2.error) as exc:
            log.warning("Could not load PP-HumanSeg: %s", exc)

    @property
    def is_available(self) -> bool:
        return self._net is not None

    def apply(self, bgr_frame: np.ndarray, *, enabled: bool, strength: float, mode: str,
              studio_dim_darkness: float, chroma_color: str = DEFAULT_CHROMA_COLOR,
              replacement: np.ndarray | None = None) -> np.ndarray:
        if not enabled or (strength <= 0.01 and mode == "bokeh"):
            return bgr_frame
        with self._lock:
            if self._net is None:
                return bgr_frame
            try:
                now = time.monotonic()
                fresh = (self._previous_shape == bgr_frame.shape and now - self._mask_time < 0.1)
                small = cv2.resize(bgr_frame, (192, 192))
                if self._reuse_next and fresh:
                    matte = self._previous
                    self._reuse_next = False
                else:
                    blob = cv2.dnn.blobFromImage(small, 1 / 127.5, (192, 192),
                                                 (127.5, 127.5, 127.5), swapRB=True)
                    self._net.setInput(blob)
                    matte = self._net.forward()[0, 1]
                    if self._alternate and fresh:
                        matte = cv2.addWeighted(matte, 0.85, self._previous, 0.15, 0)
                    self._previous = matte
                    self._previous_shape = bgr_frame.shape
                    self._mask_time = now
                    self._reuse_next = self._alternate
                alpha = guided_upsample(matte, small, bgr_frame)
                return composite_background(
                    bgr_frame, alpha, strength, mode, studio_dim_darkness, chroma_color, replacement
                )
            except cv2.error as exc:
                log.warning("CPU background disabled after inference error: %s", exc)
                self._net = None
                return bgr_frame

    def close(self) -> None:
        with self._lock:
            self._net = None


def guided_upsample(matte, small, frame):
    """Fit a local linear mask to luma at model resolution and evaluate at full size."""
    guide = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32) / 255
    window = (5, 5)
    mean = cv2.blur(guide, window)
    alpha_mean = cv2.blur(matte, window)
    covariance = cv2.blur(guide * matte, window) - mean * alpha_mean
    variance = cv2.blur(guide * guide, window) - mean * mean
    slope = covariance / (variance + 0.001)
    intercept = cv2.blur(alpha_mean - slope * mean, window)
    size = (frame.shape[1], frame.shape[0])
    full_guide = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    alpha = cv2.resize(cv2.blur(slope, window) / 255, size) * full_guide
    alpha += cv2.resize(intercept, size)
    return np.clip(alpha, 0, 1, out=alpha)
