"""Play the same synthetic MKV from the video library and AFX audio demo."""

import os
from fractions import Fraction
from time import monotonic
from unittest.mock import Mock

import av
import numpy as np
import pytest
from PySide6.QtCore import QTimer
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QInputDialog, QListWidget

from frame_forge.afx_demo import AfxDemoController, AfxDemoState
from frame_forge.afx_settings import AfxSettings
from frame_forge.afx_status import AfxDenoiserPaths, AfxDenoiserState, AfxDenoiserStatus
from frame_forge.config import RuntimeConfig, load_runtime_config, resolve_paths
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
    monkeypatch.setattr("frame_forge.ui.main_window.detect_afx_cleanup", Mock(return_value=readiness))
    studio_paths = AfxDenoiserPaths(tmp_path, tmp_path, tmp_path, tmp_path, tmp_path)
    studio_status = Mock(return_value=AfxDenoiserStatus(
        AfxDenoiserState.READY_ON_DISK, "Synthetic GPU", paths=studio_paths,
    ))
    monkeypatch.setattr("frame_forge.ui.main_window.detect_studio_voice", studio_status)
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
        window.show()
        window._afx_version.setCurrentIndex(window._afx_version.findData(2))
        window._afx_strength.setValue(60)
        expected = pcm.astype(np.float32) / np.float32(32_768)
        for rate in (16_000, 48_000):
            window._afx_rate.setCurrentIndex(window._afx_rate.findData(rate))
            for noise, room_echo in ((False, False), (True, True), (False, True), (True, False)):
                window._afx_noise_removal.setChecked(noise)
                window._afx_room_echo_removal.setChecked(room_echo)
                assert window._afx_version.isVisible() == (noise and not room_echo)
                assert window._afx_strength.isVisible() == noise
                if room_echo:
                    assert window._afx_cleanup_model.text() == ("Combined" if noise else "Dereverb")
                window._afx_start_button.click()
                wait_for_status("Demo completed")
                settings = modes[-1]
                assert (settings.sample_rate, settings.noise_removal, settings.room_echo_removal) == (
                    rate, noise, room_echo,
                )
                assert (settings.denoiser_version, settings.strength) == (2, 60)
                np.testing.assert_array_equal(
                    played[-1], expected if settings.bypass else expected * np.float32(0.5),
                )
            configured = window.settings_store.load().afx
            window._afx_demo_compare.setCurrentIndex(1)
            window._afx_start_button.click()
            wait_for_status("Demo completed")
            assert modes[-1].bypass and modes[-1].sample_rate == 48_000
            np.testing.assert_array_equal(played[-1], expected)
            assert window.settings_store.load().afx == configured
            assert window._afx_source_path.text() == str(sample)
            window._afx_demo_compare.setCurrentIndex(0)
            window._afx_start_button.click()
            wait_for_status("Demo completed")
            assert modes[-1] == configured
            np.testing.assert_array_equal(played[-1], expected * np.float32(0.5))
        assert window._afx_studio_voice.isEnabled()
        window._afx_studio_voice.click()
        assert window._afx_noise_removal.isChecked()
        assert window._afx_room_echo_removal.isEnabled()
        assert "Audio Cleanup runs before Studio Voice" in window._afx_studio_status.text()
        window._afx_mic_profile.setCurrentIndex(window._afx_mic_profile.findData(5))
        window._afx_start_button.click()
        wait_for_status("Demo completed")
        assert modes[-1].studio_voice and modes[-1].mic_profile == 5 and modes[-1].noise_removal
        assert window.settings_store.load().afx == modes[-1]
        window._afx_rate.setCurrentIndex(window._afx_rate.findData(16_000))
        assert window._afx_studio_card.isHidden()
        assert not window._settings.afx.studio_voice
        window._afx_rate.setCurrentIndex(window._afx_rate.findData(48_000))
        assert window._afx_studio_card.isVisible()
        assert not window._afx_studio_voice.isChecked()
        studio_status.return_value = AfxDenoiserStatus(
            AfxDenoiserState.READY_ON_DISK, "Synthetic GPU",
            paths=AfxDenoiserPaths(tmp_path, tmp_path, tmp_path, tmp_path),
        )
        window._refresh_audio_effects_status()
        assert not window._afx_mic_profile.model().item(6).isEnabled()
        window._afx_studio_voice.click()
        assert not window._afx_start_button.isEnabled()
        window._afx_mic_profile.setCurrentIndex(window._afx_mic_profile.findData(-1))
        assert window._afx_start_button.isEnabled()
        assert window.controller._sample_path == (sample,)
        assert not window.controller.is_active
        assert {path: path.read_bytes() for path in paths.samples_dir.iterdir()} == originals
    finally:
        window._afx_demo.stop()
        assert window._afx_demo.wait(5)
        window.close()
        app.processEvents()


