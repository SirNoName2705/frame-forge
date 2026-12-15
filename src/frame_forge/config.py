"""Portable-First runtime configuration and path resolution for frame-forge."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

from frame_forge.environments import ENVIRONMENTS_SUBDIR, migrate_legacy_hdris
from frame_forge.logger import configure_logging, get_logger

DEFAULT_CAMERA_DEVICE = "auto"
DEFAULT_CAMERA_BY_ID = DEFAULT_CAMERA_DEVICE
DEFAULT_VCAM_DEVICE = "/dev/video10"
DEFAULT_VCAM_LABEL = "Frame Forge Camera"
DEFAULT_GPU_ID = 0
DEFAULT_WIDTH = 1920
DEFAULT_HEIGHT = 1080
DEFAULT_FPS = 30
MAX_SAFE_FOCUS_ABSOLUTE = 850
NGC_KEY_ENV_VARS = ("NGC_CLI_API_KEY", "NGC_API_KEY")


def is_docker_container() -> bool:
    return Path("/.dockerenv").exists()


def detect_portable_root() -> Path | None:
    """Return repository / portable checkout root if running from one, else None."""
    pkg_root = Path(__file__).resolve().parents[2]
    if (pkg_root / "pyproject.toml").is_file() or (pkg_root / "local").is_dir():
        return pkg_root
    cwd = Path.cwd().resolve()
    if (cwd / "pyproject.toml").is_file() or (cwd / "local").is_dir():
        return cwd
    return None


def read_dotenv_values(dotenv_path: Path) -> dict[str, str]:
    """Read literal dotenv assignments without evaluating them."""
    values: dict[str, str] = {}
    for raw_line in dotenv_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        if line.startswith(("export ", "export\t")):
            line = line[len("export") :].strip()
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        if key:
            values.setdefault(key, value)
    return values


def load_dotenv_file(dotenv_path: Path | None = None) -> Path | None:
    """Load runtime overrides from .env without clobbering existing environment values."""
    if dotenv_path is None:
        portable_root = detect_portable_root()
        if portable_root is None:
            return None
        dotenv_path = portable_root / ".env"

    if not dotenv_path.is_file():
        return None

    for key, value in read_dotenv_values(dotenv_path).items():
        # Credentials are resolved when provisioning so edits and removals take effect.
        if key not in NGC_KEY_ENV_VARS:
            os.environ.setdefault(key, value)
    return dotenv_path


@dataclass(frozen=True, slots=True)
class AppPaths:
    """Resolved Portable-First (or XDG fallback) directory layout."""

    portable_root: Path | None
    local_dir: Path
    config_dir: Path
    presets_dir: Path
    nvidia_dir: Path
    nvidia_external_dir: Path
    shim_dir: Path
    environments_dir: Path
    afxsdk_dir: Path
    arsdk_dir: Path
    vfxsdk_dir: Path
    models_dir: Path
    samples_dir: Path
    logs_dir: Path

    def ensure_dirs(self) -> None:
        """Create user-writable runtime directories and move previously installed HDRIs."""
        for directory in (
            self.local_dir,
            self.config_dir,
            self.presets_dir,
            self.nvidia_dir,
            self.shim_dir,
            self.environments_dir,
            self.models_dir,
            self.samples_dir,
            self.logs_dir,
        ):
            directory.mkdir(parents=True, exist_ok=True)
        migrate_legacy_hdris(self.nvidia_dir, self.environments_dir)


@dataclass(frozen=True, slots=True)
class RuntimeConfig:
    """Top-level runtime settings resolved from environment and Portable-First defaults."""

    paths: AppPaths
    camera_device: str = DEFAULT_CAMERA_BY_ID
    vcam_device: str = DEFAULT_VCAM_DEVICE
    gpu_id: int = DEFAULT_GPU_ID
    width: int = DEFAULT_WIDTH
    height: int = DEFAULT_HEIGHT
    fps: int = DEFAULT_FPS
    usb_watchdog_enabled: bool = False


def resolve_paths(local_dir_override: str | Path | None = None) -> AppPaths:
    """Resolve Portable-First ./local/ paths, falling back to XDG only outside a checkout."""
    load_dotenv_file()
    portable_root = detect_portable_root()

    raw_local = local_dir_override or os.environ.get("FRAME_FORGE_LOCAL_DIR")
    if raw_local:
        candidate = Path(raw_local).expanduser()
        if not candidate.is_absolute() and portable_root is not None:
            candidate = portable_root / candidate
        local_dir = candidate.resolve()
        config_dir = local_dir / "config"
        presets_dir = local_dir / "presets"
        nvidia_dir = local_dir / "nvidia"
        samples_dir = local_dir / "samples"
        logs_dir = (portable_root / "logs") if portable_root is not None else (local_dir / "logs")
    elif portable_root is not None:
        local_dir = (portable_root / "local").resolve()
        config_dir = local_dir / "config"
        presets_dir = local_dir / "presets"
        nvidia_dir = local_dir / "nvidia"
        samples_dir = local_dir / "samples"
        logs_dir = (portable_root / "logs").resolve()
    else:
        xdg_config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config").expanduser()
        xdg_data = Path(
            os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share")
        ).expanduser()
        xdg_state = Path(
            os.environ.get("XDG_STATE_HOME", Path.home() / ".local" / "state")
        ).expanduser()
        local_dir = (xdg_data / "frame-forge").resolve()
        config_dir = (xdg_config / "frame-forge").resolve()
        presets_dir = config_dir / "presets"
        nvidia_dir = local_dir / "nvidia"
        samples_dir = local_dir / "samples"
        logs_dir = (xdg_state / "frame-forge" / "logs").resolve()

    env_logs = os.environ.get("FRAME_FORGE_LOGS_DIR")
    if env_logs:
        logs_dir = Path(env_logs).expanduser().resolve()

    return AppPaths(
        portable_root=portable_root,
        local_dir=local_dir,
        config_dir=config_dir,
        presets_dir=presets_dir,
        nvidia_dir=nvidia_dir,
        nvidia_external_dir=nvidia_dir / "external",
        shim_dir=nvidia_dir / "shim",
        environments_dir=local_dir / ENVIRONMENTS_SUBDIR,
        afxsdk_dir=nvidia_dir / "afxsdk",
        arsdk_dir=nvidia_dir / "arsdk",
        vfxsdk_dir=nvidia_dir / "vfxsdk",
        models_dir=nvidia_dir / "models",
        samples_dir=samples_dir,
        logs_dir=logs_dir,
    )


def load_runtime_config(local_dir_override: str | Path | None = None) -> RuntimeConfig:
    """Load RuntimeConfig, initialize logging, and ensure Portable-First directories exist."""
    paths = resolve_paths(local_dir_override=local_dir_override)
    paths.ensure_dirs()
    configure_logging(logs_dir=paths.logs_dir)
    log = get_logger("config")

    camera_device = os.environ.get("FRAME_FORGE_CAMERA_DEVICE", DEFAULT_CAMERA_BY_ID)
    vcam_device = os.environ.get("FRAME_FORGE_VCAM_DEVICE", DEFAULT_VCAM_DEVICE)
    gpu_id = int(os.environ.get("FRAME_FORGE_GPU_ID", str(DEFAULT_GPU_ID)))
    width = int(os.environ.get("FRAME_FORGE_WIDTH", str(DEFAULT_WIDTH)))
    height = int(os.environ.get("FRAME_FORGE_HEIGHT", str(DEFAULT_HEIGHT)))
    fps = int(os.environ.get("FRAME_FORGE_FPS", str(DEFAULT_FPS)))
    watchdog_raw = os.environ.get("FRAME_FORGE_USB_WATCHDOG", "0").strip().lower()
    usb_watchdog_enabled = watchdog_raw in {"1", "true", "yes", "on"}

    log.debug(
        "Resolved runtime config: local_dir=%s vcam=%s gpu=%d %dx%d@%d",
        paths.local_dir,
        vcam_device,
        gpu_id,
        width,
        height,
        fps,
    )
    return RuntimeConfig(
        paths=paths,
        camera_device=camera_device,
        vcam_device=vcam_device,
        gpu_id=gpu_id,
        width=width,
        height=height,
        fps=fps,
        usb_watchdog_enabled=usb_watchdog_enabled,
    )
