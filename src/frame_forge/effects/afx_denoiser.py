"""On-demand session for an optional NVIDIA Audio Effects Cleanup model."""

import json
import os
import socket
import subprocess
import sys
from collections.abc import Callable, Iterable, Iterator
from contextlib import ExitStack
from types import TracebackType
from typing import Self

import numpy as np
from numpy.typing import NDArray

from frame_forge.afx_settings import STUDIO_VOICE_EFFECT
from frame_forge.afx_status import (
    AfxDenoiserState,
    detect_afx_cleanup,
    detect_afx_denoiser,
    detect_studio_voice,
)
from frame_forge.config import RuntimeConfig
from frame_forge.logger import get_logger

_START_TIMEOUT = 60.0
_RUN_TIMEOUT = 5.0
_CLOSE_TIMEOUT = 5.0
_DISK_ERRORS = {
    AfxDenoiserState.GPU_UNAVAILABLE: "CUDA device or driver unavailable",
    AfxDenoiserState.GPU_UNSUPPORTED: "CUDA device unsupported by AFX",
    AfxDenoiserState.CORE_MISSING: "AFX core SDK or shared runtime missing",
    AfxDenoiserState.DENOISER_MISSING: "AFX feature library or selected model missing",
}


class AfxDenoiserError(RuntimeError):
    """Failure to start or use an AFX session, with the disk state when applicable."""

    def __init__(self, message: str, *, state: AfxDenoiserState | None = None) -> None:
        super().__init__(message)
        self.state = state


class AfxDenoiserSession:
    """Synchronous session for one PCM stream. Use as a context manager or close explicitly."""

    def __init__(
        self, config: RuntimeConfig, *, bypass: bool = False, sample_rate: int = 48_000,
        denoiser_version: int = 1, strength: int = 100, effect: str = "denoiser",
        mic_profile: int = -1,
    ) -> None:
        self._closed = False
        self._strength_supported = effect not in ("dereverb", STUDIO_VOICE_EFFECT)
        self.set_strength(strength)
        self._applied_strength = strength
        self.strength_provider: Callable[[], int] | None = None
        self._resources: ExitStack | None = None
        self._worker = None
        self.input_samples: int | None = None
        self.output_samples: int | None = None
        if bypass:
            return

        if effect == STUDIO_VOICE_EFFECT:
            status = detect_studio_voice(config)
        elif effect == "denoiser":
            status = detect_afx_denoiser(config, sample_rate, denoiser_version)
        else:
            status = detect_afx_cleanup(config, sample_rate, effect)
        paths = status.paths
        if status.state != AfxDenoiserState.READY_ON_DISK or paths is None:
            message = _DISK_ERRORS.get(status.state, "AFX model paths unavailable")
            raise AfxDenoiserError(f"{message} ({effect}, CUDA device {config.gpu_id})", state=status.state)

        if mic_profile != -1 and paths.profile_model is None:
            raise AfxDenoiserError("Studio Voice microphone profile model missing. Open Models & Setup.")

        # The core opens the unversioned feature name. glibc reads its search path at
        # process startup, and this keeps the AFX SDK separate from the video SDKs.
        env = os.environ.copy()
        lib_dirs = [
            str(paths.feature_library.parent.absolute()),
            str(paths.runtime_lib_dir.absolute()),
            *(directory for directory in env.get("LD_LIBRARY_PATH", "").split(os.pathsep) if directory),
        ]
        env["LD_LIBRARY_PATH"] = os.pathsep.join(dict.fromkeys(lib_dirs))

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
                            str(sample_rate),
                            str(denoiser_version),
                            str(strength if self._strength_supported else 100),
                            effect,
                            str(mic_profile),
                            str(paths.profile_model.absolute()) if paths.profile_model else "",
                        ],
                        env=env,
                        pass_fds=(worker_fd,),
                    )
            except OSError as exc:
                raise AfxDenoiserError(f"Could not start AFX worker: {exc}") from exc

            response = self._read_response("startup")
            self.input_samples = response["input_samples"]
            self.output_samples = response["output_samples"]
            self._connection.settimeout(_RUN_TIMEOUT)
            self._resources = resources.pop_all()

    def process_blocks(
        self, chunks: Iterable[NDArray[np.float32]],
    ) -> Iterator[NDArray[np.float32]]:
        """Process one mono stream at the configured model rate and yield the original number of samples.

        Each chunk is a one-dimensional native-endian float32 array with finite
        samples in [-1, 1]. Chunks may have any length. Only the end of the
        stream is zero-padded for the SDK, and padding is removed before yielding.
        In bypass mode, the session yields the validated chunks unchanged and
        leaves both SDK block sizes unset. Consume the stream within the session.
        Invalid PCM raises ValueError and session or SDK errors raise AfxDenoiserError.
        """
        self._require_open()
        block_size = self.input_samples
        if block_size is None:
            for samples in chunks:
                self._require_open()
                _validate_pcm(samples)
                yield samples
            return

        block = np.empty(block_size, dtype=np.float32)
        filled = 0
        for samples in chunks:
            _validate_pcm(samples)
            offset = 0
            while offset < samples.size:
                count = min(block_size - filled, samples.size - offset)
                block[filled:filled + count] = samples[offset:offset + count]
                filled += count
                offset += count
                if filled == block_size:
                    yield self._run_block(block)
                    filled = 0

        if filled:
            block[filled:] = 0
            yield self._run_block(block)[:filled]

    def _require_open(self) -> None:
        if self._closed:
            raise AfxDenoiserError("AFX session is closed")

    def set_strength(self, strength: int) -> None:
        """Apply the intensity at the next block boundary."""
        if type(strength) is not int or not 0 <= strength <= 100:
            raise ValueError("AFX strength must be an integer from 0 to 100")
        self._strength = strength

    def _run_block(self, block: NDArray[np.float32]) -> NDArray[np.float32]:
        self._require_open()
        try:
            strength = self.strength_provider() if self.strength_provider else self._strength
            if self._strength_supported and strength != self._applied_strength:
                self._connection.sendall(f"strength {strength}\n".encode())
                self._read_response("intensity update")
                self._applied_strength = strength
            self._connection.sendall(b"run\n" + block.tobytes())
            self._read_response("NvAFX_Run")
            output = self._channel.read(block.nbytes)
            if len(output) != block.nbytes:
                raise AfxDenoiserError("Incomplete PCM output from AFX worker during NvAFX_Run")
        except (AfxDenoiserError, OSError) as exc:
            # A failed Run ends the worker's command loop or leaves the connection out of sync.
            self._closed = True
            if self._resources is not None:
                self._resources.close()
            if isinstance(exc, AfxDenoiserError):
                raise
            raise AfxDenoiserError(f"AFX worker connection failed during NvAFX_Run: {exc}") from exc
        return np.frombuffer(output, dtype=np.float32)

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
        if self._resources is None:
            return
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


def _validate_pcm(samples: NDArray[np.float32]) -> None:
    if not isinstance(samples, np.ndarray) or samples.ndim != 1 or samples.dtype != np.float32:
        raise ValueError("Expected mono PCM as a one-dimensional float32 array")
    if not np.all((samples >= -1.0) & (samples <= 1.0)):
        raise ValueError("PCM samples must be finite and in [-1, 1]")
