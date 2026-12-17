import json
import os
import socket
import sys
from dataclasses import replace
from unittest.mock import Mock, patch

import pytest

from frame_forge.afx_status import (
    AfxDenoiserPaths,
    AfxDenoiserState,
    AfxDenoiserStatus,
    detect_afx_denoiser,
)
from frame_forge.config import RuntimeConfig, load_runtime_config, resolve_paths
from frame_forge.effects import afx_denoiser, afx_denoiser_worker
from frame_forge.effects.afx_denoiser import AfxDenoiserError, AfxDenoiserSession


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
    monkeypatch.setattr("frame_forge.afx_status.cuda_device", lambda _: device)
    config = RuntimeConfig(resolve_paths(tmp_path), gpu_id=2)

    with pytest.raises(AfxDenoiserError, match="CUDA device 2") as exc:
        AfxDenoiserSession(config)

    assert exc.value.state is expected
    launch.assert_not_called()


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
    monkeypatch.setattr(afx_denoiser, "detect_afx_denoiser", lambda _: status)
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
