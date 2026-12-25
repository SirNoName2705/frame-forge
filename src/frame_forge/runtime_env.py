"""Idempotent runtime environment bootstrap for native Linux NVIDIA AR SDK."""

from __future__ import annotations

import ctypes
import ctypes.util
import os
import re
import shutil
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path

from frame_forge.config import AppPaths, resolve_paths
from frame_forge.logger import SESSION_LOG_ENV, configure_logging, get_logger

_BOOTSTRAP_GUARD_ENV = "_FRAME_FORGE_ENV_BOOTSTRAPPED"
_LIBSTDCXX_SONAME = "libstdc++.so.6"
_PINNED_LIBSTDCXX: ctypes.CDLL | None = None


def _preload_entries(raw: str | None) -> list[str]:
    """Split LD_PRELOAD (glibc accepts ':' and whitespace as separators)."""
    return [p for p in re.split(r"[:\s]+", raw or "") if p]


def _same_file(a: str, b: str) -> bool:
    try:
        return os.path.realpath(a) == os.path.realpath(b)
    except OSError:
        return a == b


def _ldconfig_lookup(soname: str) -> list[str]:
    """Return absolute library paths for a soname from the dynamic linker cache (`ldconfig -p`)."""
    ldconfig = shutil.which("ldconfig") or next(
        (p for p in ("/sbin/ldconfig", "/usr/sbin/ldconfig") if Path(p).is_file()), None
    )
    if ldconfig is None:
        return []
    try:
        res = subprocess.run([ldconfig, "-p"], capture_output=True, text=True, timeout=5.0, check=False)
    except (OSError, subprocess.SubprocessError):
        return []
    found: list[str] = []
    want_64bit = sys.maxsize > 2**32
    for line in res.stdout.splitlines():
        name, sep, target = line.strip().partition(" => ")
        if not sep or name.split(" ", 1)[0] != soname:
            continue
        is_64bit = "64" in name.partition("(")[2]
        if is_64bit == want_64bit:
            found.append(target.strip())
    return found


def resolve_system_libstdcxx(paths: AppPaths | None = None) -> Path | None:
    """Resolve the host/container system `libstdc++.so.6` (never a copy bundled inside NVIDIA SDK dirs)."""
    excluded: list[Path] = []
    if paths is not None:
        excluded = [paths.nvidia_dir.resolve()]

    def _acceptable(candidate: Path) -> bool:
        if not candidate.is_file():
            return False
        real = candidate.resolve()
        return not any(real.is_relative_to(ex) for ex in excluded)

    multiarch = sysconfig.get_config_var("MULTIARCH") or "x86_64-linux-gnu"
    search_dirs = (
        f"/usr/lib/{multiarch}",
        f"/lib/{multiarch}",
        "/usr/lib64",
        "/lib64",
        "/usr/lib",
        "/lib",
    )
    soname = _LIBSTDCXX_SONAME
    for directory in search_dirs:
        candidate = Path(directory) / soname
        if _acceptable(candidate):
            return candidate

    # Fallback for non-standard layouts: ctypes.util / ldconfig cache lookup.
    if ctypes.util.find_library("stdc++") is not None:
        for target in _ldconfig_lookup(soname):
            candidate = Path(target)
            if candidate.is_absolute() and _acceptable(candidate):
                return candidate
    return None


def pin_system_libstdcxx(paths: AppPaths | None = None) -> Path | None:
    """Load system libstdc++ with RTLD_GLOBAL so later RTLD_GLOBAL SDK libs cannot hijack std::ostream symbols.

    Complements LD_PRELOAD for in-process runs without re-exec (e.g. containers that already
    carry the bootstrap guard): global-scope lookups are resolved in load order, so system
    libstdc++ must enter the global scope before libnvARFaceBoxDetection.so (BL-0008).
    """
    global _PINNED_LIBSTDCXX
    lib = resolve_system_libstdcxx(paths)
    if lib is None:
        return None
    if _PINNED_LIBSTDCXX is None:
        try:
            _PINNED_LIBSTDCXX = ctypes.CDLL(str(lib), mode=os.RTLD_GLOBAL | os.RTLD_NOW)
        except OSError as exc:
            get_logger("runtime_env").warning("Could not pin system %s globally: %s", lib, exc)
            return None
    return lib


def sdk_cudart_path(sdk_dir: Path) -> Path:
    relative = Path("external/cuda/lib/libcudart.so.12")
    per_sdk = sdk_dir / relative
    if per_sdk.is_file():
        return per_sdk
    shared = sdk_dir.parent / relative
    return shared if shared.is_file() else per_sdk


def sdk_nvcv_path(nvidia_dir: Path) -> Path:
    """Choose the NvCVImage ABI for VFX consumers when AR and VFX share a SONAME."""
    from frame_forge.sdk_lifecycle import detect_installed_sdk_version, version_gte

    vfx_sdk = nvidia_dir / "vfxsdk"
    vfx_library = vfx_sdk / "lib" / "libNVCVImage.so.1"
    # VFX 1.3.1 requires NvCVImage_GetVersion, which AR 1.2 does not export.
    if vfx_library.is_file() and version_gte(detect_installed_sdk_version(vfx_sdk, "vfx"), "1.3.1"):
        return vfx_library
    for ar_name in ("libNVCVImage.so.1.2.0", "libNVCVImage.so.1"):
        ar_library = nvidia_dir / "arsdk" / "lib" / ar_name
        if ar_library.is_file():
            return ar_library
    return vfx_library


