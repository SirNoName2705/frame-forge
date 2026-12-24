"""Versioned side-by-side lifecycle management for native NVIDIA Maxine SDKs (VFX, AR, AFX).

Guarantees:
- Zero auto-delete: neither migrations, upgrades, rollbacks, nor failed staging runs ever
  automatically delete existing installed SDK versions, feature models, or cached archives.
- Version-bound external runtime sharing: CUDA/TensorRT runtimes (~4.3 GiB) are shared in
  signature-named pools (`external-<sig>/`) so newer SDKs never overwrite older offline runtimes.
- Atomic symlink switching: active runtime paths (`vfxsdk`, `arsdk`, `afxsdk`, `external`)
  switch atomically via temporary symlinks + `os.replace`.
"""

from __future__ import annotations

import fcntl
import json
import os
import re
import shutil
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from frame_forge import afx_packages
from frame_forge.config import AppPaths
from frame_forge.logger import get_logger
from frame_forge.models_catalog import (
    SDK_CORES,
    features_for_family,
    format_sm,
    is_core_installed_at,
    is_feature_installed_at,
)

log = get_logger("sdk_lifecycle")

SDK_FAMILIES: tuple[str, ...] = ("vfx", "ar", "afx")
ARCHIVES_SUBDIR = "archives"
SDK_MANIFEST_FILENAME = ".frame-forge-sdk.json"

_CORE_VERSION_SCRIPT_RE = re.compile(r'^\s*SDK_CORE_VERSION="([^"]+)"', re.MULTILINE)
_AFX_VERSION_SCRIPT_RE = re.compile(r'^\s*MODEL_VERSION="([^"]+)"', re.MULTILINE)
_AFX_HEADER_DEFINE_RE = re.compile(
    r"^\s*#define\s+NVAUDIOEFFECTS_(MAJOR|MINOR|PATCH)_VERSION\s+(\d+)",
    re.MULTILINE,
)
_LINUX_SUFFIX_RE = re.compile(r"[_-]linux(?:[_-]x86_64)?$", re.IGNORECASE)


def normalize_sdk_version(raw: str) -> str:
    """Strip NGC platform tags (e.g. '1.3.1.0_linux' -> '1.3.1.0') and surrounding whitespace."""
    cleaned = _LINUX_SUFFIX_RE.sub("", raw.strip())
    return cleaned.strip()


def version_sort_key(version: str) -> tuple[tuple[int, int | str], ...]:
    """Build a comparable tuple key for dotted Maxine version strings (e.g. '1.3.1.0')."""
    normalized = normalize_sdk_version(version)
    if not normalized:
        return ()
    parts: list[tuple[int, int | str]] = []
    for token in re.split(r"[.\-_]+", normalized):
        if token.isdigit():
            parts.append((0, int(token)))
        else:
            parts.append((1, token))
    return tuple(parts)


def version_gte(actual: str | None, required: str | None) -> bool:
    """Return True when `actual` is greater than or equal to `required`."""
    if not required:
        return True
    if not actual:
        return False
    return version_sort_key(actual) >= version_sort_key(required)


def format_byte_size(num_bytes: int) -> str:
    """Format byte counts into human-readable decimal units (MB / GB)."""
    if num_bytes <= 0:
        return "0 MB"
    gb = num_bytes / (1000**3)
    if gb >= 0.1:
        return f"{gb:.2f} GB" if gb < 10 else f"{gb:.1f} GB"
    mb = num_bytes / (1000**2)
    if mb >= 0.1:
        return f"{mb:.1f} MB"
    kb = num_bytes / 1000
    return f"{kb:.0f} KB"


