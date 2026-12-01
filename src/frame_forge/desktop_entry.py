"""Freedesktop / XDG desktop launcher and hicolor icon installer for Linux desktops."""

from __future__ import annotations

import os
import shlex
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from frame_forge.config import detect_portable_root
from frame_forge.logger import get_logger

log = get_logger("desktop_entry")

APP_ID = "frame-forge"


@dataclass(frozen=True, slots=True)
class DesktopInstallResult:
    """Paths written by install_desktop_entry."""

    desktop_file: Path
    icon_file: Path
    exec_command: str


def resolve_xdg_data_home(override: str | Path | None = None) -> Path:
    """Return the user's XDG_DATA_HOME directory (defaults to ~/.local/share)."""
    if override is not None:
        return Path(override).expanduser().resolve()
    raw = os.environ.get("XDG_DATA_HOME", "").strip()
    if raw:
        return Path(raw).expanduser().resolve()
    return (Path.home() / ".local" / "share").resolve()


def bundled_icon_path() -> Path:
    """Return path to the bundled 256x256 PNG application icon."""
    asset = Path(__file__).resolve().parent / "assets" / "frame-forge.png"
    if asset.is_file():
        return asset
    repo_root = detect_portable_root()
    if repo_root is not None:
        fallback = repo_root / "data" / "frame-forge.png"
        if fallback.is_file():
            return fallback
    raise FileNotFoundError("Bundled frame-forge.png icon not found")


def resolve_desktop_exec_command(portable_root: Path | None = None) -> tuple[str, Path | None]:
    """Build a reliable absolute Exec= command that works from KDE/GNOME GUI sessions.

    Graphical desktop sessions often omit ~/.local/bin from PATH, so we resolve
    the absolute path to uv or the virtualenv's frame-forge entrypoint.
    """
    root = portable_root.resolve() if portable_root is not None else detect_portable_root()
    if root is not None and (root / "pyproject.toml").is_file():
        venv_entry = root / ".venv" / "bin" / "frame-forge"
        uv_bin = shutil.which("uv")
        if uv_bin is None:
            for candidate in (Path.home() / ".local" / "bin" / "uv", Path.home() / ".cargo" / "bin" / "uv"):
                if candidate.is_file() and os.access(candidate, os.X_OK):
                    uv_bin = str(candidate)
                    break
        if uv_bin is not None:
            cmd = f"{shlex.quote(str(Path(uv_bin).resolve()))} run --directory {shlex.quote(str(root))} frame-forge"
            return cmd, root
        if venv_entry.is_file() and os.access(venv_entry, os.X_OK):
            return shlex.quote(str(venv_entry)), root

    sibling_entry = Path(sys.executable).resolve().parent / "frame-forge"
    if sibling_entry.is_file() and os.access(sibling_entry, os.X_OK):
        return shlex.quote(str(sibling_entry)), root

    which_entry = shutil.which("frame-forge")
    if which_entry is not None:
        return shlex.quote(str(Path(which_entry).resolve())), root

    return f"{shlex.quote(str(Path(sys.executable).resolve()))} -m frame_forge.app", root


def render_desktop_entry(exec_command: str, working_dir: Path | None = None, icon_value: str = APP_ID) -> str:
    """Render a valid Freedesktop Desktop Entry specification 1.5 file."""
    lines = [
        "[Desktop Entry]",
        "Version=1.5",
        "Type=Application",
        "Name=Frame Forge",
        "GenericName=Webcam Effects Studio",
        "Comment=Local Linux webcam studio with real-time RTX video effects",
        f"Exec={exec_command}",
    ]
    if working_dir is not None:
        lines.append(f"Path={working_dir}")
    lines.extend(
        [
            f"Icon={icon_value}",
            "Terminal=false",
            "Categories=AudioVideo;Video;Qt;",
            "Keywords=webcam;camera;v4l2;rtx;blur;relighting;eye-contact;",
            "StartupNotify=true",
            f"StartupWMClass={APP_ID}",
            "",
        ]
    )
    return "\n".join(lines)


def _refresh_desktop_caches(data_home: Path) -> None:
    """Best-effort refresh of XDG desktop & icon caches for KDE Plasma / GNOME."""
    apps_dir = data_home / "applications"
    icons_root = data_home / "icons" / "hicolor"

    update_db = shutil.which("update-desktop-database")
    if update_db and apps_dir.is_dir():
        subprocess.run([update_db, str(apps_dir)], capture_output=True, check=False, timeout=10)

    gtk_cache = shutil.which("gtk-update-icon-cache")
    if gtk_cache and icons_root.is_dir():
        subprocess.run([gtk_cache, "-f", "-t", str(icons_root)], capture_output=True, check=False, timeout=10)

    for kbuild in ("kbuildsycoca6", "kbuildsycoca5"):
        bin_path = shutil.which(kbuild)
        if bin_path:
            subprocess.run([bin_path, "--noincremental"], capture_output=True, check=False, timeout=15)
            break


def install_desktop_entry(
    xdg_data_home: str | Path | None = None,
    portable_root: Path | None = None,
    refresh_caches: bool = True,
) -> DesktopInstallResult:
    """Install Frame Forge launcher and icon into the user's XDG data directory."""
    data_home = resolve_xdg_data_home(xdg_data_home)
    apps_dir = data_home / "applications"
    icon_dir = data_home / "icons" / "hicolor" / "256x256" / "apps"
    apps_dir.mkdir(parents=True, exist_ok=True)
    icon_dir.mkdir(parents=True, exist_ok=True)

    src_icon = bundled_icon_path()
    dst_icon = icon_dir / f"{APP_ID}.png"
    shutil.copy2(src_icon, dst_icon)

    exec_cmd, work_dir = resolve_desktop_exec_command(portable_root=portable_root)
    desktop_path = apps_dir / f"{APP_ID}.desktop"
    desktop_path.write_text(
        render_desktop_entry(exec_command=exec_cmd, working_dir=work_dir, icon_value=APP_ID),
        encoding="utf-8",
    )
    desktop_path.chmod(0o755)

    if refresh_caches:
        _refresh_desktop_caches(data_home)

    log.info("Installed desktop launcher %s and icon %s (Exec=%s)", desktop_path, dst_icon, exec_cmd)
    return DesktopInstallResult(desktop_file=desktop_path, icon_file=dst_icon, exec_command=exec_cmd)


def uninstall_desktop_entry(
    xdg_data_home: str | Path | None = None,
    refresh_caches: bool = True,
) -> list[Path]:
    """Remove Frame Forge launcher and icon from the user's XDG data directory."""
    data_home = resolve_xdg_data_home(xdg_data_home)
    targets = [
        data_home / "applications" / f"{APP_ID}.desktop",
        data_home / "icons" / "hicolor" / "256x256" / "apps" / f"{APP_ID}.png",
    ]
    removed: list[Path] = []
    for path in targets:
        if path.is_file() or path.is_symlink():
            path.unlink()
            removed.append(path)
            log.info("Removed %s", path)

    if refresh_caches and removed:
        _refresh_desktop_caches(data_home)
    return removed