@pytest.mark.skipif(
    os.environ.get("FRAME_FORGE_TEST_NATIVE_AFX") != "1", reason="requires local AFX SDK and CUDA GPU",
)
def test_native_cleanup_demo_keeps_library_sample_unchanged(tmp_path, monkeypatch):
    sample = tmp_path / "synthetic.mkv"
    rng = np.random.default_rng(42)
    time = np.arange(10_093) / 48_000
    pcm = (8_000 * np.sin(2 * np.pi * 220 * time) + rng.normal(0, 3_800, time.size)).astype(np.int16)
    _write_sample(sample, pcm)
    original = sample.read_bytes()
    reference = pcm.astype(np.float32) / np.float32(32_768)
    played = []

    def play(chunks, *, stop_event):
        played.append(np.concatenate(list(chunks)))
        return not stop_event.is_set()

    monkeypatch.setattr("frame_forge.afx_demo.play_afx_blocks", play)
    demo = AfxDemoController(load_runtime_config())
    try:
        for rate in (16_000, 48_000):
            for noise, room_echo in ((False, False), (True, False), (False, True), (True, True)):
                settings = AfxSettings(sample_rate=rate, noise_removal=noise, room_echo_removal=room_echo)
                assert demo.start(sample, settings=settings, library_sample=True)
                assert demo.wait(30)
                assert demo.status.state is AfxDemoState.COMPLETED, demo.status.error
                processed = played[-1]
                assert processed.shape == reference.shape
                assert np.isfinite(processed).all() and np.any(processed)
                assert np.array_equal(processed, reference) == settings.bypass
        studio_outputs = []
        for profile in (-1, 0, 1, 2, 3, 4, 5):
            settings = AfxSettings(studio_voice=True, mic_profile=profile)
            assert demo.start(sample, settings=settings, library_sample=True)
            assert demo.wait(30)
            assert demo.status.state is AfxDemoState.COMPLETED, demo.status.error
            processed = played[-1]
            assert processed.shape == reference.shape
            assert np.isfinite(processed).all() and np.any(processed)
            studio_outputs.append(processed)
        assert not np.array_equal(studio_outputs[0], reference)
        assert all(np.max(np.abs(output - studio_outputs[0])) > 1e-4 for output in studio_outputs[1:])
        for version, noise, room_echo in (
            (2, True, False), (1, True, False), (1, False, True), (1, True, True),
        ):
            settings = AfxSettings(
                denoiser_version=version, noise_removal=noise,
                room_echo_removal=room_echo, studio_voice=True,
            )
            assert demo.start(sample, settings=settings, library_sample=True)
            assert demo.wait(30)
            assert demo.status.state is AfxDemoState.COMPLETED, demo.status.error
            processed = played[-1]
            assert processed.shape == reference.shape
            assert np.isfinite(processed).all() and np.any(processed)
            assert np.max(np.abs(processed - studio_outputs[0])) > 1e-4
        assert sample.read_bytes() == original
    finally:
        demo.stop()
        assert demo.wait(30)
