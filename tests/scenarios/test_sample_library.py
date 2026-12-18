"""Sample recording and playback in an isolated portable library."""

import threading
import time
from unittest.mock import Mock

import av
import cv2
import numpy as np
import pytest

from frame_forge.config import RuntimeConfig, resolve_paths
from frame_forge.devices.sample_microphone import Microphone
from frame_forge.pipeline import PipelineController, sources


def write_legacy_clip(path, value):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30, (64, 48))
    assert writer.isOpened()
    try:
        for _ in range(3):
            writer.write(np.full((48, 64, 3), value, np.uint8))
    finally:
        writer.release()
    return path


class SyntheticCamera:
    def __init__(self, **kwargs):
        pass

    def open(self):
        pass

    def read(self):
        time.sleep(0.002)
        return np.full((48, 64, 3), 175, np.uint8)

    def close(self):
        pass


def test_recordings_survive_collisions_and_cancellation(tmp_path, monkeypatch):
    paths = resolve_paths(tmp_path)
    paths.ensure_dirs()
    legacy = write_legacy_clip(paths.samples_dir / "sample.mp4", 40)
    original = legacy.read_bytes()
    monkeypatch.setattr(sources, "LiveCameraSource", SyntheticCamera)
    monkeypatch.setattr("frame_forge.pipeline.controller.LiveCameraSource", SyntheticCamera)
    open_microphone = Mock(side_effect=AssertionError("Video-only recording opened the microphone"))
    monkeypatch.setattr("frame_forge.pipeline.av_sample.PulseSampleMicrophone", open_microphone)
    controller = PipelineController(RuntimeConfig(paths=paths, width=64, height=48, fps=30))
    try:
        assert sources.default_sample_path(paths.samples_dir) == legacy
        controller.start_preview("sample_loop")
        deadline = time.monotonic() + 3
        while controller.get_metrics().frames_captured < 4:
            assert time.monotonic() < deadline
            time.sleep(0.01)
        before = controller.get_metrics().frames_captured
        first = controller.record_sample(10, filename="sample.mp4")
        assert first.name == "sample.mkv"
        assert sources.default_sample_path(paths.samples_dir) == first
        assert controller.get_metrics().frames_captured > before
        controller.set_source("camera")
        deadline = time.monotonic() + 3
        while not isinstance(controller._active_source, SyntheticCamera):
            assert time.monotonic() < deadline
            time.sleep(0.01)
        second = controller.record_sample(10)
        assert second.name == "sample-2.mkv"
        for path in (first, second):
            with av.open(str(path)) as clip:
                assert "matroska" in clip.format.name.split(",")
                assert len(clip.streams.video) == 1 and not clip.streams.audio
            cap = cv2.VideoCapture(str(path))
            assert cap.get(cv2.CAP_PROP_FPS) == 30
            decoded = 0
            while cap.read()[0]:
                decoded += 1
            assert decoded == 300
            cap.release()
        saved = {p: p.read_bytes() for p in paths.samples_dir.iterdir()}
        cancel = threading.Event()
        with pytest.raises(RuntimeError, match="Incomplete recording"):
            controller.record_sample(10, cancel=cancel, progress=lambda pct: cancel.set())
        assert {p: p.read_bytes() for p in paths.samples_dir.iterdir()} == saved
        assert legacy.read_bytes() == original
        open_microphone.assert_not_called()
    finally:
        controller.shutdown()


@pytest.mark.parametrize("selection", [(1,), (0, 2), (0, 1, 2)])
def test_playlist_order_and_wrap(tmp_path, selection, monkeypatch):
    values = (45, 120, 200)
    paths = [write_legacy_clip(tmp_path / f"{i}.mp4", value) for i, value in enumerate(values)]
    log = Mock()
    monkeypatch.setattr(sources, "log", log)
    loop = sources.SampleLoopSource(tuple(paths[i] for i in selection), realtime=False)
    loop.open()
    try:
        for i in selection * 2:
            for _ in range(3):
                assert abs(loop.read().mean() - values[i]) < 8
    finally:
        loop.close()
    assert [entry.args[0].split()[0] for entry in log.info.call_args_list] == ["Opened", "Closed"]
    if len(selection) > 1:
        assert [entry.args[0].split()[0] for entry in log.debug.call_args_list[:2]] == ["Closed", "Opened"]