def directory_tree_bytes(root: Path) -> int:
    """Sum physical file sizes inside `root` without following symlinks (deduplicates hardlinks)."""
    if not root.exists() or root.is_symlink():
        return 0
    total = 0
    seen_inodes: set[tuple[int, int]] = set()
    for dirpath, dirnames, filenames in os.walk(root, followlinks=False):
        # Do not descend into symlinked directories
        dirnames[:] = [d for d in dirnames if not os.path.islink(os.path.join(dirpath, d))]
        for fname in filenames:
            fpath = os.path.join(dirpath, fname)
            try:
                st = os.lstat(fpath)
            except OSError:
                continue
            if os.path.islink(fpath):
                continue
            key = (st.st_dev, st.st_ino)
            if st.st_nlink > 1:
                if key in seen_inodes:
                    continue
                seen_inodes.add(key)
            total += st.st_size
    return total


def sdk_link_path(nvidia_dir: Path, family: str) -> Path:
    """Return the canonical active SDK path (`local/nvidia/{vfx,ar,afx}sdk`)."""
    spec = SDK_CORES[family]
    return nvidia_dir / spec.sdk_subdir


def versioned_sdk_dir(nvidia_dir: Path, family: str, version: str) -> Path:
    """Return the side-by-side versioned directory (`local/nvidia/{vfx,ar,afx}sdk-<version>`)."""
    spec = SDK_CORES[family]
    norm = normalize_sdk_version(version)
    if not norm or "/" in norm or ".." in norm:
        raise ValueError(f"Invalid SDK version: {version!r}")
    return nvidia_dir / f"{spec.sdk_subdir}-{norm}"


def archives_dir_for(nvidia_dir: Path, family: str, version: str | None = None) -> Path:
    """Return the permanent local archive vault directory (`local/nvidia/archives/<family>[/<ver>]`)."""
    base = nvidia_dir / ARCHIVES_SUBDIR / family
    return base / normalize_sdk_version(version) if version else base


def _atomic_symlink(target: str | Path, link_path: Path) -> None:
    """Atomically create or replace `link_path` to point to `target`."""
    link_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".link-", dir=link_path.parent) as tmp:
        staged = Path(tmp) / link_path.name
        staged.symlink_to(target)
        os.replace(staged, link_path)


