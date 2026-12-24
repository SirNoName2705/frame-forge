"""Unit tests for Maxine SDK side-by-side lifecycle, archive vault, and NGC update discovery."""

from __future__ import annotations

import json
import os
import runpy
from pathlib import Path
from types import SimpleNamespace

import pytest

from frame_forge import afx_packages
from frame_forge.config import resolve_paths
from frame_forge.models_catalog import SDK_CORES, is_core_installed, is_feature_installed
from frame_forge.ngc_updates import (
    NgcUpdateCheckError,
    build_releases_from_records,
    check_sdk_updates,
    is_linux_x86_64_version_tag,
)
from frame_forge.sdk_lifecycle import (
    active_sdk_version,
    delete_inactive_sdk_version,
    list_installed_sdk_versions,
    migrate_legacy_sdk_layout,
    switch_active_sdk_version,
    versioned_sdk_dir,
)

SETUP = Path(__file__).resolve().parents[2] / "scripts/native_install.py"


def _populate_shared_external(ext_dir: Path, *, cuda_ver: str = "12.8.90", trt_ver: str = "10.9.0") -> None:
    cuda_lib = ext_dir / "cuda/lib"
    trt_lib = ext_dir / "tensorrt/lib"
    cuda_lib.mkdir(parents=True, exist_ok=True)
    trt_lib.mkdir(parents=True, exist_ok=True)

    cudart_real = cuda_lib / f"libcudart.so.{cuda_ver}"
    cudart_real.write_bytes(b"cudart-binary")
    if not (cuda_lib / "libcudart.so.12").exists():
        (cuda_lib / "libcudart.so.12").symlink_to(cudart_real.name)

    cudnn_real = cuda_lib / "libcudnn.so.9.7.1"
    cudnn_real.write_bytes(b"cudnn-binary")
    if not (cuda_lib / "libcudnn.so.9").exists():
        (cuda_lib / "libcudnn.so.9").symlink_to(cudnn_real.name)

    trt_real = trt_lib / f"libnvinfer.so.{trt_ver}"
    trt_real.write_bytes(b"tensorrt-binary")
    if not (trt_lib / "libnvinfer.so.10").exists():
        (trt_lib / "libnvinfer.so.10").symlink_to(trt_real.name)
    if not (cuda_lib / "libnvinfer.so.10").exists():
        (cuda_lib / "libnvinfer.so.10").symlink_to("../../tensorrt/lib/libnvinfer.so.10")


def _populate_vfx_sdk(sdk_dir: Path, version: str, *, ext_target: str = "../external") -> None:
    (sdk_dir / "lib/models").mkdir(parents=True, exist_ok=True)
    (sdk_dir / "features").mkdir(parents=True, exist_ok=True)
    so_short = ".".join(version.split(".")[:3])
    real_vfx = sdk_dir / "lib" / f"libVideoFXLocal.so.{so_short}"
    real_vfx.write_bytes(b"vfx-core")
    (sdk_dir / "lib/libVideoFXLocal.so.1").symlink_to(real_vfx.name)
    real_nvcv = sdk_dir / "lib" / f"libNVCVImage.so.{so_short}"
    real_nvcv.write_bytes(b"nvcv")
    (sdk_dir / "lib/libNVCVImage.so.1").symlink_to(real_nvcv.name)
    (sdk_dir / "features/install_feature.sh").write_text(
        f'#!/bin/bash\nVFXSDK_PATH="/usr/local/VideoFX"\nSDK_CORE_VERSION="{version}"\n',
        encoding="utf-8",
    )
    if not (sdk_dir / "external").is_symlink():
        (sdk_dir / "external").symlink_to(ext_target)


def _populate_afx_sdk(sdk_dir: Path, version: str = "3.0.0", *, ext_target: str = "../external") -> None:
    (sdk_dir / "nvafx/lib").mkdir(parents=True, exist_ok=True)
    (sdk_dir / "features").mkdir(parents=True, exist_ok=True)
    (sdk_dir / afx_packages.CORE_LIBRARY).write_bytes(b"afx-core")
    (sdk_dir / "features/download_features.sh").write_text(
        f'#!/bin/bash\nMODEL_VERSION="{version}"\n',
        encoding="utf-8",
    )
    if not (sdk_dir / "external").is_symlink():
        (sdk_dir / "external").symlink_to(ext_target)


