"""Disk readiness for the optional AFX denoiser."""

from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path

from frame_forge import afx_packages
from frame_forge.afx_settings import AFX_SAMPLE_RATES
from frame_forge.config import RuntimeConfig
from frame_forge.devices.cuda import cuda_device
from frame_forge.models_catalog import SDK_CORES, format_sm, is_core_installed

_DENOISER = "denoiser"
_DENOISER_LIBRARY = "lib/libnv_audiofx_denoiser.so"


class AfxDenoiserState(Enum):
    GPU_UNAVAILABLE = auto()
    GPU_UNSUPPORTED = auto()
    CORE_MISSING = auto()
    DENOISER_MISSING = auto()
    READY_ON_DISK = auto()


@dataclass(frozen=True, slots=True)
class AfxDenoiserPaths:
    core_library: Path
    feature_library: Path
    runtime_lib_dir: Path
    model: Path


@dataclass(frozen=True, slots=True)
class AfxDenoiserStatus:
    state: AfxDenoiserState
    gpu_name: str
    sm: str | None = None
    paths: AfxDenoiserPaths | None = None


def detect_afx_denoiser(
    config: RuntimeConfig, sample_rate: int = 48_000, denoiser_version: int = 1,
) -> AfxDenoiserStatus:
    """Recheck the selected GPU and local SDK files without loading AFX or downloading models."""
    if sample_rate not in AFX_SAMPLE_RATES:
        raise ValueError(f"Unsupported AFX sample rate: {sample_rate}")
    if denoiser_version not in (1, 2):
        raise ValueError(f'Unsupported Denoiser version: {denoiser_version}')
    gpu_name, capability = cuda_device(config.gpu_id)
    if capability is None:
        return AfxDenoiserStatus(AfxDenoiserState.GPU_UNAVAILABLE, gpu_name)
    sm = format_sm(capability, "afx")
    if sm is None:
        return AfxDenoiserStatus(AfxDenoiserState.GPU_UNSUPPORTED, gpu_name)
    if not is_core_installed(config.paths, SDK_CORES["afx"]):
        return AfxDenoiserStatus(AfxDenoiserState.CORE_MISSING, gpu_name, sm)

    sdk = config.paths.afxsdk_dir
    folder = Path("features") / _DENOISER
    model_family = "denoiser_v2" if denoiser_version == 2 else "denoiser"
    model_name = f"models/sm_{sm}/{model_family}_{sample_rate // 1000}k.trtpkg"
    model = sdk / folder / model_name
    missing = AfxDenoiserStatus(AfxDenoiserState.DENOISER_MISSING, gpu_name, sm)
    if not afx_packages.feature_ready(sdk, _DENOISER, sm, required=(_DENOISER_LIBRARY, model_name)):
        return missing
    try:
        # The installer records a model alias alongside its target in the same SM folder.
        model_dir = sdk.resolve() / folder / Path(model_name).parent
        if model.resolve(strict=True).parent != model_dir:
            return missing
    except (OSError, RuntimeError):
        return missing

    return AfxDenoiserStatus(
        AfxDenoiserState.READY_ON_DISK,
        gpu_name,
        sm,
        AfxDenoiserPaths(
            core_library=sdk / afx_packages.CORE_LIBRARY,
            feature_library=sdk / folder / _DENOISER_LIBRARY,
            runtime_lib_dir=sdk / afx_packages.RUNTIME_LIB_DIR,
            model=model,
        ),
    )
