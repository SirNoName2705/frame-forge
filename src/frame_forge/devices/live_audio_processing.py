"""Process and locally monitor verified 48 kHz mono live audio."""

from __future__ import annotations

import os
import subprocess
from collections.abc import Iterator
from contextlib import contextmanager

import numpy as np

from frame_forge.afx_settings import AfxSettings
from frame_forge.config import RuntimeConfig
from frame_forge.devices.virtual_microphone import BLOCK_BYTES, SAMPLE_RATE
from frame_forge.effects.afx_denoiser import AfxDenoiserError
from frame_forge.effects.afx_pipeline import AfxPipelineSession


class LiveDenoiser:
    """Adapt one native 10 ms block at a time to the live PCM transport."""

    def __init__(self, config: RuntimeConfig, settings: AfxSettings) -> None:
        self._session = AfxPipelineSession(config, settings)
        if self._session.transport_block_samples != (BLOCK_BYTES // 2,) * 2:
            self.close()
            raise AfxDenoiserError("The live denoiser requires 480-sample input and output blocks")

    def process(self, pcm: bytes) -> bytes:
        samples = np.frombuffer(pcm, dtype="<i2").astype(np.float32) / 32768.0
        processed, = self._session.process_blocks((samples,))
        return np.clip(np.rint(processed * 32768.0), -32768, 32767).astype("<i2").tobytes()

    def set_strength(self, strength: int) -> None:
        self._session.set_strength(strength)

    def close(self) -> None:
        self._session.close()


@contextmanager
def local_monitor() -> Iterator[int]:
    """Route to the system playback output with bounded, nonblocking writes."""
    with subprocess.Popen(
        [
            "pacat", "--playback", "--raw", f"--rate={SAMPLE_RATE}", "--channels=1",
            "--format=s16le", "--latency-msec=20", "--process-time-msec=10",
        ],
        stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        bufsize=0, pipesize=4096,
    ) as player:
        try:
            assert player.stdin is not None
            fd = player.stdin.fileno()
            os.set_blocking(fd, False)
            yield fd
        finally:
            if player.poll() is None:
                player.kill()
