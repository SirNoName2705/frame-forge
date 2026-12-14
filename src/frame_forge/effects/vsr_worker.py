"""Run same-size VSR filters with an isolated NVIDIA runtime."""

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

    memory = None
    frame = None
    engine = None
    try:
        memory = SharedMemory(memory_name)
        frame = np.ndarray((height, width, 3), dtype=np.uint8, buffer=memory.buf)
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
            if memory is not None:
                memory.close()
            connection.close()


class IsolatedDenoise:
    """Keep a same-size filter's NGX allocations in a terminable process."""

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
        self._closed = False
        self._connection: Connection | None = None
        self._worker = None
        self._frame: np.ndarray | None = None
        self._memory = SharedMemory(create=True, size=height * width * 3)
        worker_connection = None
        try:
            self._frame = np.ndarray((height, width, 3), dtype=np.uint8, buffer=self._memory.buf)
            context = multiprocessing.get_context("spawn")
            self._connection, worker_connection = context.Pipe()
            self._worker = context.Process(
                target=_process_frames,
                args=(
                    worker_connection, self._memory.name, width, height, quality, strength,
                    nvidia_dir, gpu_id,
                ),
                name=f"frame-forge-vsr-{quality}",
                daemon=True,
            )
            self._worker.start()
            worker_connection.close()
            self._wait_for_worker(timeout=10)
        except BaseException:
            if worker_connection is not None:
                worker_connection.close()
            self.close()
            raise

    def _wait_for_worker(self, timeout: float) -> None:
        assert self._connection is not None
        if not self._connection.poll(timeout):
            raise RuntimeError("NVIDIA VSR worker timed out")
        try:
            error = self._connection.recv()
        except EOFError as exc:
            raise RuntimeError("NVIDIA VSR worker exited") from exc
        if error is not None:
            raise RuntimeError(error)

    def process(self, frame: np.ndarray, *, strength: float | None = None) -> np.ndarray:
        if self._frame is None or self._connection is None:
            raise RuntimeError("NVIDIA VSR worker is closed")
        np.copyto(self._frame, frame)
        self._connection.send(self._strength if strength is None else strength)
        self._wait_for_worker(timeout=3)
        return self._frame.copy()

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        worker, connection = self._worker, self._connection
        try:
            if worker is not None and worker.pid is not None:
                if connection is not None:
                    with suppress(OSError):
                        connection.send(None)
                worker.join(timeout=1)
                if worker.is_alive():
                    worker.terminate()
                    worker.join(timeout=1)
                if worker.is_alive():
                    worker.kill()
                    worker.join()
                worker.close()
        finally:
            if connection is not None:
                connection.close()
            self._frame = None
            try:
                self._memory.close()
            finally:
                with suppress(FileNotFoundError):
                    self._memory.unlink()
