"""Offline showcase exports using synthetic clips and isolated CPU-only runtime paths."""

import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import cv2
import numpy as np
import pytest

from frame_forge.presets import EffectsSettings, Preset, PresetStore

CLI = Path(__file__).resolve().parents[2] / "scripts/render_showcase_clips.py"


def clip(path):
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 8, (120, 80))
    assert writer.isOpened()
    for i in range(8):
        frame = np.full((80, 120, 3), (30 + 18 * i, 75, 120), np.uint8)
        frame[:, :24] = 220
        writer.write(frame)
    writer.release()
    return path


def frames(path):
    cap = cv2.VideoCapture(str(path))
    try:
        assert cap.isOpened()
        assert cap.get(cv2.CAP_PROP_FPS) == pytest.approx(8)
        result = []
        while True:
            ok, frame = cap.read()
            if not ok:
                return result
            result.append(frame)
    finally:
        cap.release()


def run_cli(tmp, *args, **env):
    return subprocess.run(
        [sys.executable, str(CLI), "--output-dir", str(tmp / "out"), *map(str, args)],
        env={**os.environ, "FRAME_FORGE_LOCAL_DIR": str(tmp / "runtime"), **env},
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )


@pytest.mark.parametrize("use_ffmpeg", [True, False])
def test_synchronized_exports(tmp_path, use_ffmpeg):
    if use_ffmpeg and not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg unavailable")
    source = clip(tmp_path / "source.mp4")
    result = run_cli(
        tmp_path,
        "--input",
        source,
        "--crop",
        "24,4,80,64",
        "--max-seconds",
        ".75",
        "--profile",
        "relight_glasshouse",
        "--sweep-webp",
        **({} if use_ffmpeg else {"PATH": str(tmp_path)}),
    )
    assert result.returncode == 0, result.stderr
    out = tmp_path / "out"
    (record,) = json.loads((out / "manifest.json").read_text())["renders"]
    assert record["frame_count"] == 6
    assert (record["width"], record["height"], record["fps"]) == (80, 64, 8)
    assert min(record["mean_ms_per_frame"], record["median_ms_per_frame"]) > 0
    assert record["image_tune_fallback"] and record["active_providers"] == {"image_tune": "cpu"}
    assert not record["capabilities"]["relighting_available"]
    assert record["files"] == {
        "before": "source__before.mp4",
        "after": "source__relight_glasshouse__after.mp4",
        "hstack": "source__relight_glasshouse__hstack.mp4",
        "split_sweep": "source__relight_glasshouse__split_sweep.webp",
    }
    reference, after, stack = [
        frames(out / record["files"][key]) for key in ("before", "after", "hstack")
    ]
    assert len(reference) == len(after) == len(stack) == 6
    for raw, left, right, pair in zip(frames(source), reference, after, stack):
        assert pair.shape == (64, 160, 3)
        assert np.mean(cv2.absdiff(left, raw[4:68, 24:104])) < 6
        assert np.mean(cv2.absdiff(pair[:, :80], left)) < 4
        assert np.mean(cv2.absdiff(pair[:, 80:], right)) < 4
        assert np.mean(cv2.absdiff(left, right)) > 2
    ok, animation = cv2.imreadanimation(str(out / record["files"]["split_sweep"]))
    assert ok and len(animation.frames) == 6 and animation.loop_count == 0
    assert sum(animation.durations) == 750
    splits = [image.mean(axis=(0, 2)).argmax() for image in animation.frames]
    assert splits[0] < 6 and splits[3] > 72 and splits[-1] < splits[3]
    if use_ffmpeg:
        data = (out / record["files"]["after"]).read_bytes()
        assert b"avc1" in data and data.index(b"moov") < data.index(b"mdat")


