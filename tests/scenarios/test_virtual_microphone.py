"""Verify the silent desktop microphone without using a physical input."""

import json
import os
import subprocess
import time

import pytest

from frame_forge.devices.virtual_microphone import SOURCE_LABEL, SOURCE_NAME, VirtualMicrophone


def _sources() -> list[dict]:
    result = subprocess.check_output(["pactl", "--format=json", "list", "sources"], timeout=3)
    return [source for source in json.loads(result) if source["name"] == SOURCE_NAME]


def _defaults() -> tuple[bytes, bytes]:
    return tuple(
        subprocess.check_output(["pactl", "get-default-" + device], timeout=3).strip()
        for device in ("sink", "source")
    )


def _wait_for_sources(count: int) -> list[dict]:
    deadline = time.monotonic() + 3
    sources = _sources()
    while len(sources) != count and time.monotonic() < deadline:
        time.sleep(0.05)
        sources = _sources()
    assert len(sources) == count
    return sources


def test_missing_pipewire_tool_is_nonfatal(monkeypatch, caplog) -> None:
    monkeypatch.setenv("PATH", "")
    microphone = VirtualMicrophone()
    microphone.start()
    microphone.close()
    assert f"Could not start {SOURCE_LABEL}" in caplog.text


@pytest.mark.skipif(os.environ.get("FRAME_FORGE_TEST_PIPEWIRE") != "1", reason="requires a PipeWire session")
def test_silent_virtual_microphone_lifecycle() -> None:
    microphone = VirtualMicrophone()
    defaults = _defaults()
    assert not _sources()
    for _ in range(2):
        try:
            microphone.start()
            microphone.start()
            source, = _wait_for_sources(1)
            assert source["description"] == SOURCE_LABEL
            assert source["properties"]["media.class"] == "Audio/Source"
            assert _defaults() == defaults
            with subprocess.Popen(
                ["parec", "--device=" + SOURCE_NAME, "--format=s16le", "--rate=48000", "--channels=1", "--raw"],
                stdout=subprocess.PIPE,
            ) as consumer:
                try:
                    pcm = subprocess.check_output(["head", "-c", "8192"], stdin=consumer.stdout, timeout=3)
                    assert pcm == bytes(8192)
                finally:
                    consumer.terminate()
        finally:
            microphone.close()
        _wait_for_sources(0)
        assert _defaults() == defaults