def ensure_osrelease_shim(paths: AppPaths) -> Path | None:
    """Return path to libosrelease_shim.so, compiling scripts/osrelease_shim.c if needed."""
    if not any((sdk / "lib").is_dir() for sdk in (paths.arsdk_dir, paths.vfxsdk_dir)):
        return None
    shim_so = paths.shim_dir / "libosrelease_shim.so"
    if shim_so.is_file():
        return shim_so

    if paths.portable_root is None:
        return None

    shim_src = paths.portable_root / "scripts" / "osrelease_shim.c"
    gcc = shutil.which("gcc")
    if not shim_src.is_file() or not gcc:
        return None

    try:
        paths.shim_dir.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=paths.shim_dir) as temp:
            built = Path(temp) / shim_so.name
            subprocess.run(
                [gcc, "-shared", "-fPIC", "-O2", str(shim_src), "-o", str(built), "-ldl"],
                check=True, capture_output=True, text=True, timeout=10.0,
            )
            built.replace(shim_so)
        return shim_so
    except (OSError, subprocess.SubprocessError):
        return None


def compute_required_env_updates(paths: AppPaths) -> dict[str, str]:
    """Compute environment variables required before dynamic linker loads AR/VFX SDKs."""
    updates: dict[str, str] = {}
    sdk_libs = [sdk / "lib" for sdk in (paths.arsdk_dir, paths.vfxsdk_dir) if (sdk / "lib").is_dir()]
    if not sdk_libs:
        return updates

    # C.UTF-8 preserves '.' decimal separator for TensorRT/NvCV while keeping Qt6 & child tools UTF-8 clean.
    if os.environ.get("LC_ALL") != "C.UTF-8":
        updates["LC_ALL"] = "C.UTF-8"

    runtime_dirs: list[Path] = []
    seen_real: set[Path] = set()
    for sdk in (paths.vfxsdk_dir, paths.arsdk_dir):
        for sub in ("external/cuda/lib", "external/tensorrt/lib"):
            candidate = sdk / sub
            if candidate.is_dir():
                real = candidate.resolve()
                if real not in seen_real:
                    seen_real.add(real)
                    runtime_dirs.append(candidate)
    if not runtime_dirs:
        external = paths.nvidia_external_dir
        runtime_dirs.extend([external / "cuda/lib", external / "tensorrt/lib"])

    required_lib_dirs = [str(d) for d in (*sdk_libs, *runtime_dirs)]
    current_ld = [p for p in os.environ.get("LD_LIBRARY_PATH", "").split(":") if p]
    ordered_ld = required_lib_dirs + [p for p in current_ld if p not in required_lib_dirs]
    if ordered_ld != current_ld:
        updates["LD_LIBRARY_PATH"] = ":".join(ordered_ld)

    current_preload = _preload_entries(os.environ.get("LD_PRELOAD"))
    required_preload: list[str] = []
    shim_so = ensure_osrelease_shim(paths)
    if shim_so is not None:
        required_preload.append(str(shim_so))
    # BL-0008: bind std::ostream symbols to the system libstdc++ before any RTLD_GLOBAL NVIDIA SDK
    # library (libnvARFaceBoxDetection.so leaks a broken weak _ZNSo6sentryC1ERSo).
    libstdcxx = resolve_system_libstdcxx(paths)
    if libstdcxx is not None:
        required_preload.append(str(libstdcxx))
    missing_preload = [
        req for req in required_preload if not any(_same_file(req, cur) for cur in current_preload)
    ]
    if missing_preload:
        kept = [cur for cur in current_preload if not any(_same_file(cur, req) for req in required_preload)]
        updates["LD_PRELOAD"] = ":".join([*required_preload, *kept])

    return updates


def ensure_nvidia_runtime_env(allow_reexec: bool = True, *, prepare_dirs: bool = True) -> AppPaths:
    """Ensure dynamic-linker env vars for the native NVIDIA SDKs are active via one-shot execve."""
    paths = resolve_paths()
    if prepare_dirs:
        paths.ensure_dirs()
    session_log = configure_logging(logs_dir=paths.logs_dir)
    log = get_logger("runtime_env")

    if paths.nvidia_dir.is_dir():
        from frame_forge.sdk_lifecycle import migrate_legacy_sdk_layout

        migrate_legacy_sdk_layout(paths.nvidia_dir)

    updates = compute_required_env_updates(paths)
    if not updates:
        _pin_libstdcxx_if_sdk(paths)
        return paths

    if not allow_reexec or os.environ.get(_BOOTSTRAP_GUARD_ENV) == "1":
        for key, val in updates.items():
            os.environ[key] = val
        log.debug("Applied in-process env updates (no re-exec): %s", list(updates.keys()))
        _pin_libstdcxx_if_sdk(paths)
        return paths

    new_env = os.environ.copy()
    new_env.update(updates)
    new_env[_BOOTSTRAP_GUARD_ENV] = "1"
    new_env[SESSION_LOG_ENV] = str(session_log)
    log.info("Re-execing process once to activate local NVIDIA runtime linker paths (session_log=%s)", session_log)
    os.execve(sys.executable, [sys.executable, *sys.argv], new_env)
    return paths


def _pin_libstdcxx_if_sdk(paths: AppPaths) -> None:
    if not any((sdk / "lib").is_dir() for sdk in (paths.arsdk_dir, paths.vfxsdk_dir)):
        return
    pinned = pin_system_libstdcxx(paths)
    if pinned is None:
        get_logger("runtime_env").warning(
            "System %s not found; NVIDIA AR SDK may hijack std::ostream symbols (BL-0008)", _LIBSTDCXX_SONAME
        )
