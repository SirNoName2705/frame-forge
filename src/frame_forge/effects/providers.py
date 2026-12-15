"""Backend identities and initialization order for background effects."""

from __future__ import annotations

from collections.abc import Callable
from enum import StrEnum
from pathlib import Path
from typing import Protocol

import numpy as np

from frame_forge.effects.blur import BackgroundBlurEffect
from frame_forge.effects.portable import PortableBackground
from frame_forge.presets import DEFAULT_CHROMA_COLOR


class Provider(StrEnum):
    NVIDIA_AR = "nvidia_ar"
    NVIDIA_VFX = "nvidia_vfx"
    TENSORRT_MODNET = "tensorrt_modnet"
    PORTABLE_CPU_ONNX = "portable_cpu_onnx"


class BackgroundProvider(Protocol):
    @property
    def is_available(self) -> bool: ...

    def apply(self, bgr_frame: np.ndarray, *, enabled: bool, strength: float, mode: str,
              studio_dim_darkness: float, chroma_color: str = DEFAULT_CHROMA_COLOR,
              replacement: np.ndarray | None = None) -> np.ndarray: ...

    def close(self) -> None: ...


# The native VFX stage goes first and shares its matte with relighting.
# Standalone providers are initialized lazily only when that stage is unavailable.
# [MODNET-FALLBACK-GATE: BL-0076] `scripts/setup_nvidia_local.sh` provisions MODNet + TensorRT
# builder deps only when `SKIP_VFX_SDK=1`; re-enable default MODNet provisioning there if needed.
BACKGROUND_FALLBACKS: dict[Provider, Callable[[Path, int], BackgroundProvider] | None] = {
    Provider.TENSORRT_MODNET: BackgroundBlurEffect,
    Provider.PORTABLE_CPU_ONNX: PortableBackground,
}


def select_background_fallback(
    nvidia_dir: Path, gpu_id: int,
) -> tuple[Provider | None, BackgroundProvider | None]:
    for provider, factory in BACKGROUND_FALLBACKS.items():
        if factory is not None:
            backend = factory(nvidia_dir, gpu_id)
            if backend.is_available:
                return provider, backend
            backend.close()
    return None, None
