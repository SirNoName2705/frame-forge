"""Install native Maxine cores and optional features in the portable data directory."""

import argparse
import ctypes
import fcntl
import hashlib
import logging
import os
import re
import shutil
import signal
import subprocess
import sys
import tarfile
import tempfile
from pathlib import Path

# Support direct execution both from a source checkout and an installed wheel.
ROOT = Path(__file__).resolve().parents[1]
src = ROOT / "src"
sys.path.insert(0, str(src if src.is_dir() else ROOT.parent))
from frame_forge import afx_packages
from frame_forge.environments import ENVIRONMENTS_SUBDIR, migrate_legacy_hdris
from frame_forge.logger import configure_logging
from frame_forge.models_catalog import (
    SDK_CORES,
    feature_dependencies,
    features_for_family,
)
from frame_forge.ngc_output import safe_ngc_output
from frame_forge.sdk_lifecycle import (
    archives_dir_for,
    detect_external_pool_name,
    detect_installed_sdk_version,
    installed_ngc_features_at,
    migrate_legacy_sdk_layout,
    normalize_sdk_version,
    version_gte,
    versioned_sdk_dir,
    write_sdk_manifest,
)

log = logging.getLogger("frame_forge.native_install")

CORES = {
    "afx": ("Audio_Effects_SDK", "3.0.0"),
    "vfx": ("VideoFX", "1.3.0.0", "libVideoFXLocal.so.1", "libNVCVImage.so.1"),
    "ar": ("ARSDK", "1.2.0.0", "libnvARPoseLocal.so.1", "libNVCVImage.so.1"),
}
GPU_CODES = {"75": "t4", "86": "a2", "89": "l4", "90": "h100", "120": "b40"}
MODELS = {
    "nvvfxgreenscreen": ["AIGS_288x512_{sm}_m2.engine.trtpkg"],
    "nvvfxrelighting": [
        "relight_" + frame + "frame_perf_{sm}.engine.trtpkg" for frame in ("0th", "nth")
    ],
    "nvvfxbackgroundblur": [],
    "nvargazeredirection": [
        "gazeredir_" + part + "_fp16_multiprofile_{sm}.engine.trtpkg"
        for part in ("encoder", "decoder")
    ],
    "nvarlandmarkdetection": [
        f"faceland_fp16_multiprofile_{points}_mode{mode}_{{sm}}.engine.trtpkg"
        for points in (68, 126)
        for mode in (0, 1)
    ],
    "nvarfaceboxdetection": [
        "face_detection_multiprofile_{sm}.engine.trtpkg",
        "face_and_landmark_detector_119_fp32_{sm}.engine.trtpkg",
    ],
}
HDRS = {
    "glasshouse_interior_1k.hdr": "b15f510134f09a63409f063151f9d650f0265b5c6a3f92c1533e4efad5ac8235",
    "cobblestone_street_night_1k.hdr": "d12d245f4202d9fafe426c2b100f10e9a64981023ed762b24ec568c29289a326",
}
CLI_SHA = "86278bac0bdb4f2b63a1daa3a138abf1980f49bf94cc812fd4fecf1281673bf6"


def ready(path):
    return path.is_file() and path.stat().st_size > 0


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def gpu_sm(index):
    driver = ctypes.CDLL("libcuda.so.1")
    dev, major, minor = (ctypes.c_int() for _ in range(3))
    if (
        driver.cuInit(0)
        or driver.cuDeviceGet(ctypes.byref(dev), index)
        or driver.cuDeviceComputeCapability(ctypes.byref(major), ctypes.byref(minor), dev)
    ):
        raise ValueError(f"Cannot query CUDA GPU {index}")
    sm = f"{major.value}{minor.value}"
    if sm not in GPU_CODES and sm not in afx_packages.GPU_CODES:
        raise ValueError(f"No native SDK profile for SM {sm}")
    return sm


def config(path):
    values = {}
    if path.is_file():
        for line in path.read_text().splitlines():
            match = re.fullmatch(r"\s*(?:export\s+)?(\w+)\s*=\s*(.*?)\s*", line)
            if match:
                key, value = match.groups()
                if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                    value = value[1:-1]
                values[key] = value
    return values | os.environ.copy()


def copy_tree(source, target):
    """Merge missing files, publishing each completed copy atomically."""
    target.mkdir(parents=True, exist_ok=True)
    for item in source.iterdir():
        copy_item(item, target / item.name)


def copy_item(item, path):
    if item.is_dir() and not item.is_symlink():
        copy_tree(item, path)
    elif not os.path.lexists(path):
        if item.is_symlink():
            path.symlink_to(item.readlink())
        else:
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
                name = Path(tmp.name)
            try:
                subprocess.run(["cp", "-p", "--reflink=auto", item, name], check=True)
                name.replace(path)
            finally:
                name.unlink(missing_ok=True)


def install_afx_runtime(external, shared):
    # AFX ships TensorRT inside cuda/lib. Keep one canonical copy for all SDKs
    # and expose it in the layout expected by AFX via relative links.
    cuda = shared / "cuda/lib"
    trt = shared / "tensorrt/lib"
    cuda.mkdir(parents=True, exist_ok=True)
    trt.mkdir(parents=True, exist_ok=True)
    notices = external / "ThirdPartyLicenses.txt"
    if notices.is_file():
        copy_item(notices, shared / "AFX-ThirdPartyLicenses.txt")
    for item in (external / "cuda/lib").iterdir():
        if item.name.startswith("libnvinfer"):
            copy_item(item, trt / item.name)
            alias = cuda / item.name
            if not os.path.lexists(alias):
                alias.symlink_to(Path("../../tensorrt/lib") / item.name)
        else:
            copy_item(item, cuda / item.name)