def test_gui_sample_controls(tmp_path, monkeypatch):
    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication, QDialogButtonBox, QListWidget, QPushButton

    from frame_forge.presets import Preset, PresetStore
    from frame_forge.ui.main_window import MainWindow

    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr(sources, "LiveCameraSource", SyntheticCamera)
    monkeypatch.setattr("frame_forge.pipeline.controller.LiveCameraSource", SyntheticCamera)
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(tmp_path)
    paths.ensure_dirs()
    config = RuntimeConfig(paths=paths, camera_device="/dev/nonexistent", width=64, height=48)
    window = MainWindow(config, PresetStore(paths.presets_dir), Preset())
    try:
        window.source_combo.setCurrentIndex(1)
        assert "empty" in window.record_status.text()
        assert window.record_with_mic.isChecked()
        window.record_with_mic.setChecked(False)
        assert window.record_duration_combo.currentData() == 10
        window.record_duration_combo.setCurrentIndex(window.record_duration_combo.findData(20))
        window.record_button.click()
        window.record_button.click()
        assert window.record_status.text() == "Recording… 0%"
        def await_result():
            deadline = time.monotonic() + 5
            while not window.record_button.isEnabled():
                assert time.monotonic() < deadline
                app.processEvents()
                time.sleep(0.01)
        await_result()
        silent_sample = paths.samples_dir / "sample.mkv"
        assert window.record_status.text() == f"Saved: {silent_sample}"
        assert cv2.VideoCapture(str(silent_sample)).get(cv2.CAP_PROP_FRAME_COUNT) == 20 * config.fps
        for name, value in (("b.mp4", 80), ("a.mp4", 30)):
            write_legacy_clip(paths.samples_dir / name, value)
        def choose():
            dialog = app.activeModalWidget()
            clips = dialog.findChild(QListWidget)
            clips.item(0).setSelected(True)
            clips.item(2).setSelected(True)
            dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok).click()
        QTimer.singleShot(0, choose)
        window.samples_button.click()
        assert window.source_combo.currentData() == "sample_loop"
        assert [p.name for p in window.controller._sample_path] == ["a.mp4", "sample.mkv"]
        def choose_all():
            dialog = app.activeModalWidget()
            next(b for b in dialog.findChildren(QPushButton) if b.text() == "Select all").click()
            dialog.findChild(QDialogButtonBox).button(QDialogButtonBox.StandardButton.Ok).click()

        QTimer.singleShot(0, choose_all)
        window.samples_button.click()
        assert [p.name for p in window.controller._sample_path] == ["a.mp4", "b.mp4", "sample.mkv"]

        def fail(**kwargs):
            raise RuntimeError("Camera unavailable")
        monkeypatch.setattr(sources, "LiveCameraSource", fail)
        window.record_button.click()
        await_result()
        assert "Recording failed: Camera unavailable" == window.record_status.text()

        microphones = [Microphone("mic-a", "Microphone A", 1), Microphone("mic-b", "Microphone B", 2)]
        monkeypatch.setattr("frame_forge.ui.main_window.list_sample_microphones", lambda: microphones)
        window._refresh_audio_choices()
        capture = Mock(side_effect=RuntimeError("Microphone disappeared"))
        monkeypatch.setattr(window.controller, "record_sample", capture)
        window.record_with_mic.setChecked(True)
        window.record_button.click()
        await_result()
        assert capture.call_args.kwargs["microphone"] == ""
        capture.reset_mock()

        window.microphone_source.setCurrentIndex(window.microphone_source.findData("mic-b"))
        assert window.settings_store.load().microphone_source == "mic-b"
        assert window.controller._mic_monitor.target_source == "mic-b"

        microphones[:] = [Microphone("mic-pro", "Microphone Pro", 3)]
        window._refresh_audio_choices()
        assert window.microphone_source.findData("mic-pro") >= 0
        assert window.microphone_source.currentData() == "mic-b"
        assert window.microphone_source.currentText() == "mic-b (unavailable)"
        assert window.settings_store.load().microphone_source == "mic-b"

        window.record_button.click()
        assert window.record_cancel_button.isVisibleTo(window)
        await_result()
        capture.assert_called_once()
        assert capture.call_args.kwargs["microphone"] == "mic-b"
        assert capture.call_args.kwargs["duration_seconds"] == 20
        assert not window.record_cancel_button.isVisibleTo(window)
        assert window.record_status.text() == "Recording failed: Microphone disappeared"
    finally:
        window.close()
