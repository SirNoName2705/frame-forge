"""Measure synchronization at the video presentation and audio sink boundary."""

from fractions import Fraction
from time import monotonic, sleep

import av
import numpy as np
import pytest

from frame_forge.afx_demo import AfxDemoController, AfxDemoState
from frame_forge.config import RuntimeConfig, resolve_paths
from frame_forge.effects.afx_denoiser import AfxDenoiserSession
from frame_forge.pipeline import PipelineController
from frame_forge.presets import EffectsSettings, Preset

_RATE = 48_000


def write_marked_clip(path, *, frames=25, audio=True):
    with av.open(str(path), "w", format="matroska") as clip:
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
        def __init__(self, config, *, bypass):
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

    monkeypatch.setattr("frame_forge.afx_demo.AfxDenoiserSession", DelayedAudio)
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
        while len(video_marks) < 6 and monotonic() < deadline:
            assert demo.status.state is AfxDemoState.RUNNING, demo.status
            sleep(0.005)

        assert len(video_marks) == len(audio_marks) == 6
        offsets = (np.array(video_marks) - audio_marks) * 1000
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
