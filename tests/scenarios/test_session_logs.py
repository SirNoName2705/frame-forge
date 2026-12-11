"""Scenario tests for per-run session logs, 5-run retention, execve continuity, SIGKILL survival, and transition logs."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from pathlib import Path
from unittest.mock import patch

import cv2
import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from frame_forge.config import RuntimeConfig, resolve_paths
from frame_forge.logger import configure_logging, list_session_logs, reset_logging_state
from frame_forge.pipeline.sources import LiveCameraSource
from frame_forge.presets import PresetStore
from frame_forge.ui.main_window import MainWindow


def _write_sample_mp4(path: Path, frames: int = 18) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"mp4v"), 30.0, (640, 360))
    assert writer.isOpened()
    frame = np.full((360, 640, 3), (40, 120, 80), dtype=np.uint8)
    for idx in range(frames):
        frame[:, :, 0] = (40 + idx * 5) % 255
        writer.write(frame)
    writer.release()
    return path


def _base_subproc_env(local_dir: Path, logs_dir: Path, *, trigger_reexec: bool = False) -> dict[str, str]:
    env = os.environ.copy()
    env.pop("_FRAME_FORGE_SESSION_LOG", None)
    env.pop("_FRAME_FORGE_ENV_BOOTSTRAPPED", None)
    env["FRAME_FORGE_LOCAL_DIR"] = str(local_dir)
    env["FRAME_FORGE_LOGS_DIR"] = str(logs_dir)
    env["QT_QPA_PLATFORM"] = "offscreen"
    if trigger_reexec:
        env["LC_ALL"] = "C"
        env.pop("LD_LIBRARY_PATH", None)
    else:
        env["LC_ALL"] = "C.UTF-8"
    return env


def test_six_isolated_runs_with_reexec_sigkill_and_manual_crashlog_retention(tmp_path: Path) -> None:
    """Verify BL-0013: 6 starts retain last 5 session logs, re-exec counts as 1 run, SIGKILL & manual logs survive."""
    local_dir = tmp_path / "local"
    logs_dir = tmp_path / "logs"
    logs_dir.mkdir(parents=True, exist_ok=True)
    # Empty arsdk/lib directory triggers ensure_nvidia_runtime_env updates (LC_ALL / LD_LIBRARY_PATH) -> real os.execve
    (local_dir / "nvidia" / "arsdk" / "lib").mkdir(parents=True, exist_ok=True)
    _write_sample_mp4(local_dir / "samples" / "sample.mp4")

    manual_logs = {
        "frame-forge_crash_ohneUsbWatchdog.log": "crash without watchdog\n",
        "frame-forge_mit_watchdog_crash.log": "crash with watchdog\n",
        "session-20261130-150000-000001-p999-crash.log": "renamed session crash\n",
        "frame-forge.log": "legacy single rotating log\n",
    }
    for filename, content in manual_logs.items():
        (logs_dir / filename).write_text(content, encoding="utf-8")

    # Run 1: triggers os.execve bootstrap -> must produce exactly 1 session log (later pruned on Run 6)
    r1 = subprocess.run(
        [sys.executable, "-m", "frame_forge.app", "--list-presets"],
        env=_base_subproc_env(local_dir, logs_dir, trigger_reexec=True),
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )
    assert r1.returncode == 0
    sessions_after_r1 = list_session_logs(logs_dir)
    assert len(sessions_after_r1) == 1
    run1_log = sessions_after_r1[0]
    run1_text = run1_log.read_text(encoding="utf-8")
    assert "Re-execing process once to activate local NVIDIA runtime linker paths" in run1_text
    assert run1_text.count("Session started:") == 1

    # Run 2: headless sample_loop with Normal Meeting, watchdog off
    subprocess.run(
        [
            sys.executable,
            "-m",
            frame_forge_app := "frame_forge.app",
            "--headless",
            "--source",
            "sample_loop",
            "--preset",
            "Normal Meeting",
            "--duration",
            "0.2",
        ],
        env=_base_subproc_env(local_dir, logs_dir, trigger_reexec=True),
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )

    # Run 3: headless sample_loop with Kaputt + --usb-watchdog
    subprocess.run(
        [
            sys.executable,
            "-m",
            frame_forge_app,
            "--headless",
            "--source",
            "sample_loop",
            "--preset",
            "Kaputt",
            "--usb-watchdog",
            "--duration",
            "0.2",
        ],
        env=_base_subproc_env(local_dir, logs_dir, trigger_reexec=False),
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )

    # Run 4: abrupt termination via SIGKILL mid-stream (simulating native crash)
    before_r4 = set(list_session_logs(logs_dir))
    proc4 = subprocess.Popen(
        [
            sys.executable,
            "-m",
            frame_forge_app,
            "--headless",
            "--source",
            "sample_loop",
            "--preset",
            "Fancy Eyes",
            "--duration",
            "30",
        ],
        env=_base_subproc_env(local_dir, logs_dir, trigger_reexec=True),
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    run4_log: Path | None = None
    deadline = time.monotonic() + 10.0
    while time.monotonic() < deadline:
        new_logs = [p for p in list_session_logs(logs_dir) if p not in before_r4]
        if new_logs and "Started capture pipeline" in new_logs[-1].read_text(encoding="utf-8"):
            run4_log = new_logs[-1]
            break
        time.sleep(0.05)
    assert run4_log is not None, "Abrupt-kill test process never reached capture pipeline start"
    proc4.send_signal(signal.SIGKILL)
    proc4.wait(timeout=5)

    # Run 5: clean run after crash with re-exec
    subprocess.run(
        [
            sys.executable,
            "-m",
            frame_forge_app,
            "--headless",
            "--source",
            "sample_loop",
            "--preset",
            "Normal Meeting",
            "--duration",
            "0.2",
        ],
        env=_base_subproc_env(local_dir, logs_dir, trigger_reexec=True),
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )

    # Run 6: 6th start -> Run 1 must be pruned, Runs 2..6 (including Run 4 SIGKILL) retained
    subprocess.run(
        [
            sys.executable,
            "-m",
            frame_forge_app,
            "--headless",
            "--source",
            "sample_loop",
            "--preset",
            "Kaputt",
            "--duration",
            "0.2",
        ],
        env=_base_subproc_env(local_dir, logs_dir, trigger_reexec=True),
        capture_output=True,
        text=True,
        timeout=15,
        check=True,
    )

    retained = list_session_logs(logs_dir)
    assert len(retained) == 5
    assert not run1_log.exists(), "Oldest 6th-back session log should have been pruned"
    assert run4_log in retained, "Abruptly SIGKILLed session log must remain among the last 5 runs"

    for session_path in retained:
        content = session_path.read_text(encoding="utf-8")
        assert content.count("Session started:") == 1
        assert f"log={session_path}" in content

    run2_text = retained[0].read_text(encoding="utf-8")
    assert "source=sample_loop preset='Normal Meeting' usb_watchdog=off" in run2_text
    assert "Re-execing process once to activate local NVIDIA runtime linker paths" in run2_text

    run3_text = retained[1].read_text(encoding="utf-8")
    assert "source=sample_loop preset='Kaputt' usb_watchdog=on" in run3_text

    run4_text = run4_log.read_text(encoding="utf-8")
    assert "Started capture pipeline (source=sample_loop" in run4_text
    assert "PipelineController shut down cleanly" not in run4_text

    latest_link = logs_dir / "latest.log"
    assert latest_link.is_symlink()
    assert latest_link.resolve() == retained[-1]

    for filename, expected_content in manual_logs.items():
        manual_path = logs_dir / filename
        assert manual_path.is_file(), f"Manual/legacy log {filename} was unexpectedly deleted"
        assert manual_path.read_text(encoding="utf-8") == expected_content


def test_gui_sample_loop_startup_and_transition_logging(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Verify GUI --source sample_loop avoids opening physical camera and logs preset/watchdog/source transitions."""
    app = QApplication.instance() or QApplication([])
    local_dir = tmp_path / "local"
    logs_dir = tmp_path / "logs"
    monkeypatch.setenv("FRAME_FORGE_LOCAL_DIR", str(local_dir))
    monkeypatch.setenv("FRAME_FORGE_LOGS_DIR", str(logs_dir))
    monkeypatch.delenv("_FRAME_FORGE_SESSION_LOG", raising=False)

    reset_logging_state()
    paths = resolve_paths(local_dir_override=local_dir)
    paths.ensure_dirs()
    clip_a = _write_sample_mp4(paths.samples_dir / "sample.mp4")
    clip_b = _write_sample_mp4(paths.samples_dir / "sample-2.mp4")
    session_log = configure_logging(logs_dir=logs_dir)

    store = PresetStore(paths.presets_dir)
    store.ensure_defaults()
    normal_preset = store.load("Normal Meeting")
    cfg = RuntimeConfig(paths=paths, width=640, height=360, fps=30)

    with (
        patch.object(LiveCameraSource, "open", side_effect=AssertionError("Physical camera must not open in sample_loop startup")),
        patch("frame_forge.ui.main_window.list_easyeffects_presets", return_value=([], [])),
        patch("frame_forge.ui.main_window.list_pipewire_devices", return_value=([], [])),
    ):
        window = MainWindow(
            config=cfg,
            preset_store=store,
            initial_preset=normal_preset,
            initial_source="sample_loop",
            initial_sample_path=clip_a,
        )
        try:
            assert window.source_combo.currentData() == "sample_loop"
            deadline = time.monotonic() + 3.0
            while window.controller.get_metrics().frames_captured < 3 and time.monotonic() < deadline:
                app.processEvents()
                time.sleep(0.03)
            assert window.controller.get_metrics().frames_captured >= 3

            # Toggle watchdog on and off via UI checkbox
            window.watchdog.setChecked(True)
            window.watchdog.setChecked(False)

            # Switch preset via combo box
            window.preset_combo.setCurrentText("Kaputt")

            # Hot-switch sample clip selection
            window.controller.set_source("sample_loop", (clip_b,))
            app.processEvents()
        finally:
            window.close()

    log_text = session_log.read_text(encoding="utf-8")
    assert "Started capture pipeline (source=sample_loop" in log_text
    assert "USB watchdog state changed: off -> on (reason=ui_checkbox)" in log_text
    assert "USB watchdog state changed: on -> off (reason=ui_checkbox)" in log_text
    assert "Applied preset 'Kaputt' (previous='Normal Meeting'" in log_text
    assert "Source changed: 'sample_loop' -> 'sample_loop'" in log_text
    assert str(clip_b) in log_text


