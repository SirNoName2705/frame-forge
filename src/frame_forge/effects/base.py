"""Hot-swappable effects for frames after pre-crop."""

from __future__ import annotations

import threading
import time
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
from frame_forge.pipeline_spec import EARLY_PIPELINE_ORDER, PIPELINE_ORDER
from frame_forge.presets import DEFAULT_BLUR_STRENGTH, MEDIA_BACKGROUND_MODES, EffectsSettings

_VSR_STAGE_SETTINGS = {
    "_denoise": ("denoise_enabled", "denoise_method", "denoise_quality"),
    "_deblur": ("deblur_enabled", "deblur_position", "deblur_quality"),
    "_vsr": ("vsr_enabled", "vsr_position", "vsr_quality"),
}


def fault_active(cfg: EffectsSettings) -> bool:
    return cfg.fault_sim_enabled and cfg.fault_sim_intensity > 0.01


def apply_eye_contact_settings(
    effect: EyeContactEffect, frame: np.ndarray, cfg: EffectsSettings, *, strict: bool = False
) -> np.ndarray:
    return effect.apply(
        frame,
        enabled=cfg.eye_contact_enabled,
        alpha=cfg.eye_contact_alpha,
        lookaway=cfg.eye_contact_lookaway,
        multi_person=cfg.eye_contact_multi_person,
        eye_size_sensitivity=cfg.eye_size_sensitivity,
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
        chroma_color=cfg.chroma_color,
        hide_office_chair=cfg.hide_office_chair,
        mask_precision=cfg.mask_precision,
        background_asset=cfg.background_asset,
        background_hdri=cfg.background_hdri,
        background_same_hdri=cfg.background_same_hdri,
        background_pan_deg=cfg.background_pan_deg,
        background_fov_deg=cfg.background_fov_deg,
        background_gain=cfg.background_gain,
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
    deblur_fallback: str | None = None
    background_fallback: str | None = None
    frame_generation_available: bool = False
    frame_generation_bypassed: bool = False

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
        environments_dir: Path | None = None,
    ) -> None:
        self._settings = (initial_settings or EffectsSettings()).sanitized()
        self._settings_lock = threading.Lock()
        self._pending_vsr_resets: set[str] = set()
        self._background_lock = threading.Lock()
        self._nvidia_dir = nvidia_dir
        self._gpu_id = gpu_id
        self._output_size = output_size
        self._closed = False
        self._background_fallback: str | None = None
        self.gpu_stage_ms = 0.0

        self._denoise = LiveVideoSuperResolution(nvidia_dir, gpu_id, isolate_same_size=True)
        self._webcam_denoise = WebcamDenoiseEffect(nvidia_dir, gpu_id)
        self._deblur = LiveVideoSuperResolution(nvidia_dir, gpu_id, isolate_same_size=True)
        self._vsr = LiveVideoSuperResolution(nvidia_dir, gpu_id)
        self.eye_contact = EyeContactEffect(arsdk_dir=nvidia_dir / "arsdk", gpu_id=gpu_id)
        self.vfx_studio = VFXStudioEngine(nvidia_dir=nvidia_dir, gpu_id=gpu_id, environments_dir=environments_dir)
        if self.vfx_studio.blur_available:
            self.background_provider, self.blur = Provider.NVIDIA_VFX, None
        else:
            self.background_provider, self.blur = select_background_fallback(nvidia_dir, gpu_id)
        self.image_tune = ImageTuneEffect()
        self.fault_sim = FaultSimEffect()
        operations = {
            "vsr": self._apply_upscale,
            "deblur": self._apply_deblur,
            "eye_contact": self._apply_eye_contact,
            "background": self._apply_background,
            "image_tune": self._apply_image_tune,
        }
        self._orders = {}
        for vsr_position, order in (("early", EARLY_PIPELINE_ORDER), ("late", PIPELINE_ORDER)):
            for deblur_position, anchor in (("early", "eye_contact"), ("late", "image_tune")):
                stages = [stage for stage in order if stage != "crop"]
                before = "vsr" if deblur_position == vsr_position else anchor
                stages.insert(stages.index(before), "deblur")
                self._orders[vsr_position, deblur_position] = tuple(operations[stage] for stage in stages)

    @property
    def capabilities(self) -> EffectCapabilities:
        with self._background_lock:
            return self._capabilities()

    def _capabilities(self) -> EffectCapabilities:
        fallback_available = self.blur is not None and self.blur.is_available
        settings = self._settings
        fault_enabled = fault_active(settings)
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
            vsr_fallback=self._vsr.fallback if settings.vsr_enabled and not fault_enabled else None,
            denoise_bypassed=bool(settings.denoise_enabled and denoise_bypassed and not fault_enabled),
            deblur_fallback=(
                self._deblur.fallback if settings.deblur_enabled and not fault_enabled else None
            ),
            background_fallback=(
                self._background_fallback
                if settings.blur_enabled and settings.blur_mode in MEDIA_BACKGROUND_MODES and not fault_enabled
                else None
            ),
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
            previous = self._settings
            if fault_active(clean) and not fault_active(previous):
                self._pending_vsr_resets.update(_VSR_STAGE_SETTINGS)
            for stage, fields in _VSR_STAGE_SETTINGS.items():
                if any(getattr(clean, field) != getattr(previous, field) for field in fields):
                    self._pending_vsr_resets.add(stage)
            self._settings = clean

    def prepare_frame(self) -> EffectsSettings:
        """Release dirty VSR stages on the capture thread, even while input is idle."""
        with self._settings_lock:
            cfg = self._settings
            if not self._pending_vsr_resets:
                return cfg
            pending = self._pending_vsr_resets
            self._pending_vsr_resets = set()
        for stage in pending:
            getattr(self, stage).reset()
        return cfg

    def release_vsr(self) -> None:
        """Release VSR resources when the current run is interrupted."""
        for stage in _VSR_STAGE_SETTINGS:
            getattr(self, stage).reset()

    def process(self, frame: np.ndarray) -> np.ndarray:
        """Run enabled effects in order on a BGR uint8 frame."""
        return self.process_with_settings(frame, self.prepare_frame())

    def process_with_settings(
        self, frame: np.ndarray, cfg: EffectsSettings, *, reset_temporal: bool = False
    ) -> np.ndarray:
        """Process one frame using an immutable per-frame settings snapshot."""
        self.gpu_stage_ms = 0.0
        # When Fault Sim ('Kaputt') is active, skip GPU AI models to save power and maximize alibi look
        if fault_active(cfg):
            self.release_vsr()
            self.release_background()
            self._webcam_denoise.apply(frame, enabled=False, strength=cfg.webcam_denoise_strength)
            return self.fault_sim.apply(
                frame,
                enabled=True,
                intensity=cfg.fault_sim_intensity,
                fps_cap=cfg.fault_sim_fps_cap,
                mode=cfg.fault_sim_mode,
            )
        self.fault_sim.apply(frame, enabled=False)

        start = time.perf_counter()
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
        denoise_bypassed = (
            self._denoise.fallback if cfg.denoise_method == "vsr" else self._webcam_denoise.bypassed
        )
        if cfg.denoise_enabled and not denoise_bypassed:
            self.gpu_stage_ms += (time.perf_counter() - start) * 1000
        for apply in self._orders[cfg.vsr_position, cfg.deblur_position]:
            out = apply(out, cfg)
        return out

    def _apply_eye_contact(self, frame: np.ndarray, cfg: EffectsSettings) -> np.ndarray:
        if cfg.eye_contact_enabled and cfg.eye_contact_alpha > 0.001:
            start = time.perf_counter()
            result = apply_eye_contact_settings(self.eye_contact, frame, cfg)
            if self.eye_contact.is_available:
                self.gpu_stage_ms += (time.perf_counter() - start) * 1000
            return result
        return frame

    def _apply_background(self, frame: np.ndarray, cfg: EffectsSettings) -> np.ndarray:
        # Keep the last frame's status visible while its replacement is rendered.
        if self.vfx_studio.blur_available:
            start = time.perf_counter()
            result = apply_vfx_studio_settings(self.vfx_studio, frame, cfg)
            self._background_fallback = self.vfx_studio.background_fallback
            if cfg.blur_enabled or cfg.relight_enabled:
                self.gpu_stage_ms += (time.perf_counter() - start) * 1000
            return result
        if not cfg.blur_enabled or cfg.blur_mode != "custom":
            self.vfx_studio.release_background()
        if not cfg.blur_enabled:
            self._background_fallback = None
            return frame

        from frame_forge.effects.background_media import style_background

        mode, strength = cfg.blur_mode, cfg.blur_strength
        replacement = None
        fallback = None
        if mode == "custom":
            replacement = self.vfx_studio.custom_background(
                cfg.background_asset, frame, strength, cfg.studio_dim_darkness
            )
            if replacement is None:
                fallback = "media_unavailable"
        elif mode == "hdri":
            fallback = "projection_unavailable"
        if fallback:
            mode, strength = "bokeh", max(strength, DEFAULT_BLUR_STRENGTH)

        result = frame
        with self._background_lock:
            if self.blur is not None:
                start = time.perf_counter()
                result = self.blur.apply(
                    frame,
                    enabled=True,
                    strength=strength,
                    mode=mode,
                    studio_dim_darkness=cfg.studio_dim_darkness,
                    chroma_color=cfg.chroma_color,
                    replacement=replacement,
                )
                if self.background_provider == Provider.TENSORRT_MODNET:
                    self.gpu_stage_ms += (time.perf_counter() - start) * 1000

        if result is frame and cfg.blur_mode in MEDIA_BACKGROUND_MODES:
            result = style_background(frame, max(strength, DEFAULT_BLUR_STRENGTH))
            fallback = "full_frame_blur"
        self._background_fallback = fallback
        return result

    def release_background(self) -> None:
        self.vfx_studio.release_background()
        self._background_fallback = None

    def _apply_image_tune(self, frame: np.ndarray, cfg: EffectsSettings) -> np.ndarray:
        if cfg.image_tune_enabled:
            return apply_image_tune_settings(self.image_tune, frame, cfg)
        return frame

    def _apply_deblur(self, frame: np.ndarray, cfg: EffectsSettings) -> np.ndarray:
        start = time.perf_counter()
        result = self._deblur.apply(
            frame, enabled=cfg.deblur_enabled, quality=cfg.deblur_quality, strength=cfg.deblur_strength,
        )
        if cfg.deblur_enabled and not self._deblur.fallback:
            self.gpu_stage_ms += (time.perf_counter() - start) * 1000
        return result

    def _apply_upscale(self, frame: np.ndarray, cfg: EffectsSettings) -> np.ndarray:
        start = time.perf_counter()
        result = self._vsr.apply(
            frame, enabled=cfg.vsr_enabled, quality=cfg.vsr_quality, strength=cfg.vsr_strength,
            output_size=self._output_size,
        )
        if cfg.vsr_enabled and not self._vsr.fallback:
            self.gpu_stage_ms += (time.perf_counter() - start) * 1000
        return result

    def close(self) -> None:
        self._vsr.close()
        self._deblur.close()
        self._denoise.close()
        self._webcam_denoise.close()
        with self._background_lock:
            self._closed = True
            if self.blur is not None:
                self.blur.close()
        self.vfx_studio.close()
        self.eye_contact.close()