def require_nvidia_consent(args):
    if args.accept_nvidia_eula:
        return
    legal = "https://www.nvidia.com/en-us/agreements/enterprise-software"
    community_pdf = (
        "https://www.nvidia.com/content/dam/en-zz/Solutions/license-agreements/enterprise-software/"
        "NVIDIA-Models-Community-License-2025-04-15-FINAL.pdf"
    )
    print(
        "Review the NVIDIA terms before downloading Maxine SDKs, models or the NGC CLI.\n"
        f"Software License Agreement: {legal}/nvidia-software-license-agreement/\n"
        f"AI Product Terms: {legal}/product-specific-terms-for-ai-products/\n"
        f"Open Model License (VFX): {legal}/nvidia-open-model-license/\n"
        f"Community Model License (AR): {community_pdf}\n"
        "NGC Terms of Use: https://ngc.nvidia.com/legal/terms\n"
        "See THIRD_PARTY_NOTICES.md and the license PDFs included in the SDKs and model packages.",
        file=sys.stderr,
    )
    if args.from_gui or not sys.stdin.isatty():
        raise ValueError("Pass --accept-nvidia-eula after reviewing the NVIDIA terms.")
    print(
        "Do you accept the NVIDIA Maxine SDK, Model License and NGC terms? [y/N] ",
        end="",
        file=sys.stderr,
        flush=True,
    )
    if sys.stdin.readline().strip().lower() not in ("y", "yes"):
        raise ValueError("NVIDIA terms declined. Download cancelled.")
    args.accept_nvidia_eula = True


def ngc_cli(work, automatic):
    binary = shutil.which("ngc")
    if binary:
        return binary
    home_bin = Path.home() / ".local/bin"
    target = home_bin / "ngc"
    if os.access(target, os.X_OK):
        return target
    if not automatic and (
        not sys.stdin.isatty()
        or input("Install official NVIDIA NGC CLI to ~/.local/bin/ngc? [y/N] ").strip().lower()
        not in ("y", "yes")
    ):
        raise ValueError("Install ngc or pass --install-ngc-cli to download it.")
    archive = work / "ngc.zip"
    url = "https://api.ngc.nvidia.com/v2/resources/nvidia/ngc-apps/ngc_cli/versions/5.2.0/files/ngccli_linux.zip"
    subprocess.run(["curl", "-fsSL", "--retry", "2", "-o", archive, url], check=True)
    if digest(archive) != CLI_SHA:
        raise ValueError("NGC CLI checksum mismatch")
    home_bin.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=home_bin) as tmp:
        subprocess.run(["unzip", "-q", archive, "-d", tmp], check=True)
        (executable,) = (p for p in Path(tmp).rglob("ngc") if p.is_file())
        executable.chmod(0o755)
        bundle = home_bin / "ngc-cli-5.2.0"
        if not bundle.exists():
            executable.parent.rename(bundle)
        target.symlink_to(bundle.name + "/ngc")
    return target


def authenticated(cmd, keys, work):
    if not keys:
        raise ValueError("Set NGC_CLI_API_KEY or NGC_API_KEY to download NVIDIA resources.")
    for key in keys:
        env = os.environ | {
            "NGC_CLI_API_KEY": key,
            "NGC_API_KEY": key,
            "TERM": "dumb",
            "NGC_CLI_FORMAT_TYPE": "json",
            "NGC_CLI_HOME": str(work / "ngc-home"),
        }
        # Report each complete line while long-running downloads are still active.
        lines = []
        with subprocess.Popen(
            cmd, env=env, cwd=work, stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT, text=True, errors="replace",
        ) as process:
            for line in process.stdout:
                if log.isEnabledFor(logging.DEBUG):
                    log.debug("NGC | %s", safe_ngc_output(line.rstrip(), keys))
                lines.append(line)
            status = process.wait()
        log.debug("NGC command %s finished with exit %d", Path(cmd[0]).name, status)
        output = re.sub(r"\x1b\[[0-9;]*m", "", "".join(lines))
        auth_error = re.search(
            r"\b(401|403|unauthorized|forbidden)\b|authenticat\w* failed|invalid.*key|failed to authenticate",
            output,
            re.IGNORECASE,
        )
        if not status and not auth_error and "-- ERROR:" not in output:
            return output
        if not auth_error:
            break
    raise ValueError("NGC request failed. Check key permissions, connectivity and free space.")


def _vendor_sdk_tar_filter(member, dest_path):
    """Apply Python's strict `data_filter` while skipping dangling absolute build-host symlinks
    (e.g. NVIDIA's `/etc/alternatives/libcudnn*` header links in VFX 1.3.1.0)."""
    try:
        return tarfile.data_filter(member, dest_path)
    except (tarfile.AbsoluteLinkError, tarfile.LinkOutsideDestinationError):
        log.debug(
            "Skipping vendor archive symlink outside destination: %s -> %s",
            member.name,
            member.linkname,
        )
        return None


def _atomic_symlink(target, link_path):
    link_path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".link-", dir=link_path.parent) as tmp:
        staged = Path(tmp) / link_path.name
        staged.symlink_to(target)
        os.replace(staged, link_path)


def _valid_external_link(sdk):
    external = sdk / "external"
    try:
        if not external.is_symlink():
            return False
        raw = os.readlink(external)
        if os.path.isabs(raw):
            return False
        parts = Path(raw).parts
        return len(parts) == 2 and parts[0] == ".." and parts[1].startswith("external") and external.is_dir()
    except OSError:
        return False


def _hardlink_or_copy(src_file, dst_file):
    if os.path.lexists(dst_file):
        return
    dst_file.parent.mkdir(parents=True, exist_ok=True)
    if src_file.is_symlink():
        dst_file.symlink_to(src_file.readlink())
        return
    try:
        os.link(src_file, dst_file)
    except OSError:
        copy_item(src_file, dst_file)


