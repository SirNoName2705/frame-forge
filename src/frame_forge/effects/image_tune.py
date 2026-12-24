"""Fast LUT/CLAHE image tuning: backlight/shadow lift, color temperature, and post-crop sharpen."""

from __future__ import annotations

import threading

import cv2
import numpy as np


class ImageTuneEffect:
    """Zero-dependency real-time tone, color-temperature, and unsharp-mask post-processor."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._temp_key: float | None = None
        self._temp_lut_bgr: np.ndarray | None = None
        self._shadow_key: float | None = None
        self._shadow_lut: np.ndarray | None = None

    def _get_shadow_lut(self, lift: float) -> np.ndarray:
        key = round(float(lift), 3)
        if self._shadow_key == key and self._shadow_lut is not None:
            return self._shadow_lut
        x = np.linspace(0.0, 1.0, 256, dtype=np.float32)
        # Lift dark/midtones smoothly via gamma < 1 while tapering off above 0.82 to protect highlights
        gamma = max(0.52, 1.0 - 0.42 * key)
        lifted = np.power(np.clip(x, 1e-6, 1.0), gamma)
        highlight_protect = np.clip((x - 0.78) / 0.22, 0.0, 1.0)
        curve = x * highlight_protect + lifted * (1.0 - highlight_protect)
        blended = x + key * (curve - x)
        lut = np.clip(np.round(blended * 255.0), 0.0, 255.0).astype(np.uint8)
        self._shadow_key = key
        self._shadow_lut = lut
        return lut

    def _get_temp_lut(self, color_temp: float) -> np.ndarray:
        key = round(float(color_temp), 3)
        if self._temp_key == key and self._temp_lut_bgr is not None:
            return self._temp_lut_bgr
        x = np.linspace(0.0, 1.0, 256, dtype=np.float32)
        # Weight strongest in midtones (sin curve) so pure black (0) and pure white (255) never clip/tint
        midtone = np.sin(x * np.pi)
        shift = float(key) * 22.0 * midtone
        b = np.clip(np.round(x * 255.0 - shift), 0.0, 255.0).astype(np.uint8)
        g = np.clip(np.round(x * 255.0 + shift * 0.16), 0.0, 255.0).astype(np.uint8)
        r = np.clip(np.round(x * 255.0 + shift), 0.0, 255.0).astype(np.uint8)
        lut = np.stack([b, g, r], axis=-1).reshape(256, 1, 3)
        self._temp_key = key
        self._temp_lut_bgr = lut
        return lut

    def apply(
        self,
        bgr_frame: np.ndarray,
        enabled: bool = False,
        shadow_lift: float = 0.0,
        color_temp: float = 0.0,
        sharpen_amount: float = 0.0,
        brightness: float = 0.0,
        contrast: float = 0.0,
        saturation: float = 0.0,
    ) -> np.ndarray:
        """Apply optional shadow/backlight lift, color temperature LUT, and post-crop sharpen."""
        if not enabled:
            return bgr_frame
        if (
            not (brightness or contrast or saturation)
            and shadow_lift <= 0.01
            and abs(color_temp) <= 0.01
            and sharpen_amount <= 0.01
        ):
            return bgr_frame

        out = bgr_frame
        with self._lock:
            if brightness or contrast:
                gray_levels = np.arange(256, dtype=np.float32)
                levels = (gray_levels - 127.5) * (1 + contrast) + 127.5 + 255 * brightness
                out = cv2.LUT(out, np.clip(np.round(levels), 0, 255).astype(np.uint8))

            if saturation:
                hsv = cv2.cvtColor(out, cv2.COLOR_BGR2HSV)
                hsv[:, :, 1] = np.clip(np.round(hsv[:, :, 1] * (1 + saturation)), 0, 255).astype(np.uint8)
                out = cv2.cvtColor(hsv, cv2.COLOR_HSV2BGR)

            if shadow_lift > 0.01:
                ycrcb = cv2.cvtColor(out, cv2.COLOR_BGR2YCrCb)
                y_orig = ycrcb[:, :, 0]
                y_lifted = cv2.LUT(y_orig, self._get_shadow_lut(shadow_lift))
                clahe = cv2.createCLAHE(clipLimit=1.1 + 2.0 * float(shadow_lift), tileGridSize=(8, 8))
                y_clahe = clahe.apply(y_lifted)
                clahe_mix = min(0.55, 0.55 * float(shadow_lift))
                ycrcb[:, :, 0] = cv2.addWeighted(y_clahe, clahe_mix, y_lifted, 1.0 - clahe_mix, 0.0)
                out = cv2.cvtColor(ycrcb, cv2.COLOR_YCrCb2BGR)

            if abs(color_temp) > 0.01:
                out = cv2.LUT(out, self._get_temp_lut(color_temp))

            if sharpen_amount > 0.01:
                blurred = cv2.GaussianBlur(out, (0, 0), sigmaX=1.15)
                amount = 0.90 * float(sharpen_amount)
                out = cv2.addWeighted(out, 1.0 + amount, blurred, -amount, 0.0)

        return out
