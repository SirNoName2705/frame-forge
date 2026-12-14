"""Run live denoising with a separate NVIDIA VSR runtime."""

from __future__ import annotations

import multiprocessing
from contextlib import suppress
from multiprocessing.connection import Connection
from multiprocessing.shared_memory import SharedMemory
from pathlib import Path

import numpy as np


def _process_frames(
    connection: Connection,
    memory_name: str,
    width: int,
    height: int,
    quality: int,
    strength: float,
    nvidia_dir: Path,
    gpu_id: int,
) -> None:
    from frame_forge.effects.vsr import VideoSuperResolution

    memory = SharedMemory(memory_name)
    frame = np.ndarray((height, width, 3), dtype=np.uint8, buffer=memory.buf)
    engine = None
    try:
        engine = VideoSuperResolution(
            width, height, quality=quality, strength=strength, nvidia_dir=nvidia_dir, gpu_id=gpu_id
        )
        connection.send(None)
        while (strength := connection.recv()) is not None:
            np.copyto(frame, engine.process(frame, strength=strength))
            connection.send(None)
    except (EOFError, BrokenPipeError):
        pass
    except (AttributeError, OSError, RuntimeError, ValueError) as exc:
        with suppress(OSError):
            connection.send(str(exc))
    finally:
        try:
            if engine is not None:
                engine.close()
        finally:
            del frame
            memory.close()
            connection.close()


class IsolatedDenoise:
    """Prevent NGX memory retention when live denoise and VSR use separate handles."""

    def __init__(
        self,
        width: int,
        height: int,
        *,
        quality: int,
        strength: float,
        nvidia_dir: Path,
        gpu_id: int,
    ) -> None:
        from frame_forge.effects.vsr import vsr_runtime_installed

        if not vsr_runtime_installed(nvidia_dir):
            raise FileNotFoundError("The local NVIDIA Video Super Resolution runtime is unavailable")

        self._strength = strength
        self._memory = SharedMemory(create=True, size=height * width * 3)
        self._frame: np.ndarray | None = np.ndarray(
            (height, width, 3), dtype=np.uint8, buffer=self._memory.buf
        )
        context = multiprocessing.get_context("spawn")
        self._connection, worker_connection = context.Pipe()
        self._worker = context.Process(
            target=_process_frames,
            args=(worker_connection, self._memory.name, width, height, quality, strength, nvidia_dir, gpu_id),
            name="frame-forge-denoise",
            daemon=True,
        )
        try:
            self._worker.start()
            worker_connection.close()
            self._wait_for_worker(timeout=10)
        except BaseException:
            self.close()
            raise
        finally:
            worker_connection.close()

    def _wait_for_worker(self, timeout: float) -> None:
        if not self._connection.poll(timeout):
            raise RuntimeError("NVIDIA denoise worker timed out")
        try:
            error = self._connection.recv()
        except EOFError as exc:
            raise RuntimeError("NVIDIA denoise worker exited") from exc
        if error is not None:
            raise RuntimeError(error)

    def process(self, frame: np.ndarray, *, strength: float | None = None) -> np.ndarray:
        if self._frame is None:
            raise RuntimeError("NVIDIA denoise worker is closed")
        np.copyto(self._frame, frame)
        self._connection.send(self._strength if strength is None else strength)
        self._wait_for_worker(timeout=3)
        return self._frame.copy()

    def close(self) -> None:
        if self._connection.closed:
            return
        try:
            if self._worker.pid is not None:
                with suppress(OSError):
                    self._connection.send(None)
                self._worker.join(timeout=1)
                if self._worker.is_alive():
                    self._worker.terminate()
                    self._worker.join(timeout=1)
                if self._worker.is_alive():
                    self._worker.kill()
                    self._worker.join()
                self._worker.close()
        finally:
            self._connection.close()
            self._frame = None
            self._memory.close()
            self._memory.unlink()