def _archive_tree_hardlinked(source_dir, vault_dir):
    """Preserve downloaded feature files in `local/nvidia/archives/` at 0 extra bytes via hardlinks."""
    if not source_dir.is_dir():
        return
    vault_dir.mkdir(parents=True, exist_ok=True)
    for item in source_dir.rglob("*"):
        if item.is_dir() and not item.is_symlink():
            continue
        rel = item.relative_to(source_dir)
        _hardlink_or_copy(item, vault_dir / rel)


def _archive_vfx_ar_feature(sdk, kind, version, feature, sm):
    vault_feat = archives_dir_for(sdk.parent, kind, version) / "features" / feature
    feat_dir = sdk / "features" / feature
    if feat_dir.is_dir():
        _archive_tree_hardlinked(feat_dir, vault_feat / "feature_pkg")
    # Also capture any linked .trtpkg models referenced from sdk/lib/models for this feature
    models_vault = vault_feat / "models"
    manifest = feat_dir / f".models-sm{sm}"
    recorded = manifest.read_text().splitlines() if manifest.is_file() else []
    patterns = model_patterns(feature, sm)
    models_dir = sdk / "lib/models"
    if models_dir.is_dir():
        for pattern in patterns:
            for candidate in models_dir.glob(pattern):
                real = candidate.resolve()
                if ready(real):
                    _hardlink_or_copy(real, models_vault / candidate.name)
        for name in recorded:
            candidate = models_dir / name.strip()
            if candidate.exists():
                real = candidate.resolve()
                if ready(real):
                    _hardlink_or_copy(real, models_vault / candidate.name)


def _restore_vfx_ar_feature_from_vault(sdk, kind, version, feature, sm, work):
    vault_feat = archives_dir_for(sdk.parent, kind, version) / "features" / feature
    pkg = vault_feat / "feature_pkg"
    if not pkg.is_dir():
        return False
    target = sdk / "features" / feature
    copy_tree(pkg, target)
    models_vault = vault_feat / "models"
    if models_vault.is_dir():
        for model in models_vault.glob("*.trtpkg"):
            publish_model(sdk, feature, model, work)
    for model in target.rglob("*.trtpkg"):
        link = sdk / "lib/models" / model.name
        if not os.path.lexists(link):
            link.symlink_to(os.path.relpath(model, link.parent))
    for lib in target.glob("lib/*.so*"):
        link_plugin(sdk, lib)
    if feature_ready(sdk, feature, sm):
        log.info("[%s] Restored %s (SM %s) offline from local archive vault", kind.upper(), feature, sm)
        return True
    return False


def _archive_afx_feature(sdk, version, effect):
    feat_dir = sdk / "features" / effect
    if feat_dir.is_dir():
        vault_feat = archives_dir_for(sdk.parent, "afx", version) / "features" / effect
        _archive_tree_hardlinked(feat_dir, vault_feat)


def _restore_afx_feature_from_vault(sdk, version, effect, sm):
    vault_feat = archives_dir_for(sdk.parent, "afx", version) / "features" / effect
    if not vault_feat.is_dir():
        return False
    copy_tree(vault_feat, sdk / "features" / effect)
    if afx_packages.feature_ready(sdk, effect, sm):
        log.info("[AFX] Restored %s (SM %s) offline from local archive vault", effect, sm)
        return True
    return False


def core_missing(sdk, kind):
    if kind == "afx":
        missing = [sdk / name for name in afx_packages.CORE_FILES if not ready(sdk / name)]
        if not _valid_external_link(sdk):
            missing.append(sdk / "external")
        return missing
    paths = [sdk / "lib" / name for name in CORES[kind][2:]]
    paths += [
        sdk / "features/install_feature.sh",
        sdk / "external/cuda/lib/libcudart.so.12",
        sdk / "external/tensorrt/lib/libnvinfer.so.10",
    ]
    if kind == "ar":
        paths.append(sdk / "lib/models/face_model3.nvf")
    return [p for p in paths if not ready(p)] + (
        [] if _valid_external_link(sdk) else [sdk / "external"]
    )


def _find_cached_core_archive(kind, version, vault_dir, cache):
    expected = (
        afx_packages.ARCHIVE
        if (kind == "afx" and version == "3.0.0")
        else (
            f"NVIDIA_AFX_SDK_Linux_{version}"
            if kind == "afx"
            else f"{kind.upper()}SDK_linux_{version}.tgz"
        )
    )
    for search_root in (vault_dir, cache):
        if not search_root.is_dir():
            continue
        if kind == "afx" and version != "3.0.0":
            matches = sorted(search_root.rglob(f"*{version}*.tar.gz")) + sorted(
                search_root.rglob(f"*{version}*.tgz")
            )
            if matches:
                return matches[0]
        else:
            found = next(search_root.rglob(expected), None)
            if found:
                return found
    if vault_dir.is_dir():
        any_tar = sorted(vault_dir.glob("*.tgz")) + sorted(vault_dir.glob("*.tar.gz"))
        if any_tar:
            return any_tar[0]
    return None


