"""On-demand session for the optional NVIDIA Audio Effects denoiser."""

import json
import os
import socket
import subprocess
import sys
from contextlib import ExitStack
from types import TracebackType
from typing import Self

from frame_forge.afx_status import AfxDenoiserState, detect_afx_denoiser
from frame_forge.config import RuntimeConfig
from frame_forge.logger import get_logger

_START_TIMEOUT = 60.0
_CLOSE_TIMEOUT = 5.0
_DISK_ERRORS = {
    AfxDenoiserState.GPU_UNAVAILABLE: "CUDA device or driver unavailable",
    AfxDenoiserState.GPU_UNSUPPORTED: "CUDA device unsupported by AFX",
    AfxDenoiserState.CORE_MISSING: "AFX core SDK or shared runtime missing",
    AfxDenoiserState.DENOISER_MISSING: "AFX denoiser library or 48 kHz model missing",
}


class AfxDenoiserError(RuntimeError):
    """Failure to start or use an AFX session, with the disk state when applicable."""

    def __init__(self, message: str, *, state: AfxDenoiserState | None = None) -> None:
        super().__init__(message)
        self.state = state


class AfxDenoiserSession:
    """Synchronous, single-caller session. Use as a context manager or close explicitly."""

    def __init__(self, config: RuntimeConfig) -> None:
        status = detect_afx_denoiser(config)
        paths = status.paths
        if status.state != AfxDenoiserState.READY_ON_DISK or paths is None:
            message = _DISK_ERRORS.get(status.state, "AFX denoiser paths unavailable")
            raise AfxDenoiserError(f"{message} (CUDA device {config.gpu_id})", state=status.state)

        # The core opens the unversioned feature name. glibc reads its search path at
        # process startup, and this keeps the AFX SDK separate from the video SDKs.
        env = os.environ.copy()
        lib_dirs = [
            str(paths.feature_library.parent.absolute()),
            str(paths.runtime_lib_dir.absolute()),
            *(directory for directory in env.get("LD_LIBRARY_PATH", "").split(os.pathsep) if directory),
        ]
        env["LD_LIBRARY_PATH"] = os.pathsep.join(dict.fromkeys(lib_dirs))

        self._worker = None
        with ExitStack() as resources:
            try:
                # Reap after closing the connection so an idle worker sees EOF.
                resources.callback(self._reap_worker)
                connection, worker_connection = socket.socketpair()
                with worker_connection:
                    self._connection = resources.enter_context(connection)
                    self._connection.settimeout(_START_TIMEOUT)
                    self._channel = resources.enter_context(connection.makefile("rb"))
                    worker_fd = worker_connection.fileno()
                    self._worker = subprocess.Popen(
                        [
                            sys.executable, "-m", "frame_forge.effects.afx_denoiser_worker",
                            str(worker_fd),
                            str(config.gpu_id),
                            str(paths.core_library.absolute()),
                            str(paths.feature_library.absolute()),
                            str(paths.runtime_lib_dir.absolute()),
                            str(paths.model.absolute()),
                        ],
                        env=env,
                        pass_fds=(worker_fd,),
                    )
            except OSError as exc:
                raise AfxDenoiserError(f"Could not start AFX worker: {exc}") from exc

            response = self._read_response("startup")
            self.input_samples = response["input_samples"]
            self.output_samples = response["output_samples"]
            self._resources = resources.pop_all()
        self._closed = False

    def _read_response(self, operation: str) -> dict:
        try:
            line = self._channel.readline()
        except TimeoutError as exc:
            raise AfxDenoiserError(f"AFX worker timed out during {operation}") from exc
        except OSError as exc:
            raise AfxDenoiserError(f"AFX worker connection failed during {operation}: {exc}") from exc

        if not line:
            try:
                status = self._worker.wait(timeout=_CLOSE_TIMEOUT)
            except subprocess.TimeoutExpired as exc:
                raise AfxDenoiserError(f"AFX worker disconnected during {operation}") from exc
            raise AfxDenoiserError(f"AFX worker exited during {operation} (status {status})")

        try:
            response = json.loads(line)
        except ValueError as exc:
            raise AfxDenoiserError(f"Invalid AFX worker response during {operation}") from exc
        if "error" in response:
            raise AfxDenoiserError(response["error"])
        return response

    def _reap_worker(self) -> None:
        if self._worker is not None:
            try:
                self._worker.wait(timeout=_CLOSE_TIMEOUT)
            except subprocess.TimeoutExpired:
                self._worker.kill()
                self._worker.wait()

    def close(self) -> None:
        """Destroy the native effect and reap the worker. Repeated calls are safe."""
        if self._closed:
            return
        self._closed = True
        with self._resources:
            self._connection.settimeout(_CLOSE_TIMEOUT)
            try:
                self._connection.sendall(b"close\n")
            except OSError as exc:
                raise AfxDenoiserError(f"Could not close AFX worker: {exc}") from exc
            self._read_response("shutdown")

    def __enter__(self) -> Self:
        return self

    def __exit__(
        self, exc_type: type[BaseException] | None, exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        try:
            self.close()
        except AfxDenoiserError:
            if exc is None:
                raise
            get_logger("afx_denoiser").exception("AFX session cleanup failed")