def test_live_test_helper_with_temporary_local_data_and_sample(tmp_path: Path) -> None:
    """Verify BL-0012: scripts/live_test.sh prints the 5-step guide + manual notes, binds to 1 session log, and keeps data intact."""
    repo_root = Path(__file__).resolve().parents[2]
    script = repo_root / "scripts" / "live_test.sh"
    local_dir = tmp_path / "local"
    logs_dir = tmp_path / "logs"

    sample_clip = _write_sample_mp4(local_dir / "samples" / "sample.mp4", frames=24)
    sample_bytes_before = sample_clip.read_bytes()

    store = PresetStore(local_dir / "presets")
    store.ensure_defaults()
    custom_preset = store.load("Normal Meeting")
    custom_preset.name = "User Custom Keep"
    custom_preset_path = store.save(custom_preset)
    custom_preset_before = custom_preset_path.read_text(encoding="utf-8")

    env = _base_subproc_env(local_dir, logs_dir, trigger_reexec=False)
    # Point camera device to a bogus path to guarantee GUI never opens physical camera in Sample Loop startup
    env["FRAME_FORGE_CAMERA_DEVICE"] = "/dev/v4l/by-id/must-never-be-opened-in-sample-guide"

    # 1. Verify --print-guide exits cleanly without creating session logs and lists all 5 steps + 3 manual steps
    printed = subprocess.run(
        [str(script), "--print-guide"],
        cwd=repo_root,
        env=env,
        capture_output=True,
        text=True,
        timeout=10,
        check=True,
    )
    guide_out = printed.stdout
    for expected_token in (
        "[1/5] SAMPLE",
        "[2/5] KAPUTT",
        "[3/5] CROP",
        "[4/5] EYE CONTACT",
        "[5/5] VCAM",
        "[Manuell A] Live-V4L2",
        "[Manuell B] Mic-Gate",
        "[Manuell C] Physischer USB-Abziehtest",
        "source=sample_loop | preset='Normal Meeting'",
    ):
        assert expected_token in guide_out
    assert not list_session_logs(logs_dir)

    # 2. Launch actual guided GUI helper (offscreen) with temporary data & sample
    proc = subprocess.Popen(
        [str(script)],
        cwd=repo_root,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
    )
    try:
        active_log: Path | None = None
        deadline = time.monotonic() + 15.0
        while time.monotonic() < deadline:
            sessions = list_session_logs(logs_dir)
            if sessions:
                candidate = sessions[-1]
                txt = candidate.read_text(encoding="utf-8")
                if "Opened sample loop" in txt:
                    active_log = candidate
                    break
            time.sleep(0.05)
        assert active_log is not None, f"Guided GUI helper did not open sample loop within timeout (rc={proc.poll()})"
    finally:
        proc.send_signal(signal.SIGTERM)
        out, _err = proc.communicate(timeout=10)

    sessions = list_session_logs(logs_dir)
    assert len(sessions) == 1
    session_file = sessions[0]
    assert f"Sitzungslog (dieser Lauf): {session_file}" in out
    assert guide_out.count("[1/5] SAMPLE") == 1
    assert out.count(str(session_file)) >= 7, "Every step in the printed guide must point to this run's session log"

    session_text = session_file.read_text(encoding="utf-8")
    assert "Session started:" in session_text
    assert "mode=gui source=sample_loop preset='Normal Meeting' usb_watchdog=off" in session_text
    assert f"Opened sample loop {sample_clip.resolve()}" in session_text
    assert "must-never-be-opened-in-sample-guide" not in session_text
    assert "PipelineController shut down cleanly" in session_text

    # Existing clip & user preset must remain untouched
    assert sample_clip.read_bytes() == sample_bytes_before
    assert custom_preset_path.read_text(encoding="utf-8") == custom_preset_before

