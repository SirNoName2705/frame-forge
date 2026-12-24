"""Game Forge console and live pipeline scenarios with a simulated UVC source."""

import importlib
import tomllib
from pathlib import Path
from threading import Event
from time import monotonic
from unittest.mock import Mock

import cv2
import numpy as np
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QPushButton

from frame_forge.config import RuntimeConfig, resolve_paths
from frame_forge.devices.capture_modes import CaptureMode
from frame_forge.devices.v4l2 import CameraDeviceInfo
from frame_forge.game.audio import AudioRequest, AudioSource
from frame_forge.game.settings import GameSettings, GameSettingsStore
from frame_forge.ui.game.control import ControlWindow
from frame_forge.ui.game.live import frame_rect


def test_game_cli_routes(tmp_path, monkeypatch):
    from frame_forge import app
    from frame_forge.game import app as game_app

    paths = resolve_paths(local_dir_override=tmp_path)
    monkeypatch.setattr(game_app, "ensure_nvidia_runtime_env", lambda **_: paths)
    incompatible = Mock(side_effect=AssertionError("Game launcher entered Meeting"))
    monkeypatch.setattr(app, "preload_eye_contact_session", incompatible)
    monkeypatch.setattr(app, "load_runtime_config", incompatible)
    monkeypatch.setattr("frame_forge.ui.game.input.list_capture_cameras", lambda _: [])
    monkeypatch.setattr("frame_forge.game.pipeline.probe_v4l2_capture_free", incompatible)
    scripts = tomllib.loads(Path("pyproject.toml").read_text())["project"]["scripts"]

    def inspect_event_loop(self):
        windows = {window.windowTitle(): window for window in self.topLevelWidgets() if window.isVisible()}
        assert set(windows) == {"Game Forge · Control Window", "Game Forge · Live Window"}
        windows["Game Forge · Control Window"]._present()
        assert "No capture device selected" in windows["Game Forge · Control Window"].video_input.status.text()
        windows["Game Forge · Control Window"].close()
        return 0

    monkeypatch.setattr(QApplication, "exec", inspect_event_loop)
    for script, args in (("frame-forge", ["--game"]), ("game-forge", [])):
        module, entry = scripts[script].split(":")
        assert getattr(importlib.import_module(module), entry)(args) == 0
    incompatible.assert_not_called()


def _wait_for(predicate, timeout=3000):
    deadline = monotonic() + timeout / 1000
    while not predicate() and monotonic() < deadline:
        QTest.qWait(10)
    assert predicate()


