import json
import os
import socket
import subprocess
import sys
from collections.abc import Iterator
from dataclasses import replace
from time import perf_counter
from unittest.mock import Mock, patch

import numpy as np
import pytest
from numpy.typing import NDArray

from frame_forge.afx_settings import AfxSettings
from frame_forge.afx_status import (
    AfxDenoiserPaths,
    AfxDenoiserState,
    AfxDenoiserStatus,
    detect_afx_denoiser,
)
from frame_forge.config import RuntimeConfig, load_runtime_config, resolve_paths
from frame_forge.devices.live_audio_processing import LiveDenoiser
from frame_forge.effects import afx_denoiser, afx_denoiser_worker
from frame_forge.effects.afx_denoiser import AfxDenoiserError, AfxDenoiserSession
from frame_forge.effects.afx_pipeline import AfxPipelineSession


@pytest.mark.parametrize(
    ("device", "expected"),
    [
        (("", None), AfxDenoiserState.GPU_UNAVAILABLE),
        (("Supported GPU", (8, 9)), AfxDenoiserState.CORE_MISSING),
    ],
)
def test_unavailable_session_does_not_start_worker(tmp_path, monkeypatch, device, expected):
    launch = Mock()
    monkeypatch.setattr(afx_denoiser.subprocess, "Popen", launch)
    probe_gpu = Mock(return_value=device)
    monkeypatch.setattr("frame_forge.afx_status.cuda_device", probe_gpu)
    config = RuntimeConfig(resolve_paths(tmp_path), gpu_id=2)

    with pytest.raises(AfxDenoiserError, match="CUDA device 2") as exc:
        AfxDenoiserSession(config)

    assert exc.value.state is expected
    with AfxDenoiserSession(config, bypass=True) as bypass:
        pcm = np.array([-1.0, 0.1, -0.0, 0.5, 1.0], dtype=np.float32)[::2]
        [output] = bypass.process_blocks([pcm])
        assert output.tobytes() == pcm.tobytes()
    probe_gpu.assert_called_once_with(2)
    launch.assert_not_called()


@pytest.mark.parametrize(
    ("samples", "message"),
    [
        (np.zeros((2, 1), dtype=np.float32), "one-dimensional float32"),
        (np.zeros(2, dtype=np.int16), "one-dimensional float32"),
        (np.array([np.nan], dtype=np.float32), "finite and in"),
        (np.array([np.inf], dtype=np.float32), "finite and in"),
        (np.array([-1.01, 1.01], dtype=np.float32), "finite and in"),
    ],
)
def test_invalid_pcm_is_reported_in_bypass(tmp_path, samples, message):
    config = RuntimeConfig(resolve_paths(tmp_path))
    with AfxDenoiserSession(config, bypass=True) as session, pytest.raises(ValueError, match=message):
        list(session.process_blocks([samples]))


@pytest.mark.parametrize(
    ("program", "message", "exit_status"),
    [
        ("import os; os._exit(23)", r"exited during startup \(status 23\)", 23),
        ("import time; time.sleep(20)", "timed out during startup", -9),
    ],
)
def test_failed_worker_is_reaped(tmp_path, monkeypatch, program, message, exit_status):
    config = RuntimeConfig(resolve_paths(tmp_path))
    paths = AfxDenoiserPaths(tmp_path / "core.so", tmp_path / "feature.so", tmp_path, tmp_path / "model")
    status = AfxDenoiserStatus(AfxDenoiserState.READY_ON_DISK, "Test GPU", "89", paths)
    monkeypatch.setattr(afx_denoiser, "detect_afx_denoiser", lambda *_args: status)
    monkeypatch.setattr(afx_denoiser, "_START_TIMEOUT", 1.0)
    monkeypatch.setattr(afx_denoiser, "_CLOSE_TIMEOUT", 0.2)
    start = afx_denoiser.subprocess.Popen
    open_socket_pair = socket.socketpair
    workers = []
    endpoints = []

    def launch(_command, **kwargs):
        worker = start([sys.executable, "-c", program], **kwargs)
        workers.append(worker)
        return worker

    def socketpair():
        pair = open_socket_pair()
        endpoints.extend(pair)
        return pair

    monkeypatch.setattr(afx_denoiser.subprocess, "Popen", launch)
    monkeypatch.setattr(afx_denoiser.socket, "socketpair", socketpair)
    with pytest.raises(AfxDenoiserError, match=message):
        AfxDenoiserSession(config)
    # Check returncode before calling poll/wait so the test cannot reap an abandoned worker.
    assert [worker.returncode for worker in workers] == [exit_status]
    assert [endpoint.fileno() for endpoint in endpoints] == [-1, -1]


