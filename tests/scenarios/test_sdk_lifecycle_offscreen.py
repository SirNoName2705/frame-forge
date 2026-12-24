"""Offscreen GUI scenarios for SDK update check, side-by-side upgrade, and offline rollback."""

from __future__ import annotations

import os
from pathlib import Path

import pytest
from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtWidgets import QApplication, QMessageBox

from frame_forge.config import RuntimeConfig, resolve_paths
from frame_forge.ngc_updates import NgcSdkRelease, SdkFamilyUpdateReport
from frame_forge.sdk_lifecycle import active_sdk_version
from frame_forge.ui.models_setup import ModelsSetup

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def _seed_vfx_130_install(nvidia_dir: Path) -> None:
    ext = nvidia_dir / "external"
    (ext / "cuda/lib").mkdir(parents=True, exist_ok=True)
    (ext / "tensorrt/lib").mkdir(parents=True, exist_ok=True)
    (ext / "cuda/lib/libcudart.so.12.8.90").write_bytes(b"cudart")
    (ext / "cuda/lib/libcudart.so.12").symlink_to("libcudart.so.12.8.90")
    (ext / "tensorrt/lib/libnvinfer.so.10.9.0").write_bytes(b"trt")
    (ext / "tensorrt/lib/libnvinfer.so.10").symlink_to("libnvinfer.so.10.9.0")

    sdk = nvidia_dir / "vfxsdk"
    (sdk / "lib/models").mkdir(parents=True, exist_ok=True)
    (sdk / "features/nvvfxvideosuperres/lib").mkdir(parents=True, exist_ok=True)
    (sdk / "lib/libVideoFXLocal.so.1.3.0").write_bytes(b"vfx130")
    (sdk / "lib/libVideoFXLocal.so.1").symlink_to("libVideoFXLocal.so.1.3.0")
    (sdk / "lib/libNVCVImage.so.1.3.0").write_bytes(b"nvcv130")
    (sdk / "lib/libNVCVImage.so.1").symlink_to("libNVCVImage.so.1.3.0")
    (sdk / "features/install_feature.sh").write_text(
        '#!/bin/bash\nSDK_CORE_VERSION="1.3.0.0"\n', encoding="utf-8"
    )
    (sdk / "external").symlink_to("../external")

    plugin = sdk / "features/nvvfxvideosuperres/lib/libnvVFXVideoSuperRes.so"
    plugin.write_bytes(b"vsr-so")
    (sdk / "lib/libnvVFXVideoSuperRes.so").symlink_to(
        "../features/nvvfxvideosuperres/lib/libnvVFXVideoSuperRes.so"
    )
    (sdk / "features/nvvfxvideosuperres/.models-sm89").write_text("", encoding="utf-8")


