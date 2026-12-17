"""Record a real MKV from timestamped synthetic video and microphone inputs."""

import queue
import threading
import time

import av
import numpy as np
import pytest

from frame_forge.config import RuntimeConfig, resolve_paths
from frame_forge.devices.sample_microphone import AudioBlock
from frame_forge.pipeline import PipelineController

FRAME_TIMES_MS = (0, 40, 85, 140, 180, 236, 280, 330, 380, 440, 495, 540, 600)
FLASHES_MS = (140, 495)


@pytest.fixture
def synthetic_inputs(monkeypatch):
    state = {"camera_failure": False, "microphone_failure": False}
    pcm = ((np.arange(28_800) % 512) - 256).astype("<i2")
    for timestamp in FLASHES_MS:
        pcm[timestamp * 48 : timestamp * 48 + 48] = 18_000

    class Microphone:
        def __init__(self, source):
            assert source == "synthetic-mic"
            self.blocks = queue.Queue()
            self.stop = threading.Event()

        def __enter__(self):
            state["origin"] = time.monotonic_ns() + 100_000_000
            self.blocks.put(AudioBlock(state["origin"] - 100_000_000, bytes(1920)))
            self.thread = threading.Thread(target=self._capture)
            self.thread.start()
            return self

        def _capture(self):
            for start in range(960, len(pcm), 960):
                timestamp = state["origin"] + start * 1_000_000_000 // 48_000
                deliver_at = (timestamp + 40_000_000) / 1e9
                if self.stop.wait(max(0, deliver_at - time.monotonic())):
                    return
                if state["microphone_failure"] and start >= 9600:
                    state["microphone_failed"] = True
                    return
                self.blocks.put(AudioBlock(timestamp, pcm[start : start + 960].tobytes()))

        def check(self, **kwargs):
            if state.get("microphone_failed"):
                raise RuntimeError("The recording microphone was disconnected or changed")

        def __exit__(self, *_args):
            self.stop.set()
            self.thread.join()

    class Camera:
        output_fps = 20

        def __init__(self, **kwargs):
            self.frames = iter(FRAME_TIMES_MS)

        def open(self):
            pass

        def read(self):
            timestamp = next(self.frames)
            self.capture_timestamp_ns = state["origin"] + timestamp * 1_000_000
            time.sleep(max(0, self.capture_timestamp_ns / 1e9 - time.monotonic()))
            if state["camera_failure"] and timestamp == 180:
                return None
            value = 250 if timestamp in FLASHES_MS else 25
            return np.full((48, 64, 3), value, dtype=np.uint8)

        def close(self):
            pass

    monkeypatch.setattr("frame_forge.pipeline.av_sample.PulseSampleMicrophone", Microphone)
    monkeypatch.setattr("frame_forge.pipeline.controller.LiveCameraSource", Camera)
    return state, pcm


def test_recording_preserves_camera_timestamps_and_lossless_pcm(tmp_path, synthetic_inputs):
    _state, pcm = synthetic_inputs
    paths = resolve_paths(tmp_path)
    paths.ensure_dirs()
    existing = paths.samples_dir / "sample.mkv"
    existing.write_bytes(b"existing sample")
    controller = PipelineController(RuntimeConfig(paths=paths, width=64, height=48, fps=20))
    try:
        path = controller.record_sample(0.6, microphone="synthetic-mic")
    finally:
        controller.shutdown()

    assert path == paths.samples_dir / "sample-2.mkv"
    assert existing.read_bytes() == b"existing sample"
    assert set(paths.samples_dir.iterdir()) == {existing, path}
    with av.open(str(path)) as clip:
        assert clip.metadata["creation_time"]
        video = clip.streams.video[0]
        assert video.codec_context.name == "h264"
        assert not video.codec_context.has_b_frames
        assert video.codec_context.pix_fmt == "yuv420p"
        assert [video.codec_context.width, video.codec_context.height] == [64, 48]
        frames = list(clip.decode(video))
        assert [frame.pts for frame in frames] == list(FRAME_TIMES_MS[:-1])
        flashes = [frame.pts for frame in frames if frame.to_ndarray(format="bgr24").mean() > 200]
        assert flashes == list(FLASHES_MS)

    with av.open(str(path)) as clip:
        audio = clip.streams.audio[0]
        codec = audio.codec_context
        assert (codec.name, codec.sample_rate, codec.channels) == ("flac", 48_000, 1)
        blocks = list(clip.decode(audio))
        assert blocks[0].pts == 20
        captured = np.concatenate([block.to_ndarray()[0] for block in blocks])
        np.testing.assert_array_equal(captured, pcm[960:])
        audio_flashes = np.flatnonzero(np.diff(captured > 10_000, prepend=False) & (captured > 10_000))
        assert list(audio_flashes // 48 + blocks[0].pts) == flashes


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        ("cancel", "Recording cancelled"),
        ("camera_failure", "Camera stopped delivering sample frames"),
        ("microphone_failure", "The recording microphone was disconnected"),
    ],
)
def test_incomplete_av_recordings_are_not_published(tmp_path, synthetic_inputs, failure, message):
    state, _pcm = synthetic_inputs
    state[failure] = True
    paths = resolve_paths(tmp_path)
    controller = PipelineController(RuntimeConfig(paths=paths, width=64, height=48, fps=20))
    cancel = threading.Event()
    try:
        with pytest.raises(RuntimeError, match=message):
            controller.record_sample(
                0.6, microphone="synthetic-mic", cancel=cancel,
                progress=(lambda percent: percent > 5 and cancel.set()) if failure == "cancel" else None,
            )
    finally:
        controller.shutdown()
    assert list(paths.samples_dir.iterdir()) == []
