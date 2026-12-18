"""Probe the live route with synthetic sources and a local PipeWire-Pulse consumer."""

import json
import os
import subprocess
import time
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from select import select
from statistics import median, quantiles

import numpy as np
import pytest

from frame_forge.afx_settings import AfxSettings
from frame_forge.config import load_runtime_config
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
def _signal(path, name, sample, *, pulsed=False, prebuilt=False):
    if prebuilt:
        second = sample
    else:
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


def _virtual_source_index():
    return next((
        line.split()[0] for line in _pactl("list", "sources", "short").splitlines()
        if line.split()[1] == SOURCE_NAME.encode()
    ), None)


def _assert_isolated_runtime():
    # Default changes in these tests must only reach the isolated test server.
    runtime = Path(os.environ["PIPEWIRE_RUNTIME_DIR"]).resolve()
    assert runtime != Path(f"/run/user/{os.getuid()}")
    assert os.environ["PULSE_SERVER"] == f"unix:{runtime}/pulse/native"


@pytest.mark.skipif(
    os.environ.get("FRAME_FORGE_TEST_PIPEWIRE_ISOLATED") != "1",
    reason="requires an isolated PipeWire session with an isolated Pulse default",
)
def test_live_bypass_routes_and_rechecks(tmp_path):
    _assert_isolated_runtime()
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


@pytest.mark.skipif(
    os.environ.get("FRAME_FORGE_TEST_PIPEWIRE_ISOLATED") != "1",
    reason="requires an isolated session with synthetic signal sources",
)
def test_live_afx_error_fallback_and_local_monitor(tmp_path):
    _assert_isolated_runtime()
    name, sample = "ff_synthetic_monitor", b"\x00\x16"
    sink = _pactl("load-module", "module-null-sink", "sink_name=ff_test_monitor").strip()
    output = VirtualMicrophone()
    live = LiveMicrophone(output, name)
    try:
        _pactl("set-default-sink", "ff_test_monitor")
        output.start()
        _until(lambda: SOURCE_NAME.encode() in _pactl("list", "sources", "short"))
        with (
            _signal(tmp_path / "monitor.raw", name, sample),
            _consumer(SOURCE_NAME) as virtual,
            _consumer("ff_test_monitor.monitor") as local,
        ):
            live.set_monitoring(True)
            _receive(local, sample)
            assert live.status.monitoring and not live.status.sending
            _assert_silent(virtual)

            # No AFX runtime configuration injects a startup error.
            live.configure_processing(bypass=False)
            live.set_enabled(True)
            _until(lambda: "AFX error (muted)" in live.status.reason)
            _assert_silent(virtual)
            _assert_silent(local)
            live.set_enabled(False)
            live.configure_processing(bypass=False, raw_fallback=True)
            _receive(local, sample)
            _assert_silent(virtual)
            live.set_enabled(True)
            _receive(virtual, sample)
            assert live.status.sending and "raw fallback" in live.status.reason

            live.set_source("missing-test-source")
            _until(lambda: "unavailable" in live.status.reason)
            _assert_silent(virtual)
            _assert_silent(local)
            live.set_source(name)
            _receive(virtual, sample)

            live.set_enabled(False)
            _receive(local, sample)
            _assert_silent(virtual)
            live.set_monitoring(False)
            _assert_silent(local)
            _until(lambda: not _live_streams())
    finally:
        live.close()
        output.close()
        _pactl("unload-module", sink.decode())


@contextmanager
def _voiced_pulses(path, name):
    """Emit short synthesized utterances with gaps for a voice denoiser."""
    words = ("zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine")
    utterances = []
    for word in words:
        pcm = subprocess.check_output(
            [
                "ffmpeg", "-v", "error", "-f", "lavfi", "-i", f"flite=text={word}:voice=slt",
                "-ar", "48000", "-ac", "1", "-f", "s16le", "-",
            ],
            timeout=5,
        )
        assert len(pcm) <= 144_000
        utterances.append(pcm.ljust(144_000, b"\0"))
    with _signal(path, name, b"".join(utterances), prebuilt=True):
        yield


def _measure_voiced_delay(direct, virtual, live, *, block_count=900):
    # Compare energy envelopes in consecutive windows. AFX can attenuate
    # individual syllables enough to move or remove an amplitude crossing.
    pcm = {direct: bytearray(), virtual: bytearray()}
    first_byte_time = {}
    deadline = time.monotonic() + block_count / 100 + 4
    while min(map(len, pcm.values())) < block_count * BLOCK_BYTES:
        assert time.monotonic() < deadline
        readable, _, _ = select([direct, virtual], [], [], 0.1)
        for fd in readable:
            chunk = os.read(fd, BLOCK_BYTES)
            assert chunk
            first_byte_time.setdefault(fd, time.monotonic())
            pcm[fd].extend(chunk)
        assert not live.status.reason
    envelopes = {}
    for fd, payload in pcm.items():
        samples = np.frombuffer(payload[:block_count * BLOCK_BYTES], dtype="<i2").astype(np.float32)
        envelopes[fd] = np.sqrt(np.mean(samples.reshape(block_count, -1) ** 2, axis=1))
    delays = []
    time_offset = 1000 * (first_byte_time[virtual] - first_byte_time[direct])
    for begin in range(0, block_count, 180):
        reference = envelopes[direct][begin:begin + 180]
        observed = envelopes[virtual][begin:begin + 180]
        reference = reference - reference.mean()
        observed = observed - observed.mean()
        scale = np.linalg.norm(reference) * np.linalg.norm(observed)
        assert scale > 0
        correlation = np.correlate(observed, reference, mode="full") / scale
        center = len(reference) - 1
        nearby = correlation[center - 30:center + 31]
        assert nearby.max() > 0.35
        delays.append(time_offset + (int(nearby.argmax()) - 30) * 10)
    assert max(map(abs, delays)) < 350
    return delays


