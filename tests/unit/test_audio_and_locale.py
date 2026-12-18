"""Targeted regression tests for UTF-8 locale bootstrap, EasyEffects preset parsing, and PipeWire mic selection."""

from __future__ import annotations

import io
import logging
from pathlib import Path
from unittest.mock import Mock, patch

import pytest

from frame_forge.config import resolve_paths
from frame_forge.devices import audio_hooks, mic_monitor, sample_microphone
from frame_forge.devices.audio_hooks import (
    clean_easyeffects_preset_name,
    parse_easyeffects_presets_output,
    parse_wpctl_status_output,
    resolve_pipewire_node_id,
    utf8_subprocess_env,
)
from frame_forge.devices.mic_monitor import MicMonitor
from frame_forge.devices.sample_microphone import Microphone, PulseSampleMicrophone
from frame_forge.presets import AudioHookSettings
from frame_forge.runtime_env import compute_required_env_updates

WPCTL_SAMPLE = """\
PipeWire 'pipewire-0' [1.4.9, user@workstation, cookie:12345]
 └─ Clients:

Audio
 ├─ Devices:
 │      66. Terra HD1080PC Camera               [alsa]
 │     200. [G533 Wireless Headset Dongle]      [alsa]
 │
 ├─ Sinks:
 │     202. USB Audio Speakers                  [vol: 0.40]
 │     301. Easy Effects Sink                   [vol: 1.00]
 │     302. Internal                            [vol: 1.00]
 │  *  227. [G533 Wireless Headset Dongle] Analog Stereo [vol: 0.57]
 │
 ├─ Sources:
 │  *   47. USB Composite Device Mono           [vol: 1.00]
 │      86. USB Audio Microphone                [vol: 1.00]
 │     226. Terra HD1080PC Camera Analog Stereo [vol: 1.00]
 │     303. easyeffects_source                  [vol: 1.00]
 │
 └─ Streams:

Video
"""