def _install_mock_vfx_feature(sdk_dir: Path, ngc_feature: str, sm: str = "89") -> None:
    lib_dir = sdk_dir / "features" / ngc_feature / "lib"
    lib_dir.mkdir(parents=True, exist_ok=True)
    plugin = lib_dir / f"lib{ngc_feature}.so"
    plugin.write_bytes(b"plugin-so")
    (sdk_dir / "lib" / plugin.name).symlink_to(f"../features/{ngc_feature}/lib/{plugin.name}")
    model_dir = sdk_dir / "features" / ngc_feature / "models"
    model_dir.mkdir(parents=True, exist_ok=True)
    model_name = f"{ngc_feature}_{sm}.engine.trtpkg"
    model_file = model_dir / model_name
    model_file.write_bytes(b"trt-engine")
    (sdk_dir / "lib/models" / model_name).symlink_to(
        f"../../features/{ngc_feature}/models/{model_name}"
    )
    (sdk_dir / "features" / ngc_feature / f".models-sm{sm}").write_text(
        f"{model_name}\n",
        encoding="utf-8",
    )


def _install_mock_afx_feature(sdk_dir: Path, effect: str, sm: str = "89") -> None:
    feat_dir = sdk_dir / "features" / effect
    (feat_dir / "lib").mkdir(parents=True, exist_ok=True)
    (feat_dir / "models" / f"sm_{sm}").mkdir(parents=True, exist_ok=True)
    rel_so = f"lib/libnv_audiofx_{effect}.so"
    rel_model = f"models/sm_{sm}/{effect}_48k.trtpkg"
    (feat_dir / rel_so).write_bytes(b"afx-plugin")
    (feat_dir / rel_model).write_bytes(b"afx-model")
    (feat_dir / f".installed-sm{sm}").write_text(f"{rel_so}\n{rel_model}\n", encoding="utf-8")


def test_legacy_migration_offline_rollback_and_shared_runtime_refcount(tmp_path: Path) -> None:
    paths = resolve_paths(tmp_path / "local")
    nvidia = paths.nvidia_dir
    _populate_shared_external(nvidia / "external", cuda_ver="12.8.90", trt_ver="10.9.0")
    _populate_vfx_sdk(nvidia / "vfxsdk", "1.3.0.0")
    _install_mock_vfx_feature(nvidia / "vfxsdk", "nvvfxvideosuperres", "89")
    _populate_afx_sdk(nvidia / "afxsdk", "3.0.0")
    _install_mock_afx_feature(nvidia / "afxsdk", "studio_voice", "89")

    # Legacy cache tarball should also be hardlinked into `archives/` without deleting `.cache`
    legacy_tar = nvidia / ".cache/VFXSDK_linux_1.3.0.0.tgz"
    legacy_tar.parent.mkdir(parents=True)
    legacy_tar.write_bytes(b"cached-tarball")

    migrated = migrate_legacy_sdk_layout(nvidia)
    assert "external -> external-cuda12.8.90-trt10.9.0" in migrated
    assert "vfxsdk -> vfxsdk-1.3.0.0" in migrated
    assert "afxsdk -> afxsdk-3.0.0" in migrated
    assert legacy_tar.is_file()
    assert (nvidia / "archives/vfx/1.3.0.0/VFXSDK_linux_1.3.0.0.tgz").is_file()

    # Idempotent second call performs zero mutations
    assert migrate_legacy_sdk_layout(nvidia) == []
    assert active_sdk_version(paths, "vfx") == "1.3.0.0"
    assert is_core_installed(paths, SDK_CORES["vfx"])
    assert is_core_installed(paths, SDK_CORES["afx"])

    # Stage a second VFX version sharing a NEW external runtime pool side-by-side
    _populate_shared_external(
        nvidia / "external-cuda12.9.0-trt10.11.0", cuda_ver="12.9.0", trt_ver="10.11.0"
    )
    vfx_131 = versioned_sdk_dir(nvidia, "vfx", "1.3.1.0")
    _populate_vfx_sdk(vfx_131, "1.3.1.0", ext_target="../external-cuda12.9.0-trt10.11.0")
    _install_mock_vfx_feature(vfx_131, "nvvfxvideodeinterlacing", "89")

    # Switch active VFX offline to 1.3.1.0, then rollback offline to 1.3.0.0, then back to 1.3.1.0
    switched = switch_active_sdk_version(paths, "vfx", "1.3.1.0", (8, 9))
    assert switched.version == "1.3.1.0" and switched.is_active
    assert active_sdk_version(paths, "vfx") == "1.3.1.0"
    assert os.readlink(nvidia / "external") == "external-cuda12.9.0-trt10.11.0"

    rolled_back = switch_active_sdk_version(paths, "vfx", "1.3.0.0", (8, 9))
    assert rolled_back.version == "1.3.0.0" and rolled_back.is_active
    assert os.readlink(nvidia / "external") == "external-cuda12.8.90-trt10.9.0"

    # Active version deletion MUST be strictly rejected
    with pytest.raises(ValueError, match="active"):
        delete_inactive_sdk_version(paths, "vfx", "1.3.0.0")

    # Switch back to 1.3.1.0 and delete inactive 1.3.0.0:
    # `external-cuda12.8.90-trt10.9.0` is STILL used by `afxsdk-3.0.0`, so it MUST NOT be deleted!
    switch_active_sdk_version(paths, "vfx", "1.3.1.0", (8, 9))
    freed = delete_inactive_sdk_version(paths, "vfx", "1.3.0.0")
    assert freed > 0
    assert not (nvidia / "vfxsdk-1.3.0.0").exists()
    assert (nvidia / "external-cuda12.8.90-trt10.9.0").is_dir()
    assert (nvidia / "archives/vfx/1.3.0.0/VFXSDK_linux_1.3.0.0.tgz").is_file()
    assert is_core_installed(paths, SDK_CORES["afx"])

    # Re-stage 1.3.0.0, switch back to 1.3.0.0, and delete inactive 1.3.1.0:
    # `external-cuda12.9.0-trt10.11.0` has 0 remaining references -> cleaned up cleanly!
    _populate_vfx_sdk(
        nvidia / "vfxsdk-1.3.0.0", "1.3.0.0", ext_target="../external-cuda12.8.90-trt10.9.0"
    )
    switch_active_sdk_version(paths, "vfx", "1.3.0.0", (8, 9))
    delete_inactive_sdk_version(paths, "vfx", "1.3.1.0")
    assert not (nvidia / "vfxsdk-1.3.1.0").exists()
    assert not (nvidia / "external-cuda12.9.0-trt10.11.0").exists()


