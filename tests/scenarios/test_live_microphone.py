"""Probe the live route with synthetic sources and a local PipeWire-Pulse consumer."""

import json
import os
import subprocess
import time
from contextlib import contextmanager
from pathlib import Path
from select import select
from statistics import median, quantiles

import pytest

from frame_forge.devices.live_microphone import LiveMicrophone
from frame_forge.devices.virtual_microphone import BLOCK_BYTES, SOURCE_NAME, VirtualMicrophone


def _pactl(*args):
    return subprocess.check_output(["pactl", *args], timeout=3)


def _until(predicate, timeout=4):
    deadline = time.monotonic() + timeout
    while not predicate():
        assert time.monotonic() < deadline
        time.sleep(0.01)


@contextmanager
def _signal(path, name, sample, *, pulsed=False):
    second = bytes(76_800) + sample * 9600 if pulsed else sample * 48_000
    path.write_bytes(second * 60)
    with path.open("rb") as stream, subprocess.Popen(
        [
            "pw-cat", "--playback", "--raw", "--target=0", "--rate=48000", "--channels=1",
            "--format=s16", "--latency=10ms", "--properties",
            f"{{ media.class=Audio/Source node.name={name} device.api=alsa }}", "-",
        ],
        stdin=stream, stderr=subprocess.DEVNULL,
    ) as source:
        try:
            _until(lambda: name.encode() in _pactl("list", "sources", "short"))
            yield
        finally:
            source.terminate()


@contextmanager
def _consumer(source):
    with subprocess.Popen(
        [
            "parec", f"--device={source}", "--raw", "--rate=48000", "--channels=1",
            "--format=s16le", "--latency-msec=10", "--process-time-msec=10",
            "--property=node.dont-move=true", "--property=node.dont-fallback=true",
        ],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0,
    ) as consumer:
        try:
            yield consumer.stdout.fileno()
        finally:
            consumer.terminate()


def _read(fd, size):
    deadline = time.monotonic() + 4
    data = bytearray()
    while len(data) < size:
        assert select([fd], [], [], max(0, deadline - time.monotonic()))[0]
        chunk = os.read(fd, size - len(data))
        assert chunk
        data.extend(chunk)
    return bytes(data)


def _receive(fd, sample):
    _until(lambda: sample * 96 in _read(fd, BLOCK_BYTES))


def _assert_silent(fd):
    # A running Pulse client can still have frames already delivered by PipeWire.
    silence = bytes(12 * BLOCK_BYTES)
    _until(lambda: _read(fd, len(silence)) == silence)


def _live_streams():
    return [
        item for item in json.loads(_pactl("--format=json", "list", "source-outputs"))
        if item["properties"].get("media.name", "").startswith("frame-forge-live-")
    ]


