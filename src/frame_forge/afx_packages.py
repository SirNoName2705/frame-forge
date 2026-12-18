"""Filesystem layout of NVIDIA's Linux Audio Effects SDK 3.0.0."""

from pathlib import Path

RESOURCE = "nvidia/maxine/maxine_linux_audio_effects_sdk:3.0.0"
ARCHIVE = "NVIDIA_AFX_SDK_Linux_3.0.0.12.tar.gz"
CORE_LIBRARY = "nvafx/lib/libnv_audiofx.so"
RUNTIME_LIB_DIR = "external/cuda/lib"
GPU_CODES = {
    "75": "t4", "80": "a100", "86": "a2", "89": "l4", "90": "h100",
    "100": "b200", "120": "rtx_pro_6000",
}
RATES = {
    "denoiser": ("16k", "48k"),
    "dereverb": ("16k", "48k"),
    "dereverb_denoiser": ("16k", "48k"),
    "studio_voice": ("16k", "48k"),
    "superres": ("8k_to_16k", "16k_to_48k"),
}
CORE_FILES = (
    CORE_LIBRARY,
    "features/download_features.sh",
    f"{RUNTIME_LIB_DIR}/libcudart.so.12",
    f"{RUNTIME_LIB_DIR}/libcudnn.so.9",
    f"{RUNTIME_LIB_DIR}/libnvinfer.so.10",
)


def feature_ready(sdk: Path, effect: str, sm: str, *, required: tuple[str, ...] = (),
    verify_all: bool = True,) -> bool:
    """Check all libraries and models recorded after both variants passed verification."""
    folder = sdk / "features" / effect
    try:
        files = (folder / f".installed-sm{sm}").read_text().splitlines()
        return bool(files) and all(name in files for name in required) and all(
            (folder / name).is_file() and (folder / name).stat().st_size > 0
            for name in (files if verify_all else required)
        )
    except (OSError, UnicodeError):
        return False
