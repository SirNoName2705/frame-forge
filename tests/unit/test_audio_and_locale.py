"""Targeted regression tests for UTF-8 locale bootstrap, EasyEffects preset parsing, and PipeWire mic selection."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from frame_forge.config import resolve_paths
from frame_forge.devices.audio_hooks import (
    AudioNode,
    clean_easyeffects_preset_name,
    parse_easyeffects_presets_output,
    parse_wpctl_status_output,
    resolve_pipewire_node_id,
    utf8_subprocess_env,
)
from frame_forge.devices.mic_monitor import MicMonitor
from frame_forge.runtime_env import compute_required_env_updates

WPCTL_SAMPLE = """\
PipeWire 'pipewire-0' [1.4.9, tobias@workstation, cookie:12345]
 └─ Clients:

Audio
 ├─ Devices:
 │      66. Terra HD1080PC Camera               [alsa]
 │     200. [G533 Wireless Headset Dongle]      [alsa]
 │
 ├─ Sinks:
 │     202. USB Audio Speakers                  [vol: 0.40]
 │  *  227. [G533 Wireless Headset Dongle] Analog Stereo [vol: 0.57]
 │
 ├─ Sources:
 │  *   47. USB Composite Device Mono           [vol: 1.00]
 │      86. USB Audio Microphone                [vol: 1.00]
 │     226. Terra HD1080PC Camera Analog Stereo [vol: 1.00]
 │
 └─ Streams:

Video
"""


def test_runtime_env_sets_utf8_locale_and_vfxsdk_ld_library_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    local_dir = tmp_path / "local"
    (local_dir / "nvidia" / "arsdk" / "deps").mkdir(parents=True)
    (local_dir / "nvidia" / "vfxsdk" / "deps").mkdir(parents=True)
    monkeypatch.setenv("LC_ALL", "C")
    monkeypatch.delenv("LD_LIBRARY_PATH", raising=False)

    paths = resolve_paths(local_dir_override=local_dir)
    updates = compute_required_env_updates(paths)

    assert updates["LC_ALL"] == "C.UTF-8"
    ld_parts = updates["LD_LIBRARY_PATH"].split(":")
    assert ld_parts[:4] == [
        str(paths.arsdk_dir),
        str(paths.arsdk_dir / "deps"),
        str(paths.vfxsdk_dir),
        str(paths.vfxsdk_dir / "deps"),
    ]


def test_easyeffects_parser_strips_tab_indices_and_ignores_qt_locale_warnings() -> None:
    noisy_output = (
        "Output presets:\n"
        "1\tOutput_safe\n"
        "\n"
        "Input presets:\n"
        "1\tSTT_clean_input\n"
        'Detected locale "C" with character encoding "ANSI_X3.4-1968", which is not UTF-8.\n'
        'Qt depends on a UTF-8 locale, and has switched to "C.UTF-8" instead.\n'
        "If this causes problems, reconfigure your locale. See the locale(1) manual\n"
        "for more information.\n"
    )
    out_presets, in_presets = parse_easyeffects_presets_output(noisy_output)
    assert out_presets == ["Output_safe"]
    assert in_presets == ["STT_clean_input"]
    assert clean_easyeffects_preset_name("1\tSTT_clean_input") == "STT_clean_input"


def test_pipewire_resolves_terra_camera_mic_with_or_without_legacy_id_prefix() -> None:
    sinks, sources = parse_wpctl_status_output(WPCTL_SAMPLE)
    assert [s.node_id for s in sinks] == [202, 227]
    assert [s.node_id for s in sources] == [47, 86, 226]

    # Exact UI label with current ID, stale ID from previous boot, or clean device name all resolve to 226!
    assert (
        resolve_pipewire_node_id("226: Terra HD1080PC Camera Analog Stereo", kind="source", candidates=sources) == 226
    )
    assert (
        resolve_pipewire_node_id("59: Terra HD1080PC Camera Analog Stereo", kind="source", candidates=sources) == 226
    )
    assert resolve_pipewire_node_id("Terra HD1080PC Camera Analog Stereo", kind="source", candidates=sources) == 226
    assert (
        resolve_pipewire_node_id("227: [G533 Wireless Headset Dongle] Analog Stereo", kind="sink", candidates=sinks)
        == 227
    )


def test_mic_monitor_targets_selected_pipewire_source(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LC_ALL", "C")
    env = utf8_subprocess_env()
    assert env["LC_ALL"] == "C.UTF-8"

    sources = [
        AudioNode(node_id=47, name="USB Composite Device Mono", is_default=True),
        AudioNode(node_id=226, name="Terra HD1080PC Camera Analog Stereo", is_default=False),
    ]
    with (
        patch("frame_forge.devices.mic_monitor.shutil.which", side_effect=lambda b: f"/usr/bin/{b}"),
        patch("frame_forge.devices.audio_hooks.list_pipewire_devices", return_value=([], sources)),
    ):
        mon = MicMonitor(lambda _db: None, target_source="Terra HD1080PC Camera Analog Stereo")
        cmds = mon._build_commands(mon.target_source)
        assert len(cmds) == 1
        assert cmds[0][:4] == ["/usr/bin/pw-cat", "--record", "--target", "226"]
