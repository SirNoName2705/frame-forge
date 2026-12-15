"""Frame Generation checks for the live preview and V4L2 output."""

from __future__ import annotations

import os
import re
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import replace

import cv2
import numpy as np
import pytest

from frame_forge.config import RuntimeConfig
from frame_forge.effects.frame_generation import VideoFrameGeneration
from frame_forge.pipeline.controller import PipelineController
from frame_forge.pipeline.output_pacer import OutputFrame, OutputPacer
from frame_forge.presets import CropRect, EffectsSettings, Preset
from frame_forge.runtime_env import ensure_nvidia_runtime_env


@pytest.mark.parametrize("drop_late", [True, False])
def test_pacer_can_discard_late_synthetic_frames_without_discarding_the_original(drop_late: bool) -> None:
    pacer = OutputPacer()
    pacer.set_drop_late(drop_late)
    original = np.zeros((2, 2, 3), dtype=np.uint8)
    generated = (np.ones_like(original), np.full_like(original, 2))
    pacer.queue_pair(
        OutputFrame(original, original, original), generated, input_fps=30,
        captured_at=1.0, ready_at=1.02, generation=pacer.generation,
    )
    assert pacer.fps == 90
    frame, _ = pacer.take(1.2)
    assert frame.processed is original
    next_original = np.full_like(original, 3)
    pacer.queue_pair(
        OutputFrame(next_original, next_original, next_original), generated, input_fps=30,
        captured_at=1.2, ready_at=1.29, generation=pacer.generation,
    )
    if not drop_late:
        for expected in generated:
            frame, _ = pacer.take(1.3)
            assert frame.processed is expected
    frame, _ = pacer.take(1.3)
    assert frame.processed is next_original


def test_pacer_preserves_timely_interpolation_with_an_offset_output_clock() -> None:
    pacer = OutputPacer()
    original = np.zeros((2, 2, 3), dtype=np.uint8)
    generated = np.ones_like(original)
    pacer.queue_pair(
        OutputFrame(original, original, original), (generated,), input_fps=30,
        captured_at=1.0, ready_at=1.02, generation=pacer.generation,
    )
    frame, _ = pacer.take(1.039)
    assert frame.processed is original
    frame, _ = pacer.take(1.056)
    assert frame.processed is generated


def test_native_frame_generation_sample_loop() -> None:
    if os.environ.get("FRAME_FORGE_TEST_NATIVE_VFG") != "1":
        pytest.skip("Set FRAME_FORGE_TEST_NATIVE_VFG=1 with the local NVIDIA SDK, clips and idle loopback")
    subprocess.run([sys.executable, __file__], check=True, timeout=220)


def _assert_native_motion(engine: VideoFrameGeneration) -> None:
    previous = np.zeros((720, 1280, 3), dtype=np.uint8)
    cv2.circle(previous, (640, 360), 50, (25, 201, 255), -1)
    current = np.roll(previous, 16, axis=1)
    try:
        frames = engine.interpolate(previous, current, mode=1, multiplier=4)
        centers = [np.where(frame[:, :, 2] > 127)[1].mean() for frame in frames]
        np.testing.assert_allclose(centers, [644, 648, 652], atol=1)
    finally:
        engine.reset()


def _reported_rate(device: str) -> float:
    result = subprocess.run(
        ["v4l2-ctl", "-d", device, "--get-parm"], capture_output=True, text=True, check=True, timeout=5,
    )
    match = re.search(r"Frames per second:\s*([\d.]+)", result.stdout)
    assert match, result.stdout
    return float(match.group(1))