def test_ngc_update_discovery_filtering_curation_and_key_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    paths = resolve_paths(tmp_path / "local")
    _populate_shared_external(paths.nvidia_dir / "external")
    _populate_vfx_sdk(paths.nvidia_dir / "vfxsdk", "1.3.0.0")
    migrate_legacy_sdk_layout(paths.nvidia_dir)

    assert is_linux_x86_64_version_tag("vfx", "1.3.1.0_linux")
    assert not is_linux_x86_64_version_tag("vfx", "1.3.1.0_windows")
    assert not is_linux_x86_64_version_tag("vfx", "1.3.1.0_linux_aarch64")
    assert is_linux_x86_64_version_tag("afx", "3.0.0")
    assert not is_linux_x86_64_version_tag("afx", "3.0.0_windows")

    records = [
        {"versionId": "1.3.0.0_linux", "createdDate": "2026-08-22T00:00:00Z"},
        {"versionId": "1.3.1.0_windows", "createdDate": "2026-12-18T00:00:00Z"},
        {"versionId": "1.3.1.0_linux", "createdDate": "2026-12-18T00:00:00Z"},
        {"versionId": "1.4.0.0_linux", "createdDate": "2027-03-01T00:00:00Z"},
    ]
    releases = build_releases_from_records("vfx", records)
    assert [r.version for r in releases] == ["1.4.0.0", "1.3.1.0", "1.3.0.0"]
    assert not releases[0].is_curated  # 1.4.0.0 > tested_up_to (1.3.1.0)
    assert releases[1].is_curated  # 1.3.1.0 <= tested_up_to (1.3.1.0)

    # Verify primary -> alternate NGC key retry without leaking keys
    attempted_keys: list[str] = []

    def fake_token(api_key: str, *, timeout: float = 10.0) -> str:
        attempted_keys.append(api_key)
        if api_key == "bad-primary-secret":
            raise NgcUpdateCheckError("HTTP 401 bad-primary-secret", auth_failed=True)
        return "valid-bearer"

    monkeypatch.setattr("frame_forge.ngc_updates._obtain_bearer_token", fake_token)
    monkeypatch.setattr(
        "frame_forge.ngc_updates._query_resource_versions_http",
        lambda resource_name, token, timeout=12.0: records,
    )

    reports = check_sdk_updates(
        paths,
        ("bad-primary-secret", "good-secondary-secret"),
        families=("vfx",),
        compute_cap=(8, 9),
    )
    assert attempted_keys == ["bad-primary-secret", "good-secondary-secret"]
    vfx_rep = reports["vfx"]
    assert vfx_rep.active_version == "1.3.0.0"
    # Prefers curated 1.3.1.0 over uncurated 1.4.0.0 as recommended upgrade
    assert vfx_rep.recommended_upgrade is not None
    assert vfx_rep.recommended_upgrade.version == "1.3.1.0"