@pytest.mark.skipif(
    os.environ.get("FRAME_FORGE_TEST_PIPEWIRE_ISOLATED") != "1"
    or os.environ.get("FRAME_FORGE_TEST_NATIVE_AFX") != "1",
    reason="requires isolated PipeWire, local AFX SDK and a CUDA GPU",
)
def test_live_native_cleanup_transition_and_delay(tmp_path):
    _assert_isolated_runtime()
    config = load_runtime_config()
    name = "ff_synthetic_afx"
    output = VirtualMicrophone()
    live = LiveMicrophone(output, name, config)
    try:
        output.start()
        _until(_virtual_source_index)
        source_index = _virtual_source_index()
        with _voiced_pulses(tmp_path / "voiced.raw", name):
            with _consumer(SOURCE_NAME) as virtual:
                _assert_silent(virtual)
            results = {}
            for version, noise, room_echo in (
                (1, False, False), (1, True, False), (2, True, False),
                (2, False, True), (2, True, True),
            ):
                for rate in (48_000, 16_000):
                    label = f"{rate // 1000} kHz"
                    settings = AfxSettings(
                        sample_rate=rate, noise_removal=noise, room_echo_removal=room_echo, denoiser_version=version,
                    )
                    effect = "Bypass" if settings.bypass else settings.cleanup_effect
                    if effect == "denoiser":
                        effect = f"Denoiser v{version}"
                    label = f"{effect} {label}"
                    live.configure_processing(settings=settings)
                    live.set_enabled(True)
                    _until(lambda: live.status.sending, timeout=30)
                    assert not live.status.reason
                    with _consumer(name) as direct, _consumer(SOURCE_NAME) as virtual:
                        results[label] = _measure_voiced_delay(direct, virtual, live)
                        if noise:
                            revision = live._revision
                            live.configure_processing(settings=replace(settings, strength=45))
                            assert live._revision == revision
                            _read(virtual, 24 * BLOCK_BYTES)
                    assert live.status.sending and not live.status.reason
                    assert _virtual_source_index() == source_index
            live.set_enabled(False)
            with _consumer(SOURCE_NAME) as virtual:
                _assert_silent(virtual)
            for label, delays in results.items():
                p95 = quantiles(delays, n=20, method="inclusive")[-1]
                print(f"{label} relative to direct (ms): "
                      f"{delays}, median {median(delays):.1f}, p95 {p95:.1f}")
    finally:
        live.close()
        output.close()


@pytest.mark.skipif(
    os.environ.get("FRAME_FORGE_TEST_PIPEWIRE_ISOLATED") != "1"
    or os.environ.get("FRAME_FORGE_TEST_NATIVE_AFX") != "1",
    reason="requires isolated PipeWire, local AFX SDK and a CUDA GPU",
)
def test_live_native_studio_voice_profile_switch_and_cleanup_chain(tmp_path):
    _assert_isolated_runtime()
    name = "ff_synthetic_studio"
    output = VirtualMicrophone()
    live = LiveMicrophone(output, name, load_runtime_config())
    try:
        output.start()
        _until(_virtual_source_index)
        source_index = _virtual_source_index()
        with _voiced_pulses(tmp_path / "voiced.raw", name):
            with _consumer(SOURCE_NAME) as virtual:
                _assert_silent(virtual)
            cleanup_modes = (
                (2, True, False), (1, True, False), (1, False, True), (1, True, True),
            )
            settings_matrix = [AfxSettings(studio_voice=True, mic_profile=profile) for profile in (-1, 5)]
            for version, noise, room_echo in cleanup_modes:
                cleanup = AfxSettings(denoiser_version=version, noise_removal=noise, room_echo_removal=room_echo)
                settings_matrix.extend([
                    cleanup,
                    replace(cleanup, studio_voice=True),
                    replace(cleanup, studio_voice=True, mic_profile=5),
                ])
            for settings in settings_matrix:
                revision = live._revision
                live.configure_processing(settings=settings)
                assert live._revision > revision
                live.set_enabled(True)
                _until(lambda: live.status.sending, timeout=30)
                assert not live.status.reason
                with _consumer(name) as direct, _consumer(SOURCE_NAME) as virtual:
                    chained = settings.cleanup_enabled and settings.studio_voice
                    long_chain = chained and settings.mic_profile == -1
                    delays = _measure_voiced_delay(direct, virtual, live, block_count=2700 if long_chain else 900)
                if chained:
                    drift = median(delays[-3:]) - median(delays[:3])
                    assert drift <= 30, delays
                assert live.status.sending and not live.status.reason
                assert _virtual_source_index() == source_index
                p95 = quantiles(delays, n=20, method="inclusive")[-1]
                names = []
                if settings.cleanup_enabled:
                    names.append(f"{settings.cleanup_effect} v{settings.denoiser_version}")
                if settings.studio_voice:
                    names.append(f"Studio Voice profile {settings.mic_profile}")
                print(f"{' → '.join(names)} vs direct: median {median(delays):.1f} ms, "
                      f"p95 {p95:.1f} ms, windows {delays}")
            live.set_enabled(False)
            with _consumer(SOURCE_NAME) as virtual:
                _assert_silent(virtual)
    finally:
        live.close()
        output.close()