def install_core(kind, sdk, cache, source, work, keys, args, *, version=None):
    folder, default_version, *_ = CORES[kind]
    version = normalize_sdk_version(version or default_version)
    stage = work / f"stage-{kind}-{version}"
    vault_dir = archives_dir_for(sdk.parent, kind, version)
    log.debug("Resolving %s SDK core %s (vault=%s, cache=%s)", kind, version, vault_dir, cache)
    if source.is_dir():
        log.debug("Installing extracted core from %s", source)
        stage.mkdir()
        # Copy core files only. Optional feature libraries/models are selected below.
        for item in source.iterdir():
            if item.name in ("features", "lib", "external"):
                continue
            subprocess.run(["cp", "-a", "--reflink=auto", item, stage], check=True)
        for sub in (("features",) if kind == "afx" else ("features", "lib", "lib/models")):
            target = stage / sub
            target.mkdir(parents=True, exist_ok=True)
            for item in (source / sub).iterdir():
                if (
                    item.is_dir()
                    or item.suffix == ".trtpkg"
                    or (item.is_symlink() and "features" in str(item.readlink()))
                ):
                    continue
                shutil.copy2(item, target / item.name, follow_symlinks=False)
        external = source / "external"
    else:
        resource = (
            f"nvidia/maxine/maxine_linux_audio_effects_sdk:{version}"
            if kind == "afx"
            else f"nvidia/maxine/{kind}_sdk_core:{version}_linux"
        )
        archive = _find_cached_core_archive(kind, version, vault_dir, cache)
        if archive and vault_dir not in archive.parents:
            # Preserve legacy `.cache` archive in the permanent archive vault as well.
            vault_dir.mkdir(parents=True, exist_ok=True)
            _hardlink_or_copy(archive, vault_dir / archive.name)
        if not archive:
            require_nvidia_consent(args)
            binary = ngc_cli(work, args.install_ngc_cli or args.from_gui)
            vault_dir.mkdir(parents=True, exist_ok=True)
            download = work / f"download-{kind}-{version}"
            download.mkdir(exist_ok=True)
            log.info("[%s] Downloading SDK core %s from NGC", kind.upper(), version)
            authenticated(
                [
                    binary,
                    "registry",
                    "resource",
                    "download-version",
                    resource,
                    "--org",
                    "nvidia",
                    "--dest",
                    download,
                    "--format_type",
                    "json",
                ],
                keys,
                work,
            )
            candidates = sorted(download.rglob("*.tgz")) + sorted(download.rglob("*.tar.gz"))
            if not candidates:
                raise ValueError(f"No SDK archive found in NGC download for {resource}")
            downloaded = candidates[0]
            archive = vault_dir / downloaded.name
            if not archive.exists():
                shutil.move(downloaded, archive)
        else:
            log.info("[%s] Using locally archived SDK %s (%s)", kind.upper(), version, archive.name)
        log.info("[%s] Extracting SDK core %s", kind.upper(), version)
        extract_dir = work / f"extract-{kind}-{version}"
        extract_dir.mkdir(exist_ok=True)
        with tarfile.open(archive) as tar:
            tar.extractall(extract_dir, filter=_vendor_sdk_tar_filter)
        extracted = extract_dir / folder
        if not extracted.is_dir():
            subdirs = [p for p in extract_dir.iterdir() if p.is_dir()]
            if len(subdirs) != 1:
                raise ValueError(f"Unexpected archive layout in {archive.name}")
            extracted = subdirs[0]
        extracted.rename(stage)
        external = stage / "external"

    pool_name = detect_external_pool_name(external)
    pool_dir = sdk.parent / pool_name
    log.debug("Installing shared runtime (%s) and core in %s", pool_name, sdk)
    if kind == "afx":
        install_afx_runtime(external, pool_dir)
        notices = external / "ThirdPartyLicenses.txt"
        if notices.is_file():
            (stage / "licenses").mkdir(parents=True, exist_ok=True)
            shutil.copy2(notices, stage / "licenses" / notices.name)
    else:
        copy_tree(external, pool_dir)
    if external.parent == stage:
        shutil.rmtree(external)
    (stage / "external").symlink_to(f"../{pool_name}")
    if kind != "afx":
        script = stage / "features/install_feature.sh"
        pattern = rf"^{kind.upper()}SDK_PATH=.*$"
        code, count = re.subn(
            pattern,
            lambda _: kind.upper() + 'SDK_PATH="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"',
            script.read_text(),
            count=1,
            flags=re.MULTILINE,
        )
        if not count:
            raise ValueError("Unrecognized SDK feature installer")
        script.write_text(code)
    write_sdk_manifest(stage, family=kind, version=version, runtime_pool=pool_name)
    if sdk.exists():
        copy_tree(stage, sdk)
    else:
        stage.rename(sdk)
    missing = core_missing(sdk, kind)
    if missing:
        raise ValueError(f"Incomplete core: {missing[0]}")


def select_features(kind, selection):
    specs = features_for_family(kind)
    offered = tuple(spec.ngc_feature_id for spec in specs)
    if selection == "none":
        return ()
    if selection == "all":
        return offered
    if selection == "recommended":
        if kind == "afx":
            return ("denoiser",)
        return tuple(spec.ngc_feature_id for spec in specs if spec.recommended)
    requested = tuple(name.strip() for name in selection.split(","))
    for name in requested:
        if name not in offered:
            raise ValueError(f"{kind.upper()} feature not offered by Frame Forge: {name!r}")
    return requested


def available_features(kind, sdk, selected, sm, work, keys, args):
    """Intersect the offer with the vendor inventory, including old offline manifests."""
    manifest = sdk / "features/.available"
    if work is None:
        available = set(manifest.read_text().splitlines())
    else:
        require_nvidia_consent(args)
        output = authenticated(
            ["bash", sdk / "features/install_feature.sh", "--list-features", "-g", GPU_CODES[sm]],
            keys,
            work,
        )
        available = set(re.findall(r"^\s*✓\s+(\w+)\s+", output, re.MULTILINE))
    compatible = tuple(name for name in selected if name in available)
    if not compatible:
        raise ValueError(f"No compatible {kind} features offered by Frame Forge were discovered")
    if work is not None:
        manifest.write_text("\n".join(compatible) + "\n")
    return compatible


