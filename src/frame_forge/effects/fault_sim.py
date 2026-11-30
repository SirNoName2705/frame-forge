"""1-click reversible sensor/stream fault simulation ('Kaputt' alibi mode)."""

from __future__ import annotations

import time

import cv2
import numpy as np


class FaultSimEffect:
    """Simulates a failing out-of-focus / overexposed / low-FPS USB webcam without touching hardware."""

    def __init__(self) -> None:
        self._last_update_ts: float = 0.0
        self._held_frame: np.ndarray | None = None
        self._rng = np.random.default_rng(42)

    def apply(
        self,
        bgr_frame: np.ndarray,
        enabled: bool = False,
        intensity: float = 0.85,
        fps_cap: float = 4.0,
        mode: str = "artifact_storm",
    ) -> np.ndarray:
        """Apply realistic degraded webcam artifacts; returns pristine frame immediately when disabled."""
        if not enabled or intensity <= 0.01:
            self._held_frame = None
            return bgr_frame

        now = time.monotonic()
        min_interval = 1.0 / max(1.0, min(30.0, float(fps_cap)))
        if (
            self._held_frame is not None
            and self._held_frame.shape == bgr_frame.shape
            and (now - self._last_update_ts) < min_interval
        ):
            return self._held_frame

        h, w = bgr_frame.shape[:2]
        level = max(0.05, min(1.0, float(intensity)))

        if mode == "freeze_glitch":
            if self._held_frame is not None and self._held_frame.shape == bgr_frame.shape and (now - self._last_update_ts) < min_interval:
                return self._held_frame
            h, w = bgr_frame.shape[:2]
            frozen = cv2.resize(cv2.resize(bgr_frame, (max(16, w // 12), max(16, h // 12)), interpolation=cv2.INTER_AREA),
                                (w, h), interpolation=cv2.INTER_NEAREST)
            if self._rng.random() < 0.35:
                y = int(self._rng.integers(0, max(1, h - 12)))
                frozen[y : y + 12] = np.roll(frozen[y : y + 12], int(self._rng.integers(-w // 8, w // 8)), axis=1)
            self._held_frame = frozen
            self._last_update_ts = now
            return frozen

        if mode == "heavy_pixelation":
            h, w = bgr_frame.shape[:2]
            divisor = max(3, round(4 + level * 18))
            tiny = cv2.resize(bgr_frame, (max(16, w // divisor), max(16, h // divisor)), interpolation=cv2.INTER_AREA)
            pixelated = cv2.resize(tiny, (w, h), interpolation=cv2.INTER_NEAREST)
            self._held_frame = pixelated
            self._last_update_ts = now
            return pixelated

        # 1. Heavy optical defocus + low-bitrate sub-QCIF blockiness
        scale_div = max(4, round(4 + level * 18))
        tiny_w = max(32, w // scale_div)
        tiny_h = max(24, h // scale_div)
        tiny = cv2.resize(bgr_frame, (tiny_w, tiny_h), interpolation=cv2.INTER_AREA)
        ksize = max(5, round(3 + level * 9) * 2 + 1)
        tiny = cv2.GaussianBlur(tiny, (ksize, ksize), 0)

        # 2. Blown-out auto-exposure + green/magenta white-balance drift on tiny buffer (fast!)
        f_tiny = tiny.astype(np.float32)
        gain = 1.0 + 0.55 * level
        bias = 28.0 * level
        f_tiny[:, :, 0] = f_tiny[:, :, 0] * (gain * 0.86) + bias * 0.6  # B
        f_tiny[:, :, 1] = f_tiny[:, :, 1] * (gain * 1.06) + bias * 1.1  # G
        f_tiny[:, :, 2] = f_tiny[:, :, 2] * (gain * 1.15) + bias * 1.3  # R

        # 3. Horizontal USB/UVC readout banding + coarse chroma noise
        band_amp = 14.0 * level
        row_idx = np.arange(tiny_h, dtype=np.float32)[:, None, None]
        phase = float((now * 3.7) % 6.283)
        banding = np.sin(row_idx * 0.65 + phase) * band_amp
        noise = self._rng.normal(0.0, 9.0 * level, size=f_tiny.shape).astype(np.float32)
        degraded_tiny = np.clip(f_tiny + banding + noise, 0.0, 255.0).astype(np.uint8)

        # Upsample with INTER_NEAREST mixed with INTER_LINEAR for authentic broken-MJPG look
        blocky = cv2.resize(degraded_tiny, (w, h), interpolation=cv2.INTER_LINEAR)
        soft_k = max(3, round(level * 6) * 2 + 1)
        degraded = cv2.blur(blocky, (soft_k, soft_k), borderType=cv2.BORDER_REPLICATE)

        self._held_frame = degraded
        self._last_update_ts = now
        return degraded
