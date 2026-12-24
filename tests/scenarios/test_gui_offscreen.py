"""One small offscreen construction/apply/close smoke for the native UI."""

from __future__ import annotations

import errno
import hashlib
import io
import os
import shlex
import sys
import wave
from dataclasses import replace
from pathlib import Path
from threading import Event
from time import monotonic
from unittest.mock import Mock

import numpy as np
import pytest
import yaml

pytest.importorskip("PySide6")

from PySide6.QtCore import QLocale, QSettings, QSize, Qt, QTimer, QTranslator
from PySide6.QtGui import QDesktopServices, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QFileDialog,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QWidget,
)

from frame_forge.afx_demo import AfxDemoState, AfxDemoStatus
from frame_forge.afx_packages import CORE_FILES
from frame_forge.app_settings import AppSettings, AppSettingsStore
from frame_forge.config import RuntimeConfig, resolve_paths
from frame_forge.devices.audio_hooks import AudioNode
from frame_forge.devices.live_microphone import LiveMicrophoneStatus
from frame_forge.devices.v4l2 import CameraDeviceInfo
from frame_forge.environments import write_hdri_manifest
from frame_forge.integrations.polyhaven import PolyHavenHdriOffer
from frame_forge.pipeline.controller import PipelineController
from frame_forge.presets import (
    AudioHookSettings,
    EffectsSettings,
    Preset,
    PresetStore,
    V4L2Settings,
    resolve_relight_hdr_path,
)
from frame_forge.ui.cards import BackgroundStudioCard, RelightingCard
from frame_forge.ui.i18n import _CATALOGS, SUPPORTED_LANGUAGES, tr
from frame_forge.ui.main_window import MainWindow, run_gui
from frame_forge.ui.models_setup import ModelsSetup
from frame_forge.ui.restart_dialog import prompt_restart
from frame_forge.ui.theme import apply_theme
from frame_forge.ui.widgets import ForgeSliderRow, ForgeToggle


@pytest.mark.parametrize("internal_audio", [None, False])
def test_virtual_microphone_follows_desktop_audio_mode(tmp_path, monkeypatch, internal_audio):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    paths.ensure_dirs()
    config = RuntimeConfig(paths=paths, camera_device="/dev/nonexistent")
    microphone = Mock()
    monkeypatch.setattr("frame_forge.ui.main_window.VirtualMicrophone", lambda: microphone)
    list_presets = Mock(return_value=([], []))
    resolve_command = Mock(return_value=None)
    monkeypatch.setattr("frame_forge.ui.main_window.list_easyeffects_presets", list_presets)
    monkeypatch.setattr("frame_forge.devices.audio_hooks.resolve_easyeffects_cmd", resolve_command)
    monkeypatch.setattr("frame_forge.ui.main_window.is_docker_container", lambda: False)
    store = PresetStore(paths.presets_dir)
    preset = Preset(audio_hooks=AudioHookSettings(switch_easyeffects=True, easyeffects_input_preset="Mic"))
    store.save(preset)
    window = MainWindow(config, store, preset, app_settings=AppSettings(internal_live_audio=internal_audio))
    uses_easyeffects = internal_audio is False
    try:
        assert window.internal_live_audio.isChecked() is not uses_easyeffects
        assert window.ee_card.isHidden() is not uses_easyeffects
        assert microphone.start.call_count == int(not uses_easyeffects)
        assert list_presets.call_count == int(uses_easyeffects)
        assert resolve_command.call_count == int(uses_easyeffects)
        if not uses_easyeffects:
            window._load_preset(preset.name)
            window._refresh_audio_choices()
            window.apply_audio_button.click()
            list_presets.assert_not_called()
            resolve_command.assert_not_called()
            assert window.ee_input.currentText() == "Mic"
        window.internal_live_audio.setChecked(uses_easyeffects)
        assert window.settings_store.load().internal_live_audio is uses_easyeffects
        assert window.ee_enabled.isChecked()
        assert window.ee_card.isHidden() is uses_easyeffects
        assert microphone.start.call_count == 1
        assert microphone.close.call_count == int(not uses_easyeffects)
    finally:
        window.close()
        app.processEvents()
    assert microphone.close.call_count == 1 + int(not uses_easyeffects)


