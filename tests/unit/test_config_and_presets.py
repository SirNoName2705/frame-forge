"""Targeted unit tests for safety-critical V4L2 clamps, CropRect geometry, and Portable-First paths."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock

import pytest

from frame_forge.config import MAX_SAFE_FOCUS_ABSOLUTE, resolve_paths
from frame_forge.devices.mic_monitor import SpeakingGate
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
    assert safe.exposure_time_absolute == 5000


def test_crop_rect_enforces_bounds_and_even_yuyv_dimensions() -> None:
    crop = CropRect(enabled=True, x=1800, y=950, width=501, height=303)
    x, y, w, h = crop.clamp_to_frame(1920, 1080)
    assert w % 2 == 0 and h % 2 == 0
    assert x >= 0 and y >= 0
    assert x + w <= 1920 and y + h <= 1080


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