def with_dependencies(kind, selected):
    ordered = {}

    def add(name):
        if name not in ordered:
            for dependency in feature_dependencies(kind, name):
                add(dependency)
            ordered[name] = None

    for name in selected:
        add(name)
    return tuple(ordered)


def feature_ready(sdk, feature, sm):
    lib = sdk / "features" / feature / "lib"
    libs = list(lib.glob("*.so*"))
    if not libs or not all(
        ready(p) and (sdk / "lib" / p.name).is_file() and p.samefile(sdk / "lib" / p.name)
        for p in libs
    ):
        return False
    models = MODELS.get(feature)
    if models is None:
        manifest = sdk / "features" / feature / f".models-sm{sm}"
        if not manifest.is_file():
            return False
        models = manifest.read_text().splitlines()
    for model in models:
        path = sdk / "lib/models" / model.format(sm=sm)
        if not ready(path) or not path.is_symlink() or path.readlink().is_absolute():
            return False
        if not path.resolve().is_relative_to((sdk / "features").resolve()):
            return False
    return True


def model_patterns(feature, sm):
    return [m.format(sm=sm).replace("_m2.", "_m*") for m in MODELS.get(feature, [])]


def publish_model(sdk, feature, model, work):
    """Keep a single engine in its feature package with a relative SDK lookup link."""
    directory = sdk / "features" / feature / "models"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / model.name
    if not ready(target):
        pending = work / (model.name + ".partial")
        shutil.copy2(model, pending)
        pending.replace(target)
    link = sdk / "lib/models" / model.name
    pending_link = work / (model.name + ".link")
    pending_link.symlink_to(os.path.relpath(target, link.parent))
    pending_link.replace(link)


def install_afx_feature(sdk, effect, sm, work, keys, args, *, version="3.0.0"):
    if _restore_afx_feature_from_vault(sdk, version, effect, sm):
        return
    require_nvidia_consent(args)
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        stage = Path(tmp)
        # The vendor script uses fixed /tmp filenames. Scope those to this run
        # and keep temporary auth responses inside the private staging directory.
        script = stage / "download_features.sh"
        code = (sdk / "features" / script.name).read_text()
        code = code.replace("/tmp/temp_list", '"${TMPDIR}/temp_list"')
        code = code.replace("/tmp/temp_lib.tar.gz", '"${TMPDIR}/temp_lib.tar.gz"')
        code = code.replace(" ${TEMP_FILE} |", ' "${TEMP_FILE}" |')
        code = code.replace("cat ${OUTPUT_FILE}", 'cat "${OUTPUT_FILE}"')
        script.write_text(code)
        payloads = []
        for rate in afx_packages.RATES[effect]:
            out = stage / rate
            variant = f"{effect}-{rate}"
            log.debug("Downloading AFX feature=%s version=%s sm=%s", variant, version, sm)
            output = authenticated(
                ["env", f"TMPDIR={stage}", "bash", "-e", "-o", "pipefail", script,
                 "--gpu", afx_packages.GPU_CODES[sm], "--effects", variant,
                 "--output-dir", out, "--verbose"],
                keys, work,
            )
            folder = out / effect
            models_dir = folder / "models" / f"sm_{sm}"
            models = [m for m in models_dir.glob("*.trtpkg") if not m.is_symlink()]
            verified = set(re.findall(r"^-- File verified: ([^/\n]+)$", output, re.MULTILINE))
            libraries = list(folder.rglob("*.so*"))
            if (not models or not libraries or any(not ready(p) for p in models + libraries)
                    or any(model.name not in verified for model in models)):
                raise ValueError(f"Incomplete AFX package {variant} for SM {sm}")
            payloads.append(folder)
        # Publish only after every variant passed the vendor checksum. Keep
        # models for other GPUs and record all required aliases and libraries.
        target = sdk / "features" / effect
        paths = set()
        for folder in payloads:
            files = [file for file in folder.rglob("*") if file.is_file()]
            for file in files:
                relative = file.relative_to(folder)
                dest = target / relative
                dest.parent.mkdir(parents=True, exist_ok=True)
                paths.add(str(relative))
                file.replace(dest)
        manifest = stage / "manifest"
        manifest.write_text("".join(name + "\n" for name in sorted(paths)))
        manifest.replace(target / f".installed-sm{sm}")
    _archive_afx_feature(sdk, version, effect)


