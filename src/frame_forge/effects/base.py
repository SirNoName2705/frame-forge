"""Hot-swappable effects for frames after pre-crop."""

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
from frame_forge.effects.vsr import LiveVideoSuperResolution, vsr_runtime_installed
from frame_forge.effects.webcam_denoise import WebcamDenoiseEffect
from frame_forge.presets import EffectsSettings


def apply_eye_contact_settings(
    effect: EyeContactEffect, frame: np.ndarray, cfg: EffectsSettings, *, strict: bool = False
) -> np.ndarray:
    return effect.apply(
        frame,
        enabled=cfg.eye_contact_enabled,
        alpha=cfg.eye_contact_alpha,
        lookaway=cfg.eye_contact_lookaway,
        strict=strict,
    )


def apply_vfx_studio_settings(
    effect: VFXStudioEngine, frame: np.ndarray, cfg: EffectsSettings, *, strict: bool = False
) -> np.ndarray:
    return effect.apply(
        frame,
        blur_enabled=cfg.blur_enabled,
        blur_mode=cfg.blur_mode,
        blur_strength=cfg.blur_strength,
        studio_dim_darkness=cfg.studio_dim_darkness,
        relight_enabled=cfg.relight_enabled,
        relight_alpha=cfg.relight_alpha,
        relight_hdr=cfg.relight_hdr,
        relight_pan_deg=cfg.relight_pan_deg,
        relight_brightness=cfg.relight_brightness,
        strict=strict,
    )


def apply_image_tune_settings(
    effect: ImageTuneEffect, frame: np.ndarray, cfg: EffectsSettings
) -> np.ndarray:
    return effect.apply(
        frame,
        enabled=cfg.image_tune_enabled,
        shadow_lift=cfg.shadow_lift,
        color_temp=cfg.color_temp,
        sharpen_amount=cfg.sharpen_amount,
    )


@dataclass(frozen=True, slots=True)
class EffectCapabilities:
    """Availability status of local GPU acceleration modules."""

    eye_contact_available: bool
    blur_available: bool
    relighting_available: bool = False
    vfx_blur_available: bool = False
    background_provider: Provider | None = None
    vsr_available: bool = False
    vsr_fallback: str | None = None
    denoise_bypassed: bool = False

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
        *,
        output_size: tuple[int, int] | None = None,
    ) -> None:
        self._settings = (initial_settings or EffectsSettings()).sanitized()
        self._settings_lock = threading.Lock()
        self._background_lock = threading.Lock()
        self._nvidia_dir = nvidia_dir
        self._gpu_id = gpu_id
        self._output_size = output_size
        self._closed = False

        self._denoise = LiveVideoSuperResolution(nvidia_dir, gpu_id, isolate_denoise=True)
        self._webcam_denoise = WebcamDenoiseEffect(nvidia_dir, gpu_id)
        self._vsr = LiveVideoSuperResolution(nvidia_dir, gpu_id)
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
        settings = self._settings
        fault_active = settings.fault_sim_enabled and settings.fault_sim_intensity > 0.01
        denoise_bypassed = (
            self._webcam_denoise.bypassed if settings.denoise_method == "webcam" else self._denoise.fallback
        )
        return EffectCapabilities(
            eye_contact_available=self.eye_contact.is_available,
            blur_available=bool(self.vfx_studio.blur_available or fallback_available),
            relighting_available=self.vfx_studio.relighting_available,
            vfx_blur_available=self.vfx_studio.blur_available,
            background_provider=self.background_provider,
            vsr_available=vsr_runtime_installed(self._nvidia_dir),
            vsr_fallback=self._vsr.fallback if settings.vsr_enabled and not fault_active else None,
            denoise_bypassed=bool(settings.denoise_enabled and denoise_bypassed and not fault_active),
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

    def process_with_settings(
        self, frame: np.ndarray, cfg: EffectsSettings, *, reset_temporal: bool = False
    ) -> np.ndarray:
        """Process one frame using an immutable per-frame settings snapshot."""
        # When Fault Sim ('Kaputt') is active, skip GPU AI models to save power and maximize alibi look
        if cfg.fault_sim_enabled and cfg.fault_sim_intensity > 0.01:
            self._webcam_denoise.apply(frame, enabled=False, strength=cfg.webcam_denoise_strength)
            return self.fault_sim.apply(
                frame,
                enabled=True,
                intensity=cfg.fault_sim_intensity,
                fps_cap=cfg.fault_sim_fps_cap,
                mode=cfg.fault_sim_mode,
            )
        self.fault_sim.apply(frame, enabled=False)

        out = self._denoise.apply(
            frame,
            enabled=cfg.denoise_enabled and cfg.denoise_method == "vsr",
            quality=cfg.denoise_quality,
            strength=cfg.denoise_strength,
        )
        out = self._webcam_denoise.apply(
            out,
            enabled=cfg.denoise_enabled and cfg.denoise_method == "webcam",
            strength=cfg.webcam_denoise_strength,
            reset_temporal=reset_temporal,
        )
        if cfg.vsr_position == "early":
            out = self._apply_vsr(out, cfg)

        if cfg.eye_contact_enabled and cfg.eye_contact_alpha > 0.001:
            out = apply_eye_contact_settings(self.eye_contact, out, cfg)

        if self.vfx_studio.blur_available:
            out = apply_vfx_studio_settings(self.vfx_studio, out, cfg)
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

        if cfg.vsr_position == "late":
            out = self._apply_vsr(out, cfg)

        if cfg.image_tune_enabled:
            out = apply_image_tune_settings(self.image_tune, out, cfg)

        return out

    def _apply_vsr(self, frame: np.ndarray, cfg: EffectsSettings) -> np.ndarray:
        return self._vsr.apply(
            frame,
            enabled=cfg.vsr_enabled,
            quality=cfg.vsr_quality,
            strength=cfg.vsr_strength,
            output_size=self._output_size,
        )

    def close(self) -> None:
        self._vsr.close()
        self._denoise.close()
        self._webcam_denoise.close()
        with self._background_lock:
            self._closed = True
            if self.blur is not None:
                self.blur.close()
        self.vfx_studio.close()
        self.eye_contact.close()