@contextmanager
def _install_lock(nvidia_dir: Path):
    nvidia_dir.mkdir(parents=True, exist_ok=True)
    lock_path = nvidia_dir / ".install.lock"
    with lock_path.open("a", encoding="utf-8") as handle:
        fcntl.flock(handle, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(handle, fcntl.LOCK_UN)


def _first_version_suffix(directory: Path, prefix: str) -> str | None:
    """Extract full version suffix from the most specific matching `prefix*` library file."""
    if not directory.is_dir():
        return None
    best: str | None = None
    for entry in directory.iterdir():
        name = entry.name
        if not name.startswith(prefix):
            continue
        suffix = name[len(prefix) :].lstrip(".")
        if not suffix or not re.fullmatch(r"\d+(?:\.\d+)+", suffix):
            continue
        if best is None or version_sort_key(suffix) > version_sort_key(best):
            best = suffix
    return best


def detect_external_pool_name(external_dir: Path) -> str:
    """Derive a deterministic version-bound pool directory name for a CUDA/TensorRT runtime tree."""
    cuda_ver = _first_version_suffix(external_dir / "cuda/lib", "libcudart.so.")
    trt_ver = _first_version_suffix(external_dir / "tensorrt/lib", "libnvinfer.so.")
    if trt_ver is None:
        trt_ver = _first_version_suffix(external_dir / "cuda/lib", "libnvinfer.so.")
    tokens: list[str] = []
    if cuda_ver:
        tokens.append(f"cuda{cuda_ver}")
    if trt_ver:
        tokens.append(f"trt{trt_ver}")
    if not tokens:
        return "external-shared"
    return "external-" + "-".join(tokens)


def write_sdk_manifest(sdk_dir: Path, *, family: str, version: str, runtime_pool: str | None = None) -> None:
    """Persist lightweight metadata inside a versioned SDK directory."""
    manifest_path = sdk_dir / SDK_MANIFEST_FILENAME
    existing: dict[str, object] = {}
    if manifest_path.is_file():
        try:
            loaded = json.loads(manifest_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                existing = loaded
        except (OSError, json.JSONDecodeError):
            existing = {}
    payload = {
        **existing,
        "family": family,
        "version": normalize_sdk_version(version),
        "updated_at": datetime.now(UTC).isoformat(),
    }
    payload.setdefault("installed_at", payload["updated_at"])
    if runtime_pool:
        payload["runtime_pool"] = runtime_pool
    tmp = sdk_dir / f"{SDK_MANIFEST_FILENAME}.tmp"
    tmp.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    os.replace(tmp, manifest_path)


def read_sdk_manifest(sdk_dir: Path) -> dict[str, object]:
    """Read `.frame-forge-sdk.json` from `sdk_dir` if present."""
    manifest_path = sdk_dir / SDK_MANIFEST_FILENAME
    if not manifest_path.is_file():
        return {}
    try:
        data = json.loads(manifest_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def detect_installed_sdk_version(sdk_dir: Path, family: str) -> str | None:
    """Detect the concrete Maxine SDK version of an installed (or legacy unversioned) directory."""
    if not sdk_dir.is_dir():
        return None

    manifest = read_sdk_manifest(sdk_dir)
    manifest_ver = manifest.get("version")
    if isinstance(manifest_ver, str) and manifest_ver.strip():
        return normalize_sdk_version(manifest_ver)

    spec = SDK_CORES[family]
    prefix = f"{spec.sdk_subdir}-"
    for candidate_name in (sdk_dir.name, sdk_dir.resolve().name):
        if candidate_name.startswith(prefix):
            extracted = candidate_name[len(prefix) :].strip()
            if extracted:
                return normalize_sdk_version(extracted)

    if family in ("vfx", "ar"):
        script = sdk_dir / "features/install_feature.sh"
        if script.is_file():
            try:
                match = _CORE_VERSION_SCRIPT_RE.search(script.read_text(encoding="utf-8", errors="replace"))
                if match:
                    return normalize_sdk_version(match.group(1))
            except OSError:
                pass
        lib_prefix = "libVideoFXLocal.so." if family == "vfx" else "libnvARPoseLocal.so."
        so_ver = _first_version_suffix(sdk_dir / "lib", lib_prefix)
        if so_ver:
            dots = so_ver.split(".")
            return f"{so_ver}.0" if len(dots) == 3 else so_ver

    if family == "afx":
        dl_script = sdk_dir / "features/download_features.sh"
        if dl_script.is_file():
            try:
                match = _AFX_VERSION_SCRIPT_RE.search(
                    dl_script.read_text(encoding="utf-8", errors="replace")
                )
                if match:
                    return normalize_sdk_version(match.group(1))
            except OSError:
                pass
        header = sdk_dir / "version.h"
        if header.is_file():
            try:
                defines = dict(_AFX_HEADER_DEFINE_RE.findall(header.read_text(encoding="utf-8", errors="replace")))
                if {"MAJOR", "MINOR", "PATCH"} <= defines.keys():
                    return f"{defines['MAJOR']}.{defines['MINOR']}.{defines['PATCH']}"
            except OSError:
                pass

    # Fallback for synthetic/minimal valid cores without vendor version headers.
    if (sdk_dir / spec.verify_relpath).is_file():
        return spec.version
    return None


def _sdk_runtime_pool_name(sdk_dir: Path) -> str | None:
    ext = sdk_dir / "external"
    if not ext.is_symlink():
        return None
    try:
        raw_target = os.readlink(ext)
    except OSError:
        return None
    resolved = (sdk_dir / raw_target).resolve()
    if resolved.parent == sdk_dir.resolve().parent and resolved.name.startswith("external"):
        return resolved.name
    return Path(raw_target).name


def _all_versioned_sdk_dirs(nvidia_dir: Path) -> list[tuple[str, str, Path]]:
    """Return `(family, version, path)` for all `<family>sdk-<version>` directories on disk."""
    if not nvidia_dir.is_dir():
        return []
    found: list[tuple[str, str, Path]] = []
    for family in SDK_FAMILIES:
        prefix = f"{SDK_CORES[family].sdk_subdir}-"
        for entry in nvidia_dir.iterdir():
            if entry.is_symlink() or not entry.is_dir():
                continue
            if not entry.name.startswith(prefix):
                continue
            ver = entry.name[len(prefix) :].strip()
            if not ver or ver.startswith("."):
                continue
            found.append((family, ver, entry))
    return found


def _preserve_legacy_cache_archives(nvidia_dir: Path) -> None:
    """Hardlink/copy any existing `.tgz`/`.tar.gz` from `.cache` into `archives/` (never deletes `.cache`)."""
    legacy_cache = nvidia_dir / ".cache"
    if not legacy_cache.is_dir():
        return
    for archive in legacy_cache.rglob("*"):
        if not archive.is_file():
            continue
        name = archive.name
        family: str | None = None
        version: str | None = None
        m_vfx = re.fullmatch(r"VFXSDK_linux_([\d.]+)\.tgz", name)
        m_ar = re.fullmatch(r"ARSDK_linux_([\d.]+)\.tgz", name)
        m_afx = re.fullmatch(r"NVIDIA_AFX_SDK_Linux_([\d.]+)\.tar\.gz", name)
        if m_vfx:
            family, version = "vfx", m_vfx.group(1)
        elif m_ar:
            family, version = "ar", m_ar.group(1)
        elif m_afx:
            parts = m_afx.group(1).split(".")
            family, version = "afx", ".".join(parts[:3]) if len(parts) >= 3 else m_afx.group(1)
        if family is None:
            continue
        dest_dir = archives_dir_for(nvidia_dir, family, version)
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_file = dest_dir / name
        if dest_file.exists():
            continue
        try:
            os.link(archive, dest_file)
        except OSError:
            try:
                shutil.copy2(archive, dest_file)
            except OSError:
                pass


def migrate_legacy_sdk_layout(nvidia_dir: Path) -> list[str]:
    """Idempotently migrate unversioned `local/nvidia/{vfxsdk,arsdk,afxsdk,external}` to side-by-side layout.

    Never deletes any files or directories. Safe to call at startup and before setup actions.
    Returns human-readable descriptions of migrated items (empty when already migrated or absent).
    """
    if not nvidia_dir.is_dir():
        return []

    needs_ext_migration = (
        (nvidia_dir / "external").exists()
        and not (nvidia_dir / "external").is_symlink()
        and (nvidia_dir / "external").is_dir()
        and any((nvidia_dir / "external").iterdir())
    )
    needs_sdk_migration = any(
        sdk_link_path(nvidia_dir, fam).exists()
        and not sdk_link_path(nvidia_dir, fam).is_symlink()
        and sdk_link_path(nvidia_dir, fam).is_dir()
        and detect_installed_sdk_version(sdk_link_path(nvidia_dir, fam), fam) is not None
        for fam in SDK_FAMILIES
    )
    if not needs_ext_migration and not needs_sdk_migration:
        return []

    migrated: list[str] = []
    with _install_lock(nvidia_dir):
        ext_link = nvidia_dir / "external"
        active_pool_name: str | None = None
        if ext_link.exists() and not ext_link.is_symlink() and ext_link.is_dir():
            if any(ext_link.iterdir()):
                pool_name = detect_external_pool_name(ext_link)
                pool_dir = nvidia_dir / pool_name
                if not pool_dir.exists():
                    os.rename(ext_link, pool_dir)
                    _atomic_symlink(pool_name, ext_link)
                    active_pool_name = pool_name
                    migrated.append(f"external -> {pool_name}")
                    log.info("Migrated shared NVIDIA external runtime to versioned pool %s", pool_name)
                else:
                    active_pool_name = pool_name
        elif ext_link.is_symlink():
            try:
                target = Path(os.readlink(ext_link)).name
                if target.startswith("external-"):
                    active_pool_name = target
            except OSError:
                pass

        for family in SDK_FAMILIES:
            link = sdk_link_path(nvidia_dir, family)
            if not link.exists() or link.is_symlink() or not link.is_dir():
                continue
            detected_ver = detect_installed_sdk_version(link, family)
            if detected_ver is None:
                continue

            target_dir = versioned_sdk_dir(nvidia_dir, family, detected_ver)
            if target_dir.exists():
                # Side-by-side target already exists; never overwrite or delete either folder.
                log.warning(
                    "Skipping legacy migration for %s: both %s and %s exist; preserving both untouched",
                    family,
                    link,
                    target_dir,
                )
                continue

            sdk_ext = link / "external"
            if active_pool_name and sdk_ext.is_symlink():
                try:
                    if os.readlink(sdk_ext) == "../external":
                        _atomic_symlink(f"../{active_pool_name}", sdk_ext)
                except OSError:
                    pass

            pool_used = _sdk_runtime_pool_name(link) or active_pool_name
            write_sdk_manifest(link, family=family, version=detected_ver, runtime_pool=pool_used)
            os.rename(link, target_dir)
            _atomic_symlink(target_dir.name, link)
            migrated.append(f"{link.name} -> {target_dir.name}")
            log.info("Migrated %s SDK installation to side-by-side %s", family.upper(), target_dir.name)

        _preserve_legacy_cache_archives(nvidia_dir)

    return migrated


@dataclass(frozen=True, slots=True)
class InstalledSdkVersion:
    """Snapshot of a single locally installed Maxine SDK version on disk."""

    family: str
    version: str
    path: Path
    is_active: bool
    core_valid: bool
    installed_feature_ids: tuple[str, ...]
    installed_ngc_features: tuple[str, ...]
    runtime_pool: str | None
    sdk_dir_bytes: int
    exclusive_bytes: int

    @property
    def size_label(self) -> str:
        return format_byte_size(self.exclusive_bytes)


def active_sdk_dir(paths: AppPaths, family: str) -> Path | None:
    """Return the resolved active directory for `family`, if installed."""
    migrate_legacy_sdk_layout(paths.nvidia_dir)
    link = sdk_link_path(paths.nvidia_dir, family)
    if not link.exists():
        return None
    try:
        resolved = link.resolve(strict=True)
    except OSError:
        return None
    return resolved if resolved.is_dir() else None


def active_sdk_version(paths: AppPaths, family: str) -> str | None:
    """Return the active SDK version string for `family` (e.g. '1.3.0.0'), or None if not installed."""
    resolved = active_sdk_dir(paths, family)
    if resolved is None:
        return None
    return detect_installed_sdk_version(resolved, family)


def installed_ngc_features_at(
    sdk_dir: Path,
    family: str,
    compute_cap: tuple[int, int] | None,
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    """Return `(catalog_feature_ids, ngc_feature_ids)` installed in `sdk_dir`."""
    cat_ids: list[str] = []
    ngc_ids: list[str] = []
    sm = format_sm(compute_cap, family)
    for spec in features_for_family(family):
        if not spec.ngc_feature_id:
            continue
        if sm is not None:
            ok = is_feature_installed_at(sdk_dir, spec, compute_cap)
        else:
            # Without a detected GPU (e.g. offline inspection), check plugin presence on disk.
            if family == "afx":
                feat_dir = sdk_dir / "features" / spec.ngc_feature_id
                ok = feat_dir.is_dir() and any(feat_dir.glob(".installed-sm*"))
            else:
                lib_dir = sdk_dir / "features" / spec.ngc_feature_id / "lib"
                ok = lib_dir.is_dir() and any(lib_dir.glob("*.so*"))
        if ok:
            cat_ids.append(spec.id)
            ngc_ids.append(spec.ngc_feature_id)

    # Also detect any extra non-catalog vendor features downloaded directly in `features/`
    features_root = sdk_dir / "features"
    if features_root.is_dir():
        for entry in sorted(features_root.iterdir()):
            if not entry.is_dir() or entry.name.startswith(".") or entry.name in ngc_ids:
                continue
            if family == "afx":
                if any(entry.glob(".installed-sm*")) and entry.name in afx_packages.RATES:
                    ngc_ids.append(entry.name)
            elif any((entry / "lib").glob("*.so*")):
                ngc_ids.append(entry.name)

    return tuple(cat_ids), tuple(ngc_ids)


def list_installed_sdk_versions(
    paths: AppPaths,
    family: str,
    compute_cap: tuple[int, int] | None = None,
    *,
    include_sizes: bool = True,
) -> tuple[InstalledSdkVersion, ...]:
    """List all locally available side-by-side versions for `family` (newest version first)."""
    migrate_legacy_sdk_layout(paths.nvidia_dir)
    nvidia_dir = paths.nvidia_dir
    if not nvidia_dir.is_dir():
        return ()

    active_resolved = active_sdk_dir(paths, family)
    all_sdks = _all_versioned_sdk_dirs(nvidia_dir)

    # Count references to each runtime pool across ALL installed SDKs so shared CUDA/TRT
    # pools are only counted toward `exclusive_bytes` when owned solely by one SDK version.
    pool_refcounts: dict[str, int] = {}
    for _fam, _ver, sdk_path in all_sdks:
        pool = _sdk_runtime_pool_name(sdk_path)
        if pool:
            pool_refcounts[pool] = pool_refcounts.get(pool, 0) + 1

    # Also include an unmigrated active directory if one could not be renamed (e.g. collision).
    candidates: list[tuple[str, Path]] = [
        (ver, sdk_path) for fam, ver, sdk_path in all_sdks if fam == family
    ]
    link = sdk_link_path(nvidia_dir, family)
    if link.is_dir() and not link.is_symlink():
        ver = detect_installed_sdk_version(link, family)
        if ver and all(p.resolve() != link.resolve() for _, p in candidates):
            candidates.append((ver, link))

    pool_sizes: dict[str, int] = {}
    results: list[InstalledSdkVersion] = []
    core_spec = SDK_CORES[family]

    for ver, sdk_path in candidates:
        core_ok = is_core_installed_at(sdk_path, core_spec)
        # Skip incomplete/aborted staging remnants unless they happen to be active
        is_act = active_resolved is not None and sdk_path.resolve() == active_resolved
        if not core_ok and not is_act:
            continue
        cat_ids, ngc_ids = installed_ngc_features_at(sdk_path, family, compute_cap)
        pool = _sdk_runtime_pool_name(sdk_path)
        sdk_bytes = directory_tree_bytes(sdk_path) if include_sizes else 0
        excl_bytes = sdk_bytes
        if include_sizes and pool and pool_refcounts.get(pool, 0) == 1:
            if pool not in pool_sizes:
                pool_sizes[pool] = directory_tree_bytes(nvidia_dir / pool)
            excl_bytes += pool_sizes[pool]

        results.append(
            InstalledSdkVersion(
                family=family,
                version=ver,
                path=sdk_path,
                is_active=is_act,
                core_valid=core_ok,
                installed_feature_ids=cat_ids,
                installed_ngc_features=ngc_ids,
                runtime_pool=pool,
                sdk_dir_bytes=sdk_bytes,
                exclusive_bytes=excl_bytes,
            )
        )

    results.sort(key=lambda item: version_sort_key(item.version), reverse=True)
    return tuple(results)


def switch_active_sdk_version(
    paths: AppPaths,
    family: str,
    target_version: str,
    compute_cap: tuple[int, int] | None = None,
) -> InstalledSdkVersion:
    """Offline 0-second switch / rollback of the active SDK symlink to an installed local version."""
    migrate_legacy_sdk_layout(paths.nvidia_dir)
    norm = normalize_sdk_version(target_version)
    target_dir = versioned_sdk_dir(paths.nvidia_dir, family, norm)
    core_spec = SDK_CORES[family]

    if not target_dir.is_dir() or not is_core_installed_at(target_dir, core_spec):
        raise ValueError(
            f"{family.upper()} SDK {norm} is not completely installed locally at {target_dir}."
        )

    with _install_lock(paths.nvidia_dir):
        link = sdk_link_path(paths.nvidia_dir, family)
        if link.exists() and not link.is_symlink():
            raise ValueError(
                f"Cannot switch {link}: path is a non-symlink directory (refusing to overwrite)."
            )
        _atomic_symlink(target_dir.name, link)

        pool = _sdk_runtime_pool_name(target_dir)
        ext_link = paths.nvidia_dir / "external"
        if (
            pool
            and pool != "external"
            and (paths.nvidia_dir / pool).is_dir()
            and (not ext_link.exists() or ext_link.is_symlink())
        ):
            _atomic_symlink(pool, ext_link)

    log.info("Switched active %s SDK to offline version %s (%s)", family.upper(), norm, target_dir)
    versions = list_installed_sdk_versions(paths, family, compute_cap)
    for item in versions:
        if item.version == norm:
            return item
    raise RuntimeError(f"Switched {family.upper()} SDK to {norm}, but failed to reload state")


def delete_inactive_sdk_version(
    paths: AppPaths,
    family: str,
    target_version: str,
    *,
    delete_unshared_runtime: bool = True,
    delete_cached_archives: bool = False,
) -> int:
    """Explicit opt-in removal of a strictly INACTIVE locally installed SDK version.

    - Refuses to delete the currently active version.
    - Never touches shared `external-<sig>` runtime pools still referenced by any other SDK.
    - Leaves `archives/` intact by default so offline re-extraction stays possible unless
      `delete_cached_archives=True` is explicitly passed.
    Returns total freed bytes.
    """
    migrate_legacy_sdk_layout(paths.nvidia_dir)
    norm = normalize_sdk_version(target_version)
    nvidia_dir = paths.nvidia_dir
    target_dir = versioned_sdk_dir(nvidia_dir, family, norm)

    if not target_dir.exists() or target_dir.is_symlink():
        raise ValueError(f"{family.upper()} SDK {norm} does not exist as an inactive version directory.")

    active = active_sdk_dir(paths, family)
    if active is not None and target_dir.resolve() == active.resolve():
        raise ValueError(
            f"Cannot delete {family.upper()} SDK {norm} while it is the active version. "
            "Switch to another installed version first."
        )

    freed = 0
    with _install_lock(nvidia_dir):
        # Re-check active status under lock
        link = sdk_link_path(nvidia_dir, family)
        if link.exists() and link.resolve() == target_dir.resolve():
            raise ValueError(f"Cannot delete active {family.upper()} SDK {norm}.")

        pool = _sdk_runtime_pool_name(target_dir)
        freed += directory_tree_bytes(target_dir)
        shutil.rmtree(target_dir)
        log.info("Manually deleted inactive %s SDK version %s (%s)", family.upper(), norm, target_dir)

        if delete_unshared_runtime and pool and pool.startswith("external-"):
            remaining_refs = [
                sdk_path
                for _fam, _ver, sdk_path in _all_versioned_sdk_dirs(nvidia_dir)
                if _sdk_runtime_pool_name(sdk_path) == pool
            ]
            ext_link = nvidia_dir / "external"
            active_ext_points_here = (
                ext_link.is_symlink()
                and (nvidia_dir / os.readlink(ext_link)).resolve() == (nvidia_dir / pool).resolve()
            )
            pool_dir = nvidia_dir / pool
            if not remaining_refs and not active_ext_points_here and pool_dir.is_dir() and not pool_dir.is_symlink():
                freed += directory_tree_bytes(pool_dir)
                shutil.rmtree(pool_dir)
                log.info("Removed unreferenced runtime pool %s", pool)

        if delete_cached_archives:
            arch_dir = archives_dir_for(nvidia_dir, family, norm)
            if arch_dir.is_dir() and not arch_dir.is_symlink():
                freed += directory_tree_bytes(arch_dir)
                shutil.rmtree(arch_dir)
                log.info("Manually deleted cached archives for %s %s", family.upper(), norm)

    return freed