def test_live_av_sync_offset_direction_reset_and_persistence(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr("frame_forge.ui.i18n._language", "en")
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    paths.ensure_dirs()
    config = RuntimeConfig(paths=paths, camera_device="/dev/nonexistent")
    preset_store = PresetStore(paths.presets_dir)
    live = Mock(status=LiveMicrophoneStatus())
    monkeypatch.setattr("frame_forge.ui.main_window.VirtualMicrophone", Mock(return_value=Mock()))
    monkeypatch.setattr("frame_forge.ui.main_window.LiveMicrophone", lambda *_args: live)

    window = MainWindow(config, preset_store, Preset(), app_settings=AppSettings())
    try:
        slider = window._av_sync_slider
        assert slider.get_value() == 0
        slider.set_value(12, emit=True)
        assert slider._readout.text() == "Video delayed by 120 ms"
        assert window.controller._video_delay is not None
        live.set_send_delay.assert_called_with(0)
        slider.set_value(-12, emit=True)
        assert slider._readout.text() == "Audio delayed by 120 ms"
        assert window.controller._video_delay is None
        live.set_send_delay.assert_called_with(120)
    finally:
        window.close()
        app.processEvents()

    window = MainWindow(config, preset_store, Preset())
    try:
        assert window._av_sync_slider.get_value() == -12
        live.set_send_delay.assert_called_with(120)
        _find_button(window._audio_effects_tab, "Reset Offset").click()
        assert window._av_sync_slider.get_value() == 0
        assert window._av_sync_slider._readout.text() == "0 ms"
        assert window.settings_store.load().av_sync_offset_ms == 0
        live.set_send_delay.assert_called_with(0)
    finally:
        window.close()
        app.processEvents()


def test_live_outputs_and_private_sample_transitions(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr("frame_forge.ui.i18n._language", "en")
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    paths.ensure_dirs()
    config = RuntimeConfig(paths=paths, camera_device="/dev/nonexistent")
    output = Mock(running=True)
    live = Mock(status=LiveMicrophoneStatus())
    monkeypatch.setattr("frame_forge.ui.main_window.VirtualMicrophone", lambda: output)
    monkeypatch.setattr("frame_forge.ui.main_window.LiveMicrophone", lambda *_args: live)
    monkeypatch.setattr(PipelineController, "start_preview", Mock(return_value=None))
    window = MainWindow(config, PresetStore(paths.presets_dir), Preset(), app_settings=AppSettings())
    camera = window.controller
    running = Event()
    monkeypatch.setattr(PipelineController, "is_active", property(lambda _camera: running.is_set()))
    activate = Mock(side_effect=lambda **_kw: running.set())
    deactivate = Mock(side_effect=lambda **_kw: running.clear())
    monkeypatch.setattr(camera, "activate", activate)
    monkeypatch.setattr(camera, "deactivate", deactivate)
    try:
        assert window.live_microphone_device_status.text() == "Frame Forge Mic is available"
        assert window.live_microphone_status.text() == "Frame Forge Mic is muted"
        assert not window.live_monitor.isChecked()
        assert not window.live_raw_fallback.isChecked()
        window.live_monitor.click()
        live.set_monitoring.assert_called_once_with(True)
        live.set_enabled.assert_not_called()
        window._afx_noise_removal.setChecked(True)
        live.configure_processing.assert_called_with(settings=window._settings.afx, raw_fallback=False)
        window.live_raw_fallback.click()
        live.configure_processing.assert_called_with(settings=window._settings.afx, raw_fallback=True)
        assert window._settings.afx.sample_rate == 48_000
        window._afx_rate.setCurrentIndex(window._afx_rate.findData(16_000))
        assert window._settings.afx.sample_rate == 16_000
        assert window.settings_store.load().afx == window._settings.afx
        live.configure_processing.assert_called_with(settings=window._settings.afx, raw_fallback=True)
        live.set_enabled.assert_not_called()
        window.activate_microphone_button.click()
        live.set_enabled.assert_called_once_with(True)
        activate.assert_not_called()
        window.activate_all_button.click()
        live.set_enabled.assert_called_once_with(True)
        activate.assert_called_once()
        window.activate_microphone_button.click()
        assert camera.is_active
        live.set_enabled.reset_mock()
        window.activate_all_button.click()
        live.set_enabled.assert_called_once_with(True)
        activate.assert_called_once()
        window.activate_all_button.click()
        live.set_enabled.assert_called_with(False)
        deactivate.assert_called_once_with(stop_preview=False)

        activate.side_effect = RuntimeError("camera setup failed")
        warning = Mock()
        monkeypatch.setattr(QMessageBox, "warning", warning)
        window.activate_all_button.click()
        warning.assert_called_once()
        assert not camera.is_active
        assert window.live_microphone_button.isChecked()
        live.set_enabled.assert_called_with(True)

        source = window.source_combo
        clips = [paths.samples_dir / "first.mkv", paths.samples_dir / "second.mkv"]
        monkeypatch.setattr(window, "_library", lambda: tuple(clips))

        def verify_private_switch(mode, *_args, **_kw):
            if mode == "sample_loop":
                live.set_enabled.assert_called_with(False)
                assert not window.live_microphone_button.isChecked()
                assert not window.activate_microphone_button.isEnabled()
                live.set_monitoring.assert_called_with(False)
                assert not window.live_monitor.isChecked()

        switch = Mock(side_effect=verify_private_switch)
        monkeypatch.setattr(camera, "set_source", switch)
        source.setCurrentIndex(source.findData("sample_loop"))
        window._sample_paths = (clips[1],)
        window._change_source()
        assert switch.call_count == 2
        assert not window.activate_all_button.isEnabled()
        configured = window._settings.afx
        live.configure_processing.reset_mock()
        live.set_enabled.reset_mock()
        monkeypatch.setattr(camera, "link_sample_audio", Mock(return_value=None))
        window._sample_audio_compare.setCurrentIndex(1)
        live.configure_processing.assert_not_called()
        live.set_enabled.assert_not_called()
        assert window.settings_store.load().afx == configured
        with monkeypatch.context() as sample_playback:
            playback = Mock(status=AfxDemoStatus(AfxDemoState.FAILED))
            sample_playback.setattr(window, "_preview_audio", playback)
            source.setCurrentIndex(source.findData("camera"))
            assert window.activate_microphone_button.isEnabled()
            assert not window.activate_microphone_button.isChecked()
            live.set_enabled.assert_not_called()
            assert not window._sample_audio_compare.isEnabled()
            assert window._sample_audio_compare.currentIndex() == 0
            assert window._settings.afx == configured
        assert window.activate_microphone_button.isEnabled()

        window.activate_microphone_button.click()
        clips.clear()
        source.setCurrentIndex(source.findData("sample_loop"))
        assert source.currentData() == "camera"
        assert not window.live_microphone_button.isChecked()
        live.set_enabled.assert_called_with(False)
    finally:
        window.close()
        app.processEvents()


def test_activate_offers_copyable_camera_setup(tmp_path, monkeypatch) -> None:
    for language in SUPPORTED_LANGUAGES:
        with monkeypatch.context() as patch:
            _check_camera_setup(tmp_path / language, patch, language, errno.ENOENT)
    with monkeypatch.context() as patch:
        _check_camera_setup(tmp_path / "permission", patch, "de", errno.EACCES)


def _check_camera_setup(tmp_path, monkeypatch, language, error) -> None:
    catalog = _CATALOGS[language]
    title = "Set up virtual camera"
    copy = "Copy command"
    next_step = "After setup completes, select Activate again."
    monkeypatch.setattr("frame_forge.ui.i18n._language", language)
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    paths.ensure_dirs()
    device = "/dev/video942"
    config = RuntimeConfig(paths=paths, camera_device="/dev/nonexistent", vcam_device=device)
    window = MainWindow(config, PresetStore(paths.presets_dir), Preset())
    window.setLayoutDirection(QLocale(language).textDirection())
    open_device = os.open
    available = False

    def open_virtual_camera(path, *args, **kwargs):
        if path == device:
            if not available:
                raise OSError(error, os.strerror(error), device)
            return open_device("/dev/null", *args, **kwargs)
        return open_device(path, *args, **kwargs)

    monkeypatch.setattr(os, "open", open_virtual_camera)
    monkeypatch.setattr(window.controller, "start_preview", Mock())
    checked = Mock()

    def inspect_dialog(dialog):
        assert dialog.windowTitle() == catalog.get(title, title), language
        labels = [label.text() for label in dialog.findChildren(QLabel)]
        assert any(device in label for label in labels)
        assert catalog.get(next_step, next_step) in labels, language
        field = dialog.findChild(QLineEdit)
        assert field.isReadOnly()
        assert field.layoutDirection() == Qt.LayoutDirection.LeftToRight
        assert field.text() == (
            "curl -fsSL https://raw.githubusercontent.com/SirNoName2705/frame-forge/main/install.sh "
            "| bash -s -- --camera-only /dev/video942"
        )
        app.clipboard().clear()
        next(button for button in dialog.findChildren(QPushButton) if button.text() == catalog.get(copy, copy)).click()
        assert app.clipboard().text() == field.text()
        checked()

    monkeypatch.setattr(QDialog, "exec", inspect_dialog)
    try:
        window.activate_button.click()
        checked.assert_called_once()
        assert not window.controller.is_active
        available = True
        monkeypatch.setattr("frame_forge.devices.v4l2.fcntl.ioctl", Mock())
        window.activate_button.click()
        assert window.controller.is_active
    finally:
        window.close()


@pytest.fixture(autouse=True)
def legacy_settings(tmp_path, monkeypatch):
    settings = QSettings(str(tmp_path / "legacy.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr("frame_forge.app_settings.QSettings", lambda *_args: settings)
    return settings


def _find_button(window: QWidget, label: str) -> QPushButton:
    return next(btn for btn in window.findChildren(QPushButton) if btn.text() == label)


@pytest.mark.parametrize(("language", "effects", "in_docker"), [
    ("en", "Effects", False), ("de", "Effekte", True),
])
def test_main_window_offscreen_construct_apply_close(
    tmp_path, monkeypatch, language, effects, in_docker,
) -> None:
    monkeypatch.setattr("frame_forge.ui.i18n._language", language)
    monkeypatch.setattr("frame_forge.ui.main_window.is_docker_container", lambda: in_docker)
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    paths.ensure_dirs()
    config = RuntimeConfig(paths=paths, camera_device="/dev/nonexistent", width=640, height=360, fps=30)
    store = PresetStore(paths.presets_dir)
    preset = Preset()
    window = MainWindow(config, store, preset)
    assert window.mirror_preview.text() == tr("⇄ Mirror")
    assert effects in [window.tabs.tabText(i) for i in range(window.tabs.count())]
    assert window.tabs.isTabVisible(window.tabs.indexOf(window._models_setup_tab)) is not in_docker
    audio_effects_index = window.tabs.indexOf(window._audio_effects_tab)
    assert window.tabs.isTabVisible(audio_effects_index)
    assert window.tabs.tabText(audio_effects_index) == tr("Audio Effects")
    setup_shortcuts = [
        button for button in window._audio_effects_tab.findChildren(QPushButton)
        if button.text() == tr("Open Models && Setup")
    ]
    assert bool(setup_shortcuts) is not in_docker
    assert window.tabs.tabText(window.tabs.count() - 1) == {"en": "Settings", "de": "Einstellungen"}[language]
    for card in (window.relight_card, window.effect_cards["image_tune"]):
        assert card.isAncestorOf(_find_button(card, tr("Restore Defaults")))

    assert window.relight_card.isHidden()
    assert window.frame_generation_card.isHidden()
    drop_late = window._settings_tab.findChild(QCheckBox, "drop_late_generated_frames")
    assert drop_late.isChecked()
    drop_late.click()
    assert not window.settings_store.load().drop_late_generated_frames
    window.show_unavailable_features.click()
    assert window.settings_store.load().show_unavailable_features
    assert not window.relight_card.isHidden() and not window.relight_card.isEnabled()
    assert not window.frame_generation_card.isHidden() and not window.frame_generation_card.isEnabled()
    assert not window.frame_generation_card.property("forgeUnwired")
    assert window.super_resolution_card.profile.findChild(QComboBox).findData("fast_spatial") == -1
    hide_image_tune = window._settings_tab.findChild(QCheckBox, "hide_image_tune")
    hide_kaputt = window._settings_tab.findChild(QCheckBox, "hide_kaputt")
    hide_image_tune.click()
    hide_kaputt.click()
    assert window.effect_cards["image_tune"].isHidden() and window.effect_cards["kaputt"].isHidden()
    assert window.settings_store.load().hide_image_tune and window.settings_store.load().hide_kaputt
    window.set_show_unavailable_features(False)
    assert not window.show_unavailable_features.isChecked()
    assert window.relight_card.isHidden()

    assert window.source_combo.currentData() == "camera"
    window._load_preset(preset.name)
    window.close()
    app.processEvents()


def test_window_language_changes_on_next_launch(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr("frame_forge.ui.i18n._language", "en")
    monkeypatch.setattr("signal.signal", Mock())
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    paths.ensure_dirs()
    store = PresetStore(paths.presets_dir)
    settings_path = paths.config_dir / "app.yaml"
    config = RuntimeConfig(paths=paths, camera_device="/dev/nonexistent")

    def restart_later(window, _reason):
        assert yaml.safe_load(settings_path.read_text())["language"] == window.language_combo.currentData()
        return False

    prompt = Mock(side_effect=restart_later)
    monkeypatch.setattr("frame_forge.ui.main_window.prompt_restart", prompt)

    def launch(expected_language: str, label: str, next_language: str | None = None, **overrides) -> None:
        existing_translators = set(app.findChildren(QTranslator))

        def verify_window() -> int:
            window = next(
                widget for widget in app.topLevelWidgets()
                if isinstance(widget, MainWindow) and widget.isVisible()
            )
            try:
                selector = window.language_combo
                assert selector.currentData() == expected_language
                assert window.layoutDirection() == QLocale(expected_language).textDirection(), expected_language
                assert [
                    (selector.itemData(i), selector.itemText(i)) for i in range(selector.count())
                ] == list(SUPPORTED_LANGUAGES.items())
                assert window.activate_button.text() == label
                assert window.theme_combo.currentData() == overrides.get("theme", "forge")
                if next_language is not None:
                    shutdown = Mock(wraps=window.controller.shutdown)
                    monkeypatch.setattr(window.controller, "shutdown", shutdown)
                    selector.setCurrentIndex(selector.findData(next_language))
                    prompt.assert_called_once()
                    prompt.reset_mock()
                    assert window.isVisible()
                    assert not window.restart_requested
                    shutdown.assert_not_called()
                    assert window.activate_button.text() == label
                    assert yaml.safe_load(settings_path.read_text())["language"] == next_language
                return 0
            finally:
                window.close()

        monkeypatch.setattr(app, "exec", verify_window)
        try:
            assert run_gui(config, store, Preset(), **overrides) == 0
        finally:
            for translator in set(app.findChildren(QTranslator)) - existing_translators:
                app.removeTranslator(translator)
                translator.deleteLater()

    languages = list(SUPPORTED_LANGUAGES)
    for code, next_code in zip(languages, languages[1:] + languages[:1], strict=True):
        launch(code, _CATALOGS[code].get("Activate Virtual Camera", "Activate Virtual Camera"), next_code)
    launch(
        "de", _CATALOGS["de"].get("Activate Virtual Camera", "Activate Virtual Camera"), language="de", theme="dark"
    )
    saved = yaml.safe_load(settings_path.read_text())
    assert (saved["language"], saved["theme"]) == ("en", "forge")
    launch("en", "Activate Virtual Camera")


@pytest.mark.parametrize("change_theme", [False, True])
def test_window_language_restart_closes_then_reexecs(tmp_path, monkeypatch, change_theme) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setenv("_FRAME_FORGE_ENV_BOOTSTRAPPED", "1")
    monkeypatch.setattr("frame_forge.ui.i18n._language", "en")
    monkeypatch.setattr("signal.signal", Mock())
    argv = ["frame-forge", "--language", "en", "--preset", "Normal Meeting", "--language=en", "--theme=dark"]
    monkeypatch.setattr(sys, "argv", argv)
    monkeypatch.setattr("frame_forge.ui.main_window.prompt_restart", Mock(return_value=True))
    monkeypatch.setattr("frame_forge.ui.main_window.apply_theme", Mock())
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    config = RuntimeConfig(paths=paths, camera_device="/dev/nonexistent")

    def close_window_for_restart() -> int:
        window = next(
            widget for widget in app.topLevelWidgets()
            if isinstance(widget, MainWindow) and widget.isVisible()
        )
        shutdown = Mock(wraps=window.controller.shutdown)
        monkeypatch.setattr(window.controller, "shutdown", shutdown)
        if change_theme:
            window.theme_combo.setCurrentIndex(window.theme_combo.findData("light"))
        window.language_combo.setCurrentIndex(window.language_combo.findData("de"))
        assert window.restart_requested
        assert not window.isVisible()
        assert not window._timer.isActive()
        assert not window._v4l2_timer.isActive()
        assert window.record_cancel.is_set()
        shutdown.assert_called_once()
        assert window.settings_store.load().language == "de"
        assert window.settings_store.load().theme == ("light" if change_theme else "forge")
        return 0

    def execv(executable, arguments):
        assert "_FRAME_FORGE_ENV_BOOTSTRAPPED" not in os.environ
        assert executable == sys.executable
        expected = [sys.executable, "-m", "frame_forge", "--preset", "Normal Meeting"]
        if not change_theme:
            expected.append("--theme=dark")
        assert arguments == expected

    monkeypatch.setattr(app, "exec", close_window_for_restart)
    reexec = Mock(side_effect=execv)
    monkeypatch.setattr(os, "execv", reexec)
    assert run_gui(config, PresetStore(paths.presets_dir), Preset(), language="en", theme="dark") == 0
    reexec.assert_called_once()


@pytest.mark.parametrize("restart_now", [False, True])
def test_restart_dialog_buttons(restart_now, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr("frame_forge.ui.i18n._language", "de")
    app = QApplication.instance() or QApplication([])
    parent = QWidget()
    observed = {}

    def click_button():
        dialog = app.activeModalWidget()
        if isinstance(dialog, QMessageBox):
            observed["title"] = dialog.windowTitle()
            observed["reason"] = dialog.text()
            observed["default"] = dialog.defaultButton().text()
            observed["escape"] = dialog.escapeButton().text()
            button = dialog.defaultButton() if restart_now else dialog.escapeButton()
            button.click()

    QTimer.singleShot(0, click_button)
    assert prompt_restart(parent, "Ein Neustart ist nötig.") is restart_now
    assert observed == {
        "title": "Neustart erforderlich",
        "reason": "Ein Neustart ist nötig.",
        "default": "Jetzt neu starten",
        "escape": "Später neu starten",
    }


def test_window_size_is_restored_within_available_screen(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    paths.ensure_dirs()
    store = PresetStore(paths.presets_dir)
    settings = AppSettingsStore(paths.config_dir / "app.yaml")
    config = RuntimeConfig(paths=paths, camera_device="/dev/nonexistent")

    def open_window():
        window = MainWindow(config, store, Preset())
        window.show()
        return window

    window = open_window()
    try:
        available = window.screen().availableGeometry().size()
        frame = window.frameGeometry().size() - window.size()
        assert window.size() == QSize(1360, 860).boundedTo(available - frame)
        chosen = window.size() - QSize(0, 100)
        window.resize(chosen)
    finally:
        window.close()

    window = open_window()
    try:
        assert window.size() == chosen
    finally:
        window.close()

    settings.update(window_width=available.width() + 1000, window_height=available.height() + 1000)
    window = open_window()
    try:
        assert window.frameGeometry().size() == available
        scroll = window._effects_tab
        window.tabs.setCurrentWidget(scroll)
        window.pre_crop_card.set_expanded(True)
        control = _find_button(window.pre_crop_card, tr("Reset Crop"))
        scroll.ensureWidgetVisible(control)
        viewport = scroll.viewport()
        assert viewport.rect().contains(control.mapTo(viewport, control.rect().center()))
        window.resize(chosen)
        _find_button(window, "Reset window size to default (1360 × 860)").click()
        assert window.size() == QSize(1360, 860).boundedTo(available - frame)
        assert settings.load() == AppSettings()
    finally:
        window.close()
        app.processEvents()
    assert settings.load() == AppSettings()


def test_app_settings_migrates_qsettings_once(tmp_path, monkeypatch, legacy_settings) -> None:
    legacy_settings.setValue("language", "de")
    legacy_settings.setValue("window_size", QSize(1200, 720))
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    assert paths.config_dir == tmp_path / "local" / "config"
    store = AppSettingsStore(paths.config_dir / "app.yaml")
    expected = AppSettings(language="de", theme="auto", window_width=1200, window_height=720)
    assert store.load() == expected

    def unexpected_qsettings(*_args):
        pytest.fail("Existing YAML must bypass QSettings migration")

    monkeypatch.setattr("frame_forge.app_settings.QSettings", unexpected_qsettings)
    assert store.load() == expected
    store.path.write_text("language: de\ntheme: [dark]\nwindow_width: 100\nfuture_setting: true\n")
    assert store.load() == AppSettings(language="de")
    store.path.write_text("language: [de]\n")
    assert store.load() == AppSettings()


def test_comparison_setting_requires_explicit_yaml_boolean(tmp_path) -> None:
    store = AppSettingsStore(tmp_path / "app.yaml")
    for value in ("{}", "send_comparison_to_vcam: 'false'", "send_comparison_to_vcam: 'true'",
                  "send_comparison_to_vcam: 1"):
        store.path.write_text(value)
        assert not store.load().send_comparison_to_vcam
    for enabled in (True, False):
        store.update(send_comparison_to_vcam=enabled)
        assert store.load().send_comparison_to_vcam is enabled


def test_app_settings_location_for_system_install(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr("frame_forge.config.detect_portable_root", lambda: None)
    monkeypatch.delenv("FRAME_FORGE_LOCAL_DIR", raising=False)
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "xdg"))
    assert resolve_paths().config_dir == tmp_path / "xdg" / "frame-forge"
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    assert resolve_paths().environments_dir == tmp_path / "share/frame-forge/environments"

    monkeypatch.setenv("FRAME_FORGE_LOCAL_DIR", str(tmp_path / "mounted"))
    assert resolve_paths().config_dir == tmp_path / "mounted" / "config"


def test_theme_changes_live_and_save(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr("frame_forge.ui.theme._kde_window_color", lambda: None)
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    config = RuntimeConfig(paths=paths, camera_device="/dev/nonexistent")
    window = MainWindow(config, PresetStore(paths.presets_dir), Preset())
    selector = window.theme_combo
    role = QPalette.ColorRole.Window
    apply_theme(app, "auto")
    system_color = app.palette().color(role)
    try:
        for mode, color in (
            ("dark", "#202326"),
            ("light", "#eff0f1"),
            ("forge", "#141518"),
            ("auto", system_color.name()),
        ):
            selector.setCurrentIndex(selector.findData(mode))
            assert app.palette().color(role).name() == color
            assert window.settings_store.load().theme == mode
    finally:
        window.close()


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
    controller.camera_control_specs = None
    controller.get_metrics.return_value = Mock(
        capture_fps=30.0,
        process_ms=1.5,
        gpu_stage_ms=1.0,
        active=False,
        mic_level_db=-60.0,
        mic_speaking=False,
    )
    controller.capabilities = Mock(eye_contact_available=False, blur_available=False, vsr_available=True)
    monkeypatch.setattr("frame_forge.ui.models_setup.cuda_device", lambda _index: ("Mock RTX", (8, 6)))
    monkeypatch.setattr(
        "frame_forge.ui.main_window.is_feature_installed", lambda _paths, feature, _compute: feature.id == "vfx_denoising"
    )

    config = RuntimeConfig(paths=paths, camera_device="/dev/nonexistent", width=1920, height=1080, fps=30)
    window = MainWindow(config, store, fancy, controller=controller)
    try:
        app.processEvents()
        # Startup applies initial preset once and triggers zero accidental V4L2 widget-sync writes
        controller.apply_preset.assert_called_once_with(fancy, run_audio_hooks=False, allow_easyeffects=False)
        controller.update_v4l2.assert_not_called()
        assert not window._v4l2_timer.isActive()

        exposure_combo = window.v4l2_controls["auto_exposure"]
        assert isinstance(exposure_combo, QComboBox)
        assert exposure_combo.currentData() == 1
        assert window._get_v4l2_control_value("saturation") == 84
        assert window._get_v4l2_control_value("gamma") == 179
        assert window._get_v4l2_control_value("contrast") == 52
        assert window._get_v4l2_control_value("brightness") == -23
        eye_toggle = next(
            toggle for toggle in window.eye_contact_card.findChildren(ForgeToggle)
            if toggle.accessibleName() == tr("Eye Contact")
        )
        assert window.eye_contact_card.is_active()
        assert eye_toggle.isHidden() and not eye_toggle.isEnabled()
        assert window.background_card.blur.isHidden() and not window.background_card.blur.isEnabled()
        assert window.effect_cards["kaputt"].isEnabled()
        assert window.ee_output.currentText() == ""
        assert window.audio_source.currentText() == ""

        # Start -> immediate Save As without touching controls preserves every single setting
        controller.apply_preset.reset_mock()
        monkeypatch.setattr(QInputDialog, "getText", lambda *_a, **_kw: ("Fancy Eyes test", True))
        next(action for action in _find_button(window, tr("More")).menu().actions()
             if action.text() == tr("Save As…")).trigger()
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

        # 30 FPS button sends the full profile while changing only the desired exposure fields
        window._load_preset("Aperture Copy")
        controller.update_v4l2.reset_mock()
        window.profile_30fps_button.click()
        controller.update_v4l2.assert_called_once_with(window.preset.v4l2, force=True)
        assert exposure_combo.currentData() == 1
        assert window._get_v4l2_control_value("exposure_time_absolute") == 175
        assert window._get_v4l2_control_value("saturation") == 84
        assert isinstance(V4L2Settings(), V4L2Settings)

        # Super Resolution and Denoise both update the running controller and persist their settings.
        vsr, denoise = window.super_resolution_card, window.denoise_card
        vsr.set_active(True, emit=True)
        vsr.position.set_value("early", emit=True)
        vsr.profile.set_value("streaming", emit=True)
        vsr.quality.set_value(23, emit=True)
        vsr.strength.set_value(73, emit=True)
        denoise.set_active(True, emit=True)
        denoise.method.set_value("webcam", emit=True)
        denoise.temporal_strength.set_value(1, emit=True)
        controller.update_effects.assert_called_with(window.preset.effects)
        assert window._save_as("VSR webcam")
        window._load_preset("Fancy Eyes test")
        assert not vsr.is_active() and not denoise.is_active()
        window._load_preset("VSR webcam")
        assert vsr.is_active() and denoise.is_active()
        assert (vsr.position.get_value(), vsr.quality.get_value(), vsr.strength.get_value()) == (
            "early", 23, 73
        )
        assert (denoise.method.get_value(), denoise.temporal_strength.get_value()) == ("webcam", 1)
    finally:
        window.close()
        app.processEvents()


def test_preview_raw_vs_processed_switch_coalescing_and_crop_restore(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import time

    import cv2
    import numpy as np

    from frame_forge.pipeline import PipelineController, sources
    from frame_forge.presets import CropRect

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr("frame_forge.ui.main_window.list_easyeffects_presets", lambda: ([], []))
    monkeypatch.setattr("frame_forge.ui.main_window.list_pipewire_devices", lambda: ([], []))

    def make_bordered_frame(center_bgr: tuple[int, int, int]) -> np.ndarray:
        frame = np.zeros((180, 320, 3), dtype=np.uint8)
        frame[:, :] = (0, 0, 240)  # pure red outer border
        frame[30:150, 60:260] = center_bgr
        return frame

    class BorderedCamera:
        def __init__(self, **_kwargs: object) -> None:
            pass

        def open(self) -> None:
            pass

        def read(self) -> np.ndarray:
            time.sleep(0.004)
            return make_bordered_frame((0, 200, 0))  # green center

        def close(self) -> None:
            pass

    monkeypatch.setattr(sources, "LiveCameraSource", BorderedCamera)
    monkeypatch.setattr("frame_forge.pipeline.controller.LiveCameraSource", BorderedCamera)

    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    paths.ensure_dirs()

    # Create sample_loop clip with blue center and red outer border
    clip_path = paths.samples_dir / "sample.mp4"
    writer = cv2.VideoWriter(str(clip_path), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (320, 180))
    assert writer.isOpened()
    for _ in range(12):
        writer.write(make_bordered_frame((210, 0, 0)))
    writer.release()

    config = RuntimeConfig(paths=paths, camera_device="/dev/nonexistent", width=320, height=180, fps=30)
    store = PresetStore(paths.presets_dir)
    initial = Preset(
        name="Preview Check",
        crop=CropRect(enabled=True, x=60, y=30, width=200, height=120, lock_aspect=False),
        effects=EffectsSettings(eye_contact_enabled=False, blur_enabled=False, fault_sim_enabled=False),
    )
    controller = PipelineController(config=config, initial_preset=initial)
    window = MainWindow(config, store, initial, controller=controller)

    try:
        def wait_preview(predicate, timeout: float = 3.0) -> None:
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                app.processEvents()
                cur = window._preview.current_frame
                if cur is not None and predicate(cur):
                    return
                time.sleep(0.01)
            raise AssertionError("Preview predicate did not become true within timeout")

        # 1. Before Activate: Live Camera defaults to Effect Preview (pre-cropped 200x120, green corner, no red border)
        assert not controller.is_active
        assert window.preview_mode == "processed"
        wait_preview(lambda f: f.shape == (120, 200, 3) and int(f[5, 5, 1]) > 150 and int(f[5, 5, 2]) < 40)

        # Switch to Raw Source on Live Camera -> uncropped 320x180 with red border at (5, 5), pipeline output stays cropped!
        window.preview_mode_combo.setCurrentIndex(window.preview_mode_combo.findData("raw"))
        app.processEvents()
        assert window.preview_mode == "raw"
        wait_preview(lambda f: f.shape == (180, 320, 3) and int(f[5, 5, 2]) > 180)
        vcam_buf, _ = controller.frame_buffer.latest()
        assert vcam_buf.shape == (120, 200, 3)

        # 2. Switch back to Effect Preview, toggle Kaputt ON -> visible difference in Effect Preview while Raw stays clean
        window.preview_mode_combo.setCurrentIndex(window.preview_mode_combo.findData("processed"))
        app.processEvents()
        clean_crop = window._preview.current_frame.copy()
        window.effect_cards["kaputt"].set_active(True, emit=True)
        wait_preview(lambda f: f.shape == (120, 200, 3) and not np.array_equal(f, clean_crop))

        # Switching preview mode during a running raw recording leaves recorded raw frames & active effects untouched
        import threading

        rec_out: list[Path] = []
        rec_thread = threading.Thread(
            target=lambda: rec_out.append(controller.record_sample(duration_seconds=0.2, filename="live_rec.mp4")),
            daemon=True,
        )
        rec_thread.start()
        window.preview_mode_combo.setCurrentIndex(window.preview_mode_combo.findData("raw"))
        app.processEvents()
        window.preview_mode_combo.setCurrentIndex(window.preview_mode_combo.findData("processed"))
        app.processEvents()
        rec_thread.join(timeout=3.0)
        assert len(rec_out) == 1 and rec_out[0].is_file()
        assert rec_out[0].name == "live_rec.mkv"
        rec_cap = cv2.VideoCapture(str(rec_out[0]))
        ok_rec, rec_frame = rec_cap.read()
        rec_cap.release()
        assert ok_rec and rec_frame.shape == (180, 320, 3) and int(rec_frame[5, 5, 2]) > 150

        # 3. Crop Edit forces Raw Source and restores prior mode ("processed", then "raw") upon exit
        window.edit_crop_button.setChecked(True)
        app.processEvents()
        assert window.effective_preview_mode == "raw"
        assert not window.preview_mode_combo.isEnabled()
        wait_preview(lambda f: f.shape == (180, 320, 3))

        window.edit_crop_button.setChecked(False)
        app.processEvents()
        assert window.preview_mode == "processed"
        assert window.effective_preview_mode == "processed"
        assert window.preview_mode_combo.isEnabled()
        wait_preview(lambda f: f.shape == (120, 200, 3))

        # Also verify Crop Edit restores "raw" when user had chosen "raw" beforehand
        window.preview_mode_combo.setCurrentIndex(window.preview_mode_combo.findData("raw"))
        app.processEvents()
        window.edit_crop_button.setChecked(True)
        app.processEvents()
        window.edit_crop_button.setChecked(False)
        app.processEvents()
        assert window.preview_mode == "raw"
        assert window.preview_mode_combo.currentData() == "raw"

        # 4. Sample Loop also supports Raw vs Effect Preview without disturbing effects or pipeline buffer
        window.effect_cards["kaputt"].set_active(False, emit=True)
        window.source_combo.setCurrentIndex(window.source_combo.findData("sample_loop"))
        window.preview_mode_combo.setCurrentIndex(window.preview_mode_combo.findData("processed"))
        wait_preview(lambda f: f.shape == (120, 200, 3) and int(f[5, 5, 0]) > 140 and int(f[5, 5, 2]) < 50)
        window.preview_mode_combo.setCurrentIndex(window.preview_mode_combo.findData("raw"))
        wait_preview(lambda f: f.shape == (180, 320, 3) and int(f[5, 5, 2]) > 150)

        # 5. Single-slot coalescing: burst of 25 frames while GUI has not painted emits frame_ready only ONCE
        controller.stop_preview()
        app.processEvents()
        emits: list[int] = []
        window.frame_ready.connect(lambda: emits.append(1))
        window.set_preview_mode("processed")
        emits.clear()
        with window._frame_lock:
            window._frame_dispatch_pending = False
        for marker in range(1, 26):
            window._on_processed_preview_frame(np.full((60, 80, 3), marker, dtype=np.uint8))
        assert len(emits) == 1
        app.processEvents()
        assert int(window._preview.current_frame[0, 0, 0]) == 25
    finally:
        window.close()
        app.processEvents()


def test_interactive_crop_draw_move_resize_keys_letterbox_and_reset(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import time

    import numpy as np
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    from frame_forge.pipeline import PipelineController, sources

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr("frame_forge.ui.main_window.list_easyeffects_presets", lambda: ([], []))
    monkeypatch.setattr("frame_forge.ui.main_window.list_pipewire_devices", lambda: ([], []))

    class FullHdSyntheticCamera:
        def __init__(self, **_kwargs: object) -> None:
            self._frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
            self._frame[:, :] = (0, 0, 220)  # red exterior
            self._frame[200:880, 360:1560] = (0, 190, 0)  # green target center

        def open(self) -> None:
            pass

        def read(self) -> np.ndarray:
            time.sleep(0.005)
            return self._frame.copy()

        def close(self) -> None:
            pass

    monkeypatch.setattr(sources, "LiveCameraSource", FullHdSyntheticCamera)
    monkeypatch.setattr("frame_forge.pipeline.controller.LiveCameraSource", FullHdSyntheticCamera)

    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    paths.ensure_dirs()
    config = RuntimeConfig(paths=paths, camera_device="/dev/nonexistent", width=1920, height=1080, fps=30)
    store = PresetStore(paths.presets_dir)
    initial = Preset(name="Crop Interactive", effects=EffectsSettings())
    controller = PipelineController(config=config, initial_preset=initial)
    window = MainWindow(config, store, initial, controller=controller)
    window.show()
    preview = window._preview
    # Force a 4:3 widget size (800x600) so 1920x1080 is scaled to 800x450 with 150px of space below the top-aligned canvas
    preview.setFixedSize(800, 600)
    app.processEvents()

    try:
        # Confirm parent inside layout is a generic QWidget (not MainWindow) -> own signal required!
        assert preview.parent() is not window

        deadline = time.monotonic() + 3.0
        while preview.current_frame is None and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(0.01)
        assert preview.current_frame is not None

        window.edit_crop_button.setChecked(True)
        app.processEvents()
        img_rect = preview._image_rect()
        assert img_rect.width() == 800 and img_rect.height() == 450
        assert img_rect.y() == 0 and preview.height() - img_rect.height() == 150

        # Map desired source rectangle (480, 240) .. (1440, 840) -> widget coordinates inside letterboxed rect
        def src_to_pt(sx: int, sy: int) -> QPoint:
            wx = img_rect.x() + round(sx * img_rect.width() / 1920)
            wy = img_rect.y() + round(sy * img_rect.height() / 1080)
            return QPoint(wx, wy)

        # 1. Live drawing: rectangle updates continuously DURING mouseMoveEvent before release
        p_start = src_to_pt(480, 240)
        p_mid = src_to_pt(960, 540)
        p_end = src_to_pt(1440, 840)

        assert window.pre_crop_card.lock.is_active()
        QTest.mousePress(preview, Qt.MouseButton.LeftButton, pos=p_start)
        QTest.mouseRelease(preview, Qt.MouseButton.LeftButton, pos=p_mid)
        for handle in ("east", "northwest"):
            crop = window.preset.crop
            assert crop.width * 9 == crop.height * 16
            overlay = preview._crop_to_widget_rect(crop)
            point = (QPoint(overlay.right(), overlay.center().y()) if handle == "east"
                     else overlay.topLeft())
            QTest.mousePress(preview, Qt.MouseButton.LeftButton, pos=point)
            QTest.mouseRelease(preview, Qt.MouseButton.LeftButton, pos=point + QPoint(40, 20))
            resized = window.preset.crop
            assert resized.width != crop.width and resized.width * 9 == resized.height * 16

        _find_button(window.pre_crop_card, tr("Reset Crop")).click()
        window.pre_crop_card.lock.set_active(False, emit=True)
        QTest.mousePress(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p_start)
        QTest.mouseMove(preview, p_mid)
        app.processEvents()
        assert preview.is_dragging
        assert preview.active_crop.enabled is True
        assert abs(preview.active_crop.width - 480) <= 6

        # Verify green border pixel is actually painted on widget during drag
        grabbed = preview.grab().toImage()
        overlay_mid = preview._crop_to_widget_rect(preview.active_crop)
        border_color = grabbed.pixelColor(overlay_mid.x(), overlay_mid.y() + overlay_mid.height() // 2)
        assert border_color.green() > 200 and border_color.red() < 80

        QTest.mouseMove(preview, p_end)
        QTest.mouseRelease(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p_end)
        app.processEvents()

        crop = window.preset.crop
        assert crop.enabled is True
        assert abs(crop.x - 480) <= 4 and abs(crop.y - 240) <= 4
        assert abs(crop.width - 960) <= 6 and abs(crop.height - 600) <= 6
        w_drawn, h_drawn = crop.width, crop.height

        # 2. Interior drag moves crop without changing width/height
        overlay = preview._crop_to_widget_rect(crop)
        center = QPoint(overlay.x() + overlay.width() // 2, overlay.y() + overlay.height() // 2)
        moved_pt = QPoint(center.x() + 40, center.y() + 25)  # +96 px, +60 px in source coords
        QTest.mousePress(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, center)
        QTest.mouseMove(preview, moved_pt)
        QTest.mouseRelease(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, moved_pt)
        app.processEvents()
        moved = window.preset.crop
        assert moved.width == w_drawn and moved.height == h_drawn
        assert moved.x > crop.x + 80 and moved.y > crop.y + 45

        # Dragging deep into letterbox / outside frame clamps cleanly to [0, 1920-w] x [0, 1080-h]
        overlay = preview._crop_to_widget_rect(moved)
        c2 = QPoint(overlay.x() + overlay.width() // 2, overlay.y() + overlay.height() // 2)
        far_tl = QPoint(-100, -100)  # outside the top-left image bounds
        QTest.mousePress(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, c2)
        QTest.mouseMove(preview, far_tl)
        QTest.mouseRelease(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, far_tl)
        app.processEvents()
        assert window.preset.crop.x == 0 and window.preset.crop.y == 0
        assert window.preset.crop.width == w_drawn and window.preset.crop.height == h_drawn

        # Move back into green region (420, 240) so we can test edge & corner resizing
        overlay = preview._crop_to_widget_rect(window.preset.crop)
        c3 = QPoint(overlay.x() + overlay.width() // 2, overlay.y() + overlay.height() // 2)
        target_c3 = QPoint(c3.x() + round(420 * 800 / 1920), c3.y() + round(240 * 450 / 1080))
        QTest.mousePress(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, c3)
        QTest.mouseMove(preview, target_c3)
        QTest.mouseRelease(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, target_c3)
        app.processEvents()
        base = window.preset.crop

        # 3. East edge resize changes width while keeping x, y, height anchored
        overlay = preview._crop_to_widget_rect(base)
        east_mid = QPoint(overlay.x() + overlay.width(), overlay.y() + overlay.height() // 2)
        east_shrunk = QPoint(east_mid.x() - 50, east_mid.y())
        QTest.mousePress(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, east_mid)
        QTest.mouseMove(preview, east_shrunk)
        QTest.mouseRelease(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, east_shrunk)
        app.processEvents()
        after_east = window.preset.crop
        assert after_east.x == base.x and after_east.y == base.y and after_east.height == base.height
        assert after_east.width < base.width - 100 and after_east.width % 2 == 0

        # 4. North-West corner resize changes (x, y, width, height) while anchoring bottom-right corner
        right_anchor = after_east.x + after_east.width
        bottom_anchor = after_east.y + after_east.height
        overlay = preview._crop_to_widget_rect(after_east)
        nw_corner = QPoint(overlay.x(), overlay.y())
        nw_inward = QPoint(nw_corner.x() + 20, nw_corner.y() + 15)
        QTest.mousePress(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, nw_corner)
        QTest.mouseMove(preview, nw_inward)
        QTest.mouseRelease(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, nw_inward)
        app.processEvents()
        after_nw = window.preset.crop
        assert after_nw.x > after_east.x and after_nw.y > after_east.y
        assert abs((after_nw.x + after_nw.width) - right_anchor) <= 2
        assert abs((after_nw.y + after_nw.height) - bottom_anchor) <= 2

        # 5. Arrow keys nudge finely when focused
        preview.setFocus()
        x_before, y_before = after_nw.x, after_nw.y
        QTest.keyClick(preview, Qt.Key.Key_Right)
        QTest.keyClick(preview, Qt.Key.Key_Down)
        QTest.keyClick(preview, Qt.Key.Key_Left, Qt.KeyboardModifier.ShiftModifier)
        app.processEvents()
        nudged = window.preset.crop
        assert nudged.x == x_before + 2 - 10
        assert nudged.y == y_before + 2

        # 6. Exit Edit Crop -> Effect Preview and pipeline output contain ONLY green cropped interior (no red border!)
        window.edit_crop_button.setChecked(False)
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            app.processEvents()
            cur = window._preview.current_frame
            if cur is not None and cur.shape == (nudged.height, nudged.width, 3):
                break
            time.sleep(0.01)
        assert window._preview.current_frame.shape == (nudged.height, nudged.width, 3)
        assert int(window._preview.current_frame[5, 5, 1]) > 150 and int(window._preview.current_frame[5, 5, 2]) < 40
        buf_frame, _ = controller.frame_buffer.latest()
        assert buf_frame.shape == (nudged.height, nudged.width, 3)

        # 7. Reset Crop restores full 1920x1080 frame immediately
        _find_button(window.pre_crop_card, tr("Reset Crop")).click()
        deadline = time.monotonic() + 3.0
        while time.monotonic() < deadline:
            app.processEvents()
            cur = window._preview.current_frame
            if cur is not None and cur.shape == (1080, 1920, 3):
                break
            time.sleep(0.01)
        assert window.preset.crop.enabled is False
        assert window.preset.crop.width == 1920 and window.preset.crop.height == 1080
        assert window._preview.current_frame.shape == (1080, 1920, 3)
    finally:
        window.close()
        app.processEvents()


def test_lighting_studio_dim_mic_gate_and_live_audio_hooks_roundtrip(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr("frame_forge.ui.main_window.resolve_easyeffects_cmd", lambda: ["easyeffects"])
    monkeypatch.setattr(
        "frame_forge.ui.main_window.list_easyeffects_presets",
        lambda: (["1\tOutput_safe"], ["1\tSTT_clean_input"]),
    )
    monkeypatch.setattr(
        "frame_forge.ui.main_window.list_pipewire_devices",
        lambda: (
            [AudioNode(node_id=69, name="[G533 Wireless Headset Dongle] Analog Stereo", is_default=True)],
            [
                AudioNode(node_id=70, name="Rode Wireless Mic Analog Mono", is_default=True),
                AudioNode(node_id=226, name="Terra HD1080PC Camera Analog Stereo", is_default=False),
            ],
        ),
    )
    applied_hooks: list[object] = []
    monkeypatch.setattr("frame_forge.ui.main_window.apply_audio_hooks", lambda h: applied_hooks.append(h))
    monkeypatch.setattr(
        "frame_forge.ui.main_window.list_capture_cameras",
        lambda **_kw: [
            CameraDeviceInfo(
                path="/dev/v4l/by-id/usb-External_Cam-video-index0",
                real_device="/dev/video4",
                name="External Cam",
            )
        ],
    )

    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    paths.ensure_dirs()
    (paths.environments_dir / "glasshouse_interior_1k.hdr").touch()
    (paths.environments_dir / "glasshouse_interior_4k.hdr").touch()
    store = PresetStore(paths.presets_dir)
    store.ensure_defaults()
    preset = store.load("Fancy Eyes")

    controller = Mock()
    controller.is_active = False
    controller.camera_control_specs = None
    controller.get_metrics.return_value = Mock(
        capture_fps=30.0,
        process_ms=8.4,
        gpu_stage_ms=7.6,
        active=True,
        mic_level_db=-32.0,
        mic_speaking=True,
    )
    controller.capabilities = Mock(
        eye_contact_available=True,
        blur_available=True,
        relighting_available=True,
    )

    config = RuntimeConfig(paths=paths, camera_device="auto", width=1920, height=1080, fps=30)
    window = MainWindow(
        config, store, preset, controller=controller, app_settings=AppSettings(internal_live_audio=False),
    )
    try:
        app.processEvents()
        window._refresh_status()
        assert not window.relight_card.isHidden() and window.relight_card.isEnabled()

        # Camera device dropdown starts on "auto" and switches live camera via controller.set_camera_device
        assert window.camera_device_combo.currentData() == "auto"
        ext_cam_idx = window.camera_device_combo.findData("/dev/v4l/by-id/usb-External_Cam-video-index0")
        assert ext_cam_idx >= 1
        window.camera_device_combo.setCurrentIndex(ext_cam_idx)
        controller.set_camera_device.assert_called_once_with("/dev/v4l/by-id/usb-External_Cam-video-index0")

        # EasyEffects discovery waits for the preset's opt-in.
        assert not window.ee_input.isEnabled()
        src_items = [window.audio_source.itemText(i) for i in range(window.audio_source.count())]
        assert "Terra HD1080PC Camera Analog Stereo" in src_items

        # The shared microphone is outside the preset and independent of the system hook.
        assert window.microphone_source.currentData() == ""
        controller.set_microphone_source.assert_called_once_with("")
        window.eye_contact_card.set_active(True, emit=True)
        gate = next(
            toggle for toggle in window.eye_contact_card.findChildren(ForgeToggle)
            if toggle.text() == tr("Only while I am speaking (Mic Gate)")
        )
        gate.setChecked(True)
        assert window.preset.effects.eye_contact_mic_gate
        assert not hasattr(window.eye_contact_card, "mic_source")

        # Configure Studio Dim + AI Video Relighting + Image Tune
        background, relight = window.background_card, window.relight_card
        image_tune = window.effect_cards["image_tune"]
        background.mode.set_value("studio_dim", emit=True)
        background.darkness.set_value(55, emit=True)
        relight.set_active(True, emit=True)
        assert window.preset.effects.relight_hdr == "glasshouse"
        assert relight.asset.get_value() == "glasshouse_interior_1k.hdr"
        relight.asset.set_value("glasshouse_interior_4k.hdr", emit=True)
        image_tune.set_active(True, emit=True)

        def slider(card, label):
            return next(row for row in card.findChildren(ForgeSliderRow)
                        if any(child.text() == tr(label) for child in row.findChildren(QLabel)))

        relight_alpha = slider(relight, "Relight mix")
        relight_pan = slider(relight, "Light angle (pan)")
        relight_brightness = slider(relight, "Subject brightness")
        shadow_lift = slider(image_tune, "Shadow / Backlight lift")
        color_temp = slider(image_tune, "Color temp (Cool↔Warm)")
        sharpen = slider(image_tune, "Post-crop sharpen")
        for row, value, readout in (
            (relight_alpha, 48, "48%"),
            (relight_pan, -60, "-60°"),
            (relight_brightness, 120, "120%"),
            (shadow_lift, 40, "40%"),
            (color_temp, 35, "35"),
            (sharpen, 50, "50%"),
        ):
            row.set_value(value, emit=True)
            assert readout in [label.text() for label in row.findChildren(QLabel)]

        # Live audio hook switching with Terra HD1080PC Camera mic
        window.audio_source.setCurrentText("Terra HD1080PC Camera Analog Stereo")
        assert len(applied_hooks) == 0  # checkbox still off
        window.devices_enabled.setChecked(True)
        assert len(applied_hooks) == 1
        assert applied_hooks[-1].default_audio_source == "Terra HD1080PC Camera Analog Stereo"

        window.ee_enabled.setChecked(True)
        ee_in_items = [window.ee_input.itemText(i) for i in range(window.ee_input.count())]
        assert ee_in_items == ["", "STT_clean_input"]
        window.ee_input.setCurrentText("STT_clean_input")
        window.apply_audio_button.click()
        assert applied_hooks[-1].switch_easyeffects is True
        assert applied_hooks[-1].easyeffects_input_preset == "STT_clean_input"

        # Save & reload full preset roundtrip
        _find_button(window, "Save").click()
        reloaded = store.load("Fancy Eyes")
        fx = reloaded.effects
        assert fx.eye_contact_mic_source == preset.effects.eye_contact_mic_source
        assert fx.blur_mode == "studio_dim"
        assert fx.studio_dim_darkness == pytest.approx(0.55)
        assert fx.relight_enabled is True
        assert fx.relight_hdr == "glasshouse_interior_4k.hdr"
        assert fx.relight_alpha == pytest.approx(0.48)
        assert fx.relight_pan_deg == -60
        assert fx.relight_brightness == pytest.approx(1.20)
        assert fx.image_tune_enabled is True
        assert fx.shadow_lift == pytest.approx(0.40)
        assert fx.color_temp == pytest.approx(0.35)
        assert fx.sharpen_amount == pytest.approx(0.50)

        # Restore the defaults for both groups while preserving the rest of the preset.
        _find_button(relight, tr("Restore Defaults")).click()
        _find_button(image_tune, tr("Restore Defaults")).click()
        assert window.preset.effects == replace(
            fx,
            relight_enabled=False,
            relight_hdr="glasshouse",
            relight_alpha=0.65,
            relight_pan_deg=0,
            relight_brightness=1.0,
            image_tune_enabled=False,
            shadow_lift=0.0,
            color_temp=0.0,
            sharpen_amount=0.0,
        )
        assert relight.asset.get_value() == "glasshouse_interior_1k.hdr"
        assert relight_alpha.get_value() == 65
        assert shadow_lift.get_value() == 0

        window._load_preset("Fancy Eyes")
        assert window.preset.effects.relight_hdr == "glasshouse_interior_4k.hdr"
        assert relight.asset.get_value() == "glasshouse_interior_4k.hdr"
    finally:
        window.close()
        app.processEvents()


def test_split_before_after_drag_and_hold_before_comparison(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    import time

    import numpy as np
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    from frame_forge.pipeline import PipelineController, sources
    from frame_forge.presets import CropRect

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr("frame_forge.ui.main_window.list_easyeffects_presets", lambda: ([], []))
    monkeypatch.setattr("frame_forge.ui.main_window.list_pipewire_devices", lambda: ([], []))

    class NeutralGrayCamera:
        def __init__(self, **_kwargs: object) -> None:
            self._frame = np.full((180, 320, 3), 128, dtype=np.uint8)
            self._frame[:20, :] = (0, 0, 240)  # outer border cropped away by pre-crop
            self._frame[60:70, 90:100] = 0  # asymmetric marker inside the crop

        def open(self) -> None:
            pass

        def read(self) -> np.ndarray:
            time.sleep(0.004)
            return self._frame.copy()

        def close(self) -> None:
            pass

    monkeypatch.setattr(sources, "LiveCameraSource", NeutralGrayCamera)
    monkeypatch.setattr("frame_forge.pipeline.controller.LiveCameraSource", NeutralGrayCamera)

    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    paths.ensure_dirs()
    config = RuntimeConfig(paths=paths, camera_device="/dev/nonexistent", width=320, height=180, fps=30)
    store = PresetStore(paths.presets_dir)
    initial = Preset(
        name="Before After Check",
        crop=CropRect(enabled=True, x=60, y=30, width=200, height=120, lock_aspect=False),
        effects=EffectsSettings(
            eye_contact_enabled=False,
            blur_enabled=False,
            relight_enabled=False,
            image_tune_enabled=True,
            color_temp=1.0,  # warm shift: boosts Red channel, lowers Blue channel
        ),
    )
    controller = PipelineController(config=config, initial_preset=initial)
    window = MainWindow(config, store, initial, controller=controller)
    window.show()
    preview = window._preview
    preview.setFixedSize(400, 240)
    app.processEvents()

    try:
        def wait_preview(predicate, timeout: float = 3.0) -> None:
            deadline = time.monotonic() + timeout
            while time.monotonic() < deadline:
                app.processEvents()
                cur = preview.current_frame
                if cur is not None and predicate(cur):
                    return
                time.sleep(0.01)
            raise AssertionError("Preview predicate did not become true within timeout")

        # 1. Processed mode: entire 200x120 pre-cropped frame has warm shift (R > 140, B < 115)
        wait_preview(lambda f: f.shape == (120, 200, 3) and int(f[60, 20, 2]) > 140 and int(f[60, 20, 0]) < 115)

        # Keep the last capture fixed while exercising the independent camera writer.
        controller.stop_preview()
        app.processEvents()
        writes = []
        def write_one(frame):
            writes.append(frame.copy())
            controller._vcam_stop.set()
            return True

        monkeypatch.setattr(controller.vcam_sink, "write_frame", write_one)

        def camera_frame():
            controller._vcam_stop.clear()
            controller._vcam_writer_loop()
            return writes.pop()

        checkbox = window.send_comparison_to_vcam
        settings_tab = next(window.tabs.widget(i) for i in range(window.tabs.count())
                            if window.tabs.tabText(i) == tr("Settings"))
        assert settings_tab.isAncestorOf(checkbox)
        assert not checkbox.isChecked()
        original = preview.current_frame.copy()
        window.mirror_preview.click()
        np.testing.assert_array_equal(preview.current_frame, original[:, ::-1])
        np.testing.assert_array_equal(controller.frame_buffer.latest()[0], original)
        window.mirror_preview.click()

        # 2. Split Before / After: left side is neutral gray (128,128,128), right side is warm processed!
        window.preview_mode_combo.setCurrentIndex(window.preview_mode_combo.findData("split"))
        app.processEvents()
        assert window.preview_mode == "split"
        wait_preview(
            lambda f: f.shape == (120, 200, 3)
            and abs(int(f[60, 20, 2]) - 128) <= 2
            and int(f[60, 180, 2]) > 140
        )

        # Meanwhile virtual camera buffer stays 100% processed (even on the left side!)
        vcam_buf, _ = controller.frame_buffer.latest()
        assert int(vcam_buf[60, 20, 2]) > 140

        np.testing.assert_array_equal(camera_frame(), original)
        window.before_hold_button.pressed.emit()
        np.testing.assert_array_equal(camera_frame(), original)
        window.before_hold_button.released.emit()

        checkbox.click()
        assert window.settings_store.load().send_comparison_to_vcam
        half = camera_frame()
        np.testing.assert_array_equal(half, preview.current_frame)
        assert (half[:, 100] == 255).all()

        # 3. Dragging split wipe line to ~25% moves the boundary left so x=80 becomes processed
        rect = preview._image_rect()
        p_quarter = QPoint(rect.x() + rect.width() // 4, rect.y() + rect.height() // 2)
        QTest.mousePress(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p_quarter)
        QTest.mouseRelease(preview, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier, p_quarter)
        app.processEvents()
        assert 0.20 <= preview.split_ratio <= 0.30
        assert int(preview.current_frame[60, 80, 2]) > 140

        quarter = camera_frame()
        np.testing.assert_array_equal(quarter, preview.current_frame)
        assert (quarter[:, round(200 * preview.split_ratio)] == 255).all()
        window.mirror_preview.click()
        np.testing.assert_array_equal(camera_frame(), quarter)

        # 4. Press & Hold "Hold: Before" shows full raw pre-cropped frame; release restores Split mode
        window.before_hold_button.pressed.emit()
        app.processEvents()
        assert window.effective_preview_mode == "before_hold"
        assert abs(int(preview.current_frame[60, 180, 2]) - 128) <= 2

        held = camera_frame()
        expected = NeutralGrayCamera().read()[30:150, 60:260]
        np.testing.assert_array_equal(held, expected)
        np.testing.assert_array_equal(preview.current_frame, expected[:, ::-1])

        window.before_hold_button.released.emit()
        app.processEvents()
        assert window.effective_preview_mode == "split"
        assert int(preview.current_frame[60, 180, 2]) > 140
        np.testing.assert_array_equal(camera_frame(), quarter)
        window.edit_crop_button.setChecked(True)
        np.testing.assert_array_equal(camera_frame(), original)
        window.edit_crop_button.setChecked(False)
        window.set_preview_mode("raw")
        np.testing.assert_array_equal(camera_frame(), original)
        window.set_preview_mode("split")
        checkbox.click()
        np.testing.assert_array_equal(camera_frame(), original)
        checkbox.click()
    finally:
        window.close()
        app.processEvents()

    reopened = MainWindow(config, store, initial)
    try:
        assert reopened.send_comparison_to_vcam.isChecked()
    finally:
        reopened.close()







@pytest.mark.parametrize("mode", ["custom", "hdri"])
def test_missing_background_keeps_live_warning_and_mode_picker_stable(tmp_path, monkeypatch, mode) -> None:
    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr(PipelineController, "start_preview", Mock())
    paths = resolve_paths(tmp_path / "local")
    paths.ensure_dirs()
    preset = Preset(effects=EffectsSettings(blur_enabled=True, blur_mode=mode, background_same_hdri=False))
    window = MainWindow(RuntimeConfig(paths=paths), PresetStore(paths.presets_dir), preset)
    chain = window.controller.effect_chain
    studio = chain.vfx_studio
    monkeypatch.setattr(type(studio), "blur_available", property(lambda _: True))
    monkeypatch.setattr(type(studio), "relighting_available", property(lambda _: True))
    frame = np.zeros((288, 512, 3), dtype=np.uint8)
    card = window.background_card
    combo = card.mode.findChild(QComboBox)
    try:
        window._refresh_status()
        rows_removed = Mock()
        combo.model().rowsRemoved.connect(rows_removed)
        asset_field = "background_asset" if mode == "custom" else "background_hdri"

        def finish_frame(image, **settings):
            window._refresh_status()  # Poll after the worker starts, before it finishes the effect.
            is_media_mode = settings["blur_mode"] == mode
            if is_media_mode and studio.background_fallback:
                assert not card._runtime_note.isHidden()
                assert tr("Bokeh Blur fallback") in window.status.text()
            studio.background_fallback = (
                "media_unavailable" if is_media_mode and not settings[asset_field] else None
            )
            return image

        monkeypatch.setattr(studio, "apply", finish_frame)
        chain.process(frame)
        window._refresh_status()
        assert not card._runtime_note.isHidden()
        for _ in range(3):
            chain.process(frame)
        assert combo.currentData() == mode
        rows_removed.assert_not_called()

        combo.setCurrentIndex(combo.findData("bokeh"))
        chain.process(frame)
        window._refresh_status()
        assert chain.get_settings().blur_mode == "bokeh"
        assert card._runtime_note.isHidden()
        combo.setCurrentIndex(combo.findData(mode))
        chain.process(frame)
        window._refresh_status()
        assert not card._runtime_note.isHidden()

        asset = "test.png" if mode == "custom" else "test.hdr"
        (paths.environments_dir / asset).touch()
        picker = card.media if mode == "custom" else card.hdri
        picker.refresh_requested.emit()
        picker.set_value(asset, emit=True)
        chain.process(frame)
        window._refresh_status()
        assert card._runtime_note.isHidden()
        assert tr("Bokeh Blur fallback") not in window.status.text()
    finally:
        window.close()
        app.processEvents()


def test_environment_library_migrates_and_feeds_setup_and_pickers(tmp_path, monkeypatch) -> None:
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(tmp_path / "local")
    legacy = paths.nvidia_dir / "hdr"
    legacy.mkdir(parents=True)
    paths.environments_dir.mkdir()
    (legacy / "studio_4k.hdr").write_bytes(b"old HDRI")
    (legacy / "collision.hdr").write_bytes(b"original")
    (paths.environments_dir / "collision.hdr").write_bytes(b"current")
    for filename in ("glasshouse_interior_1k.hdr", "glasshouse_interior_4k.hdr", "Room Detail.HDR"):
        (paths.environments_dir / filename).touch()
    background_image = paths.environments_dir / "Room.JPG"
    background_image.touch()
    (paths.environments_dir / "notes.txt").touch()
    write_hdri_manifest(legacy, {"studio_4k": {"filename": "studio_4k.hdr", "label": "Studio (4K)"}})

    paths.ensure_dirs()
    paths.ensure_dirs()
    migrated = paths.environments_dir / "studio_4k.hdr"
    assert migrated.read_bytes() == b"old HDRI"
    assert not (legacy / migrated.name).exists()
    assert (legacy / "collision.hdr").read_bytes() == b"original"
    assert (paths.environments_dir / "collision.hdr").read_bytes() == b"current"
    assert resolve_relight_hdr_path(paths.environments_dir, "studio_4k") == ("studio_4k", migrated)

    setup = ModelsSetup(RuntimeConfig(paths=paths))
    relight = RelightingCard(paths)
    background = BackgroundStudioCard(paths)
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", opened.append)
    try:
        relight.sync(EffectsSettings(relight_hdr="studio_4k"))
        assert relight.asset.get_value() == "studio_4k.hdr"
        relight.sync(EffectsSettings())
        assert relight.asset.get_value() == "glasshouse_interior_1k.hdr"
        background.set_runtime(True, False, vfx_available=True, projection_available=True)
        settings = EffectsSettings()
        edits = []

        def apply_background_edit(fields):
            nonlocal settings
            edits.append(fields)
            settings = replace(settings, **fields).sanitized()
            background.sync(settings)

        background.changed.connect(apply_background_edit)
        background.mode.set_value("hdri", emit=True)
        assert not background.hdri.isEnabled() and not background.pan.isEnabled()
        background.same_hdri.set_active(False, emit=True)
        relight_combo = relight.asset.findChild(QComboBox)
        hdri_combo = background.hdri.findChild(QComboBox)
        assert [relight_combo.itemData(i) for i in range(relight_combo.count())] == [
            hdri_combo.itemData(i) for i in range(1, hdri_combo.count())
        ]
        background.hdri.set_value("studio_4k.hdr", emit=True)
        background.pan.set_value(-45, emit=True)
        background.fov.set_value(75, emit=True)
        background.bg_gain.set_value(120, emit=True)
        assert (settings.background_hdri, settings.background_pan_deg) == ("studio_4k.hdr", -45)
        assert (settings.background_fov_deg, settings.background_gain) == (75, 1.2)
        background.mode.set_value("custom", emit=True)
        media_combo = background.media.findChild(QComboBox)
        assert media_combo.count() == 2
        background.media.set_value(background_image.name, emit=True)
        assert settings.background_asset == background_image.name
        assert not background.media.property("forgeUnwired")
        background.set_active(True, emit=True)
        assert settings.blur_enabled and settings.blur_mode == "custom"
        store = PresetStore(paths.presets_dir)
        store.save(Preset(name="Media", effects=settings))
        for filename in ("glasshouse_interior_4k.hdr", "Room Detail.HDR"):
            store.save(Preset(name="Lighting", effects=replace(settings, relight_hdr=filename)))
            loaded = store.load("Lighting").effects
            relight.sync(loaded)
            assert relight.asset.get_value() == filename
            assert resolve_relight_hdr_path(paths.environments_dir, loaded.relight_hdr) == (
                filename, paths.environments_dir / filename
            )
        before = len(edits)
        background.sync(store.load("Media").effects)
        assert len(edits) == before and media_combo.currentData() == background_image.name
        background.set_runtime(True, False, fallback="media_unavailable")
        assert background._runtime_note.text() == tr("Background media is unavailable. Using Bokeh Blur.")

        for picker in (relight.asset, background.hdri, background.media):
            picker.open_folder_requested.emit()
        card = setup.hdri_card
        _find_button(card, tr("Open Environments Folder")).click()
        _find_button(card, tr("Open Poly Haven")).click()
        assert [url.toLocalFile() for url in opened[:4]] == [str(paths.environments_dir)] * 4
        assert opened[4].host() == "polyhaven.com"

        data = b"new HDRI"
        offer = PolyHavenHdriOffer(
            asset_id="cloudy_park",
            choice_slug="cloudy_park_2k",
            name="Cloudy Park",
            resolution="2k",
            filename="cloudy_park_2k.hdr",
            url="https://dl.polyhaven.org/test.hdr",
            size_bytes=len(data),
            md5=hashlib.md5(data).hexdigest(),
        )
        fetch = Mock(return_value=offer)
        monkeypatch.setattr("frame_forge.ui.polyhaven_card.fetch_hdri_offer", fetch)
        monkeypatch.setattr("frame_forge.integrations.polyhaven.urlopen", lambda *_a, **_kw: io.BytesIO(data))
        monkeypatch.setattr(QMessageBox, "question", lambda *_a: QMessageBox.StandardButton.Yes)
        installed = []
        setup.hdri_installed.connect(installed.append)
        assert [card.polyhaven_res_combo.itemText(i) for i in range(3)] == ["1K", "2K", "4K"]
        card.polyhaven_res_combo.setCurrentIndex(1)
        url = "https://polyhaven.com/a/cloudy_park"
        card.polyhaven_id_input.setText(url)
        card.polyhaven_fetch_button.click()
        fetch.assert_called_once_with(url, resolution="2k")
        assert installed == [offer.choice_slug]
        assert (paths.environments_dir / offer.filename).read_bytes() == data
        assert not (legacy / offer.filename).exists()
    finally:
        setup.close()
        relight.close()
        background.close()
        app.processEvents()


@pytest.mark.parametrize(("language", "missing", "restart_text"), [
    ("en", "Not installed", "Restart Frame Forge now"),
    ("de", "Nicht installiert", "Frame Forge jetzt neu starten"),
])
def test_models_setup_runs_off_thread_and_preserves_credentials(
    tmp_path, monkeypatch, language, missing, restart_text,
):
    import time

    from PySide6.QtCore import QEventLoop, QTimer
    from PySide6.QtWidgets import QLineEdit

    from frame_forge.effects.base import EffectCapabilities
    from frame_forge.effects.providers import Provider
    from frame_forge.ngc_credentials import set_session_ngc_key

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.delenv("NGC_CLI_API_KEY", raising=False)
    monkeypatch.delenv("NGC_API_KEY", raising=False)
    monkeypatch.setattr("frame_forge.ui.i18n._language", language)
    monkeypatch.setattr("frame_forge.ui.main_window.is_docker_container", lambda: False)
    monkeypatch.setattr("frame_forge.ui.models_setup.cuda_device", lambda index: ("Test RTX", (8, 9)))
    monkeypatch.setattr("frame_forge.afx_status.cuda_device", lambda index: ("Test RTX", (8, 9)))
    restart_prompt = Mock(return_value=False)
    monkeypatch.setattr("frame_forge.ui.models_setup.prompt_restart", restart_prompt)
    set_session_ngc_key(None)
    app = QApplication.instance() or QApplication([])
    paths = replace(resolve_paths(tmp_path / "local"), portable_root=tmp_path)
    paths.ensure_dirs()
    script = tmp_path / "scripts" / "setup_nvidia_local.sh"
    script.parent.mkdir()
    script.touch()
    window = MainWindow(
        RuntimeConfig(paths, camera_device="/dev/nonexistent"),
        PresetStore(paths.presets_dir),
        Preset(),
    )
    window._timer.stop()
    window.show()
    panel = window.models_setup

    try:
        # Verify 4 modular sub-tabs and absence of inline NGC key input inside ModelsSetup
        assert [panel.subtabs.tabText(i) for i in range(panel.subtabs.count())] == [
            "Base && HDRIs",
            "Video Effects (VFX)",
            "Eye Contact && AR",
            "Audio Effects (AFX)",
        ]
        assert {family: {card.spec.ngc_feature_id for card in tab.cards_by_id.values()}
                for family, tab in panel.sdk_tabs.items()} == {
            "vfx": {
                "nvvfxbackgroundblur", "nvvfxrelighting", "nvvfxdenoising", "nvvfxupscale",
                "nvvfxvideosuperres", "nvvfxvideoframegeneration", "nvvfxtruehdr",
                "nvvfxvideodeinterlacing", "nvvfxdownscale",
            },
            "ar": {"nvargazeredirection"},
            "afx": {"studio_voice", "denoiser", "dereverb", "dereverb_denoiser", "superres"},
        }
        assert not any(
            edit.echoMode() == QLineEdit.EchoMode.Password
            for edit in panel.findChildren(QLineEdit)
        )
        assert panel.vfx_tab.core_card.gpu_label.text() == "Test RTX"
        assert panel.ar_tab.core_card.gpu_label.text() == "Test RTX"
        assert panel.vfx_tab.core_card.status_label.text() == missing
        assert panel.ar_tab.core_card.status_label.text() == missing
        assert panel.afx_tab.core_card.status_label.text() == missing
        assert panel.afx_tab.core_card.core_button.isEnabled()
        assert all(
            card.action_button.isEnabled()
            for card in panel.afx_tab.cards_by_id.values()
        )

        panel.set_capabilities(EffectCapabilities(True, True, True, True, Provider.NVIDIA_VFX))
        assert "GPU Background" in panel.vfx_tab.core_card.status_label.text()
        assert "Eye Contact" in panel.ar_tab.core_card.status_label.text()
        panel.set_capabilities(EffectCapabilities(False, False))

        # Jump button from Models & Setup switches straight to Settings NGC key input
        panel.configure_key_button.click()
        assert window.tabs.currentWidget() is window._settings_tab
        assert window.ngc_key_input.echoMode() == QLineEdit.EchoMode.Password

        # Session-only key overrides .env without persisting until Remember is checked
        panel.env_file.write_text("KEEP=value\nexport NGC_API_KEY=old-file-key\n")
        window._refresh_ngc_key_status()
        window.ngc_key_remember.setChecked(False)
        window.ngc_key_input.setText("session-only-secret")
        window.ngc_key_save_button.click()
        assert "session-only-secret" not in window.ngc_key_status.text()
        assert "session-only-secret" not in panel.ngc_key_status_label.text()
        assert "Active for this session (UI)" in panel.ngc_key_status_label.text()
        assert panel.env_file.read_text().splitlines() == ["KEEP=value"]

        # Persist key across restarts (0600) via Remember checkbox, then return to Models & Setup
        window.ngc_key_remember.setChecked(True)
        window.ngc_key_input.setText("test-secret")
        window.ngc_key_save_button.click()
        assert panel.env_file.stat().st_mode & 0o777 == 0o600
        assert panel.env_file.read_text().splitlines() == [
            "KEEP=value",
            "NGC_CLI_API_KEY=test-secret",
            "NGC_API_KEY=test-secret",
        ]
        window.tabs.setCurrentWidget(window._models_setup_tab)

        panel.script.write_text(
            'IFS= read -r stdin_key\n'
            'test "$1" = --env-file && test -r "$2" || exit 3\n'
            'echo "$*" | grep -q -- "--from-gui --cores ar --ar-features recommended" || exit 4\n'
            'echo "$*" | grep -qw -- "--accept-nvidia-eula" || exit 6\n'
            'test "$stdin_key" = "test-secret" || exit 5\n'
            'printf "[1/2] checking %s" "$stdin_key"; sleep 0.05; echo; sleep 0.15\n'
        )
        loop = QEventLoop()
        live_status = []
        timer = QTimer()
        timer.timeout.connect(lambda: live_status.append(panel.status.text()) if panel.running else None)
        timer.start(10)
        panel.setup_stopped.connect(loop.quit)
        QTimer.singleShot(5000, loop, loop.quit)
        panel.ar_tab.core_card.recommended_button.click()
        assert not panel.running and not panel.nvidia_consent.isChecked()
        panel.nvidia_consent.click()
        before = time.monotonic()
        panel.ar_tab.core_card.recommended_button.click()
        loop.exec()
        timer.stop()
        assert time.monotonic() - before < 5
        assert "[1/2] checking [redacted]" in live_status
        assert "test-secret" not in panel.log.toPlainText()
        restart_prompt.assert_called_once()
        assert panel.log.isHidden() and panel.ar_tab.core_card.recommended_button.isEnabled()
        assert panel.restart.isVisible() and panel.restart.text() == restart_text
        panel.restart_requested.disconnect(window.request_restart)
        restart = Mock()
        panel.restart_requested.connect(restart)
        panel.restart.click()
        restart.assert_called_once()

        # An AFX model uses the same installer and completes without requesting a restart.
        audio_card = panel.afx_tab.cards_by_id["afx_denoiser"]
        panel.script.write_text('echo "$@"\n')
        audio_card.action_button.click()
        loop.exec()
        assert f"--cores afx --afx-features {audio_card.spec.ngc_feature_id}" in panel.log.toPlainText()
        assert audio_card.status_label.text() == tr("AFX SDK Core required")
        restart_prompt.assert_called_once()

        # Dual-key automatic retry when NGC_CLI_API_KEY and NGC_API_KEY differ in .env
        set_session_ngc_key(None)
        panel.env_file.write_text(
            "NGC_CLI_API_KEY=stale-first-key\nNGC_API_KEY=valid-second-key\n"
        )
        attempts_file = tmp_path / "gui_attempts.txt"
        panel.script.write_text(
            f'IFS= read -r stdin_key\n'
            f'echo "$stdin_key" >> "{attempts_file}"\n'
            'if [ "$stdin_key" = "stale-first-key" ]; then\n'
            '  echo "401 Unauthorized for $stdin_key" >&2\n'
            '  exit 1\n'
            'fi\n'
            'echo "[VFX] Verified with $stdin_key"\n'
        )
        panel.vfx_tab.core_card.recommended_button.click()
        loop.exec()
        assert attempts_file.read_text().splitlines() == ["stale-first-key", "valid-second-key"]
        log_text = panel.log.toPlainText()
        assert "stale-first-key" not in log_text and "valid-second-key" not in log_text
        assert not panel.log.isVisible()

        panel.script.write_text("echo 'NVIDIA setup error' >&2\nexit 1\n")
        panel.vfx_tab.core_card.recommended_button.click()
        loop.exec()
        assert panel.log.isVisible()
        assert "NVIDIA setup error" in panel.log.toPlainText()
    finally:
        set_session_ngc_key(None)
        window.close()
        app.processEvents()


def test_afx_demo_from_setup_to_bypass_without_cuda(tmp_path, monkeypatch) -> None:
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr("frame_forge.ui.i18n._language", "en")
    monkeypatch.setattr("frame_forge.ui.main_window.is_docker_container", lambda: False)
    monkeypatch.setattr("frame_forge.ui.main_window.list_capture_cameras", Mock(return_value=[]))
    monkeypatch.setattr("frame_forge.ui.main_window.list_easyeffects_presets", lambda: ([], []))
    monkeypatch.setattr("frame_forge.ui.main_window.list_pipewire_devices", lambda: ([], []))
    monkeypatch.setattr(PipelineController, "start_preview", Mock())
    gpu = Mock(return_value=("", None))
    monkeypatch.setattr("frame_forge.afx_status.cuda_device", gpu)
    monkeypatch.setattr("frame_forge.ui.models_setup.cuda_device", gpu)

    clip = tmp_path / "synthetic.wav"
    pcm = np.arange(-486, 487, dtype="<i2")
    with wave.open(str(clip), "wb") as wav:
        wav.setparams((1, 2, 48_000, 0, "NONE", "not compressed"))
        wav.writeframes(pcm.tobytes())
    monkeypatch.setattr(QFileDialog, "getOpenFileName", Mock(return_value=(str(clip), "")))

    played = []
    playback_ready = Event()
    release_playback = Event()

    def play(chunks, *, stop_event):
        played.append(list(chunks))
        if playback_ready.is_set():
            return True
        playback_ready.set()
        assert stop_event.wait(5)
        assert release_playback.wait(5)
        return False

    monkeypatch.setattr("frame_forge.afx_demo.play_afx_blocks", play)
    app = QApplication.instance() or QApplication([])
    paths = replace(resolve_paths(tmp_path / "local"), portable_root=tmp_path)
    window = MainWindow(
        RuntimeConfig(paths, camera_device="/dev/nonexistent"),
        PresetStore(paths.presets_dir),
        Preset(),
    )
    window._timer.stop()
    panel = window.models_setup
    audio_effects = window._audio_effects_tab
    start = window._afx_start_button
    stop = window._afx_stop_button
    choose = window._afx_choose_button
    noise_removal = window._afx_noise_removal
    status = window._afx_run_label

    def wait_for_status(expected):
        deadline = monotonic() + 5
        while status.text() != expected and monotonic() < deadline:
            QTest.qWait(20)
        assert status.text() == expected

    try:
        window.show()
        window.tabs.setCurrentWidget(audio_effects)
        assert window._afx_status_label.text() == "CUDA GPU unavailable"
        _find_button(audio_effects, "Open Models && Setup").click()
        assert window.tabs.currentWidget() is window._models_setup_tab
        assert panel.subtabs.currentWidget() is panel.afx_tab
        denoiser = panel.afx_tab.cards_by_id["afx_denoiser"]
        assert denoiser.status_label.text() == "Requires a supported CUDA GPU"
        assert not denoiser.action_button.isEnabled()
        window.tabs.setCurrentWidget(audio_effects)

        assert not noise_removal.isChecked()
        assert status.text() == "Demo idle"
        assert not start.isEnabled() and not stop.isEnabled()
        noise_removal.setChecked(False)
        assert not start.isEnabled()
        noise_removal.setChecked(True)
        choose.click()
        assert window._afx_source_path.text() == str(clip)
        assert not start.isEnabled()

        noise_removal.setChecked(False)
        assert start.isEnabled()
        gpu.reset_mock()
        start.click()
        assert playback_ready.wait(5)
        assert status.text() == "Demo running…"
        assert stop.isEnabled()
        assert not (start.isEnabled() or choose.isEnabled() or noise_removal.isEnabled())

        stop.click()
        assert status.text() == "Stopping demo…"
        assert not start.isEnabled() and not stop.isEnabled()
        release_playback.set()
        wait_for_status("Demo stopped")
        assert start.isEnabled() and choose.isEnabled() and noise_removal.isEnabled()

        start.click()
        wait_for_status("Demo completed")
        assert start.isEnabled() and not stop.isEnabled()
        gpu.assert_not_called()
        assert [[len(block) for block in run] for run in played] == [[480, 480, 13]] * 2
        expected = (pcm.astype(np.float32) / 32_768).tobytes()
        assert [np.concatenate(run).tobytes() for run in played] == [expected, expected]
    finally:
        release_playback.set()
        window._afx_demo.stop()
        assert window._afx_demo.wait(5)
        window.close()
        app.processEvents()


def test_afx_setup_refreshes_denoiser_readiness_from_disk(tmp_path, monkeypatch):
    from PySide6.QtCore import QEventLoop

    gpu = Mock(return_value=("Test RTX", (8, 9)))
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr("frame_forge.ui.i18n._language", "en")
    monkeypatch.setattr("frame_forge.ui.main_window.is_docker_container", lambda: False)
    monkeypatch.setattr("frame_forge.ui.models_setup.cuda_device", gpu)
    monkeypatch.setattr("frame_forge.afx_status.cuda_device", gpu)
    app = QApplication.instance() or QApplication([])
    paths = replace(resolve_paths(tmp_path / "local"), portable_root=tmp_path)
    script = tmp_path / "scripts" / "setup_nvidia_local.sh"
    script.parent.mkdir()
    script.touch()
    window = MainWindow(
        RuntimeConfig(paths, camera_device="/dev/nonexistent"),
        PresetStore(paths.presets_dir),
        Preset(),
    )
    window._timer.stop()
    panel = window.models_setup
    audio_effects = window._audio_effects_tab
    afx_status = window._afx_status_label
    setup_shortcut = _find_button(audio_effects, "Open Models && Setup")
    audio_index = next(i for i in range(window.tabs.count()) if window.tabs.tabText(i) == "Audio")
    core = panel.afx_tab.core_card
    denoiser = panel.afx_tab.cards_by_id["afx_denoiser"]
    studio_voice = panel.afx_tab.cards_by_id["afx_studio_voice"]
    panel.nvidia_consent.setChecked(True)

    def run_setup(commands, *, cancel=False):
        script.write_text(commands)
        loop = QEventLoop()
        timeout = QTimer()
        timeout.setSingleShot(True)
        timeout.timeout.connect(loop.quit)
        panel.setup_stopped.connect(loop.quit)
        if cancel:
            panel.process.readyReadStandardOutput.connect(panel.cancel_setup)
        try:
            denoiser.action_button.click()
            assert panel.running
            timeout.start(5000)
            loop.exec()
            assert timeout.isActive() and not panel.running
        finally:
            panel.setup_stopped.disconnect(loop.quit)
            if cancel:
                panel.process.readyReadStandardOutput.disconnect(panel.cancel_setup)

    try:
        window.show()
        window.tabs.setCurrentWidget(audio_effects)
        assert afx_status.isVisible()
        assert setup_shortcut.isVisible() and setup_shortcut.isEnabled()
        assert afx_status.text() == "AFX SDK Core required"
        assert core.status_label.text() == "Not installed"
        assert denoiser.status_label.text() == "AFX SDK Core required"
        assert denoiser.action_button.text() == "Download Feature"
        assert denoiser.action_button.isEnabled()

        for device, summary in (
            (("", None), "CUDA GPU unavailable"),
            (("Older GPU", (6, 1)), "GPU unsupported by NVIDIA Audio Effects"),
        ):
            window.tabs.setCurrentIndex(audio_index)
            assert window.tabs.currentWidget().isAncestorOf(window.apply_audio_button)
            assert window.apply_audio_button.isEnabled()
            gpu.return_value = device
            window.tabs.setCurrentWidget(audio_effects)
            assert afx_status.text() == summary
            panel.subtabs.setCurrentWidget(panel.base_tab)
            setup_shortcut.click()
            assert window.tabs.currentWidget() is window._models_setup_tab
            assert panel.subtabs.currentWidget() is panel.afx_tab
            assert core.status_label.text() == summary
            assert denoiser.status_label.text() == "Requires a supported CUDA GPU"
            assert not core.core_button.isEnabled() and not denoiser.action_button.isEnabled()

        gpu.return_value = ("Test RTX", (8, 9))
        sdk = paths.afxsdk_dir
        (sdk.parent / "external").mkdir(parents=True)
        sdk.mkdir()
        (sdk / "external").symlink_to("../external")
        for name in CORE_FILES:
            path = sdk / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b"core")
        for feature, filename in (
            ("denoiser", "lib/libnv_audiofx_denoiser.so"),
            ("studio_voice", "lib/libnv_audiofx_studio_voice.so"),
        ):
            folder = sdk / "features" / feature
            (folder / filename).parent.mkdir(parents=True)
            (folder / filename).write_bytes(b"feature")
            (folder / ".installed-sm89").write_text(f"{filename}\n")
        window.tabs.setCurrentWidget(audio_effects)
        assert afx_status.text() == "48 kHz denoiser model or feature files missing"
        setup_shortcut.click()
        assert core.status_label.text() == "Core installed"
        assert denoiser.status_label.text() == "48 kHz denoiser model or feature files missing"
        assert denoiser.action_button.text() == "Download Feature"
        assert studio_voice.status_label.text() == "Installed"

        feature_dir = sdk / "features" / "denoiser"
        model_name = "models/sm_89/denoiser_48k.trtpkg"
        model = feature_dir / model_name
        model.parent.mkdir(parents=True)
        model_arg = shlex.quote(str(model))
        manifest_arg = shlex.quote(str(feature_dir / ".installed-sm89"))
        run_setup(f"printf model > {model_arg}\nprintf '%s\\n' {model_name} >> {manifest_arg}\n")
        assert afx_status.text() == "48 kHz denoiser package ready on disk for the demo"
        assert denoiser.status_label.text() == "Ready on disk"
        assert denoiser.action_button.text() == "Verify Feature"
        window._afx_room_echo_removal.setChecked(True)
        assert afx_status.text() == "Dereverb at 48 kHz requires model files from Models & Setup"
        window._afx_noise_removal.setChecked(True)
        assert afx_status.text() == "Combined at 48 kHz requires model files from Models & Setup"
        window._afx_noise_removal.setChecked(False)
        window._afx_room_echo_removal.setChecked(False)
        window._afx_rate.setCurrentIndex(window._afx_rate.findData(16_000))
        assert afx_status.text() == "16 kHz denoiser model or feature files missing"
        window._afx_rate.setCurrentIndex(window._afx_rate.findData(48_000))
        assert afx_status.text() == "48 kHz denoiser package ready on disk for the demo"

        run_setup(f"rm {model_arg}\nexit 1\n")
        assert panel.status.text().startswith("Setup failed")
        assert afx_status.text() == "48 kHz denoiser model or feature files missing"
        assert denoiser.status_label.text() == "48 kHz denoiser model or feature files missing"
        assert denoiser.action_button.text() == "Download Feature"

        run_setup(f"printf model > {model_arg}\necho '[AFX] File written'\nsleep 30\n", cancel=True)
        assert panel.status.text() == "Setup canceled. You can try again."
        assert afx_status.text() == "48 kHz denoiser package ready on disk for the demo"
        assert denoiser.status_label.text() == "Ready on disk"
        assert denoiser.action_button.isEnabled()
        assert studio_voice.status_label.text() == "Installed"
    finally:
        window.close()
        app.processEvents()


@pytest.mark.parametrize(("language", "download", "verify", "ready"), [
    ("en", "Download CPU Background Model", "Verify CPU Background Model", "Ready on CPU"),
    ("de", "CPU-Hintergrundmodell herunterladen", "CPU-Hintergrundmodell prüfen", "Auf CPU bereit"),
])
def test_portable_model_setup_progress_and_outcomes(
    tmp_path, monkeypatch, language, download, verify, ready,
):
    from PySide6.QtCore import QEventLoop, QTimer

    from frame_forge.effects.providers import Provider
    from frame_forge.portable_model import DOWNLOAD_PROGRESS, SIZE, VERIFYING, model_path

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr("frame_forge.ui.i18n._language", language)
    monkeypatch.setattr("frame_forge.ui.main_window.is_docker_container", lambda: False)
    monkeypatch.setattr("frame_forge.ui.models_setup.cuda_device", lambda index: ("", None))
    monkeypatch.setattr("frame_forge.effects.portable.valid_model", Path.is_file)
    monkeypatch.setattr("frame_forge.effects.portable.cv2.dnn.readNetFromONNX", Mock(return_value=Mock()))
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(tmp_path / "local")
    paths.ensure_dirs()
    window = MainWindow(RuntimeConfig(paths, camera_device="/dev/nonexistent"), PresetStore(paths.presets_dir), Preset())
    window._update_capabilities()
    # The download completion handler must update the Effects tab without polling.
    window._timer.stop()
    window.tabs.setCurrentWidget(window._models_setup_tab)
    window.show()
    panel = window.models_setup
    assert panel.cpu_card.title() == "Standard / CPU Background Pack (ONNX)"
    assert panel.portable.text() == download
    assert not panel.vfx_tab.core_card.recommended_button.isEnabled()
    assert not panel.ar_tab.core_card.recommended_button.isEnabled()
    assert panel.vfx_tab.notice_label.text().startswith("Not available on this device")
    assert window.background_card.blur.isHidden()
    assert not window.background_card.blur.isEnabled()
    worker = tmp_path / "model-worker"
    worker.touch(mode=0o700)
    monkeypatch.setattr("frame_forge.ui.models_setup.sys.executable", str(worker))

    def run_worker(commands):
        worker.write_text("#!/bin/sh\n" + commands)
        loop = QEventLoop()
        timeout = QTimer()
        timeout.setSingleShot(True)
        timeout.timeout.connect(loop.quit)
        panel.setup_stopped.connect(loop.quit)
        panel.portable.click()
        assert panel.progress.isVisible() and panel.progress.maximum() == 0
        timeout.start(5000)
        loop.exec()
        panel.setup_stopped.disconnect(loop.quit)
        assert not panel.running and panel.progress.isHidden() and panel.portable.isEnabled()

    progress = []

    def sample_progress(value):
        if panel.progress.maximum():
            progress.append(value)
            if value == 123:
                panel.cancel.click()

    panel.progress.valueChanged.connect(sample_progress)
    run_worker(f"echo {DOWNLOAD_PROGRESS}123\nsleep 30\n")
    assert progress == [123]
    assert panel.status.text() == tr("Setup canceled. You can try again.")

    model = model_path(paths.local_dir)
    model.parent.mkdir(exist_ok=True)
    run_worker(f'echo {DOWNLOAD_PROGRESS}{SIZE}\necho {VERIFYING}\ntouch "{model}"\n')
    assert progress[-1] == SIZE
    assert panel.cpu_status.text() == ready and panel.portable.text() == verify
    assert panel.status.text() == tr("CPU background model ready — you can enable Background Blur or Studio Dim in the Effects tab right away.")
    assert window.controller.capabilities.background_provider == Provider.PORTABLE_CPU_ONNX
    assert window.controller.capabilities.blur_available
    assert not window.background_card.blur.isHidden() and window.background_card.blur.isEnabled()
    assert panel.log.isHidden() and not window.restart_requested

    run_worker("echo 'integrity check failed' >&2\nexit 1\n")
    assert panel.status.text() == tr("Setup failed (exit {code}). See the setup log for details.").format(code=1)
    assert panel.log.isVisible()
    assert "integrity check failed" in panel.log.toPlainText()
    window.close()
    app.processEvents()
