"""Atomic 0 ms hot-swappable effect chain: Eye Contact -> VFX Relighting/Blur/StudioDim -> Image Tune -> Fault Sim."""

from __future__ import annotations

import threading
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from frame_forge.effects.eye_contact import EyeContactEffect
from frame_forge.effects.fault_sim import FaultSimEffect
from frame_forge.effects.image_tune import ImageTuneEffect
from frame_forge.effects.providers import Provider, select_background_fallback
from frame_forge.effects.vfx_studio import VFXStudioEngine
from frame_forge.presets import EffectsSettings


@dataclass(frozen=True, slots=True)
class EffectCapabilities:
    """Availability status of local GPU acceleration modules."""

    eye_contact_available: bool
    blur_available: bool
    relighting_available: bool = False
    vfx_blur_available: bool = False
    background_provider: Provider | None = None

    @property
    def eye_contact_provider(self) -> Provider | None:
        return Provider.NVIDIA_AR if self.eye_contact_available else None

    @property
    def relighting_provider(self) -> Provider | None:
        return Provider.NVIDIA_VFX if self.relighting_available else None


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
        self._background_lock = threading.Lock()
        self._nvidia_dir = nvidia_dir
        self._gpu_id = gpu_id
        self._closed = False

        self.eye_contact = EyeContactEffect(arsdk_dir=nvidia_dir / "arsdk", gpu_id=gpu_id)
        self.vfx_studio = VFXStudioEngine(nvidia_dir=nvidia_dir, gpu_id=gpu_id)
        if self.vfx_studio.blur_available:
            self.background_provider, self.blur = Provider.NVIDIA_VFX, None
        else:
            self.background_provider, self.blur = select_background_fallback(nvidia_dir, gpu_id)
        self.image_tune = ImageTuneEffect()
        self.fault_sim = FaultSimEffect()

    @property
    def capabilities(self) -> EffectCapabilities:
        with self._background_lock:
            return self._capabilities()

    def _capabilities(self) -> EffectCapabilities:
        fallback_available = self.blur is not None and self.blur.is_available
        return EffectCapabilities(
            eye_contact_available=self.eye_contact.is_available,
            blur_available=bool(self.vfx_studio.blur_available or fallback_available),
            relighting_available=self.vfx_studio.relighting_available,
            vfx_blur_available=self.vfx_studio.blur_available,
            background_provider=self.background_provider,
        )

    def reload_background_fallback(self) -> EffectCapabilities:
        with self._background_lock:
            if (not self._closed and not self.vfx_studio.blur_available
                    and self.background_provider != Provider.TENSORRT_MODNET):
                provider, blur = select_background_fallback(self._nvidia_dir, self._gpu_id)
                previous = self.blur
                self.background_provider, self.blur = provider, blur
                if previous is not None:
                    previous.close()
            return self._capabilities()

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
        self.fault_sim.apply(frame, enabled=False)

        out = frame
        if cfg.eye_contact_enabled and cfg.eye_contact_alpha > 0.001:
            out = self.eye_contact.apply(
                out,
                enabled=True,
                alpha=cfg.eye_contact_alpha,
                lookaway=cfg.eye_contact_lookaway,
            )

        if self.vfx_studio.blur_available:
            out = self.vfx_studio.apply(
                out,
                blur_enabled=cfg.blur_enabled,
                blur_mode=cfg.blur_mode,
                blur_strength=cfg.blur_strength,
                studio_dim_darkness=cfg.studio_dim_darkness,
                relight_enabled=cfg.relight_enabled,
                relight_alpha=cfg.relight_alpha,
                relight_hdr=cfg.relight_hdr,
                relight_pan_deg=cfg.relight_pan_deg,
                relight_brightness=cfg.relight_brightness,
            )
        elif cfg.blur_enabled:
            with self._background_lock:
                if self.blur is not None:
                    out = self.blur.apply(
                        out,
                        enabled=True,
                        strength=cfg.blur_strength,
                        mode=cfg.blur_mode,
                        studio_dim_darkness=cfg.studio_dim_darkness,
                    )

        if cfg.image_tune_enabled:
            out = self.image_tune.apply(
                out,
                enabled=True,
                shadow_lift=cfg.shadow_lift,
                color_temp=cfg.color_temp,
                sharpen_amount=cfg.sharpen_amount,
            )

        return out

    def close(self) -> None:
        with self._background_lock:
            self._closed = True
            if self.blur is not None:
                self.blur.close()
        self.vfx_studio.close()
        self.eye_contact.close()
