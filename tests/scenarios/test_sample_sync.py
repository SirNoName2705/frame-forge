"""Measure synchronization at the video presentation and audio sink boundary."""

from fractions import Fraction
from time import monotonic, sleep
from unittest.mock import Mock

import av
import numpy as np
import pytest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from frame_forge.afx_demo import AfxDemoController, AfxDemoState
from frame_forge.afx_settings import AfxSettings
from frame_forge.config import RuntimeConfig, resolve_paths
from frame_forge.effects.afx_denoiser import AfxDenoiserSession
from frame_forge.pipeline import PipelineController
from frame_forge.pipeline.sources import SampleLoopSource
from frame_forge.presets import EffectsSettings, Preset, PresetStore
from frame_forge.ui.main_window import MainWindow

_RATE = 48_000


def write_marked_clip(path, *, frames=25, audio=True, ramp=False):
    with av.open(str(path), "w", format="matroska" if path.suffix == ".mkv" else "mp4") as clip:
        video = clip.add_stream("libx264", rate=25)
        video.codec_context.width = 64
        video.codec_context.height = 48
        video.codec_context.pix_fmt = "yuv420p"
        video.codec_context.max_b_frames = 0
        if audio:
            track = clip.add_stream("flac", rate=_RATE)
            track.codec_context.layout = "mono"
            track.codec_context.format = "s16"

        for i in range(frames):
            value = (255 if i in (5, 21) else 25) if audio else 110
            frame = av.VideoFrame.from_ndarray(np.full((48, 64, 3), value, np.uint8), format="bgr24")
            frame.pts = i
            frame.time_base = Fraction(1, 25)
            clip.mux(video.encode(frame))
        clip.mux(video.encode(None))

        if audio:
            lead = 3_840  # 80 ms, represented only as a PTS offset.
            pcm = np.zeros(frames * _RATE // 25 - lead, dtype=np.int16)
            if ramp:
                pcm[:] = np.linspace(3000, 25_000, pcm.size, dtype=np.int16)
            else:
                for mark in (0.20, 0.84):
                    offset = round(_RATE * mark) - lead
                    pcm[offset:offset + 240] = 15_000
            frame = av.AudioFrame.from_ndarray(pcm[None, :], format="s16", layout="mono")
            frame.sample_rate = _RATE
            frame.pts = lead
            frame.time_base = Fraction(1, _RATE)
            clip.mux(track.encode(frame))
            clip.mux(track.encode(None))


@pytest.mark.parametrize("vfg", [False, True])
def test_25fps_sample_stays_aligned_at_30fps_across_playlist_loops(tmp_path, monkeypatch, vfg):
    sample = tmp_path / "marked.mkv"
    silent = tmp_path / "silent.mkv"
    write_marked_clip(sample)
    write_marked_clip(silent, frames=10, audio=False)

    config = RuntimeConfig(resolve_paths(tmp_path), width=64, height=48, fps=30)
    controller = PipelineController(config, Preset(effects=EffectsSettings(frame_generation_enabled=vfg)))
    demo = AfxDemoController(config)
    audio_marks = []
    video_marks = []
    generated = []
    display_rates = []
    bright = False

    class DelayedAudio(AfxDenoiserSession):
        def __init__(self, config, settings):
            bypass = settings.bypass
            assert not bypass
            sleep(0.10)
            super().__init__(config, bypass=True)
            self.input_samples = 480

        def _run_block(self, block):
            sleep(0.001)
            return block * np.float32(0.5)

    def play(blocks, *, clock, stop_event):
        assert clock.video_ready.wait(3)
        epoch = monotonic() + 0.025
        clock.update_audio(epoch, 0)
        position = 0
        for samples in blocks:
            for index in np.flatnonzero(samples > 0.2)[:1]:
                audio_marks.append(epoch + (position + index) / _RATE)
            position += samples.size
            if stop_event.wait(max(0, epoch + position / _RATE - monotonic())):
                break

    def display(frame):
        nonlocal bright
        current = frame.mean() > 200
        if current and not bright:
            video_marks.append(monotonic())
        bright = current

    def interpolate(previous, current, *, mode, multiplier):
        sleep(0.008)
        assert not ((previous.mean() == 110) ^ (current.mean() == 110))
        generated.append(multiplier)
        return (previous.copy(),) * (multiplier - 1)

    def process(frame, *_, **__):
        sleep(0.012)
        return frame

    monkeypatch.setattr("frame_forge.afx_demo.AfxPipelineSession", DelayedAudio)
    monkeypatch.setattr("frame_forge.afx_demo.play_synchronized_blocks", play)
    monkeypatch.setattr(type(controller._frame_generation), "available", property(lambda _: True))
    monkeypatch.setattr(controller._frame_generation, "interpolate", interpolate)
    monkeypatch.setattr(controller.effect_chain, "process_with_settings", process)
    monkeypatch.setattr(controller.vcam_sink, "set_frame_rate", display_rates.append)
    controller.register_preview_callback(display)
    try:
        controller.start_preview("sample_loop", (sample, silent))
        link = controller.link_sample_audio(sample)
        assert link is not None
        assert demo.start(sample, bypass=False, library_sample=True, link=link)
        deadline = monotonic() + 8
        while min(len(video_marks), len(audio_marks)) < 6 and monotonic() < deadline:
            assert demo.status.state is AfxDemoState.RUNNING, demo.status
            sleep(0.005)

        assert min(len(video_marks), len(audio_marks)) >= 6
        offsets = (np.array(video_marks[:6]) - audio_marks[:6]) * 1000
        print(f"VFG={vfg}: offsets {offsets.round(2)} ms, drift {offsets[-1] - offsets[0]:.2f} ms")
        assert abs(offsets[0]) <= 40
        assert np.max(np.abs(offsets - offsets[0])) <= 40
        assert abs((video_marks[2] - video_marks[0]) - 1.4) <= 0.04
        assert abs((video_marks[4] - video_marks[2]) - 1.4) <= 0.04
        assert bool(generated) == vfg
        assert (60 if vfg else 30) in display_rates

        # A source change drops the previous audio session and resets video independently.
        controller.set_source("sample_loop", silent)
        assert demo.wait(1)
        assert demo.status.state is AfxDemoState.STOPPED
        assert controller.link_sample_audio(sample) is None
    finally:
        demo.stop()
        assert demo.wait(3)
        controller.shutdown()


def test_eye_contact_gate_switches_between_live_mic_and_original_sample(tmp_path, monkeypatch):
    sample = tmp_path / "voice.mkv"
    silent = tmp_path / "silent.mkv"
    write_marked_clip(sample, ramp=True)
    write_marked_clip(silent, frames=5, audio=False)
    effects = EffectsSettings(
        eye_contact_enabled=True, eye_contact_mic_gate=True, eye_contact_mic_ramp_ms=0,
    )
    config = RuntimeConfig(resolve_paths(tmp_path), width=64, height=48)
    controller = PipelineController(config, Preset(effects=effects))
    monitor = Mock()
    monkeypatch.setattr(controller, "_mic_monitor", monitor)
    controller.update_effects(effects)
    monitor.start.assert_called_once()
    controller._set_mic_level(-8)
    assert controller.get_metrics().mic_speaking

    class SilentAfx(AfxDenoiserSession):
        def __init__(self, config, settings):
            super().__init__(config, bypass=True)
            self.input_samples = 480

        def _run_block(self, block):
            return np.zeros_like(block)

    def play(blocks, **_):
        for _ in range(20):
            assert not np.any(next(blocks))

    monkeypatch.setattr("frame_forge.afx_demo.AfxPipelineSession", SilentAfx)
    monkeypatch.setattr("frame_forge.afx_demo.play_synchronized_blocks", play)
    controller.set_source("sample_loop", (sample, silent))
    monitor.stop.assert_called_once()
    controller._set_mic_level(-8)  # A late callback from the previous source.
    assert not controller.get_metrics().mic_speaking
    with controller._state_lock:
        link = controller._link_sample_audio_unlocked(None)
    assert link is not None
    AfxDemoController(config)._play_linked(link, processing=AfxSettings(noise_removal=True))
    source = SampleLoopSource(link.playlist, realtime=False)
    source.open()
    try:
        while source.clip_time < 0.4:
            assert source.read() is not None
        assert controller._eye_gate_alpha(effects, source, link) > 0
        controller.sample_transport.muted.set()
        assert controller._eye_gate_alpha(effects, source, link) > 0
        controller.set_sample_paused(True)
        assert not controller.get_metrics().mic_speaking
        assert controller._eye_gate_alpha(effects, source, link) == 0
        controller.set_sample_paused(False)
        assert controller._eye_gate_alpha(effects, source, link) > 0
        while source.sample_path != silent:
            assert source.read() is not None
        assert controller._eye_gate_alpha(effects, source, link) == 0
        controller.set_source("camera")
        assert monitor.start.call_count == 2
        assert not controller.get_metrics().mic_speaking
        controller._set_mic_level(-8)
        assert controller.get_metrics().mic_speaking
    finally:
        source.close()
        controller.shutdown()


def test_preview_sample_audio_transport(tmp_path, monkeypatch):
    monkeypatch.setattr("frame_forge.ui.i18n._language", "en")
    monkeypatch.setattr("frame_forge.ui.main_window.list_capture_cameras", Mock(return_value=[]))
    monkeypatch.setattr("frame_forge.ui.main_window.list_easyeffects_presets", lambda: ([], []))
    monkeypatch.setattr("frame_forge.ui.main_window.list_pipewire_devices", lambda: ([], []))
    monkeypatch.setattr("frame_forge.ui.models_setup.cuda_device", lambda *_: ("", None))
    modes = []
    written = []

    class SyntheticAfx(AfxDenoiserSession):
        def __init__(self, config, settings):
            bypass = settings.bypass
            modes.append(bypass)
            super().__init__(config, bypass=True)
            if not bypass:
                self.input_samples = 480

        def _run_block(self, block):
            return block * np.float32(0.5)

    def write(_stream, pcm, _size, _error):
        sleep(0.010)
        written.append(float(np.frombuffer(pcm, "<f4").mean()))
        return 0

    pulse = Mock()
    pulse.pa_simple_new.return_value = object()
    pulse.pa_simple_write.side_effect = write
    pulse.pa_simple_get_latency.return_value = 10_000
    monkeypatch.setattr("frame_forge.afx_demo.AfxPipelineSession", SyntheticAfx)
    monkeypatch.setattr("frame_forge.afx_sync_output._load_pulse", lambda: (pulse, Mock()))

    def wait_until(predicate):
        deadline = monotonic() + 4
        while not predicate() and monotonic() < deadline:
            QTest.qWait(8)
        assert predicate()

    app = QApplication.instance() or QApplication([])
    paths = resolve_paths(tmp_path)
    paths.ensure_dirs()
    sample = paths.samples_dir / "audio.mkv"
    silent = paths.samples_dir / "silent.mkv"
    legacy = paths.samples_dir / "legacy.mp4"
    write_marked_clip(sample, ramp=True)
    write_marked_clip(silent, frames=5, audio=False)
    write_marked_clip(legacy, frames=5, audio=False)
    window = MainWindow(
        RuntimeConfig(paths, camera_device="/dev/nonexistent", width=64, height=48),
        PresetStore(paths.presets_dir),
        Preset(effects=EffectsSettings(eye_contact_enabled=True, eye_contact_mic_gate=True)),
        initial_source="sample_loop",
        initial_sample_path=sample,
    )
    try:
        window._timer.stop()
        assert window.sample_pause_button.isEnabled() and window.sample_mute.isEnabled()
        assert not window.sample_mute.isChecked()
        assert not window._afx_noise_removal.isChecked()
        wait_until(lambda: any(written))
        assert window.controller.get_metrics().mic_speaking
        link = window._preview_audio_link
        assert link is not None
        before_mute = written[-1]
        start = link.clock.position(monotonic())
        offset = len(written)
        window.sample_mute.click()
        wait_until(lambda: len(written) >= offset + 5 and link.clock.position(monotonic()) > start + 0.05)
        # A block already being submitted when the checkbox changed can finish.
        assert all(sample == 0 for sample in written[offset + 1:])
        assert window.controller.get_metrics().mic_speaking
        window.sample_mute.click()
        wait_until(lambda: written[-1] > before_mute)
        assert window._preview_audio_link is link and modes == [True]

        window.sample_pause_button.click()
        assert window.sample_pause_button.text() == "Resume"
        assert not window.controller.get_metrics().mic_speaking
        offset = len(written)
        wait_until(lambda: len(written) >= offset + 5)
        paused = link.clock.position(monotonic())
        _, frames = window.controller.frame_buffer.latest()
        offset = len(written)
        wait_until(lambda: len(written) >= offset + 5)
        assert link.clock.position(monotonic()) == pytest.approx(paused, abs=0.005)
        assert window.controller.frame_buffer.latest()[1] == frames
        assert all(sample == 0 for sample in written[offset:])
        window.sample_pause_button.click()
        wait_until(lambda: written[-1] > before_mute and link.clock.position(monotonic()) > paused + 0.015)
        assert window._preview_audio_link is link and modes == [True]

        window._afx_noise_removal.setChecked(True)
        wait_until(lambda: modes == [True, False] and written[-1] > 0)
        assert window._preview_audio_link is not link
        processed_link = window._preview_audio_link
        window._sample_audio_compare.setCurrentIndex(1)
        wait_until(lambda: modes == [True, False, True])
        assert processed_link.stop.is_set()
        assert window._preview_audio_link.playlist == (sample,)
        assert window._settings.afx.noise_removal
        window._sample_audio_compare.setCurrentIndex(0)
        wait_until(lambda: modes == [True, False, True, False])
        window._sample_paths = (silent, legacy)
        window._change_source()
        wait_until(lambda: window._preview_audio.status.state is AfxDemoState.COMPLETED)
        assert modes == [True, False, True, False]
        video_only = window._preview_audio_link
        assert video_only is not None
        _, frames = window.controller.frame_buffer.latest()
        wait_until(lambda: video_only.clock.position(monotonic()) > 0.5
                   and window.controller.frame_buffer.latest()[1] > frames + 10)
        window.sample_pause_button.click()
        position = video_only.clock.position(monotonic())
        QTest.qWait(60)
        assert video_only.clock.position(monotonic()) == pytest.approx(position, abs=0.005)
        window.sample_pause_button.click()
        wait_until(lambda: video_only.clock.position(monotonic()) > position + 0.04)
    finally:
        window.close()
        wait_until(lambda: window._audio_workers_stopped() and not window.controller.is_running)
        app.processEvents()