@pytest.mark.parametrize("game_mode", [False, True])
def test_models_setup_update_check_side_by_side_upgrade_rollback_and_delete(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    game_mode: bool,
) -> None:
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(tmp_path / f"local_{game_mode}")
    paths.ensure_dirs()
    _seed_vfx_130_install(paths.nvidia_dir)

    env_file = paths.presets_dir.parent / ".env"
    env_file.write_text("NGC_API_KEY=nvapi-mock-test-key\n", encoding="utf-8")

    # Mock setup script that stages vfxsdk-1.3.1.0 side-by-side when `--vfx-version 1.3.1.0` is passed
    fake_script = tmp_path / f"fake_setup_{game_mode}.sh"
    fake_script.write_text(
        """#!/usr/bin/env bash
set -euo pipefail
read -r _SESSION_KEY || true
NVIDIA_DIR="$FRAME_FORGE_LOCAL_DIR/nvidia"
if [[ "$*" == *"--vfx-version 1.3.1.0"* && "$*" == *"--carry-installed-features"* ]]; then
    echo "[VFX] Installing SDK core 1.3.1.0"
    mkdir -p "$NVIDIA_DIR/vfxsdk-1.3.1.0/lib/models" "$NVIDIA_DIR/vfxsdk-1.3.1.0/features/nvvfxvideosuperres/lib"
    printf vfx131 > "$NVIDIA_DIR/vfxsdk-1.3.1.0/lib/libVideoFXLocal.so.1.3.1"
    ln -sf libVideoFXLocal.so.1.3.1 "$NVIDIA_DIR/vfxsdk-1.3.1.0/lib/libVideoFXLocal.so.1"
    printf nvcv131 > "$NVIDIA_DIR/vfxsdk-1.3.1.0/lib/libNVCVImage.so.1.3.1"
    ln -sf libNVCVImage.so.1.3.1 "$NVIDIA_DIR/vfxsdk-1.3.1.0/lib/libNVCVImage.so.1"
    printf '#!/bin/bash\\nSDK_CORE_VERSION="1.3.1.0"\\n' > "$NVIDIA_DIR/vfxsdk-1.3.1.0/features/install_feature.sh"
    ln -sfn ../external-cuda12.8.90-trt10.9.0 "$NVIDIA_DIR/vfxsdk-1.3.1.0/external"
    printf vsr > "$NVIDIA_DIR/vfxsdk-1.3.1.0/features/nvvfxvideosuperres/lib/libnvVFXVideoSuperRes.so"
    ln -sf ../features/nvvfxvideosuperres/lib/libnvVFXVideoSuperRes.so "$NVIDIA_DIR/vfxsdk-1.3.1.0/lib/libnvVFXVideoSuperRes.so"
    : > "$NVIDIA_DIR/vfxsdk-1.3.1.0/features/nvvfxvideosuperres/.models-sm89"
    ln -sfn vfxsdk-1.3.1.0 "$NVIDIA_DIR/vfxsdk"
elif [[ "$*" == *"nvvfxvideodeinterlacing"* ]]; then
    mkdir -p "$NVIDIA_DIR/vfxsdk-1.3.1.0/features/nvvfxvideodeinterlacing/lib"
    printf deint > "$NVIDIA_DIR/vfxsdk-1.3.1.0/features/nvvfxvideodeinterlacing/lib/libnvVFXVideoDeinterlacing.so"
    ln -sf ../features/nvvfxvideodeinterlacing/lib/libnvVFXVideoDeinterlacing.so "$NVIDIA_DIR/vfxsdk-1.3.1.0/lib/libnvVFXVideoDeinterlacing.so"
    : > "$NVIDIA_DIR/vfxsdk-1.3.1.0/features/nvvfxvideodeinterlacing/.models-sm89"
fi
""",
        encoding="utf-8",
    )
    fake_script.chmod(0o755)

    restart_prompts: list[str] = []
    monkeypatch.setattr("frame_forge.ui.models_setup.cuda_device", lambda _idx: ("Mock RTX 4090", (8, 9)))
    monkeypatch.setattr(
        "frame_forge.ui.models_setup.prompt_restart",
        lambda _parent, reason: restart_prompts.append(reason) or False,
    )

    panel = ModelsSetup(RuntimeConfig(paths), game=game_mode)
    panel.script = fake_script
    panel.refresh_catalog_states()

    try:
        # 1. Legacy 1.3.0.0 migrated automatically; 1.3.1+ features gated cleanly
        assert active_sdk_version(paths, "vfx") == "1.3.0.0"
        assert (paths.nvidia_dir / "vfxsdk-1.3.0.0").is_dir()
        core_card = panel.vfx_tab.core_card
        assert "1.3.0.0" in core_card.title()
        assert not core_card.delete_version_button.isEnabled()
        assert not core_card.switch_version_button.isEnabled()

        deint_card = panel.vfx_tab.cards_by_id["vfx_video_deinterlacing"]
        assert "Requires VFX SDK 1.3.1.0+" in deint_card.status_label.text()
        assert not deint_card.action_button.isEnabled()

        if not game_mode:
            downscale_card = panel.vfx_tab.cards_by_id["vfx_downscale"]
            assert "Requires VFX SDK 1.3.1.0+" in downscale_card.status_label.text()
            assert not downscale_card.action_button.isEnabled()
        else:
            assert "vfx_downscale" not in panel.vfx_tab.cards_by_id

        # 2. Manual Check for SDK Updates
        mock_report = SdkFamilyUpdateReport(
            family="vfx",
            title=core_card.spec.title,
            active_version="1.3.0.0",
            installed_versions=("1.3.0.0",),
            tested_up_to="1.3.1.0",
            available_releases=(
                NgcSdkRelease(
                    family="vfx",
                    version="1.3.1.0",
                    raw_version_tag="1.3.1.0_linux",
                    ngc_target="nvidia/maxine/vfx_sdk_core:1.3.1.0_linux",
                    created_date="2026-12-18",
                    size_bytes=None,
                    is_curated=True,
                    curation_note="Verified with Frame Forge (tested up to 1.3.1.0)",
                ),
                NgcSdkRelease(
                    family="vfx",
                    version="1.3.0.0",
                    raw_version_tag="1.3.0.0_linux",
                    ngc_target="nvidia/maxine/vfx_sdk_core:1.3.0.0_linux",
                    created_date="2026-08-22",
                    size_bytes=None,
                    is_curated=True,
                    curation_note="Verified with Frame Forge (tested up to 1.3.1.0)",
                ),
            ),
        )
        monkeypatch.setattr(
            "frame_forge.ui.models_setup.check_sdk_updates",
            lambda *_a, **_kw: {"vfx": mock_report},
        )

        panel.check_updates_button.click()
        loop = QEventLoop()
        QTimer.singleShot(150, loop.quit)
        loop.exec()
        app.processEvents()

        assert "1.3.1.0" in panel.update_check_status_label.text()
        assert "Upgrade Side-by-Side to 1.3.1.0" == core_card.upgrade_button.text()
        assert core_card.upgrade_button.isEnabled()

        # 3. Side-by-side upgrade to 1.3.1.0 preserves 1.3.0.0 offline and unlocks Deinterlacing
        panel.nvidia_consent.setChecked(True)
        proc_loop = QEventLoop()
        panel.setup_stopped.connect(proc_loop.quit)
        QTimer.singleShot(5000, proc_loop.quit)
        core_card.upgrade_button.click()
        proc_loop.exec()
        panel.setup_stopped.disconnect(proc_loop.quit)

        assert active_sdk_version(paths, "vfx") == "1.3.1.0"
        assert (paths.nvidia_dir / "vfxsdk-1.3.0.0").is_dir()
        assert (paths.nvidia_dir / "vfxsdk-1.3.1.0").is_dir()
        assert panel.pending_sdk_restart
        assert restart_prompts and "1.3.1.0" in restart_prompts[-1]

        # Deinterlacing is now unlocked for download!
        assert deint_card.status_label.text() == "Not installed"
        assert deint_card.action_button.isEnabled()

        proc_loop2 = QEventLoop()
        panel.setup_stopped.connect(proc_loop2.quit)
        QTimer.singleShot(5000, proc_loop2.quit)
        deint_card.action_button.click()
        proc_loop2.exec()
        panel.setup_stopped.disconnect(proc_loop2.quit)
        assert deint_card.status_label.text() == "Installed"

        # 4. Offline 0-second rollback to 1.3.0.0 and back to 1.3.1.0
        # Inactive version (1.3.0.0) is preselected in local_version_combo for 1-click rollback
        assert core_card.switch_version_button.isEnabled()
        assert core_card.delete_version_button.isEnabled()
        core_card.switch_version_button.click()
        assert active_sdk_version(paths, "vfx") == "1.3.0.0"

        # Switch back to 1.3.1.0 offline
        core_card.switch_version_button.click()
        assert active_sdk_version(paths, "vfx") == "1.3.1.0"

        # 5. Manual opt-in delete of inactive 1.3.0.0 (only when dialog confirmed)
        def confirm_destructive(self_box: QMessageBox) -> int:
            for btn in self_box.buttons():
                if self_box.buttonRole(btn) == QMessageBox.ButtonRole.DestructiveRole:
                    self_box.clickedButton = lambda b=btn: b  # type: ignore[method-assign]
                    break
            return 0

        monkeypatch.setattr(QMessageBox, "exec", confirm_destructive)
        core_card.delete_version_button.click()
        assert not (paths.nvidia_dir / "vfxsdk-1.3.0.0").exists()
        assert (paths.nvidia_dir / "vfxsdk-1.3.1.0").is_dir()
        assert (paths.nvidia_dir / "external-cuda12.8.90-trt10.9.0").is_dir()
    finally:
        panel.close()
        panel.deleteLater()
        app.processEvents()
