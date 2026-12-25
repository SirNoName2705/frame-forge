"""Game Forge console and live pipeline scenarios with a simulated UVC source."""

import importlib
import json
import queue
import tomllib
from contextlib import contextmanager
from pathlib import Path
from threading import Event, Thread
from time import monotonic, monotonic_ns
from unittest.mock import Mock

import av
import cv2
import numpy as np
from PySide6.QtCore import QCoreApplication, QEvent, QPoint, QSize, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QComboBox, QPushButton

from frame_forge.config import RuntimeConfig, resolve_paths
from frame_forge.devices.capture_modes import CaptureMode
from frame_forge.devices.sample_microphone import AudioBlock
from frame_forge.devices.v4l2 import CameraDeviceInfo
from frame_forge.game.audio import AudioRequest, AudioSource
from frame_forge.game.chain import Stage
from frame_forge.game.samples import list_samples, record_game_sample
from frame_forge.game.settings import GameSettings, GameSettingsStore
from frame_forge.ui.game.control import ControlWindow
from frame_forge.ui.game.input import VideoInput
from frame_forge.ui.game.live import LiveWindow, frame_rect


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
        assert not any(isinstance(widget, (ControlWindow, LiveWindow)) for widget in QApplication.topLevelWidgets())
    incompatible.assert_not_called()


def _wait_for(predicate, timeout=3000):
    deadline = monotonic() + timeout / 1000
    while not predicate() and monotonic() < deadline:
        QTest.qWait(10)
    assert predicate()


