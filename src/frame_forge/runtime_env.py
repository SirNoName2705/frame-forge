"""Idempotent runtime environment bootstrap for native Linux NVIDIA AR SDK."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path

from frame_forge.config import AppPaths, resolve_paths
from frame_forge.logger import SESSION_LOG_ENV, configure_logging, get_logger

_BOOTSTRAP_GUARD_ENV = "_FRAME_FORGE_ENV_BOOTSTRAPPED"


def ensure_osrelease_shim(paths: AppPaths) -> Path | None:
    """Return path to libosrelease_shim.so, compiling scripts/osrelease_shim.c if needed."""
    shim_so = paths.arsdk_dir / "libosrelease_shim.so"
    if shim_so.is_file():
        return shim_so

    if paths.portable_root is None or not paths.arsdk_dir.is_dir():
        return None

    shim_src = paths.portable_root / "scripts" / "osrelease_shim.c"
    gcc = shutil.which("gcc")
    if not shim_src.is_file() or not gcc:
        return None

    try:
        subprocess.run(
            [gcc, "-shared", "-fPIC", "-O2", str(shim_src), "-o", str(shim_so), "-ldl"],
            check=True,
            capture_output=True,
            text=True,
            timeout=10.0,
        )
        return shim_so
    except (OSError, subprocess.SubprocessError):
        return None


def compute_required_env_updates(paths: AppPaths) -> dict[str, str]:
    """Compute environment variables required before dynamic linker loads AR/VFX SDKs."""
    updates: dict[str, str] = {}
    has_arsdk = paths.arsdk_dir.is_dir()
    has_vfxsdk = paths.vfxsdk_dir.is_dir()
    if not has_arsdk and not has_vfxsdk:
        return updates

    # C.UTF-8 preserves '.' decimal separator for TensorRT/NvCV while keeping Qt6 & child tools UTF-8 clean.
    if os.environ.get("LC_ALL") != "C.UTF-8":
        updates["LC_ALL"] = "C.UTF-8"

    required_lib_dirs: list[str] = []
    if has_arsdk:
        required_lib_dirs.append(str(paths.arsdk_dir))
        deps_dir = paths.arsdk_dir / "deps"
        if deps_dir.is_dir():
            required_lib_dirs.append(str(deps_dir))
    if has_vfxsdk:
        required_lib_dirs.append(str(paths.vfxsdk_dir))
        vfx_deps_dir = paths.vfxsdk_dir / "deps"
        if vfx_deps_dir.is_dir():
            required_lib_dirs.append(str(vfx_deps_dir))

    current_ld = [p for p in os.environ.get("LD_LIBRARY_PATH", "").split(":") if p]
    missing_ld = [d for d in required_lib_dirs if d not in current_ld]
    if missing_ld:
        deduped_existing = [p for p in current_ld if p not in required_lib_dirs]
        updates["LD_LIBRARY_PATH"] = ":".join([*required_lib_dirs, *deduped_existing])

    shim_so = ensure_osrelease_shim(paths)
    if shim_so is not None:
        current_preload = [p for p in os.environ.get("LD_PRELOAD", "").split(":") if p]
        if str(shim_so) not in current_preload:
            updates["LD_PRELOAD"] = ":".join([str(shim_so), *current_preload])

    return updates


def ensure_nvidia_runtime_env(allow_reexec: bool = True) -> AppPaths:
    """Ensure dynamic-linker env vars for ./local/nvidia/arsdk are active via one-shot execve."""
    paths = resolve_paths()
    paths.ensure_dirs()
    session_log = configure_logging(logs_dir=paths.logs_dir)
    log = get_logger("runtime_env")

    updates = compute_required_env_updates(paths)
    if not updates:
        return paths

    if not allow_reexec or os.environ.get(_BOOTSTRAP_GUARD_ENV) == "1":
        for key, val in updates.items():
            os.environ[key] = val
        log.debug("Applied in-process env updates (no re-exec): %s", list(updates.keys()))
        return paths

    new_env = os.environ.copy()
    new_env.update(updates)
    new_env[_BOOTSTRAP_GUARD_ENV] = "1"
    new_env[SESSION_LOG_ENV] = str(session_log)
    log.info("Re-execing process once to activate local NVIDIA runtime linker paths (session_log=%s)", session_log)
    os.execve(sys.executable, [sys.executable, *sys.argv], new_env)
    return paths
