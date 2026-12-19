"""End-to-end scenario tests for PipelineController, Pre-Crop, Effects, and /dev/video10 loopback."""

from __future__ import annotations

import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import Mock

import cv2
import numpy as np
import pytest

from frame_forge import app
from frame_forge.app_settings import AppSettings, AppSettingsStore
from frame_forge.config import RuntimeConfig, resolve_paths
from frame_forge.devices import audio_hooks
from frame_forge.pipeline import PipelineController
from frame_forge.presets import AudioHookSettings, CropRect, EffectsSettings, Preset, PresetStore


def _create_synthetic_sample_mp4(path: Path, border_bgr: tuple[int, int, int], center_bgr: tuple[int, int, int]) -> Path:
    """Create a 30-frame 1920x1080@30 MP4 with a distinct outer border and inner region."""
    w, h = 1920, 1080
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (w, h))
    assert writer.isOpened()
    frame = np.empty((h, w, 3), dtype=np.uint8)
    for idx in range(30):
        frame[:, :] = border_bgr
        frame[180:900, 320:1600] = center_bgr
        cv2.circle(frame, (960 + (idx % 10) * 4, 540), 90, (220, 220, 220), -1)
        writer.write(frame)
    writer.release()
    return path


def test_headless_legacy_audio_preset_does_not_contact_easyeffects(tmp_path, monkeypatch):
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    paths.ensure_dirs()
    preset = Preset(name="Legacy hooks", audio_hooks=AudioHookSettings(
        switch_easyeffects=True, easyeffects_input_preset="Mic",
        switch_default_devices=True, default_audio_source="Mic",
    ))
    PresetStore(paths.presets_dir).save(preset)
    AppSettingsStore(paths.config_dir / "app.yaml").save(AppSettings())
    monkeypatch.setattr(app, "load_runtime_config", lambda: RuntimeConfig(paths=paths))
    monkeypatch.setattr(app, "ensure_nvidia_runtime_env", Mock())
    monkeypatch.setattr(app, "preload_eye_contact_session", Mock())
    monkeypatch.setattr(app, "preload_vfx_studio_session", Mock())
    monkeypatch.setattr(app.signal, "signal", Mock())
    monkeypatch.setattr(PipelineController, "start_preview", Mock())
    monkeypatch.setattr(PipelineController, "update_v4l2", Mock())
    resolve_easyeffects = Mock(return_value=None)
    set_default_device = Mock(return_value=True)
    monkeypatch.setattr(audio_hooks, "resolve_easyeffects_cmd", resolve_easyeffects)
    monkeypatch.setattr(audio_hooks, "set_default_pipewire_device", set_default_device)

    assert app.main(["--headless", "--duration", "0", "--preset", preset.name]) == 0
    resolve_easyeffects.assert_not_called()
    set_default_device.assert_called_once_with("Mic", kind="source")


