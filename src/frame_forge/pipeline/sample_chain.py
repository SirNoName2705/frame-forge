"""Reorderable offline sample processing with the production video effects."""

from __future__ import annotations

from collections.abc import Callable
from contextlib import ExitStack
from dataclasses import dataclass, field, replace
from functools import partial
from pathlib import Path
from typing import Self

import cv2
import numpy as np

from frame_forge.effects.base import (
    apply_eye_contact_settings,
    apply_image_tune_settings,
    apply_vfx_studio_settings,
)
from frame_forge.effects.eye_contact import EyeContactEffect
from frame_forge.effects.image_tune import ImageTuneEffect
from frame_forge.effects.vfx_studio import VFXStudioEngine
from frame_forge.effects.vsr import VideoSuperResolution
from frame_forge.effects.vsr_worker import IsolatedDenoise
from frame_forge.pipeline.controller import apply_pre_crop
from frame_forge.pipeline_spec import PIPELINE_ORDER, SAMPLE_STAGES, VSR_SAME_SIZE_QUALITIES
from frame_forge.presets import CropRect, EffectsSettings

MIN_BACKGROUND_WIDTH = 512
MIN_BACKGROUND_HEIGHT = 288


@dataclass(frozen=True, slots=True)
class SampleChainConfig:
    """Stage order and fixed BGR sample settings for one benchmark run."""

    order: tuple[str, ...] = PIPELINE_ORDER
    crop: CropRect = field(default_factory=CropRect)
    output_size: tuple[int, int] = (1920, 1080)
    effects: EffectsSettings = field(default_factory=EffectsSettings)
    vsr_quality: int = 3
    vsr_strength: float = 1.0
    denoise_quality: int = 10
    denoise_strength: float = 1.0


def _background_size_supported(size: tuple[int, int]) -> bool:
    return size[0] >= MIN_BACKGROUND_WIDTH and size[1] >= MIN_BACKGROUND_HEIGHT


class SampleChain:
    """Process a fixed-size BGR sample without the live camera or preview loop."""

    def __init__(
        self,
        config: SampleChainConfig,
        *,
        frame_size: tuple[int, int],
        nvidia_dir: Path,
        gpu_id: int = 0,
    ) -> None:
        order = tuple(config.order)
        if set(order).difference(SAMPLE_STAGES) or len(set(order)) != len(order):
            raise ValueError(f"Unknown or repeated stages in sample chain: {order}")
        if "crop" in order and order[0] != "crop":
            raise ValueError("Crop must be the first stage in the sample chain")
        if min(*frame_size, *config.output_size) <= 0:
            raise ValueError("Input and output dimensions must be positive")

        self._frame_size = frame_size
        self._crop = replace(config.crop, enabled=config.crop.enabled and "crop" in order)
        _, _, width, height = self._crop.clamp_to_frame(*frame_size)
        self.crop_size = (width, height)
        self.output_size = self.crop_size
        if "vsr" in order and "bicubic" in order:
            raise ValueError("Choose one scaler per chain")
        if "bicubic" in order or (
            "vsr" in order and config.vsr_quality not in VSR_SAME_SIZE_QUALITIES
        ):
            self.output_size = config.output_size

        effects = config.effects.sanitized()
        use_background = "background" in order and (effects.blur_enabled or effects.relight_enabled)
        if use_background and not _background_size_supported(self.crop_size):
            if "vsr" not in order or not _background_size_supported(self.output_size):
                raise ValueError("NVIDIA GreenScreen needs at least 512×288 after crop or VSR")
            if order.index("vsr") > order.index("background"):
                stages = list(order)
                stages.remove("vsr")
                stages.insert(stages.index("background"), "vsr")
                order = tuple(stages)

        self.order = order
        operations: dict[str, Callable[[np.ndarray], np.ndarray]] = {"crop": self.crop_frame}
        if "bicubic" in order:
            operations["bicubic"] = partial(
                cv2.resize, dsize=config.output_size, interpolation=cv2.INTER_CUBIC
            )
        with ExitStack() as resources:
            if "eye_contact" in order and effects.eye_contact_enabled:
                eye_contact = EyeContactEffect(arsdk_dir=nvidia_dir / "arsdk", gpu_id=gpu_id)
                resources.callback(eye_contact.close)
                if not eye_contact.is_available:
                    raise RuntimeError("NVIDIA Eye Contact is unavailable")
                operations["eye_contact"] = partial(
                    apply_eye_contact_settings, eye_contact, cfg=effects, strict=True
                )
            if use_background:
                background = VFXStudioEngine(nvidia_dir=nvidia_dir, gpu_id=gpu_id)
                resources.callback(background.close)
                if not background.blur_available:
                    raise RuntimeError("NVIDIA GreenScreen and Background Blur are unavailable")
                if effects.relight_enabled and not background.relighting_available:
                    raise RuntimeError("NVIDIA Relighting is unavailable")
                operations["background"] = partial(
                    apply_vfx_studio_settings, background, cfg=effects, strict=True
                )
            if "denoise" in order:
                if config.denoise_quality not in range(8, 12):
                    raise ValueError("Denoise requires quality 8–11")
                before_denoise = order[: order.index("denoise")]
                denoise_size = (
                    self.output_size
                    if {"bicubic", "vsr"}.intersection(before_denoise)
                    else self.crop_size
                )
                denoise = IsolatedDenoise(
                    *denoise_size,
                    quality=config.denoise_quality,
                    strength=config.denoise_strength,
                    nvidia_dir=nvidia_dir,
                    gpu_id=gpu_id,
                )
                resources.callback(denoise.close)
                operations["denoise"] = denoise.process
            if "vsr" in order:
                vsr = VideoSuperResolution(
                    *self.output_size,
                    quality=config.vsr_quality,
                    strength=config.vsr_strength,
                    nvidia_dir=nvidia_dir,
                    gpu_id=gpu_id,
                )
                resources.callback(vsr.close)
                operations["vsr"] = vsr.process
            if "image_tune" in order and effects.image_tune_enabled:
                operations["image_tune"] = partial(
                    apply_image_tune_settings, ImageTuneEffect(), cfg=effects
                )
            self._resources = resources.pop_all()
        self._operations = tuple(operations[stage] for stage in order if stage in operations)
        self._closed = False

    def crop_frame(self, frame: np.ndarray) -> np.ndarray:
        """Return the exact pre-crop that the configured chain uses."""
        return apply_pre_crop(frame, self._crop)

    def apply(self, frame: np.ndarray) -> np.ndarray:
        """Run the configured stages and propagate native effect failures."""
        if self._closed:
            raise RuntimeError("Sample chain is closed")
        width, height = self._frame_size
        if frame.dtype != np.uint8 or frame.shape != (height, width, 3):
            raise ValueError(f"Expected a {width}×{height} BGR uint8 frame")
        for operation in self._operations:
            frame = operation(frame)
        return frame

    def close(self) -> None:
        self._closed = True
        self._resources.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()