@pytest.mark.parametrize(
    ("stage", "message", "destroyed"),
    [
        ("driver", "insufficient driver", False),
        ("symbol", "NvAFX_Load", False),
        ("create", "NvAFX_CreateEffect", True),
        ("configure", "NvAFX_SetU32", True),
        ("load", "NvAFX_Load", True),
    ],
)
def test_native_startup_failure_frees_partial_effect(tmp_path, stage, message, destroyed):
    cuda = Mock()
    cuda.cudaSetDevice.return_value = 35 if stage == "driver" else 0
    cuda.cudaGetErrorString.return_value = b"insufficient driver"
    core = Mock()

    def create(_selector, output):
        output._obj.value = 42
        return 6 if stage == "create" else 0

    core.NvAFX_CreateEffect.side_effect = create
    core.NvAFX_DestroyEffect.return_value = 0
    core.NvAFX_SetString.return_value = 0
    core.NvAFX_SetU32.return_value = 3 if stage == "configure" else 0
    core.NvAFX_Load.return_value = 8 if stage == "load" else 0
    if stage == "symbol":
        del core.NvAFX_Load

    reader, writer = socket.socketpair()
    with reader, writer, patch.object(afx_denoiser_worker.ctypes, "CDLL", side_effect=[cuda, core, Mock()]):
        afx_denoiser_worker._serve(
            writer, 2, tmp_path / "core.so", tmp_path / "feature.so", tmp_path, tmp_path / "model",
        )
        with reader.makefile("rb") as stream:
            response = json.loads(stream.readline())

    assert message in response["error"]
    cuda.cudaSetDevice.assert_called_once_with(2)
    assert core.NvAFX_DestroyEffect.call_count == int(destroyed)
    if destroyed:
        assert core.NvAFX_DestroyEffect.call_args.args[0].value == 42


def test_native_run_error_is_reported_and_effect_destroyed(tmp_path, monkeypatch):
    class RunFailure(afx_denoiser_worker._NativeDenoiser):
        def __init__(self, *_args):
            self._handle = afx_denoiser_worker.ctypes.c_void_p(42)
            self._core = Mock()
            self._core.NvAFX_Run.side_effect = fail_run
            self._core.NvAFX_DestroyEffect.return_value = 0

        def load(self, _model, _mic_profile, _profile_model):
            return 4, 4

    def fail_run(_effect, inputs, outputs, num_samples, num_channels):
        assert (num_samples, num_channels) == (4, 1)
        assert inputs[0][:num_samples] == [-1.0, 0.5, 0.0, 0.0]
        assert outputs[0][:num_samples] == [0.0] * num_samples
        return 14

    effect = RunFailure()
    monkeypatch.setattr(afx_denoiser_worker, "_NativeDenoiser", lambda *_args: effect)
    caller, worker = socket.socketpair()
    with caller, worker, caller.makefile("rb") as responses:
        pcm = np.array([-1.0, 0.5, 0.0, 0.0], dtype=np.float32)
        caller.sendall(b"run\n" + pcm.tobytes())
        afx_denoiser_worker._serve(
            worker, 2, tmp_path / "core.so", tmp_path / "feature.so", tmp_path, tmp_path / "model",
        )
        assert json.loads(responses.readline()) == {"input_samples": 4, "output_samples": 4}
        assert "NvAFX_Run: AFX status 14 (CUDA operation failed)" in json.loads(
            responses.readline(),
        )["error"]
    effect._core.NvAFX_DestroyEffect.assert_called_once_with(effect._core.NvAFX_Run.call_args.args[0])