@pytest.mark.skipif(
    os.environ.get("FRAME_FORGE_TEST_PIPEWIRE_ISOLATED") != "1",
    reason="requires an isolated PipeWire session with an isolated Pulse default",
)
def test_live_bypass_routes_and_rechecks(tmp_path):
    # The test changes defaults only on a server explicitly isolated from the desktop.
    runtime = Path(os.environ["PIPEWIRE_RUNTIME_DIR"])
    assert runtime != Path(f"/run/user/{os.getuid()}")
    assert os.environ["PULSE_SERVER"] == f"unix:{runtime}/pulse/native"
    first, second = "ff_synthetic_one", "ff_synthetic_two"
    sample1, sample2 = b"\x00\x16", b"\x00\xe5"
    output = VirtualMicrophone()
    live = LiveMicrophone(output, first)
    with _signal(tmp_path / "second.raw", second, sample2):
        _pactl("set-default-source", second)
        try:
            output.start()
            _until(lambda: SOURCE_NAME.encode() in _pactl("list", "sources", "short"))
            assert _pactl("get-default-source").strip() == second.encode()
            with _consumer(SOURCE_NAME) as consumer:
                with _signal(tmp_path / "first.raw", first, sample1):
                    assert _pactl("get-default-source").strip() == second.encode()
                    _assert_silent(consumer)
                    assert not _live_streams()
                    live.set_enabled(True)
                    _receive(consumer, sample1)
                    assert live.status.sending
                    stream, = _live_streams()
                    moved = subprocess.run(
                        ["pactl", "move-source-output", str(stream["index"]), second],
                        check=False, capture_output=True, timeout=3,
                    )
                    assert moved.returncode != 0
                    live.set_enabled(False)
                    _assert_silent(consumer)
                    _until(lambda: not _live_streams())
                    live.set_enabled(True)
                    _receive(consumer, sample1)

                _until(lambda: live.status.reason)
                assert _pactl("get-default-source").strip() == second.encode()
                _assert_silent(consumer)
                with _signal(tmp_path / "first.raw", first, sample1):
                    assert _pactl("get-default-source").strip() == second.encode()
                    _receive(consumer, sample1)
                    live.set_source("")
                    _receive(consumer, sample2)
                    _pactl("set-default-source", first)
                    _receive(consumer, sample1)
                    _pactl("set-default-source", SOURCE_NAME)
                    _until(lambda: "feed audio back" in live.status.reason)
                    _assert_silent(consumer)
                    _pactl("set-default-source", first)
                    _receive(consumer, sample1)
            # Drop the receiver while sending, then wait beyond the usual idle suspend.
            live.set_source(second)
            _pactl("set-default-source", second)
            _until(lambda: live.status.sending)
            time.sleep(6)
            live.set_enabled(False)
            _until(lambda: not _live_streams())
            with _consumer(SOURCE_NAME) as consumer:
                assert _read(consumer, 16 * BLOCK_BYTES) == bytes(16 * BLOCK_BYTES)

        finally:
            live.close()
            output.close()
        assert _pactl("get-default-source").strip() == second.encode()


@pytest.mark.skipif(
    os.environ.get("FRAME_FORGE_TEST_PIPEWIRE_ISOLATED") != "1",
    reason="requires an isolated session with synthetic signal sources",
)
def test_measure_bypass_delay(tmp_path):
    name = "ff_synthetic_pulse"
    value = b"\x00\x16"
    output = VirtualMicrophone()
    live = LiveMicrophone(output, name)
    try:
        output.start()
        _until(lambda: SOURCE_NAME.encode() in _pactl("list", "sources", "short"))
        with (
            _signal(tmp_path / "pulses.raw", name, value, pulsed=True),
            _consumer(name) as direct,
            _consumer(SOURCE_NAME) as bypass,
        ):
            live.set_enabled(True)
            arrivals = {direct: [], bypass: []}
            previous = {direct: False, bypass: False}
            last_onset = {direct: 0.0, bypass: 0.0}
            deadline = time.monotonic() + 8
            while min(map(len, arrivals.values())) < 5:
                assert time.monotonic() < deadline
                readable, _, _ = select([direct, bypass], [], [], 0.2)
                for fd in readable:
                    pcm = os.read(fd, BLOCK_BYTES)
                    assert pcm
                    active = value * 40 in pcm
                    now = time.monotonic()
                    if active and not previous[fd] and now - last_onset[fd] > 0.5:
                        arrivals[fd].append(now)
                        last_onset[fd] = now
                    previous[fd] = active
            delays = [
                1000 * (timestamp - min(arrivals[direct], key=lambda other: abs(timestamp - other)))
                for timestamp in arrivals[bypass]
            ]
            assert max(map(abs, delays)) < 300
            p95 = quantiles(delays, n=20, method="inclusive")[-1]
            print(f"PipeWire-Pulse bypass vs direct onset (ms): {delays}, median {median(delays):.1f}, p95 {p95:.1f}")
    finally:
        live.close()
        output.close()
