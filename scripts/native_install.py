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
from frame_forge.models_catalog import feature_dependencies, features_for_family
from frame_forge.ngc_output import safe_ngc_output

log = logging.getLogger("frame_forge.native_install")

CORES = {
    "afx": ("Audio_Effects_SDK", "3.0.0"),
    "vfx": ("VideoFX", "1.3.0.0", "libVideoFXLocal.so.1.3.0", "libNVCVImage.so.1.3.0"),
    "ar": ("ARSDK", "1.2.0.0", "libnvARPoseLocal.so.1.2.0", "libNVCVImage.so.1.2.0"),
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


def core_missing(sdk, kind):
    if kind == "afx":
        missing = [sdk / name for name in afx_packages.CORE_FILES if not ready(sdk / name)]
        external = sdk / "external"
        if not external.is_symlink() or external.readlink() != Path("../external"):
            missing.append(external)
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
        []
        if sdk.joinpath("external").is_symlink() and os.readlink(sdk / "external") == "../external"
        else [sdk / "external"]
    )


def install_core(kind, sdk, cache, source, work, keys, args):
    folder, version, *_ = CORES[kind]
    stage = work / folder
    log.debug("Resolving %s SDK core %s from %s", kind, version, cache)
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
        filename = afx_packages.ARCHIVE if kind == "afx" else f"{kind.upper()}SDK_linux_{version}.tgz"
        resource = afx_packages.RESOURCE if kind == "afx" else f"nvidia/maxine/{kind}_sdk_core:{version}_linux"
        archive = next(cache.rglob(filename), None)
        if not archive:
            require_nvidia_consent(args)
            binary = ngc_cli(work, args.install_ngc_cli or args.from_gui)
            cache.mkdir(parents=True, exist_ok=True)
            download = work / "download"
            download.mkdir(exist_ok=True)
            log.debug("Downloading %s from NGC", filename)
            authenticated(
                [
                    binary,
                    "registry",
                    "resource",
                    "download-version",
                    resource,
                    "--dest",
                    download,
                    "--format_type",
                    "json",
                ],
                keys,
                work,
            )
            (downloaded,) = download.rglob(filename)
            archive = cache / filename
            shutil.move(downloaded, archive)
        log.debug("Extracting SDK archive %s", archive)
        with tarfile.open(archive) as tar:
            tar.extractall(work, filter="data")
        external = stage / "external"
    log.debug("Installing shared runtime and core in %s", sdk)
    if kind == "afx":
        install_afx_runtime(external, sdk.parent / "external")
        notices = external / "ThirdPartyLicenses.txt"
        if notices.is_file():
            shutil.copy2(notices, stage / "licenses" / notices.name)
    else:
        copy_tree(external, sdk.parent / "external")
    if external.parent == stage:
        shutil.rmtree(external)
    (stage / "external").symlink_to("../external")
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


def install_afx_feature(sdk, effect, sm, work, keys, args):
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
            log.debug("Downloading AFX feature=%s version=3.0.0 sm=%s", variant, sm)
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


def install_feature(kind, sdk, source, feature, sm, work, keys, args):
    if feature_ready(sdk, feature, sm):
        return
    target = sdk / "features" / feature
    log.debug("Resolving %s for SM %s", feature, sm)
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
        log.debug("Running install_feature.sh for %s on SM %s", feature, sm)
        output = authenticated(["bash", script, "-f", feature, "-g", GPU_CODES[sm]], keys, work)
        if not any((stage / "features" / feature).glob("lib/*.so*")):
            raise ValueError(f"No plugin downloaded for {feature}")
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
        models = re.findall(r"^-- Downloaded: ([\w.\-]+\.trtpkg) ", output, re.MULTILINE)
        if not models and f"[OK] {feature} " not in output:
            raise ValueError(f"Feature download incomplete: {feature}")
        (target / f".models-sm{sm}").write_text("".join(m + "\n" for m in models))
    if not feature_ready(sdk, feature, sm):
        raise ValueError(f"Missing files for {feature} on SM {sm}")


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


def provision(args, selections, settings, keys, dest, work):
    gpu = int(settings.get("FRAME_FORGE_GPU_ID", "0"))
    sm = gpu_sm(gpu)
    cache = Path(settings.get("FRAME_FORGE_NGC_CACHE_DIR", dest / ".cache")).resolve()
    for kind, selected in selections.items():
        if kind == "vfx" and settings.get("SKIP_VFX_SDK") == "1":
            continue
        gpu_codes = afx_packages.GPU_CODES if kind == "afx" else GPU_CODES
        if sm not in gpu_codes:
            raise ValueError(f"No {kind.upper()} model profile for SM {sm}")
        sdk = dest / (kind + "sdk")
        log.debug("Checking SDK=%s version=%s SM=%s", kind, CORES[kind][1], sm)
        source = cache / "extracted" / kind / CORES[kind][0]
        missing = core_missing(sdk, kind)
        if missing:
            if work is None:
                raise ValueError(f"Missing or invalid: {missing[0]}")
            log.info("[%s] Installing SDK core", kind.upper())
            install_core(kind, sdk, cache, source, work, keys, args)
        log.debug("Verified %s core in %s", kind, sdk)
        if kind != "afx" and getattr(args, kind + "_features") == "all":
            selected = available_features(kind, sdk, selected, sm, work, keys, args)
        for feature in with_dependencies(kind, selected):
            if kind == "afx":
                if not afx_packages.feature_ready(sdk, feature, sm) and work:
                    install_afx_feature(sdk, feature, sm, work, keys, args)
                if not afx_packages.feature_ready(sdk, feature, sm):
                    raise ValueError(f"Missing AFX libraries or models for {feature} on SM {sm}")
                log.debug("Verified AFX feature=%s version=3.0.0 sm=%s", feature, sm)
                continue
            log.debug("Checking %s feature %s on SM %s", kind, feature, sm)
            if work:
                log.info("[%s] Checking %s (SM %s)", kind.upper(), feature, sm)
                install_feature(kind, sdk, source, feature, sm, work, keys, args)
            if not feature_ready(sdk, feature, sm):
                raise ValueError(f"Missing {feature} libraries or models for SM {sm}")
            log.debug("Verified %s on SM %s", feature, sm)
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