def test_studio_voice_worst_case_carryover_and_archive_vault_restore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """If NVIDIA removes Studio Voice in AFX 3.1.0, upgrading from 3.0.0 must keep 3.0.0 Studio Voice intact."""
    paths = resolve_paths(tmp_path / "local")
    nvidia = paths.nvidia_dir
    _populate_shared_external(nvidia / "external")
    _populate_afx_sdk(nvidia / "afxsdk", "3.0.0")
    _install_mock_afx_feature(nvidia / "afxsdk", "studio_voice", "89")
    _install_mock_afx_feature(nvidia / "afxsdk", "denoiser", "89")
    migrate_legacy_sdk_layout(nvidia)
    shim = nvidia / "shim/libosrelease_shim.so"
    shim.parent.mkdir(parents=True, exist_ok=True)
    shim.write_bytes(b"shim")

    script = runpy.run_path(str(SETUP))
    provision = script["provision"]
    installer = provision.__globals__

    def fake_install_core(kind, sdk, cache, source, work, keys, args, *, version=None):
        _populate_afx_sdk(
            sdk,
            version or "3.1.0",
            ext_target="../external-cuda12.8.90-trt10.9.0",
        )

    def fake_install_afx_feature(sdk, effect, sm, work, keys, args, *, version="3.0.0"):
        if effect == "studio_voice" and version == "3.1.0":
            raise ValueError("NGC 404: studio_voice removed by vendor in 3.1.0")
        _install_mock_afx_feature(sdk, effect, sm)
        installer["_archive_afx_feature"](sdk, version, effect)

    monkeypatch.setitem(installer, "gpu_sm", lambda gpu: "89")
    monkeypatch.setitem(installer, "install_core", fake_install_core)
    monkeypatch.setitem(installer, "install_afx_feature", fake_install_afx_feature)

    args = SimpleNamespace(
        cores="afx",
        scope="all",
        afx_features="none",
        afx_version="3.1.0",
        carry_installed_features=True,
        no_activate=False,
        accept_nvidia_eula=True,
    )
    work = tmp_path / "work"
    work.mkdir()
    provision(args, {"afx": ()}, {}, [], nvidia, work)

    # 1. AFX 3.1.0 is now active with denoiser carried over
    assert active_sdk_version(paths, "afx") == "3.1.0"
    assert (nvidia / "afxsdk-3.1.0/features/denoiser/.installed-sm89").is_file()

    # 2. AFX 3.0.0 and its Studio Voice models remain 100% untouched offline!
    from frame_forge.models_catalog import features_for_family

    sv_spec = next(s for s in features_for_family("afx") if s.id == "afx_studio_voice")
    den_spec = next(s for s in features_for_family("afx") if s.id == "afx_denoiser")

    versions = list_installed_sdk_versions(paths, "afx", (8, 9), include_sizes=False)
    assert [v.version for v in versions] == ["3.1.0", "3.0.0"]

    # Instant offline rollback restores Studio Voice immediately without any network/NGC!
    switch_active_sdk_version(paths, "afx", "3.0.0", (8, 9))
    assert is_feature_installed(paths, sv_spec, (8, 9))
    assert is_feature_installed(paths, den_spec, (8, 9))

    # 3. Denoiser archived in vault for 3.1.0 restores offline even without network
    assert (nvidia / "archives/afx/3.1.0/features/denoiser/.installed-sm89").is_file()
    manifest = json.loads((nvidia / "afxsdk-3.0.0/.frame-forge-sdk.json").read_text(encoding="utf-8"))
    assert manifest["version"] == "3.0.0"


def test_vendor_tar_filter_skips_absolute_etc_alternatives_symlinks(tmp_path: Path) -> None:
    """Regression test for VFX 1.3.1.0 tarball containing `/etc/alternatives/libcudnn*` links."""
    import io
    import tarfile

    script = runpy.run_path(str(SETUP))
    tar_filter = script["_vendor_sdk_tar_filter"]

    archive = tmp_path / "vendor.tgz"
    with tarfile.open(archive, "w:gz") as tar:
        ok_info = tarfile.TarInfo("VideoFX/README.txt")
        payload = b"ok"
        ok_info.size = len(payload)
        tar.addfile(ok_info, io.BytesIO(payload))

        bad_sym = tarfile.TarInfo("VideoFX/external/cuda/include/cudnn_cnn.h")
        bad_sym.type = tarfile.SYMTYPE
        bad_sym.linkname = "/etc/alternatives/libcudnn_cnn"
        tar.addfile(bad_sym)

    out = tmp_path / "out"
    out.mkdir()
    with tarfile.open(archive) as tar:
        tar.extractall(out, filter=tar_filter)

    assert (out / "VideoFX/README.txt").read_bytes() == b"ok"
    assert not os.path.lexists(out / "VideoFX/external/cuda/include/cudnn_cnn.h")