def install_feature(kind, sdk, source, feature, sm, work, keys, args, *, version=None):
    if feature_ready(sdk, feature, sm):
        return
    sdk_ver = normalize_sdk_version(version or detect_installed_sdk_version(sdk, kind) or CORES[kind][1])
    if _restore_vfx_ar_feature_from_vault(sdk, kind, sdk_ver, feature, sm, work):
        return
    target = sdk / "features" / feature
    log.debug("Resolving %s for SM %s (SDK %s)", feature, sm, sdk_ver)
    if (source / "features" / feature).is_dir() and feature in MODELS:
        copy_tree(source / "features" / feature, target)
        for pattern in model_patterns(feature, sm):
            for model in (source / "lib/models").glob(pattern):
                publish_model(sdk, feature, model, work)
        # Some cached distributions keep engines inside the feature package.
        for model in target.rglob("*.trtpkg"):
            link = sdk / "lib/models" / model.name
            if not os.path.lexists(link):
                link.symlink_to(os.path.relpath(model, link.parent))
    for lib in target.glob("lib/*.so*"):
        link_plugin(sdk, lib)
    if feature_ready(sdk, feature, sm):
        _archive_vfx_ar_feature(sdk, kind, sdk_ver, feature, sm)
        return
    require_nvidia_consent(args)
    # The vendor script writes downloads directly to their final filenames. Give
    # it a private SDK tree so interruption cannot publish a truncated engine.
    with tempfile.TemporaryDirectory(dir=work) as tmp:
        stage = Path(tmp)
        (stage / "features").mkdir()
        (stage / "lib/models").mkdir(parents=True)
        script = stage / "features/install_feature.sh"
        shutil.copy2(sdk / "features/install_feature.sh", script)
        log.debug("Running install_feature.sh for %s on SM %s (SDK %s)", feature, sm, sdk_ver)
        base_cmd = ["bash", script, "-f", feature, "-g", GPU_CODES[sm]]
        output = ""
        try:
            output = authenticated([*base_cmd, "-v", sdk_ver], keys, work)
        except ValueError:
            output = ""
        if not any((stage / "features" / feature).glob("lib/*.so*")):
            # Fallback to vendor default compatible version lookup (e.g. 1.3.0.0 feature in 1.3.1.0 SDK)
            output = authenticated(base_cmd, keys, work)
        if not any((stage / "features" / feature).glob("lib/*.so*")):
            raise ValueError(f"No plugin downloaded for {feature}")
        stage_trtpkgs = sorted(m.name for m in (stage / "lib/models").glob("*.trtpkg"))
        copy_tree(stage / "features", sdk / "features")
        for model in (stage / "lib/models").iterdir():
            if model.suffix != ".trtpkg":
                shutil.copy2(model, sdk / "lib/models" / model.name)
                continue
            owner = next(
                (
                    dep
                    for dep in feature_dependencies(kind, feature)
                    if any(model.match(p) for p in model_patterns(dep, sm))
                ),
                feature,
            )
            publish_model(sdk, owner, model, work)
    for lib in (sdk / "features").glob("*/lib/*.so*"):
        link_plugin(sdk, lib)
    if feature not in MODELS and target.is_dir():
        models = re.findall(r"^-- Downloaded: ([\w.\-]+\.trtpkg) ", output, re.MULTILINE) or stage_trtpkgs
        if not models and f"[OK] {feature} " not in output and not any(target.glob("lib/*.so*")):
            raise ValueError(f"Feature download incomplete: {feature}")
        (target / f".models-sm{sm}").write_text("".join(m + "\n" for m in models))
    if not feature_ready(sdk, feature, sm):
        raise ValueError(f"Missing files for {feature} on SM {sm}")
    _archive_vfx_ar_feature(sdk, kind, sdk_ver, feature, sm)


def link_plugin(sdk, lib):
    link = sdk / "lib" / lib.name
    if link.is_file() and link.samefile(lib):
        return
    if link.is_symlink():
        link.unlink()
    if not link.exists():
        link.symlink_to(os.path.relpath(lib, link.parent))


def hdrs(dest, work):
    environments = dest.parent / ENVIRONMENTS_SUBDIR
    for name, sha in HDRS.items():
        path = environments / name
        if ready(path) and digest(path) == sha:
            continue
        if work is None or os.path.lexists(path):
            raise ValueError(f"Missing or invalid HDRI: {path}")
        environments.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix=".hdr-", dir=environments) as staging:
            tmp = Path(staging) / name
            for directory in (
                dest / "hdr",
                dest / "vfxsdk/hdr",
                ROOT / "local" / ENVIRONMENTS_SUBDIR,
                ROOT / "local/nvidia/hdr",
                ROOT / "local/nvidia/vfxsdk/hdr",
            ):
                candidate = directory / name
                if ready(candidate) and digest(candidate) == sha:
                    shutil.copy2(candidate, tmp)
                    break
            else:
                subprocess.run(
                    [
                        "curl",
                        "-fsSL",
                        "--retry",
                        "2",
                        "-A",
                        "FrameForge/0.1",
                        "-o",
                        tmp,
                        f"https://dl.polyhaven.org/file/ph-assets/HDRIs/hdr/1k/{name}",
                    ],
                    check=True,
                )
            if digest(tmp) != sha:
                raise ValueError(f"Invalid HDRI checksum: {name}")
            try:
                path.hardlink_to(tmp)
            except FileExistsError:
                if not ready(path) or digest(path) != sha:
                    raise ValueError(f"Invalid HDRI: {path}") from None


def _resolve_target_sdk(dest, kind, args, work):
    """Resolve `(sdk_dir, target_version, prev_active_dir, prev_active_version, use_side_by_side)`."""
    active_link = dest / (kind + "sdk")
    explicit_ver = getattr(args, f"{kind}_version", None)
    if explicit_ver:
        explicit_ver = normalize_sdk_version(explicit_ver)

    prev_active_dir = None
    prev_active_ver = None
    if active_link.exists():
        try:
            resolved = active_link.resolve(strict=True)
            if resolved.is_dir():
                prev_active_dir = resolved
                prev_active_ver = detect_installed_sdk_version(resolved, kind)
        except OSError:
            pass

    # Preserve backward compatibility for unmigrated plain directories in read-only `--verify` or unit tests.
    if active_link.exists() and not active_link.is_symlink() and not explicit_ver:
        return active_link, prev_active_ver or CORES[kind][1], prev_active_dir, prev_active_ver, False

    if work is None and not explicit_ver:
        return active_link, prev_active_ver or CORES[kind][1], prev_active_dir, prev_active_ver, False

    default_fresh = SDK_CORES[kind].tested_up_to or CORES[kind][1]
    target_ver = explicit_ver or prev_active_ver or default_fresh
    return versioned_sdk_dir(dest, kind, target_ver), target_ver, prev_active_dir, prev_active_ver, True


