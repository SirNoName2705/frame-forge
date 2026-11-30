"""Atomic 0 ms hot-swappable effect chain combining Eye Contact, Background Blur, and Fault Sim."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from frame_forge.effects.blur import BackgroundBlurEffect
from frame_forge.effects.eye_contact import EyeContactEffect
from frame_forge.effects.fault_sim import FaultSimEffect
from frame_forge.presets import EffectsSettings


@dataclass(frozen=True, slots=True)
class EffectCapabilities:
    """Availability status of local GPU acceleration modules."""

    eye_contact_available: bool
    blur_available: bool


class EffectChain:
    """Thread-safe per-frame effect chain with lock-free atomic settings snapshots."""

    def __init__(
        self,
        nvidia_dir: Path,
        gpu_id: int = 0,
        initial_settings: EffectsSettings | None = None,
    ) -> None:
        self._settings = (initial_settings or EffectsSettings()).sanitized()
        self._settings_lock = threading.Lock()

        self.eye_contact = EyeContactEffect(arsdk_dir=nvidia_dir / "arsdk", gpu_id=gpu_id)
        self.blur = BackgroundBlurEffect(nvidia_dir=nvidia_dir, gpu_id=gpu_id)
        self.fault_sim = FaultSimEffect()

    @property
    def capabilities(self) -> EffectCapabilities:
        return EffectCapabilities(
            eye_contact_available=self.eye_contact.is_available,
            blur_available=self.blur.is_available,
        )

    def get_settings(self) -> EffectsSettings:
        with self._settings_lock:
            return self._settings

    def update_settings(self, settings: EffectsSettings) -> None:
        """Atomically update effect settings for the very next frame (0 ms stream interruption)."""
        clean = settings.sanitized()
        with self._settings_lock:
            self._settings = clean

    def process(self, frame: np.ndarray) -> np.ndarray:
        """Run enabled effects in order on a BGR uint8 frame."""
        cfg = self._settings
        return self.process_with_settings(frame, cfg)

    def process_with_settings(self, frame: np.ndarray, cfg: EffectsSettings) -> np.ndarray:
        """Process one frame using an immutable per-frame settings snapshot."""

        # When Fault Sim ('Kaputt') is active, skip GPU AI models to save power and maximize alibi look
        if cfg.fault_sim_enabled and cfg.fault_sim_intensity > 0.01:
            return self.fault_sim.apply(
                frame,
                enabled=True,
                intensity=cfg.fault_sim_intensity,
                fps_cap=cfg.fault_sim_fps_cap,
                mode=cfg.fault_sim_mode,
            )
        # Clear any held fault frame immediately when fault_sim is off
        self.fault_sim.apply(frame, enabled=False)

        out = frame
        if cfg.eye_contact_enabled and cfg.eye_contact_alpha > 0.001:
            out = self.eye_contact.apply(
                out,
                enabled=True,
                alpha=cfg.eye_contact_alpha,
                lookaway=cfg.eye_contact_lookaway,
            )

        if cfg.blur_enabled and cfg.blur_strength > 0.01:
            out = self.blur.apply(
                out,
                enabled=True,
                strength=cfg.blur_strength,
            )

        return out

    def close(self) -> None:
        self.blur.close()
        self.eye_contact.close()