def test_batch_with_saved_presets(tmp_path):
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    for name in ("b.MP4", "a.mp4"):
        clip(inputs / name)
    store = PresetStore(tmp_path / "runtime/presets")
    for name in ("Neutral", "Warm"):
        store.save(Preset(name=name, effects=EffectsSettings(image_tune_enabled=name == "Warm")))
    result = run_cli(
        tmp_path,
        "--input",
        inputs,
        "--preset",
        "Neutral",
        "--preset",
        "Warm",
        "--no-sweep-webp",
        PATH=str(tmp_path),
    )
    assert result.returncode == 0, result.stderr
    out = tmp_path / "out"
    records = json.loads((out / "manifest.json").read_text())["renders"]
    assert [(r["input"], r["profile"]) for r in records] == [
        (name, preset) for name in ("a.mp4", "b.MP4") for preset in ("neutral", "warm")
    ]
    assert all(r["frame_count"] == 8 for r in records)
    assert len(list(out.glob("*__before.mp4"))) == 2
    assert not list(out.glob("*.webp"))


def test_bad_input_preserves_previous_batch(tmp_path):
    inputs = tmp_path / "inputs"
    inputs.mkdir()
    clip(inputs / "a.mp4")
    (inputs / "z.mp4").write_bytes(b"invalid")
    out = tmp_path / "out"
    out.mkdir()
    previous = out / "manifest.json"
    previous.write_text("{}")
    result = run_cli(tmp_path, "--input", inputs, "--profile", "image_tune", PATH=str(tmp_path))
    assert result.returncode and "Cannot decode" in result.stderr
    assert list(out.iterdir()) == [previous] and previous.read_text() == "{}"


def test_trim_and_select_output(tmp_path):
    source = clip(tmp_path / "source.mp4")
    result = run_cli(
        tmp_path,
        "--input",
        source,
        "--preset",
        "Normal Meeting",
        "--trim",
        "0.375:0.75",
        "--no-before",
        "--no-hstack",
        "--no-sweep-webp",
        PATH=str(tmp_path),
    )
    assert result.returncode == 0, result.stderr
    out = tmp_path / "out"
    (record,) = json.loads((out / "manifest.json").read_text())["renders"]
    assert record["files"] == {"after": "source__normal-meeting__after.mp4"}
    rendered = frames(out / record["files"]["after"])
    assert len(rendered) == 3
    for frame, expected in zip(rendered, frames(source)[3:6]):
        assert np.mean(cv2.absdiff(frame, expected)) < 6


def test_external_preset_with_cli_overrides(tmp_path):
    source = clip(tmp_path / "source.mp4")
    path = tmp_path / "independent preset.yaml"
    contents = "name: Custom HDR\neffects:\n  relight_enabled: true\n  relight_hdr: glasshouse\n"
    path.write_text(contents)
    result = run_cli(
        tmp_path,
        "--input",
        source,
        "--preset-file",
        path,
        "--set",
        "relight_hdr=street_night",
        "--set",
        "relight_pan_deg=25",
        "--set",
        "blur_strength=0.7",
        "--set",
        "image_tune_enabled=true",
        "--set",
        "color_temp=0.3",
        "--set",
        "relight_enabled=false",
        PATH=str(tmp_path),
    )
    assert result.returncode == 0, result.stderr
    (record,) = json.loads((tmp_path / "out/manifest.json").read_text())["renders"]
    assert record["profile"] == "custom-hdr"
    settings = record["effective_settings"]
    assert settings["relight_hdr"] == "street_night" and settings["relight_pan_deg"] == 25
    assert settings["blur_strength"] == 0.7 and settings["color_temp"] == 0.3
    assert settings["relight_enabled"] is False
    assert record["active_providers"] == {"image_tune": "cpu"}
    assert path.read_text() == contents


def test_override_can_disable_fallback(tmp_path):
    result = run_cli(
        tmp_path,
        "--input",
        clip(tmp_path / "source.mp4"),
        "--profile",
        "relight_glasshouse",
        "--set",
        "image_tune_enabled=false",
        "--no-hstack",
        "--no-sweep-webp",
        PATH=str(tmp_path),
    )
    assert result.returncode == 0, result.stderr
    (record,) = json.loads((tmp_path / "out/manifest.json").read_text())["renders"]
    assert record["active_providers"] == {}
    assert not record["image_tune_fallback"]