def _hardware_scenario() -> None:
    paths = ensure_nvidia_runtime_env()
    samples = tuple(sorted(paths.samples_dir.glob("*.mp4")))
    assert samples, "The local sample library is empty"
    hdri = next(iter(sorted(paths.environments_dir.glob("*_1k.hdr"))), None)
    if hdri is None:
        hdri = next(iter(sorted(paths.environments_dir.glob("*.hdr"))), None)
    assert hdri, "An HDRI is required for the native relighting check"
    config = RuntimeConfig(paths=paths, width=1920, height=1080, fps=30)
    assert VideoFrameGeneration(paths.nvidia_dir, config.gpu_id).available
    _assert_native_motion(VideoFrameGeneration(paths.nvidia_dir, config.gpu_id))

    solo = EffectsSettings(frame_generation_enabled=True)
    blur = replace(solo, frame_generation_multiplier=3, blur_enabled=True, blur_mode="bokeh")
    relight = replace(
        blur, frame_generation_multiplier=4, blur_mode="hdri", background_hdri=hdri.name,
        background_same_hdri=True, relight_hdr=hdri.name, relight_enabled=True,
    )
    vsr = replace(solo, vsr_enabled=True, vsr_quality=3)
    kaputt = replace(vsr, fault_sim_enabled=True, fault_sim_mode="heavy_pixelation")
    phases = [
        ("2×", solo), ("3× + blur", blur), ("4× + HDRI + relighting", relight),
        ("2× + VSR", vsr), ("Kaputt override", kaputt), ("2× + VSR restored", vsr),
    ]
    preset = Preset(crop=CropRect(enabled=True, x=320, y=180, width=1280, height=720), effects=solo)
    controller = PipelineController(config, initial_preset=preset)
    latest_generated = deque(maxlen=12)
    native_interpolate = controller._frame_generation.interpolate
    stats_lock = threading.Lock()
    preview_frames, generated_frames = 0, 0
    preview_shapes = set()

    def remember_generated(*args, **kwargs):
        frames = native_interpolate(*args, **kwargs)
        with stats_lock:
            latest_generated.extend(frames)
        return frames

    def preview(frame: np.ndarray) -> None:
        nonlocal preview_frames, generated_frames
        with stats_lock:
            preview_frames += 1
            generated_frames += any(frame is generated for generated in latest_generated)
            preview_shapes.add(frame.shape[:2])

    controller._frame_generation.interpolate = remember_generated
    controller.register_preview_callback(preview)

    reader_stop = threading.Event()
    reader_ready = threading.Event()
    consumer_frames = 0
    reader = cv2.VideoCapture()

    def read_loopback() -> None:
        nonlocal consumer_frames
        while not reader_stop.is_set():
            ok, frame = reader.read()
            if ok and frame is not None and frame.size:
                consumer_frames += 1
                reader_ready.set()

    worker = threading.Thread(target=read_loopback, daemon=True)
    try:
        controller.activate("sample_loop", samples)
        first_write_deadline = time.monotonic() + 10
        while not controller.get_metrics().frames_written:
            assert time.monotonic() < first_write_deadline, "Frame Forge did not start writing to loopback"
            time.sleep(0.02)
        assert reader.open(config.vcam_device, cv2.CAP_V4L2), "Could not open loopback as a consumer"
        reader.set(cv2.CAP_PROP_CONVERT_RGB, 0)
        worker.start()
        assert reader_ready.wait(5), "The loopback consumer did not receive any frames"
        assert controller.capabilities.vfx_blur_available
        assert controller.capabilities.relighting_available
        assert controller.capabilities.vsr_available

        for name, cfg in phases:
            controller.update_effects(cfg)
            rate = 30 if cfg.fault_sim_enabled else cfg.frame_generation_multiplier * 30
            deadline = time.monotonic() + 10
            while _reported_rate(config.vcam_device) != rate:
                assert time.monotonic() < deadline, f"{name} never advertised {rate} FPS"
                time.sleep(0.1)
            time.sleep(1)
            with stats_lock:
                preview_frames, generated_frames = 0, 0
                preview_shapes.clear()
            consumed_before = consumer_frames
            metrics_before = controller.get_metrics()
            now = time.monotonic()
            time.sleep(20)
            duration = time.monotonic() - now
            metrics = controller.get_metrics()
            consumed = consumer_frames - consumed_before
            with stats_lock:
                shown, synthesized, shapes = preview_frames, generated_frames, set(preview_shapes)
            capture = (metrics.frames_captured - metrics_before.frames_captured) / duration
            writes = (metrics.frames_written - metrics_before.frames_written) / duration
            print(
                f"{name}: {duration:.1f}s, input {capture:.1f}, preview {shown / duration:.1f}, "
                f"synthetic {synthesized}, V4L2 writer {writes:.1f}, consumer {consumed / duration:.1f}, "
                f"advertised {rate} FPS, preview sizes {shapes}", flush=True,
            )
            assert shown > 0 and consumed > 0 and writes > 0
            assert _reported_rate(config.vcam_device) == rate
            assert controller.is_active
            if cfg.fault_sim_enabled:
                assert synthesized == 0
                assert shapes == {(720, 1280)}
            else:
                assert synthesized > 0, f"{name} did not emit any synthetic frames"
                assert not controller.capabilities.frame_generation_bypassed
                assert shapes == ({(1080, 1920)} if cfg.vsr_enabled else {(720, 1280)})
            if cfg.blur_mode == "hdri":
                assert controller.capabilities.background_fallback is None
            if cfg.vsr_enabled and not cfg.fault_sim_enabled:
                assert metrics.vsr_fallback is None
    finally:
        reader_stop.set()
        if worker.is_alive():
            worker.join(timeout=3)
        reader.release()
        controller.shutdown()


if __name__ == "__main__":
    _hardware_scenario()