def test_game_live_pipeline(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path)
    settings = GameSettingsStore(paths.config_dir / "game.yaml")
    device = tmp_path / "uvc"
    device.touch()
    settings.save(GameSettings(device=str(device), fullscreen=True, vsr_enabled=True, width=1440, height=960))
    modes = [CaptureMode("YUYV", 720, 480, 60), CaptureMode("MJPG", 1280, 720, 60)]
    camera = CameraDeviceInfo(str(device), str(device), "Test UVC capture")
    monkeypatch.setattr("frame_forge.ui.game.input.list_capture_cameras", lambda excluded: [camera])
    monkeypatch.setattr("frame_forge.ui.game.input.list_capture_modes", lambda _: modes)
    monkeypatch.setattr("frame_forge.game.pipeline.probe_v4l2_capture_free", lambda path: (True, path))
    capture_requests = []
    opened = []
    signal_lost = Event()

    class Capture:
        def __init__(self, path, fourcc, width, height, fps):
            capture_requests.append((path, fourcc, width, height, fps))
            self.frame = np.ones((height, width, 3), dtype=np.uint8)
            self.fourcc = cv2.VideoWriter_fourcc(*fourcc)
            self.fps = fps

        def get(self, prop):
            return self.fps if prop == cv2.CAP_PROP_FPS else self.fourcc

        def read(self):
            if signal_lost.wait(0.01):
                return False, None
            return True, self.frame.copy()

        def release(self):
            pass

    class Vsr:
        def __init__(self, width, height, *, quality, strength, **kwargs):
            self.output = np.full((height, width, 3), 2, dtype=np.uint8)
            self.parameters = width, height, quality, strength
            self.closed = Event()
            opened.append(self)
            if quality == 23:
                raise RuntimeError("Model missing")

        def process(self, frame):
            return self.output

        def close(self):
            self.closed.set()

    monkeypatch.setattr("frame_forge.game.pipeline.open_capture_stream", Capture)
    monkeypatch.setattr("frame_forge.game.pipeline.VideoSuperResolution", Vsr)
    monkeypatch.setattr("frame_forge.ui.game.control.is_feature_installed", lambda *_: True)
    audio = Mock()
    audio.snapshot.return_value = (AudioSource("capture-stereo", "Capture Card Stereo", None),), "Audio off"
    monkeypatch.setattr("frame_forge.ui.game.control.CaptureAudio", lambda: audio)
    window = ControlWindow(RuntimeConfig(paths))
    try:
        window.show_windows()
        assert window.live.isFullScreen()
        QTest.keyClick(window.live, Qt.Key.Key_Escape)
        assert not window.live.isFullScreen()
        assert window.live.size().boundedTo(app.primaryScreen().availableGeometry().size()) == window.live.size()
        app.screenAdded.emit(app.primaryScreen())
        assert window.monitor.findChild(QComboBox).count() == len(app.screens()) + 1
        assert [window.sidebar.item(i).text() for i in range(4)] == ["Effects", "Video Input", "Model Setup", "Settings"]
        for index in range(4):
            window.sidebar.setCurrentRow(index)
            assert window.pages.currentIndex() == index and window.activate.isVisible()
        assert set(window.models.sdk_tabs) == {"vfx"}
        assert set(window.models.vfx_tab.cards_by_id) == {"vfx_video_superres", "vfx_frame_generation"}
        _wait_for(lambda: window.live._image.width() == 1440)
        assert opened[0].parameters == (1440, 960, 3, 1.0)
        assert "YUYV · 720×480 · 60 FPS" == window.video_input.parameters.text()
        QTest.mousePress(window.hold_before, Qt.MouseButton.LeftButton)
        assert window.live._image.width() == 720
        QTest.mouseRelease(window.hold_before, Qt.MouseButton.LeftButton)
        assert window.live._image.width() == 1440 and len(opened) == 1
        window.activate.click()
        _wait_for(opened[0].closed.is_set)
        assert window.live._image.width() == 720
        window.activate.click()
        _wait_for(lambda: window.live._image.width() == 1440)
        assert len(opened) == 2

        card = window.effects.cards["vsr"]
        card.target_width.setValue(1920)
        card.target_height.setValue(1080)
        card.strength.set_value(40, emit=True)
        window.video_input.pixel_format.set_value("MJPG", emit=True)
        _wait_for(lambda: (
            window.live._image.width() == 1920
            and window.video_input.parameters.text() == "MJPG · 1280×720 · 60 FPS"
        ))
        assert capture_requests[-1] == (str(device), "MJPG", 1280, 720, 60)
        assert opened[-1].parameters == (1920, 1080, 3, 0.4)
        assert settings.load() == window.settings
        card.target_width.setValue(640)
        assert window.effects.validation.text().startswith("Error")
        assert window.live._image.width() == 1920
        assert settings.load().stages[0].values["width"] == 1920
        card.target_width.setValue(1920)
        card.profile.set_value("Streaming", emit=True)
        card.quality.set_value(23, emit=True)
        _wait_for(lambda: "VSR unavailable" in window.pipeline_status.text())
        assert window.live._image.width() == 1280
        window.audio_card.source.set_value("capture-stereo", emit=True)
        window.audio_card.set_active(True, emit=True)
        window.audio_card.volume.set_value(55, emit=True)
        window.audio_card.mute.set_active(True, emit=True)
        audio.configure.assert_called_with(AudioRequest(str(device), "capture-stereo", True, 55, True))
        assert settings.load().audio_muted
        signal_lost.set()
        _wait_for(lambda: window.video_input.status.text() == "No input signal")
        device.unlink()
        _wait_for(lambda: window.video_input.status.text() == "Capture device disconnected")
        window.live.close()
        assert window.isVisible()
        next(button for button in window.findChildren(QPushButton) if button.text() == "Show Live Window").click()
        assert window.live.isVisible()
    finally:
        window.close()