def test_capture_mode_filters_and_cascade(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    device = "/dev/test-uvc"
    modes = [
        CaptureMode("YUYV", 1920, 1080, 60),
        CaptureMode("YUYV", 720, 480, 60),
        CaptureMode("YUYV", 720, 480, 30),
        CaptureMode("YUYV", 1280, 720, 30),
        CaptureMode("MJPG", 1280, 720, 60),
        CaptureMode("MJPG", 720, 576, 0),
        CaptureMode("MJPG", 2560, 1440, 30),
        CaptureMode("GREY", 640, 480, 30),
    ]
    monkeypatch.setattr("frame_forge.ui.game.input.list_capture_cameras", lambda _: [
        CameraDeviceInfo(device, device, "Test UVC capture"),
    ])
    monkeypatch.setattr("frame_forge.ui.game.input.list_capture_modes", lambda _: modes)
    video = VideoInput(GameSettings(device=device, mode_fourcc="YUYV", mode_width=720, mode_height=480, mode_fps=30), (), tmp_path)
    selected = Mock()
    video.selected.connect(selected)

    def options(row):
        combo = row.findChild(QComboBox)
        return [combo.itemData(index) for index in range(combo.count())]

    try:
        video.refresh()
        selected.assert_called_with(device, modes[2])
        assert options(video.pixel_format) == ["YUYV", "MJPG", "GREY"]
        assert options(video.rate) == [60, 30]
        assert video.interlaced.text() == "Interlaced?"
        video.interlaced.set_active(True, emit=True)
        assert options(video.resolution) == [QSize(1920, 1080), QSize(720, 480)]
        assert "progressive or interlaced" in video.filter_hint.text()
        video.ratio_filter.set_value("4:3", emit=True)
        assert options(video.resolution) == [QSize(720, 480)]
        assert "4:3 or 16:9" in video.resolution.findChild(QComboBox).currentText()
        selected.assert_called_with(device, modes[2])

        video.pixel_format.set_value("MJPG", emit=True)
        assert options(video.resolution) == [QSize(720, 576)]
        assert video.rate.findChild(QComboBox).currentText() == "FPS unknown"
        selected.assert_called_with(device, modes[5])
        video.ratio_filter.set_value("16:9", emit=True)
        assert video.resolution.get_value() == QSize(720, 576)

        video.ratio_filter.set_value("", emit=True)
        video.interlaced.set_active(False, emit=True)
        assert options(video.resolution) == [QSize(1280, 720), QSize(720, 576), QSize(2560, 1440)]
        video.resolution.set_value(QSize(1280, 720), emit=True)
        selected.assert_called_with(device, modes[4])
        video.pixel_format.set_value("YUYV", emit=True)
        selected.assert_called_with(device, modes[3])

        modes[:] = [modes[3]]
        video._load_modes(True)
        selected.reset_mock()
        video.interlaced.set_active(True, emit=True)
        assert "No advertised modes match" in video.filter_hint.text()
        assert options(video.pixel_format) == options(video.resolution) == options(video.rate) == []
        selected.assert_not_called()
        video.interlaced.set_active(False, emit=True)
        selected.assert_called_once_with(device, modes[0])
    finally:
        video.close()
        app.processEvents()


def test_game_live_pipeline(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path)
    settings = GameSettingsStore(paths.config_dir / "game.yaml")
    device = tmp_path / "uvc"
    device.touch()
    settings.save(GameSettings(device=str(device), fullscreen=True, vsr_enabled=True, width=1440, height=960))
    modes = [
        CaptureMode("YUYV", 720, 480, 60),
        CaptureMode("MJPG", 1280, 720, 60),
        CaptureMode("MJPG", 1280, 720, 30),
    ]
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
            self.frame = np.ones((height, width if fps != 30 else 640, 3), dtype=np.uint8)
            self.fourcc = cv2.VideoWriter_fourcc(*fourcc)
            self.fps = fps if fps != 30 else float("nan")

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
        assert window.live._fullscreen_button.isVisible()
        QTest.keyClick(window.live, Qt.Key.Key_F11)
        assert window.live.isFullScreen() and window.live._exit_hint.isVisible()
        QTest.keyClick(window.live, Qt.Key.Key_Escape)
        assert window.live.size().boundedTo(app.primaryScreen().availableGeometry().size()) == window.live.size()
        app.screenAdded.emit(app.primaryScreen())
        assert window.monitor.findChild(QComboBox).count() == len(app.screens()) + 1
        assert [window.sidebar.item(i).text() for i in range(4)] == ["Effects", "Video Input", "Model Setup", "Settings"]
        for index in range(4):
            window.sidebar.setCurrentRow(index)
            assert window.pages.currentIndex() == index and window.activate.isVisible()
        assert set(window.models.sdk_tabs) == {"vfx"}
        assert set(window.models.vfx_tab.cards_by_id) == {
            "vfx_video_superres",
            "vfx_frame_generation",
            "vfx_video_deinterlacing",
        }
        _wait_for(lambda: window.live._image.width() == 1440)
        assert opened[0].parameters == (1440, 960, 3, 1.0)
        assert "Active USB capture · YUYV · 720×480 · 60 FPS" == window.video_input.parameters.text()
        assert window.video_input.pixel_format.get_value() == "YUYV"
        assert window.video_input.resolution.get_value() == QSize(720, 480)
        assert window.video_input.rate.get_value() == 60
        stages = window.settings.stages
        window.video_input.interlaced.set_active(True, emit=True)
        assert window.settings.stages == stages
        window.video_input.interlaced.set_active(False, emit=True)
        window.video_input.aspect.set_value("16:9", emit=True)
        window.video_input.framing.set_value("Fill", emit=True)
        assert (window.live._aspect, window.live._mode) == (16 / 9, "Fill")
        window.video_input.aspect.set_value("Auto", emit=True)
        window.video_input.framing.set_value("Fit", emit=True)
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

        # Record the live source with the split visible. Neither VSR nor the white divider may be encoded.
        assert not window.settings.split_enabled
        window._update_settings(split_enabled=True)
        assert window.live._before is not None
        window.hold_before.pressed.emit()
        assert window.live._before is None
        window.hold_before.released.emit()
        window.activate.click()
        assert window.live._before is None
        window.activate.click()
        _wait_for(lambda: window.live._before is not None)
        window.record.click()
        _wait_for(lambda: window.recording_status.text() == "Recording original video")
        QTest.qWait(240)
        window.record.click()
        root = paths.samples_dir / "game"
        _wait_for(lambda: window.recording_status.text().startswith("Saved Game sample"))
        (sample,) = list_samples(root)
        assert not list(paths.samples_dir.glob("*.mkv"))
        metadata = json.loads(sample.with_name("metadata.json").read_text())
        assert [metadata[key] for key in ("width", "height", "fps", "format", "input_aspect_ratio")] == [
            720, 480, 60, "YUYV", 1.5,
        ]
        assert metadata["timestamp"].endswith("+00:00")
        with av.open(str(sample)) as clip:
            assert not clip.streams.audio
            frames = list(clip.decode(video=0))
            assert len(frames) > 2
            assert np.max(frames[0].to_ndarray(format="bgr24")) < 8
        window.video_input.source.set_value(str(sample), emit=True)
        _wait_for(lambda: window.live._before is not None and window.video_input.status.text() == "Game sample loop active")
        assert window.live._image.width() == 1440 and not window.record.isEnabled()
        _wait_for(lambda: window.pipeline._clip_generation > 0)
        window.video_input.source.set_value("", emit=True)
        _wait_for(lambda: window.video_input.status.text() == "Signal active")

        card = window.effects.cards["vsr"]
        card.target_width.setValue(1920)
        card.target_height.setValue(1080)
        card.strength.set_value(40, emit=True)
        window.video_input.pixel_format.set_value("MJPG", emit=True)
        _wait_for(lambda: (
            window.live._image.width() == 1920
            and window.video_input.parameters.text() == "Active USB capture · MJPG · 1280×720 · 60 FPS"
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
        window.video_input.rate.set_value(30, emit=True)
        _wait_for(lambda: window.video_input.parameters.text() == "Active USB capture · MJPG · 640×720 · FPS unknown")
        assert "differs in resolution." in window.video_input.negotiation.text()
        assert "HDMI / console · scan type, aspect ratio and source FPS unknown." in window.video_input.negotiation.text()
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
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_game_split_framing_and_mouse():
    app = QApplication.instance() or QApplication([])
    live = LiveWindow()
    live.resize(160, 90)
    try:
        # Different resolutions and aspect ratios, with a matching horizontal feature.
        before = np.zeros((90, 120, 3), dtype=np.uint8)
        after = np.zeros((180, 320, 3), dtype=np.uint8)
        before[45:, :, 2] = 255
        after[90:, :, 0] = 255
        live.show()
        for mode in ("Fit", "Fill", "Stretch"):
            live.present(after, 4 / 3, mode, "", before=before)
            app.processEvents()
            image = live.grab().toImage()
            assert image.pixelColor(35, 38).red() == image.pixelColor(125, 38).blue() == 0
            assert image.pixelColor(35, 52).red() == image.pixelColor(125, 52).blue() == 255
            assert image.pixelColor(80, 52).green() == 255
        QTest.mousePress(live, Qt.MouseButton.LeftButton, pos=QPoint(80, 52))
        QTest.mouseMove(live, QPoint(112, 52))
        QTest.mouseRelease(live, Qt.MouseButton.LeftButton, pos=QPoint(112, 52))
        assert live.grab().toImage().pixelColor(100, 52).red() == 255
        assert live.grab().toImage().pixelColor(112, 52).green() == 255
        live.present(after, 4 / 3, "Stretch", "")
        assert live.grab().toImage().pixelColor(112, 52).blue() == 255
        assert live.grab().toImage().pixelColor(112, 52).green() == 0
    finally:
        live.close()
        live.deleteLater()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_game_recording_with_silent_capture_audio(tmp_path, monkeypatch):
    class Silence:
        def __init__(self, source):
            assert source.name == "silent-capture" and source.index == 21
            self.blocks = queue.Queue()
            self.stop = Event()

        def __enter__(self):
            def feed():
                while not self.stop.is_set():
                    self.blocks.put(AudioBlock(monotonic_ns() - 20_000_000, bytes(1920)))
                    self.stop.wait(0.02)

            self.thread = Thread(target=feed)
            self.thread.start()
            return self

        def check(self, **kwargs):
            pass

        def __exit__(self, *_args):
            self.stop.set()
            self.thread.join()

    @contextmanager
    def capture(tap):
        def feed():
            for _ in range(12):
                if not tap.push(np.zeros((48, 64, 3), np.uint8), monotonic_ns(), 50):
                    return
                if tap.stopped.wait(0.02):
                    return
            stop.set()

        thread = Thread(target=feed)
        thread.start()
        try:
            yield
        finally:
            tap.stopped.set()
            thread.join()

    monkeypatch.setattr("frame_forge.pipeline.av_sample.PulseSampleMicrophone", Silence)
    monkeypatch.setattr("frame_forge.game.samples.list_sources", lambda: (
        AudioSource("silent-capture", "Silence", None, 21),
    ))
    stop = Event()
    path = record_game_sample(
        tmp_path, CaptureMode("YUYV", 64, 48, 50), 4 / 3,
        AudioRequest(source="silent-capture", enabled=True, muted=True), capture, stop,
    )
    with av.open(str(path)) as clip:
        assert len(clip.streams.video) == len(clip.streams.audio) == 1
        blocks = list(clip.decode(audio=0))
        assert sum(block.samples for block in blocks) >= 9000
        assert all(not block.to_ndarray().any() for block in blocks)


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
        editor.setParent(window)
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
        editor.setParent(window)
        strength = editor.cards["denoise"].findChild(ForgeSliderRow)
        assert strength.get_value() == 100
        strength.set_value(50, emit=True)
        assert editor.stages[0].values["strength"] == 0.5
        app.processEvents()
    finally:
        window.close()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)



def test_crop_editor_uses_uncropped_stage_input(tmp_path, monkeypatch):
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(local_dir_override=tmp_path)
    store = GameSettingsStore(paths.config_dir / "game.yaml")
    stages = (
        Stage("vsr", params={"quality": 0, "width": 320, "height": 240}),
        Stage("crop", enabled=False),
    )
    store.save(GameSettings(effects=stages, framing="Fit"))
    monkeypatch.setattr("frame_forge.ui.game.input.list_capture_cameras", lambda _: [])
    audio = Mock()
    audio.snapshot.return_value = (), "Audio off"
    monkeypatch.setattr("frame_forge.ui.game.control.CaptureAudio", lambda: audio)
    window = ControlWindow(RuntimeConfig(paths))
    try:
        window.show_windows()
        crop = window.effects.cards["crop"]
        crop.set_expanded(True)
        frame = np.zeros((120, 160, 3), dtype=np.uint8)
        frame[12:-12, 9:-9] = 192
        window.pipeline._publish_frame(frame, "YUYV", 60, 0, "Signal active")
        _wait_for(lambda: crop.preview.current_frame is not None)
        assert crop.preview.current_frame.shape == (240, 320, 3)
        crop.detect.click()
        detected = crop.margins.copy()
        assert all(value > 12 for value in detected.values())
        assert not window.settings.stages[1].enabled

        crop.set_active(True, emit=True)
        crop.boxes["left"].setValue(17)
        _wait_for(lambda: window.pipeline.snapshot().processed is not None)
        assert window.pipeline.snapshot().crop_input.shape == (240, 320, 3)
        assert crop.preview.active_crop.x == 17
        assert window.pipeline.snapshot().processed.shape[1] == 320 - 17 - detected["right"]
        QTest.keyClick(crop.preview, Qt.Key.Key_Right)
        assert crop.boxes["left"].value() == 18

        window.pipeline._publish_frame(np.zeros_like(frame), "YUYV", 60, 0, "Signal active", new_clip=True)
        _wait_for(lambda: crop.preview.current_frame is not None and not np.any(crop.preview.current_frame))
        before = store.load().stages[1].values
        crop.detect.click()
        assert "No clear black borders" in crop.status.text()
        assert store.load().stages[1].values == before
        next(button for button in crop.findChildren(QPushButton) if button.text() == "Reset Crop").click()
        _wait_for(lambda: window.pipeline.snapshot().processed is not None)
        assert crop.preview.active_crop.width == 320
        assert window.pipeline.snapshot().processed.shape[:2] == (240, 320)
        assert store.load().stages[1].values == {"left": 0, "top": 0, "right": 0, "bottom": 0}

        window.effects.move_stage("crop", -1)
        _wait_for(lambda: crop.preview.current_frame is not None and crop.preview.current_frame.shape == frame.shape)
    finally:
        window.close()
        app.sendPostedEvents(None, QEvent.Type.DeferredDelete)


def test_game_quality_names_preserve_saved_sdk_values():
    _app = QApplication.instance() or QApplication([])
    from frame_forge.ui.game.effects import GameSuperResolutionCard

    for quality, expected in ((4, "Ultra"), (17, "Medium"), (21, "Medium"), (23, "Ultra")):
        card = GameSuperResolutionCard(Stage.from_mapping({"kind": "vsr", "params": {"quality": quality}}))
        assert card.quality.get_value() == quality
        assert card.quality.findChild(QComboBox).currentText() == expected
        card.deleteLater()


def test_deinterlacing_card_is_independent_of_capture_filter(tmp_path, monkeypatch):
    from frame_forge.ui.widgets import ForgeChoiceRow

    app = QApplication.instance() or QApplication([])
    monkeypatch.setattr("frame_forge.ui.game.input.list_capture_cameras", lambda _: [])
    paths = resolve_paths(local_dir_override=tmp_path)
    store = GameSettingsStore(paths.config_dir / "game.yaml")
    window = ControlWindow(RuntimeConfig(paths))
    try:
        window.effects.add_stage("deinterlace")
        card = window.effects.cards["deinterlace"]
        assert not card.is_active()
        assert "Model Setup" in window._unavailable["deinterlace"]
        card.set_active(True, emit=True)
        assert window.effects.validation.text().startswith("Error")

        monkeypatch.setattr("frame_forge.ui.game.control.is_feature_installed", lambda *args: True)
        window._models_changed()
        window._input_mode = CaptureMode("YUYV", 720, 480, 30)
        mode, order = card.findChildren(ForgeChoiceRow)
        mode.set_value(0, emit=True)
        order.set_value(1, emit=True)
        assert window.effects.validation.text().startswith("Warning")
        assert "woven interlaced" in window.effects.validation.text()
        stage, = store.load().stages
        assert stage.enabled
        assert stage.values == {"mode": 0, "field_order": 1}

        window.video_input.interlaced.set_active(True, emit=True)
        assert store.load().stages == (stage,)
        assert card.is_active()
        window.effects.add_stage("vsr")
        window.effects.cards["vsr"].profile.set_value("Bicubic", emit=True)
        window.effects.move_stage("deinterlace", 1)
        assert "before Super Resolution" in window.effects.validation.text()
        app.processEvents()
    finally:
        window.close()
        QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
