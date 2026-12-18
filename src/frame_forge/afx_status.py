"""Disk readiness for optional AFX models."""

from dataclasses import dataclass
from enum import Enum, auto
from pathlib import Path

from frame_forge import afx_packages
from frame_forge.afx_settings import AFX_SAMPLE_RATES, STUDIO_VOICE_EFFECT
from frame_forge.config import RuntimeConfig
from frame_forge.devices.cuda import cuda_device
from frame_forge.models_catalog import SDK_CORES, format_sm, is_core_installed

_CLEANUP_EFFECTS = ("denoiser", "dereverb", "dereverb_denoiser")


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
    profile_model: Path | None = None


@dataclass(frozen=True, slots=True)
class AfxDenoiserStatus:
    state: AfxDenoiserState
    gpu_name: str
    sm: str | None = None
    paths: AfxDenoiserPaths | None = None


def detect_afx_denoiser(
    config: RuntimeConfig, sample_rate: int = 48_000, denoiser_version: int = 1,
) -> AfxDenoiserStatus:
    return detect_afx_cleanup(config, sample_rate, "denoiser", denoiser_version)


def detect_afx_cleanup(
    config: RuntimeConfig, sample_rate: int, effect: str, denoiser_version: int = 1,
) -> AfxDenoiserStatus:
    """Recheck the selected GPU and local SDK files without loading AFX or downloading models."""
    if sample_rate not in AFX_SAMPLE_RATES:
        raise ValueError(f"Unsupported AFX sample rate: {sample_rate}")
    if effect not in _CLEANUP_EFFECTS:
        raise ValueError(f'Unsupported AFX Cleanup effect: {effect}')
    if denoiser_version not in (1, 2) or (effect != 'denoiser' and denoiser_version != 1):
        raise ValueError(f'Unsupported Denoiser version: {denoiser_version}')
    model_family = "denoiser_v2" if denoiser_version == 2 else effect
    return _detect(config, effect, effect, f"{model_family}_{sample_rate // 1000}k.trtpkg")


def detect_studio_voice(config: RuntimeConfig) -> AfxDenoiserStatus:
    return _detect(config, "studio_voice", STUDIO_VOICE_EFFECT, f"{STUDIO_VOICE_EFFECT}_48k.trtpkg")


def _detect(config: RuntimeConfig, package: str, effect: str, model_file: str) -> AfxDenoiserStatus:
    gpu_name, capability = cuda_device(config.gpu_id)
    if capability is None:
        return AfxDenoiserStatus(AfxDenoiserState.GPU_UNAVAILABLE, gpu_name)
    sm = format_sm(capability, "afx")
    if sm is None:
        return AfxDenoiserStatus(AfxDenoiserState.GPU_UNSUPPORTED, gpu_name)
    if not is_core_installed(config.paths, SDK_CORES["afx"]):
        return AfxDenoiserStatus(AfxDenoiserState.CORE_MISSING, gpu_name, sm)

    sdk = config.paths.afxsdk_dir
    folder = Path("features") / package
    library_name = f"lib/libnv_audiofx_{effect}.so"
    model_name = f"models/sm_{sm}/{model_file}"
    model = sdk / folder / model_name
    missing = AfxDenoiserStatus(AfxDenoiserState.DENOISER_MISSING, gpu_name, sm)
    studio = effect == STUDIO_VOICE_EFFECT
    if not afx_packages.feature_ready(sdk, package, sm, required=(library_name, model_name), verify_all=not studio):
        return missing
    if not _in_model_dir(model, sdk):
        return missing

    profile_model = None
    if studio:
        profile_name = f"models/sm_{sm}/studio_voice_mic_profile_48k.trtpkg"
        candidate = sdk / folder / profile_name
        if (
            afx_packages.feature_ready(sdk, package, sm, required=(profile_name,), verify_all=False)
            and _in_model_dir(candidate, sdk)
        ):
            profile_model = candidate

    return AfxDenoiserStatus(
        AfxDenoiserState.READY_ON_DISK,
        gpu_name,
        sm,
        AfxDenoiserPaths(
            core_library=sdk / afx_packages.CORE_LIBRARY,
            feature_library=sdk / folder / library_name,
            runtime_lib_dir=sdk / afx_packages.RUNTIME_LIB_DIR,
            model=model,
            profile_model=profile_model,
        ),
    )


def _in_model_dir(model: Path, sdk: Path) -> bool:
    # The installer records a model alias and its target in the same SM folder.
    try:
        return model.resolve(strict=True).parent == sdk.resolve() / model.parent.relative_to(sdk)
    except (OSError, RuntimeError):
        return False