def test_display_framing():
    assert frame_rect(160, 90, 4 / 3, "Fit").getRect() == (20, 0, 120, 90)
    assert frame_rect(160, 90, 4 / 3, "Fill").getRect() == (0, -15, 160, 120)
    assert frame_rect(160, 90, 4 / 3, "Stretch").getRect() == (0, 0, 160, 90)
    assert frame_rect(160, 120, 16 / 9, "Fit").getRect() == (0, 15, 160, 90)
    assert frame_rect(160, 120, 16 / 9, "Fill").width() > 160


def test_game_effect_editor(tmp_path, monkeypatch):
    from frame_forge.game.chain import TITLES, Stage
    from frame_forge.ui.game.effects import GameEffects
    from frame_forge.ui.widgets import ForgeSliderRow

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr("frame_forge.ui.game.input.list_capture_cameras", lambda _: [])
    paths = resolve_paths(local_dir_override=tmp_path)
    store = GameSettingsStore(paths.config_dir / "game.yaml")
    stages = (
        Stage("crop", params={"left": 40}),
        Stage("vsr", params={"width": 1240, "height": 720, "quality": 0}),
    )
    store.save(GameSettings(effects=stages))
    window = ControlWindow(RuntimeConfig(paths))
    try:
        # Simulate known input dimensions without opening a capture device.
        window._input_mode = CaptureMode("MJPG", 1280, 720, 60)
        assert window._validate_draft()
        assert window.effects.validation.text() == "Valid"
        window.effects.move_stage("vsr", -1)
        assert window.effects.validation.text().startswith("Error")
        assert [stage.kind for stage in store.load().stages] == ["crop", "vsr"]
        window.effects.move_stage("vsr", 1)
        window.effects.cards["crop"].set_active(False, emit=True)
        assert window.effects.validation.text().startswith("Error")
        window.effects.cards["vsr"].target_width.setValue(1280)
        assert window.effects.validation.text() == "Valid"
        assert not store.load().stages[0].enabled
        assert store.load().stages[0].values["left"] == 40
        assert window.effects.cards["vsr"].is_active()

        editor = GameEffects(())
        editor.set_availability({"vfg": "Install AI Video Frame Generation in Model Setup."})
        for kind in TITLES:
            editor.add_stage(kind)
            editor.add_stage(kind)
        assert list(editor.cards) == list(TITLES)
        assert not editor.cards["vfg"].is_active()
        editor.move_stage("vfg", -1)
        assert editor.stages[-2].kind == "vfg"
        editor._populate_menu()
        assert all(not action.isEnabled() for action in editor.add.menu().actions())
        editor.remove_stage("vfg")
        editor._populate_menu()
        action = editor.add.menu().actions()[-1]
        assert action.isEnabled()
        assert "Install AI Video Frame Generation" in action.text()

        persisted = GameSettings.from_mapping({"effects": [{"kind": "denoise", "params": {"strength": 1}}]})
        editor = GameEffects(persisted.stages)
        strength = editor.cards["denoise"].findChild(ForgeSliderRow)
        assert strength.get_value() == 100
        strength.set_value(50, emit=True)
        assert editor.stages[0].values["strength"] == 0.5
        app.processEvents()
    finally:
        window.close()
