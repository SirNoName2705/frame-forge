"""One small offscreen construction/apply/close smoke for the native UI."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from unittest.mock import Mock

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QComboBox, QInputDialog, QPushButton, QSpinBox

from frame_forge.config import RuntimeConfig, resolve_paths
from frame_forge.devices.audio_hooks import AudioNode
from frame_forge.presets import EffectsSettings, Preset, PresetStore, V4L2Settings
from frame_forge.ui.main_window import MainWindow


def _find_button(window: MainWindow, label: str) -> QPushButton:
    return next(btn for btn in window.findChildren(QPushButton) if btn.text() == label)


def test_main_window_offscreen_construct_apply_close(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    paths.ensure_dirs()
    config = RuntimeConfig(paths=paths, camera_device="/dev/nonexistent", width=640, height=360, fps=30)
    store = PresetStore(paths.presets_dir)
    preset = Preset()
    window = MainWindow(config, store, preset)
    window._load_preset(preset.name)
    window.close()
    app.processEvents()


def test_preset_startup_sync_and_save_preserves_v4l2_and_exposure_modes(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr(
        "frame_forge.ui.main_window.list_easyeffects_presets",
        lambda: (["1\tOutput_safe"], ["1\tSTT_clean_input"]),
    )
    monkeypatch.setattr(
        "frame_forge.ui.main_window.list_pipewire_devices",
        lambda: (
            [AudioNode(node_id=69, name="[G533 Wireless Headset Dongle] Analog Stereo", is_default=True)],
            [AudioNode(node_id=59, name="Terra HD1080PC Camera Analog Stereo", is_default=True)],
        ),
    )

    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    paths.ensure_dirs()
    store = PresetStore(paths.presets_dir)
    store.ensure_defaults()
    fancy = store.load("Fancy Eyes")

    controller = Mock()
    controller.is_active = False
    controller.v4l2_controller = Mock()
    controller.get_metrics.return_value = Mock(
        capture_fps=30.0,
        process_ms=1.5,
        active=False,
        mic_level_db=-60.0,
        mic_speaking=False,
    )
    controller.capabilities = Mock(eye_contact_available=False, blur_available=False)

    config = RuntimeConfig(paths=paths, camera_device="/dev/nonexistent", width=1920, height=1080, fps=30)
    window = MainWindow(config, store, fancy, controller=controller)
    try:
        app.processEvents()
        # Startup applies initial preset once and triggers zero accidental V4L2 widget-sync writes
        controller.apply_preset.assert_called_once_with(fancy)
        controller.update_v4l2.assert_not_called()
        assert not window._v4l2_timer.isActive()

        exposure_combo = window.v4l2_controls["auto_exposure"]
        assert isinstance(exposure_combo, QComboBox)
        assert exposure_combo.currentData() == 1
        assert window._get_v4l2_control_value("saturation") == 84
        assert window._get_v4l2_control_value("gamma") == 179
        assert window._get_v4l2_control_value("contrast") == 52
        assert window._get_v4l2_control_value("brightness") == -23
        assert window.eye_enabled.isChecked() is True
        assert window.ee_output.currentText() == ""
        assert window.audio_source.currentText() == ""

        # Start -> immediate Save As without touching controls preserves every single setting
        controller.apply_preset.reset_mock()
        monkeypatch.setattr(QInputDialog, "getText", lambda *_a, **_kw: ("Fancy Eyes test", True))
        _find_button(window, "Save As…").click()
        app.processEvents()

        controller.apply_preset.assert_not_called()
        controller.update_v4l2.assert_not_called()

        reloaded = store.load("Fancy Eyes test")
        expected = replace(fancy, name="Fancy Eyes test")
        assert reloaded.to_dict() == expected.to_dict()

        # Verify Aperture Priority mode (auto_exposure=3) also round-trips cleanly
        aperture_preset = replace(
            fancy,
            name="Aperture Mode",
            v4l2=replace(fancy.v4l2, auto_exposure=3),
            effects=EffectsSettings(eye_contact_enabled=True, blur_enabled=False),
        )
        store.save(aperture_preset)
        window._reload_presets("Aperture Mode")
        window._load_preset("Aperture Mode")
        assert exposure_combo.currentData() == 3
        window._save_as("Aperture Copy")
        assert store.load("Aperture Copy").v4l2.auto_exposure == 3

        # Reload Fancy Eyes test, modify ONLY saturation, click Save immediately (flushes debounce once)
        window._load_preset("Fancy Eyes test")
        controller.update_v4l2.reset_mock()
        sat_spin = window.v4l2_controls["saturation"]
        assert isinstance(sat_spin, QSpinBox)
        sat_spin.setValue(96)
        assert window._v4l2_timer.isActive()
        _find_button(window, "Save").click()
        app.processEvents()

        controller.update_v4l2.assert_called_once()
        saved_single = store.load("Fancy Eyes test")
        assert saved_single.to_dict() == replace(
            expected, v4l2=replace(expected.v4l2, saturation=96)
        ).to_dict()

        # 30 FPS profile button updates only exposure fields on hardware and keeps other V4L2 fields intact
        window._load_preset("Aperture Copy")
        controller.update_v4l2.reset_mock()
        window.profile_30fps_button.click()
        controller.v4l2_controller.apply_30fps_profile.assert_called_once()
        controller.update_v4l2.assert_not_called()
        assert exposure_combo.currentData() == 1
        assert window._get_v4l2_control_value("exposure_time_absolute") == 175
        assert window._get_v4l2_control_value("saturation") == 84
        assert isinstance(V4L2Settings(), V4L2Settings)
    finally:
        window.close()
        app.processEvents()

