"""Play the same synthetic MKV from the video library and AFX audio demo."""

from fractions import Fraction
from time import monotonic
from unittest.mock import Mock

import av
import numpy as np
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog, QListWidget

from frame_forge.afx_status import AfxDenoiserState, AfxDenoiserStatus
from frame_forge.config import RuntimeConfig, resolve_paths
from frame_forge.effects.afx_denoiser import AfxDenoiserSession
from frame_forge.pipeline import PipelineController
from frame_forge.pipeline.sources import SampleLoopSource
from frame_forge.presets import Preset, PresetStore
from frame_forge.ui.main_window import MainWindow


def _write_sample(path, pcm=None):
    with av.open(str(path), mode="w", format="matroska") as clip:
        video = clip.add_stream("libx264", rate=30)
        video.codec_context.width = 64
        video.codec_context.height = 48
        video.codec_context.pix_fmt = "yuv420p"
        video.codec_context.max_b_frames = 0
        if pcm is not None:
            audio = clip.add_stream("flac", rate=48_000)
            audio.codec_context.layout = "mono"
            audio.codec_context.format = "s16"
        for index in range(8):
            frame = av.VideoFrame.from_ndarray(np.full((48, 64, 3), 100, np.uint8), format="bgr24")
            frame.pts = index
            frame.time_base = Fraction(1, 30)
            clip.mux(video.encode(frame))
        clip.mux(video.encode(None))
        if pcm is not None:
            frame = av.AudioFrame.from_ndarray(pcm[None, :], format="s16", layout="mono")
            frame.sample_rate = 48_000
            frame.pts = 0
            frame.time_base = Fraction(1, 48_000)
            clip.mux(audio.encode(frame))
            clip.mux(audio.encode(None))


def test_library_sample_is_independently_selectable_for_video_and_audio(tmp_path, monkeypatch):
    monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
    monkeypatch.setattr("frame_forge.ui.i18n._language", "en")
    monkeypatch.setattr("frame_forge.ui.main_window.list_capture_cameras", Mock(return_value=[]))
    monkeypatch.setattr("frame_forge.ui.main_window.list_easyeffects_presets", lambda: ([], []))
    monkeypatch.setattr("frame_forge.ui.main_window.list_pipewire_devices", lambda: ([], []))
    monkeypatch.setattr("frame_forge.ui.models_setup.cuda_device", lambda *_: ("", None))
    readiness = AfxDenoiserStatus(AfxDenoiserState.READY_ON_DISK, "Synthetic GPU")
    monkeypatch.setattr("frame_forge.ui.main_window.detect_afx_denoiser", Mock(return_value=readiness))
    monkeypatch.setattr(PipelineController, "start_preview", Mock())
    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(tmp_path)
    paths.ensure_dirs()
    window = MainWindow(
        RuntimeConfig(paths, camera_device="/dev/nonexistent"),
        PresetStore(paths.presets_dir),
        Preset(),
    )
    window._timer.stop()

    modes = []
    played = []

    class SyntheticAfx(AfxDenoiserSession):
        def __init__(self, config, settings):
            bypass = settings.bypass
            modes.append(settings)
            super().__init__(config, bypass=True)
            if not bypass:
                self.input_samples = 480

        def _run_block(self, block):
            return block * np.float32(0.5)

    def play(chunks, *, stop_event):
        played.append(np.concatenate(list(chunks)))
        return not stop_event.is_set()

    monkeypatch.setattr("frame_forge.afx_demo.AfxPipelineSession", SyntheticAfx)
    monkeypatch.setattr("frame_forge.afx_demo.play_afx_blocks", play)

    def select_video():
        dialog = app.activeModalWidget()
        dialog.findChild(QListWidget).item(0).setSelected(True)
        dialog.accept()

    def select_audio(name):
        def choose():
            dialog = app.activeModalWidget()
            assert isinstance(dialog, QInputDialog)
            dialog.setTextValue(name)
            dialog.accept()

        QTimer.singleShot(0, choose)
        window._afx_sample_button.click()
        assert window._afx_source_path.text() == str(paths.samples_dir / name)

    def wait_for_status(expected):
        deadline = monotonic() + 5
        while window._afx_run_label.text() != expected and monotonic() < deadline:
            QTest.qWait(20)
        assert window._afx_run_label.text() == expected

    try:
        window.tabs.setCurrentWidget(window._audio_effects_tab)
        window._afx_sample_button.click()
        assert window._afx_run_label.text() == "Sample folder is empty. Record a sample first."

        sample = paths.samples_dir / "recorded.mkv"
        silent = paths.samples_dir / "silent.mkv"
        pcm = np.arange(10_093, dtype=np.int16) * 3 - 15_000
        _write_sample(sample, pcm)
        _write_sample(silent)
        originals = {path: path.read_bytes() for path in (sample, silent)}

        QTimer.singleShot(0, select_video)
        window.samples_button.click()
        assert window.source_combo.currentData() == "sample_loop"
        assert window.controller._sample_path == (sample,)
        loop = SampleLoopSource((sample,), realtime=False)
        loop.open()
        try:
            assert abs(loop.read().mean() - 100) < 8
        finally:
            loop.close()

        select_audio(silent.name)
        window._afx_start_button.click()
        wait_for_status("Demo failed: This sample has no audio track. Record a sample with microphone audio.")
        assert modes == played == []
        assert window.controller._sample_path == (sample,)

        select_audio(sample.name)
        assert window._afx_run_label.text() == "Demo idle"
        window._afx_rate.setCurrentIndex(window._afx_rate.findData(16_000))
        for bypass in (True, False):
            window._afx_mode.setCurrentIndex(window._afx_mode.findData(bypass))
            if not bypass:
                window._afx_version.setCurrentIndex(window._afx_version.findData(2))
                window._afx_strength.setValue(60)
            window._afx_start_button.click()
            wait_for_status("Demo completed")

        expected = pcm.astype(np.float32) / np.float32(32_768)
        assert [settings.sample_rate for settings in modes] == [16_000, 16_000]
        assert [settings.bypass for settings in modes] == [True, False]
        assert [settings.denoiser_version for settings in modes] == [1, 2]
        assert [settings.strength for settings in modes] == [100, 60]
        np.testing.assert_array_equal(played[0], expected)
        np.testing.assert_array_equal(played[1], expected * np.float32(0.5))
        assert window.controller._sample_path == (sample,)
        assert not window.controller.is_active
        assert {path: path.read_bytes() for path in paths.samples_dir.iterdir()} == originals
    finally:
        window._afx_demo.stop()
        assert window._afx_demo.wait(5)
        window.close()
        app.processEvents()
