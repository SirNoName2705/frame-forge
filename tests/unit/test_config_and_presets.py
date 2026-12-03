"""Targeted unit tests for safety-critical V4L2 clamps, CropRect geometry, and Portable-First paths."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock

import numpy as np
import pytest

from frame_forge.config import MAX_SAFE_FOCUS_ABSOLUTE, resolve_paths
from frame_forge.devices.mic_monitor import SpeakingGate
from frame_forge.devices.v4l2 import VirtualCameraSink
from frame_forge.pipeline.sources import LiveCameraSource
from frame_forge.presets import (
    AudioHookSettings,
    CropRect,
    EffectsSettings,
    Preset,
    PresetStore,
    V4L2Settings,
)


def test_v4l2_focus_safety_clamp_prevents_usb_overcurrent() -> None:
    """Terra focus_absolute must never exceed 850 even if preset/user requests 1023."""
    unsafe = V4L2Settings(focus_automatic_continuous=0, focus_absolute=1023, exposure_time_absolute=99999)
    safe = unsafe.sanitized()
    assert safe.focus_absolute == MAX_SAFE_FOCUS_ABSOLUTE == 850
    assert safe.exposure_time_absolute == 99999  # The device supplies its exposure range.


def test_crop_rect_enforces_bounds_and_even_yuyv_dimensions() -> None:
    crop = CropRect(enabled=True, x=1800, y=950, width=501, height=303)
    x, y, w, h = crop.clamp_to_frame(1920, 1080)
    assert w % 2 == 0 and h % 2 == 0
    assert w * 9 == h * 16
    assert x >= 0 and y >= 0
    assert x + w <= 1920 and y + h <= 1080


def test_legacy_free_crop_keeps_its_framing_on_reload():
    raw = {"crop": {"enabled": True, "width": 1368, "height": 1080}}
    preset = Preset.from_dict(raw)
    restored = Preset.from_dict(preset.to_dict())
    assert not restored.crop.lock_aspect
    assert restored.crop.clamp_to_frame(1920, 1080) == (0, 0, 1368, 1080)
    assert Preset.from_dict({}).crop.lock_aspect


@pytest.mark.parametrize(("shape", "content"), [
    ((8, 8), (4, 0, 12, 8)), ((4, 16), (0, 2, 16, 6)), ((4, 8), (0, 0, 16, 8)),
])
def test_virtual_camera_keeps_centered_proportions(tmp_path, shape, content):
    sink = VirtualCameraSink(width=16, height=8)
    frame = np.full((*shape, 3), 255, dtype=np.uint8)
    with (tmp_path / "vcam").open("w+b") as output:
        sink._fd = output.fileno()
        assert sink.write_frame(frame)
        output.seek(0)
        luma = np.frombuffer(output.read(), dtype=np.uint8).reshape(8, 16, 2)[:, :, 0]
    expected = np.zeros((8, 16), dtype=np.uint8)
    x0, y0, x1, y1 = content
    expected[y0:y1, x0:x1] = 255
    np.testing.assert_array_equal(luma, expected)


def test_preset_store_yaml_roundtrip_and_alpha_bounds(tmp_path: Path) -> None:
    store = PresetStore(tmp_path / "presets")
    preset = Preset(
        name="Interview Mic Gate",
        v4l2=V4L2Settings(focus_absolute=999, white_balance_temperature=3400),
        crop=CropRect(enabled=True, x=160, y=90, width=1600, height=900),
        effects=EffectsSettings(
            eye_contact_enabled=True,
            eye_contact_alpha=1.5,  # clamped to 1.0
            eye_contact_lookaway=False,
            blur_enabled=True,
            blur_strength=0.72,
        ),
        audio_hooks=AudioHookSettings(
            switch_easyeffects=True,
            easyeffects_input_preset="STT_clean_input",
            easyeffects_output_preset="Output_safe",
        ),
    )
    saved_path = store.save(preset)
    assert saved_path.name == "interview-mic-gate.yaml"

    loaded = store.load("Interview Mic Gate")
    assert loaded.v4l2.focus_absolute == 850
    assert loaded.effects.eye_contact_alpha == 1.0
    assert loaded.effects.eye_contact_lookaway is False
    assert loaded.crop.width == 1600
    assert loaded.audio_hooks.easyeffects_input_preset == "STT_clean_input"


def test_portable_first_local_dir_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    custom_local = tmp_path / "portable_data"
    monkeypatch.setenv("FRAME_FORGE_LOCAL_DIR", str(custom_local))
    paths = resolve_paths()
    assert paths.local_dir == custom_local.resolve()
    assert paths.presets_dir == (custom_local / "presets").resolve()
    assert paths.nvidia_dir == (custom_local / "nvidia").resolve()
    assert paths.samples_dir == (custom_local / "samples").resolve()


def test_speaking_gate_holds_then_ramps_down() -> None:
    gate = SpeakingGate()
    alpha, speaking = gate.update(-20.0, 1.0, -38.0, 2000, 200, 0.8)
    assert speaking and alpha == 0.0
    alpha, speaking = gate.update(-20.0, 1.1, -38.0, 2000, 200, 0.8)
    assert speaking and alpha == pytest.approx(0.4)
    alpha, speaking = gate.update(-60.0, 1.2, -38.0, 2000, 200, 0.8)
    assert not speaking and alpha == pytest.approx(0.8)
    alpha, _ = gate.update(-60.0, 2.9, -38.0, 2000, 200, 0.8)
    assert alpha == pytest.approx(0.8)
    alpha, _ = gate.update(-60.0, 3.3, -38.0, 2000, 200, 0.8)
    assert alpha == pytest.approx(0.0)


def test_watchdog_releases_capture_on_first_failed_live_read(monkeypatch: pytest.MonkeyPatch) -> None:
    source = LiveCameraSource(device="/dev/video0", usb_watchdog_enabled=True)
    capture = Mock()
    capture.read.return_value = (False, None)
    source._cap = capture
    source._has_received_frame = True
    source._usb_identity = "1234:5678:serial"
    monkeypatch.setattr(source, "_resolve_same_usb_camera", lambda: None)

    assert source.read() is None
    capture.release.assert_called_once()
    assert source._cap is None


def test_camera_auto_discovery_and_explicit_path_preservation(monkeypatch: pytest.MonkeyPatch) -> None:
    from frame_forge.config import DEFAULT_CAMERA_BY_ID, DEFAULT_CAMERA_DEVICE
    from frame_forge.devices import v4l2

    assert DEFAULT_CAMERA_DEVICE == "auto"
    assert DEFAULT_CAMERA_BY_ID == "auto"

    fake_cams = [
        v4l2.CameraDeviceInfo(
            path="/dev/v4l/by-id/usb-Generic_HD_Webcam-video-index0",
            real_device="/dev/video2",
            name="Generic HD Webcam",
        )
    ]
    monkeypatch.setattr(v4l2, "list_capture_cameras", lambda exclude_devices=(): fake_cams)
    assert v4l2.resolve_camera_path("auto") == "/dev/v4l/by-id/usb-Generic_HD_Webcam-video-index0"
    assert v4l2.resolve_camera_path("") == "/dev/v4l/by-id/usb-Generic_HD_Webcam-video-index0"
    assert v4l2.resolve_camera_path("/dev/nonexistent") == "/dev/nonexistent"


def test_xdg_desktop_entry_template_and_installer_roundtrip(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    import os
    import shutil
    import subprocess

    from frame_forge.desktop_entry import install_desktop_entry, uninstall_desktop_entry

    repo_root = Path(__file__).resolve().parents[2]
    template_text = (repo_root / "data" / "frame-forge.desktop").read_text(encoding="utf-8")
    assert "/home/" not in template_text
    assert "StartupWMClass=frame-forge" in template_text

    xdg_data = tmp_path / "xdg_data"
    res = install_desktop_entry(xdg_data_home=xdg_data, portable_root=repo_root, refresh_caches=False)
    assert res.desktop_file == xdg_data / "applications" / "frame-forge.desktop"
    assert res.icon_file == xdg_data / "icons" / "hicolor" / "256x256" / "apps" / "frame-forge.png"
    assert res.desktop_file.is_file()
    assert res.icon_file.is_file() and res.icon_file.stat().st_size > 1024

    desktop_content = res.desktop_file.read_text(encoding="utf-8")
    assert "Name=Frame Forge" in desktop_content
    assert "Icon=frame-forge" in desktop_content
    assert "StartupWMClass=frame-forge" in desktop_content
    assert str(repo_root) in desktop_content

    validator = shutil.which("desktop-file-validate")
    if validator:
        chk = subprocess.run([validator, str(res.desktop_file)], capture_output=True, text=True, check=False)
        assert chk.returncode == 0, chk.stderr or chk.stdout

    removed = uninstall_desktop_entry(xdg_data_home=xdg_data, refresh_caches=False)
    assert len(removed) == 2
    assert not res.desktop_file.exists()
    assert not res.icon_file.exists()

    # Also test scripts/install_desktop.sh + --uninstall end-to-end with isolated XDG_DATA_HOME & logs
    script = repo_root / "scripts" / "install_desktop.sh"
    env = os.environ.copy()
    env["XDG_DATA_HOME"] = str(xdg_data)
    env["FRAME_FORGE_LOCAL_DIR"] = str(tmp_path / "local")
    env["FRAME_FORGE_LOGS_DIR"] = str(tmp_path / "logs")
    subprocess.run(["bash", str(script)], cwd=repo_root, env=env, check=True, capture_output=True, text=True)
    assert res.desktop_file.is_file()
    assert res.icon_file.is_file()
    subprocess.run(["bash", str(script), "--uninstall"], cwd=repo_root, env=env, check=True, capture_output=True, text=True)
    assert not res.desktop_file.exists()
    assert not res.icon_file.exists()


def test_missing_camera_retries_quietly_and_recovers(monkeypatch: pytest.MonkeyPatch) -> None:
    from frame_forge.devices import v4l2
    from frame_forge.pipeline import sources

    cameras = []
    monkeypatch.setattr(v4l2, "list_capture_cameras", lambda **kwargs: cameras)
    warning = Mock()
    monkeypatch.setattr(sources.log, "warning", warning)
    clock = Mock(monotonic=Mock(side_effect=range(100, 200)))
    monkeypatch.setattr(sources, "time", clock)
    source = LiveCameraSource()
    source.open()
    assert source.camera_missing and v4l2.resolve_camera_path("auto") is None
    for _ in range(10):
        assert source.read() is None
    warning.assert_called_once()
    cameras.append(v4l2.CameraDeviceInfo("/dev/video2", "/dev/video2", "USB camera"))
    monkeypatch.setattr(sources, "probe_v4l2_capture_free", lambda device: (True, device))
    capture = Mock()
    monkeypatch.setattr(sources.cv2, "VideoCapture", lambda *args: capture)
    monkeypatch.setattr(source.v4l2_controller, "apply_settings", Mock())
    source.read()
    assert source._cap is capture and not source.camera_missing
    warning.assert_called_once()