def test_stage1_precrop_and_zero_drop_hot_toggles(tmp_path: Path) -> None:
    """Verify Stage-1 Pre-Crop strips borders before effects, Kaputt 1-click recovery, and source hot-swap."""
    paths = resolve_paths(local_dir_override=tmp_path / "local")
    paths.ensure_dirs()

    # Sample A: pure RED outer border, pure GREEN inner crop region (320..1600, 180..900)
    clip_a = _create_synthetic_sample_mp4(
        paths.samples_dir / "clip_a.mp4",
        border_bgr=(0, 0, 255),
        center_bgr=(0, 200, 0),
    )
    # Sample B: pure BLUE center region
    clip_b = _create_synthetic_sample_mp4(
        paths.samples_dir / "clip_b.mp4",
        border_bgr=(0, 0, 255),
        center_bgr=(200, 0, 0),
    )

    cfg = RuntimeConfig(
        paths=paths,
        vcam_device="/dev/video10",
        gpu_id=0,
        width=1920,
        height=1080,
        fps=30,
    )
    initial_preset = Preset(
        name="Crop Check",
        crop=CropRect(enabled=True, x=320, y=180, width=1280, height=720),
        effects=EffectsSettings(eye_contact_enabled=False, blur_enabled=False, fault_sim_enabled=False),
    )

    use_vcam = Path("/dev/video10").exists()
    controller = PipelineController(config=cfg, initial_preset=initial_preset)
    vcam_reader: cv2.VideoCapture | None = None

    try:
        if use_vcam:
            controller.activate(source_mode="sample_loop", sample_path=clip_a)
        else:
            controller.start_preview(source_mode="sample_loop", sample_path=clip_a)

        # Wait until at least 5 frames have been captured and processed
        deadline = time.monotonic() + 4.0
        while controller.get_metrics().frames_captured < 5 and time.monotonic() < deadline:
            time.sleep(0.03)
        assert controller.get_metrics().frames_captured >= 5

        processed, _ = controller.frame_buffer.latest()
        assert processed.shape == (720, 1280, 3)
        # Red outer border (R=255, G=0) from outside crop MUST NOT leak into cropped output corners!
        corner_bgr = processed[10, 10]
        assert int(corner_bgr[1]) > 150 and int(corner_bgr[2]) < 50

        if use_vcam:
            # Open /dev/video10 as a consumer (like Zoom/Teams) and keep it open across all hot-swaps!
            time.sleep(0.15)
            vcam_reader = cv2.VideoCapture("/dev/video10", cv2.CAP_V4L2)
            assert vcam_reader.isOpened(), "Consumer failed to open /dev/video10"
            ok, vcam_frame = vcam_reader.read()
            assert ok and vcam_frame is not None
            assert vcam_frame.shape == (1080, 1920, 3)
            # Even at the top-left of the 1080p virtual cam output, red room border is absent!
            assert int(vcam_frame[10, 10, 1]) > 130 and int(vcam_frame[10, 10, 2]) < 60

        # Hot-toggle 'Kaputt' fault simulation ON in 0 ms
        controller.update_effects(
            EffectsSettings(fault_sim_enabled=True, fault_sim_intensity=0.95, fault_sim_fps_cap=5.0)
        )
        time.sleep(0.15)
        kaputt_frame, _ = controller.frame_buffer.latest()
        # Fault sim alters gain/noise across the uniform green corner
        assert not np.array_equal(kaputt_frame[10, 10], corner_bgr)

        # 1-click instant recovery: toggle 'Kaputt' OFF -> pristine green corner restored immediately
        controller.update_effects(EffectsSettings(fault_sim_enabled=False))
        time.sleep(0.12)
        recovered_frame, _ = controller.frame_buffer.latest()
        assert int(recovered_frame[10, 10, 1]) > 150 and int(recovered_frame[10, 10, 2]) < 50

        # Hot-swap input source to clip_b WITHOUT closing /dev/video10!
        controller.set_source("sample_loop", sample_path=clip_b)
        swap_deadline = time.monotonic() + 3.0
        saw_blue = False
        while time.monotonic() < swap_deadline:
            latest_f, _ = controller.frame_buffer.latest()
            if int(latest_f[10, 10, 0]) > 150 and int(latest_f[10, 10, 1]) < 50:
                saw_blue = True
                break
            time.sleep(0.03)
        assert saw_blue, "Source hot-swap to clip_b did not take effect"

        if vcam_reader is not None:
            # Drain 3 buffered frames and verify consumer still reads uninterrupted 1080p stream!
            for _ in range(4):
                ok, vcam_after = vcam_reader.read()
                assert ok and vcam_after is not None and vcam_after.shape == (1080, 1920, 3)
    finally:
        if vcam_reader is not None:
            vcam_reader.release()
        controller.shutdown()


def test_cli_headless_gpu_effects_boot_and_stream() -> None:
    """Verify full `frame-forge --headless` bootstrap loads local NVIDIA GPU effects when installed."""
    repo_root = Path(__file__).resolve().parents[2]
    sample_mp4 = repo_root / "local" / "samples" / "sample.mp4"
    vcam = Path("/dev/video10")
    if not sample_mp4.is_file() or not vcam.exists():
        pytest.skip("Local sample.mp4 or /dev/video10 not provisioned on this host")

    res = subprocess.run(
        [
            sys.executable,
            "-m",
            "frame_forge.app",
            "--headless",
            "--source",
            "sample_loop",
            "--preset",
            "Fancy Eyes",
            "--eye-alpha",
            "0.65",
            "--activate",
            "--duration",
            "1.2",
        ],
        cwd=repo_root,
        capture_output=True,
        text=True,
        timeout=20.0,
        check=False,
    )
    assert res.returncode == 0, res.stderr
    assert "Headless run finished:" in res.stderr
    if (repo_root / "local" / "nvidia" / "arsdk" / "lib" / "libnvARPoseLocal.so.1").is_file():
        assert "eye_sdk=True" in res.stderr
    if (repo_root / "local" / "nvidia" / "models" / "modnet_512x288_gpu0_fp16.engine").is_file():
        assert "blur_available=True" in res.stderr