def test_runtime_env_sets_utf8_locale_and_vfxsdk_ld_library_path(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    local_dir = tmp_path / "local"
    (local_dir / "nvidia" / "arsdk" / "lib").mkdir(parents=True)
    (local_dir / "nvidia" / "vfxsdk" / "lib").mkdir(parents=True)
    monkeypatch.setenv("LC_ALL", "C")
    monkeypatch.delenv("LD_LIBRARY_PATH", raising=False)

    paths = resolve_paths(local_dir_override=local_dir)
    updates = compute_required_env_updates(paths)

    assert updates["LC_ALL"] == "C.UTF-8"
    ld_parts = updates["LD_LIBRARY_PATH"].split(":")
    assert ld_parts[:4] == [
        str(paths.arsdk_dir / "lib"),
        str(paths.vfxsdk_dir / "lib"),
        str(paths.nvidia_external_dir / "cuda" / "lib"),
        str(paths.nvidia_external_dir / "tensorrt" / "lib"),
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

    sources = [Microphone("alsa_input.terra", "Terra", 226)]
    with (
        patch("frame_forge.devices.mic_monitor.shutil.which", return_value="/usr/bin/parec"),
        patch("frame_forge.devices.mic_monitor.list_sample_microphones", return_value=sources),
    ):
        monitor = MicMonitor(lambda _db: None, target_source="alsa_input.terra")
        assert monitor._build_commands(monitor.target_source)[0][:5] == [
            "/usr/bin/parec", "--device=alsa_input.terra",
            "--property=node.dont-fallback=true", "--property=node.dont-reconnect=true",
            "--property=node.dont-move=true",
        ]
        assert monitor._build_commands("Terra") == []
        assert monitor._build_commands("")[0][1] == "--device=@DEFAULT_SOURCE@"


def test_mic_monitor_logs_each_missing_source_episode(monkeypatch, caplog):
    source = Microphone("usb-mono", "USB Composite Device Mono", 14)
    discoveries = Mock(side_effect=[[], [], [source], [], [], []])
    process = Mock(stdout=io.BytesIO(b"\x00\x00"), poll=Mock(return_value=0))
    capture = Mock(return_value=process)
    on_level = Mock()
    monitor = MicMonitor(on_level, target_source=source.name)
    monkeypatch.setattr(mic_monitor.shutil, "which", lambda name: name)
    monkeypatch.setattr(mic_monitor, "list_sample_microphones", discoveries)
    monkeypatch.setattr(mic_monitor.subprocess, "Popen", capture)

    def wait(_delay):
        if discoveries.call_count == 5:
            monitor.set_target_source("other-mic")
        elif discoveries.call_count == 6:
            monitor._stop.set()

    monkeypatch.setattr(monitor._stop, "wait", wait)
    with caplog.at_level(logging.DEBUG, logger=mic_monitor.log.name):
        monitor._run()

    capture.assert_called_once()
    assert f"--device={source.name}" in capture.call_args.args[0]
    on_level.assert_called_once()
    assert [
        record.args[0] for record in caplog.records if "not currently present in PipeWire" in record.message
    ] == [source.name, source.name, "other-mic"]


def test_recording_uses_virtual_default_but_rejects_missing_explicit_source(monkeypatch):
    virtual_source = {"name": "virtual-input", "description": "Virtual input", "index": 50}
    monkeypatch.setattr(sample_microphone, "_pulse_list", lambda kind: [virtual_source])
    query = Mock(return_value=Mock(stdout="virtual-input\n"))
    monkeypatch.setattr(sample_microphone.subprocess, "run", query)

    microphone = PulseSampleMicrophone("")
    assert microphone.source == Microphone("virtual-input", "Virtual input", 50)
    command = microphone._command()
    assert command[command.index("-i") + 1] == "virtual-input"
    with pytest.raises(RuntimeError, match="selected recording microphone is unavailable"):
        PulseSampleMicrophone("missing")
    query.assert_called_once()


@pytest.mark.parametrize("selection", ["", "usb-mono"])
def test_recording_pins_only_explicit_stream_and_checks_route(monkeypatch, selection):
    microphone = Microphone("usb-mono", "USB Composite Device Mono", 14)
    monkeypatch.setattr(sample_microphone, "resolve_recording_microphone", lambda name: microphone)
    process = Mock(poll=Mock(return_value=None))
    spawn = Mock(return_value=process)
    monkeypatch.setattr(sample_microphone.subprocess, "Popen", spawn)
    monkeypatch.setattr(sample_microphone.threading, "Thread", Mock())

    with PulseSampleMicrophone(selection) as capture:
        properties = spawn.call_args.kwargs["env"]["PULSE_PROP"].split()
        assert ("node.dont-move=true" in properties) is bool(selection)

        stream = {"source": microphone.index, "properties": {"media.name": capture._name}}
        streams = [stream]
        monkeypatch.setattr(sample_microphone, "_pulse_list", lambda kind: streams)
        capture.check(check_route=True)
        stream["source"] = 15
        with pytest.raises(RuntimeError, match="disconnected or changed"):
            capture.check(check_route=True)
        streams.clear()
        with pytest.raises(RuntimeError, match="disconnected or changed"):
            capture.check(check_route=True)


@pytest.mark.parametrize("current,loads", [
    ("", ["Speakers", "Mic"]), ("output: Speakers\ninput: Mic", []),
])
def test_audio_hooks_set_devices_before_changed_presets(monkeypatch, current, loads):
    events = []
    def set_device(device, kind):
        events.append(kind)
        return True

    monkeypatch.setattr(audio_hooks, "set_default_pipewire_device", set_device)
    monkeypatch.setattr(audio_hooks, "resolve_easyeffects_cmd", lambda: ["easyeffects"])
    monkeypatch.setattr(audio_hooks.subprocess, "run", lambda *a, **k: Mock(stdout=current))
    monkeypatch.setattr(audio_hooks.time, "sleep", events.append)
    monkeypatch.setattr(audio_hooks, "load_easyeffects_preset", events.append)
    audio_hooks.apply_audio_hooks(AudioHookSettings(
        switch_default_devices=True, default_audio_sink="Headset", default_audio_source="Mic",
        switch_easyeffects=True, easyeffects_input_preset="Mic", easyeffects_output_preset="Speakers",
    ))
    expected = ["sink", "source"]
    for preset in loads:
        expected.extend([0.15, preset])
    assert events == expected


def test_mic_monitor_warns_once_and_backs_off_until_first_pcm(monkeypatch):
    levels, waits = [], []
    monitor = MicMonitor(levels.append)
    streams = iter([b"", b"\x00", b"\x00\x00" * 10])
    monkeypatch.setattr(mic_monitor.shutil, "which", lambda name: name if name == "parec" else None)
    monkeypatch.setattr(mic_monitor.subprocess, "Popen", lambda *a, **kw: Mock(stdout=io.BytesIO(next(streams))))
    logger = Mock()
    monkeypatch.setattr(mic_monitor, "log", logger)
    def wait(delay):
        waits.append(delay)
        assert logger.info.call_count == len(levels)
        if levels:
            monitor._stop.set()
    monkeypatch.setattr(monitor._stop, "wait", wait)
    monitor._run()
    assert len(levels) == 1 and waits[:2] == [1.0, 1.0]
    logger.warning.assert_called_once()
    logger.info.assert_called_once()
