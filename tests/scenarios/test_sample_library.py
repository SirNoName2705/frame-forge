"""Sample recording and playback in an isolated portable library."""

import threading
import time

import cv2
import numpy as np
import pytest

from frame_forge.config import RuntimeConfig, resolve_paths
from frame_forge.pipeline import PipelineController
from frame_forge.pipeline import sources


def write_clip(path, value):
    recorder = sources.RawClipRecorder(path, 64, 48, 30, 3)
    for _ in range(3):
        recorder.push(np.full((48, 64, 3), value, np.uint8))
    return recorder.result()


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
    legacy = write_clip(paths.samples_dir / "sample.mp4", 40)
    original = legacy.read_bytes()
    monkeypatch.setattr(sources, "LiveCameraSource", SyntheticCamera)
    monkeypatch.setattr("frame_forge.pipeline.controller.LiveCameraSource", SyntheticCamera)
    controller = PipelineController(RuntimeConfig(paths=paths, width=64, height=48, fps=30))
    try:
        controller.start_preview("sample_loop", legacy)
        first = controller.record_sample(10)
        controller.set_source("camera")
        deadline = time.monotonic() + 3
        while not isinstance(controller._active_source, SyntheticCamera):
            assert time.monotonic() < deadline
            time.sleep(0.01)
        second = controller.record_sample(10)
        assert len({legacy, first, second}) == 3
        for path in (first, second):
            cap = cv2.VideoCapture(str(path))
            assert cap.get(cv2.CAP_PROP_FPS) == 30
            assert sum(1 for _ in iter(lambda: cap.read()[0], False)) == 300
            cap.release()
        saved = {p: p.read_bytes() for p in paths.samples_dir.iterdir()}
        cancel = threading.Event()
        with pytest.raises(RuntimeError, match="Incomplete recording"):
            controller.record_sample(10, cancel=cancel, progress=lambda pct: cancel.set())
        assert {p: p.read_bytes() for p in paths.samples_dir.iterdir()} == saved
        assert legacy.read_bytes() == original
    finally:
        controller.shutdown()