@pytest.mark.skipif(
    os.environ.get("FRAME_FORGE_TEST_NATIVE_AFX") != "1", reason="requires local AFX SDK and CUDA GPU",
)
def test_local_afx_session_recovers_and_can_be_reopened(tmp_path, monkeypatch):
    config = load_runtime_config()
    status = detect_afx_denoiser(config)
    assert status.state is AfxDenoiserState.READY_ON_DISK
    assert status.paths is not None
    monkeypatch.delenv("LD_LIBRARY_PATH", raising=False)

    # Simulate files disappearing between the successful disk check and native startup.
    for field, filename, message in (
        ("core_library", "missing-core.so", "missing-core.so"),
        ("feature_library", "missing-feature.so", "missing-feature.so"),
        ("model", "missing-model.trtpkg", "NvAFX_Load"),
    ):
        missing = replace(status, paths=replace(status.paths, **{field: tmp_path / filename}))
        with (
            patch.object(afx_denoiser, "detect_afx_denoiser", return_value=missing),
            pytest.raises(AfxDenoiserError, match=message),
        ):
            AfxDenoiserSession(config)

    for _ in range(2):
        with AfxDenoiserSession(config) as session:
            assert (session.input_samples, session.output_samples) == (480, 480)
            assert session._worker.poll() is None
        session.close()
        assert session._worker.returncode == 0
    assert "LD_LIBRARY_PATH" not in os.environ


@pytest.mark.skipif(
    os.environ.get("FRAME_FORGE_TEST_NATIVE_AFX") != "1", reason="requires local AFX SDK and CUDA GPU",
)
@pytest.mark.parametrize("rate", [16_000, 48_000])
@pytest.mark.parametrize(("noise", "room_echo"), [(True, False), (False, True), (True, True)])
def test_local_cleanup_processes_synthetic_pcm_with_partial_final_block(rate, noise, room_echo):
    time = np.arange(48_013) / 48_000
    rng = np.random.default_rng(42)
    pcm = 0.25 * np.sin(2 * np.pi * 220 * time) + rng.normal(0.0, 0.12, time.size)
    pcm = np.clip(pcm, -1.0, 1.0).astype(np.float32)
    original = pcm.copy()
    chunks = [pcm[:478], pcm[478:479], pcm[479:4097], pcm[4097:]]
    config = load_runtime_config()

    with AfxPipelineSession(config, AfxSettings(sample_rate=rate)) as session:
        bypass = np.concatenate(list(session.process_blocks(chunks)))
    settings = AfxSettings(sample_rate=rate, noise_removal=noise, room_echo_removal=room_echo)
    with AfxPipelineSession(config, settings) as session:
        assert session.input_samples == rate // 100
        blocks = list(session.process_blocks(chunks))
        assert len(blocks[-1]) == 13
        assert all(len(block) == 480 for block in blocks[:-1])
        denoised = np.concatenate(blocks)

    assert pcm.tobytes() == bypass.tobytes() == original.tobytes()
    assert denoised.shape == pcm.shape
    assert denoised.dtype == np.float32
    assert np.isfinite(denoised).all()
    assert np.any(denoised)
    assert np.any(denoised != bypass)

    live = LiveDenoiser(config, settings)
    try:
        transport = (pcm[:48_000] * 32768).astype("<i2").reshape(-1, 480)
        live_blocks = [live.process(block.tobytes()) for block in transport]
        assert all(len(block) == 960 for block in live_blocks)
        assert any(block != original_block.tobytes() for block, original_block in zip(live_blocks, transport, strict=True))
        assert np.any(np.frombuffer(b"".join(live_blocks), dtype="<i2"))
    finally:
        live.close()