def _filter_min_version_features(kind, selected, target_ver, *, allow_skip):
    specs_by_ngc = {s.ngc_feature_id: s for s in features_for_family(kind) if s.ngc_feature_id}
    kept = []
    for ngc_id in selected:
        spec = specs_by_ngc.get(ngc_id)
        if spec and spec.min_sdk_version and not version_gte(target_ver, spec.min_sdk_version):
            if allow_skip:
                continue
            raise ValueError(
                f"{spec.title} requires {kind.upper()} SDK >= {spec.min_sdk_version} "
                f"(active/target: {target_ver}). Upgrade {kind.upper()} SDK first."
            )
        kept.append(ngc_id)
    return tuple(kept)


def provision(args, selections, settings, keys, dest, work):
    gpu = int(settings.get("FRAME_FORGE_GPU_ID", "0"))
    sm = gpu_sm(gpu)
    sm_cap = (int(sm[:-1]), int(sm[-1]))
    cache = Path(settings.get("FRAME_FORGE_NGC_CACHE_DIR", dest / ".cache")).resolve()
    carry_installed = bool(getattr(args, "carry_installed_features", False))
    no_activate = bool(getattr(args, "no_activate", False))

    for kind, selected in selections.items():
        if kind == "vfx" and settings.get("SKIP_VFX_SDK") == "1":
            continue
        gpu_codes = afx_packages.GPU_CODES if kind == "afx" else GPU_CODES
        if sm not in gpu_codes:
            raise ValueError(f"No {kind.upper()} model profile for SM {sm}")

        sdk, target_ver, prev_dir, prev_ver, side_by_side = _resolve_target_sdk(dest, kind, args, work)
        raw_feat_flag = getattr(args, kind + "_features", "")
        selected = _filter_min_version_features(
            kind,
            selected,
            target_ver,
            allow_skip=(raw_feat_flag == "all"),
        )

        carried_only: set[str] = set()
        if carry_installed and prev_dir is not None and prev_dir.is_dir():
            _, prev_features = installed_ngc_features_at(prev_dir, kind, sm_cap)
            prev_compatible = _filter_min_version_features(
                kind, prev_features, target_ver, allow_skip=True
            )
            for feat in prev_compatible:
                if feat not in selected:
                    carried_only.add(feat)
            selected = tuple(dict.fromkeys((*selected, *prev_compatible)))
            if prev_compatible:
                log.info(
                    "[%s] Carrying over installed features from %s -> %s: %s",
                    kind.upper(),
                    prev_ver or prev_dir.name,
                    target_ver,
                    ", ".join(prev_compatible),
                )

        log.debug("Checking SDK=%s version=%s SM=%s (dir=%s)", kind, target_ver, sm, sdk)
        source = cache / "extracted" / kind / CORES[kind][0]
        if target_ver != CORES[kind][1]:
            versioned_source = cache / "extracted" / kind / f"{CORES[kind][0]}-{target_ver}"
            source = versioned_source
        missing = core_missing(sdk, kind)
        if missing:
            if work is None:
                raise ValueError(f"Missing or invalid: {missing[0]}")
            log.info("[%s] Installing SDK core %s", kind.upper(), target_ver)
            install_core(kind, sdk, cache, source, work, keys, args, version=target_ver)
        log.debug("Verified %s core %s in %s", kind, target_ver, sdk)
        if kind != "afx" and raw_feat_flag == "all":
            selected = available_features(kind, sdk, selected, sm, work, keys, args)

        explicit_with_deps = set(
            with_dependencies(kind, tuple(f for f in selected if f not in carried_only))
        )
        for feature in with_dependencies(kind, selected):
            is_best_effort_carry = feature not in explicit_with_deps
            try:
                if kind == "afx":
                    if not afx_packages.feature_ready(sdk, feature, sm) and work:
                        log.info("[AFX] Checking %s (SM %s)", feature, sm)
                        install_afx_feature(sdk, feature, sm, work, keys, args, version=target_ver)
                    if not afx_packages.feature_ready(sdk, feature, sm):
                        raise ValueError(
                            f"Missing AFX libraries or models for {feature} on SM {sm}"
                        )
                    log.debug("Verified AFX feature=%s version=%s sm=%s", feature, target_ver, sm)
                    continue
                log.debug("Checking %s feature %s on SM %s", kind, feature, sm)
                if work:
                    log.info("[%s] Checking %s (SM %s)", kind.upper(), feature, sm)
                    install_feature(kind, sdk, source, feature, sm, work, keys, args)
                if not feature_ready(sdk, feature, sm):
                    raise ValueError(f"Missing {feature} libraries or models for SM {sm}")
                log.debug("Verified %s on SM %s", feature, sm)
            except ValueError as feat_err:
                if is_best_effort_carry and work is not None:
                    log.warning(
                        "[WARN] Feature '%s' could not be installed for %s %s (%s). "
                        "Your local %s %s installation remains untouched offline with '%s'.",
                        feature,
                        kind.upper(),
                        target_ver,
                        feat_err,
                        kind.upper(),
                        prev_ver or "previous",
                        feature,
                    )
                    continue
                raise

        if side_by_side and work is not None and not no_activate:
            active_link = dest / (kind + "sdk")
            if not active_link.exists() or active_link.is_symlink():
                _atomic_symlink(sdk.name, active_link)
                log.info("[%s] Activated SDK version %s (%s -> %s)", kind.upper(), target_ver, active_link.name, sdk.name)
            ext_target = os.readlink(sdk / "external") if (sdk / "external").is_symlink() else ""
            pool_name = Path(ext_target).name
            top_ext = dest / "external"
            if pool_name.startswith("external-") and (not top_ext.exists() or top_ext.is_symlink()):
                _atomic_symlink(pool_name, top_ext)

        if kind == "vfx" and ":" not in args.scope:
            hdrs(dest, work)
    shim = dest / "shim/libosrelease_shim.so"
    if work and not ready(shim) and shutil.which("gcc"):
        subprocess.run(
            [
                "gcc",
                "-shared",
                "-fPIC",
                "-O2",
                ROOT / "scripts/osrelease_shim.c",
                "-o",
                work / "shim.so",
                "-ldl",
            ],
            check=True,
        )
        shim.parent.mkdir(exist_ok=True)
        (work / "shim.so").replace(shim)
    if work is None and not ready(shim) and ":" not in args.scope:
        raise ValueError(f"Missing compatibility library: {shim}")
    # [MODNET-FALLBACK-GATE: BL-0076]
    if "vfx" in args.cores.split(",") and settings.get("SKIP_VFX_SDK") == "1":
        model_dir = dest / "models"
        engine = model_dir / f"modnet_512x288_gpu{gpu}_fp16.engine"
        if work:
            if not ready(engine):
                # Building the fallback can fetch NVIDIA TensorRT bindings via uv.
                require_nvidia_consent(args)
            subprocess.run(
                ["bash", ROOT / "scripts/setup_modnet_local.sh", dest, work, str(gpu)], check=True
            )
        if not ready(engine) or not ready(model_dir / "modnet_webcam_fp16.onnx"):
            raise ValueError("Incomplete MODNet fallback installation")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--env-file", type=Path, default=ROOT / ".env")
    parser.add_argument("--verify", action="store_true", help="Check files without writing")
    parser.add_argument("--scope", default="all", help="all, vfx, ar, afx, or sdk:feature")
    parser.add_argument("--cores", default="vfx,ar", help="Comma-separated vfx, ar, afx")
    parser.add_argument(
        "--vfx-features", default="recommended", help="Supported VFX packages: CSV, recommended, all or none"
    )
    parser.add_argument(
        "--ar-features", default="recommended", help="Supported AR packages: CSV, recommended, all or none"
    )
    parser.add_argument(
        "--afx-features", default="none", help="Supported AFX packages: CSV, recommended, all or none"
    )
    parser.add_argument("--vfx-version", default=None, help="Target VFX SDK version (e.g. 1.3.1.0)")
    parser.add_argument("--ar-version", default=None, help="Target AR SDK version (e.g. 1.2.0.0)")
    parser.add_argument("--afx-version", default=None, help="Target AFX SDK version (e.g. 3.0.0)")
    parser.add_argument(
        "--carry-installed-features",
        action="store_true",
        help="Also install features that were installed in the previously active SDK version",
    )
    parser.add_argument(
        "--no-activate",
        action="store_true",
        help="Stage the target SDK version side-by-side without switching the active symlink",
    )
    parser.add_argument("--install-ngc-cli", action="store_true")
    parser.add_argument(
        "--accept-nvidia-eula",
        action="store_true",
        help="Confirm acceptance of the NVIDIA Maxine SDK, Model License and NGC terms",
    )
    parser.add_argument(
        "--from-gui", action="store_true", help="Read session key from standard input"
    )
    args = parser.parse_args()
    if args.scope != "all":
        kind, _, feature = args.scope.partition(":")
        if not args.verify or kind not in CORES:
            parser.error("--scope requires --verify and a supported SDK")
        args.cores = kind
        if feature:
            setattr(args, kind + "_features", feature)
    if not set(args.cores.split(",")) <= CORES.keys():
        parser.error("--cores accepts vfx, ar and afx")
    try:
        selections = {
            kind: select_features(kind, getattr(args, kind + "_features"))
            for kind in args.cores.split(",")
        }
    except ValueError as error:
        parser.error(str(error))
    settings = config(args.env_file)
    debug = settings.get("FRAME_FORGE_LOG_LEVEL", "INFO").upper() == "DEBUG"
    if debug and args.from_gui:
        # The GUI forwards stderr into its active session file.
        log.setLevel(logging.DEBUG)
    elif debug:
        logs_dir = settings.get("FRAME_FORGE_LOGS_DIR")
        configure_logging(Path(logs_dir) if logs_dir else None, level=logging.DEBUG)
    log.debug("Starting %s for cores=%s", "verification" if args.verify else "setup", args.cores)
    keys = [settings.get(k, "") for k in ("NGC_CLI_API_KEY", "NGC_API_KEY")]
    if args.from_gui:
        session = sys.stdin.readline().rstrip("\r\n")
        if session:
            keys = [session]
    keys = list(
        dict.fromkeys(
            k
            for k in keys
            if k != "your_ngc_api_key_here" and re.fullmatch(r"[a-zA-Z0-9._+/=~-]+", k)
        )
    )
    if len(keys) > 1:
        log.warning(
            "NGC credentials differ. The alternate key will be tried on authentication failure."
        )
    try:
        local_dir = (ROOT / Path(settings.get("FRAME_FORGE_LOCAL_DIR", "local")).expanduser()).resolve()
        dest = local_dir / "nvidia"
        if args.verify:
            provision(args, selections, settings, keys, dest, None)
        else:
            dest.mkdir(parents=True, exist_ok=True)
            migrate_legacy_sdk_layout(dest)
            with (dest / ".install.lock").open("a") as lock:
                fcntl.flock(lock, fcntl.LOCK_EX)
                migrate_legacy_hdris(dest, local_dir / ENVIRONMENTS_SUBDIR)
                with tempfile.TemporaryDirectory(prefix=".setup-", dir=dest) as tmp:
                    provision(args, selections, settings, keys, dest, Path(tmp))
        log.info("Verified native NVIDIA files in %s", dest)
    except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError) as error:
        detail = safe_ngc_output(str(error), keys)
        log.debug("Setup failed: %s", detail)
        raise ValueError(detail) from None



if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(143))
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError, tarfile.TarError) as error:
        sys.exit(f"Setup failed: {error}")