@pytest.mark.skipif(
    os.environ.get("FRAME_FORGE_TEST_NATIVE_AFX") != "1", reason="requires local AFX SDK and CUDA GPU",
)
@pytest.mark.parametrize("rate", [16_000, 48_000])
@pytest.mark.parametrize(("version", "room_echo"), [(1, False), (2, False), (2, True)])
def test_local_cleanup_strength_changes_pcm_in_running_session(rate, version, room_echo):
    config = load_runtime_config()
    status = detect_afx_denoiser(config, rate, version)
    assert status.paths is not None
    family = "denoiser" if version == 1 else "denoiser_v2"
    assert status.paths.model.name == f"{family}_{rate // 1000}k.trtpkg"

    pcm = np.random.default_rng(42).uniform(-0.3, 0.3, 48_000).astype(np.float32)
    outputs = []
    settings = AfxSettings(
        sample_rate=rate, noise_removal=True, room_echo_removal=room_echo, denoiser_version=version,
    )
    for strength in (0, 100):
        with AfxPipelineSession(config, settings) as session:
            stream = session.process_blocks((pcm,))
            next(stream)
            worker = session._worker
            session.set_strength(strength)
            outputs.append(np.concatenate(list(stream)))
            assert session._worker is worker and worker.poll() is None

    delta = np.max(np.abs(outputs[0] - outputs[1]))
    assert np.isfinite(delta) and delta > 0.01
    label = "Combined" if room_echo else f"Denoiser v{version}"
    print(f"{label}, {rate // 1000} kHz, peak PCM strength difference: {delta:.4f}")


@pytest.mark.skipif(
    os.environ.get("FRAME_FORGE_TEST_NATIVE_AFX") != "1", reason="requires local AFX SDK and CUDA GPU",
)
def test_native_cleanup_and_studio_voice_chain_keeps_pace():
    config = load_runtime_config()
    speech = subprocess.check_output([
        "ffmpeg", "-v", "error", "-f", "lavfi", "-i", "flite=text=Frame Forge tests the live microphone:voice=slt",
        "-ar", "48000", "-ac", "1", "-f", "f32le", "-",
    ], timeout=5)
    sample = np.frombuffer(speech, dtype="<f4")
    sample = np.pad(sample, (0, -sample.size % 480 + 9600))
    sample += np.random.default_rng(42).normal(0, 0.015, sample.size).astype(np.float32)
    sample = np.clip(sample, -1, 1)

    def run(settings: AfxSettings, block_count: int) -> NDArray[np.float32]:
        chunks = np.resize(sample, block_count * 480).reshape(-1, 480)
        with AfxPipelineSession(config, settings) as session:
            consumed = 0

            def input_blocks() -> Iterator[NDArray[np.float32]]:
                nonlocal consumed
                for block in chunks:
                    consumed += 1
                    yield block

            start = perf_counter()
            result = []
            for block in session.process_blocks(input_blocks()):
                assert block.shape == (480,)
                result.append(block)
                assert consumed == len(result)
            elapsed = perf_counter() - start
        assert len(result) == block_count
        output = np.concatenate(result)
        assert np.isfinite(output).all() and np.any(output)
        if settings.studio_voice and settings.cleanup_enabled:
            print(f"{settings.cleanup_effect} v{settings.denoiser_version} → profile {settings.mic_profile}: "
                  f"{elapsed * 1000 / block_count:.2f} ms/block ({block_count} blocks)")
            assert elapsed < block_count * 0.010
        return output

    solo_voices = {
        profile: run(AfxSettings(studio_voice=True, mic_profile=profile), 300)
        for profile in (-1, 0, 1, 2, 3, 4, 5)
    }
    for version, noise, room_echo in (
        (2, True, False), (1, True, False), (1, False, True), (1, True, True),
    ):
        cleanup = AfxSettings(denoiser_version=version, noise_removal=noise, room_echo_removal=room_echo)
        cleanup_only = run(cleanup, 300)
        for profile, voice_only in solo_voices.items():
            output = run(replace(cleanup, studio_voice=True, mic_profile=profile), 3000 if profile == -1 else 300)
            assert np.max(np.abs(output[:cleanup_only.size] - cleanup_only)) > 1e-4
            assert np.max(np.abs(output[:voice_only.size] - voice_only)) > 1e-4
