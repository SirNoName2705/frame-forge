"""Own a PipeWire source that initially publishes silent 48 kHz mono PCM."""

from __future__ import annotations

import subprocess
from threading import Thread

from frame_forge.logger import get_logger

log = get_logger("virtual_microphone")
SOURCE_NAME = "frame_forge_mic"
SOURCE_LABEL = "Frame Forge Mic"
SAMPLE_RATE = 48_000
BLOCK_BYTES = SAMPLE_RATE // 100 * 2
SILENCE = bytes(BLOCK_BYTES)


class VirtualMicrophone:
    """Keep the virtual source independent of capture, processing and the UI thread."""

    def __init__(self) -> None:
        self._process: subprocess.Popen | None = None
        self._writer: Thread | None = None

    def start(self) -> None:
        if self._process is not None and self._process.poll() is None:
            return
        self.close()
        properties = (
            f'{{ media.class=Audio/Source node.name={SOURCE_NAME} '
            f'node.description="{SOURCE_LABEL}" node.virtual=true priority.session=1 }}'
        )
        try:
            self._process = subprocess.Popen(
                [
                    "pw-cat", "--playback", "--raw", "--target", "0",
                    "--rate", str(SAMPLE_RATE), "--channels", "1", "--format", "s16",
                    "--latency", "10ms", "--properties", properties, "-",
                ],
                stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                bufsize=0, pipesize=4096,
            )
        except OSError as exc:
            log.warning("Could not start %s: %s", SOURCE_LABEL, exc)
            return
        self._writer = Thread(target=self._write_silence, args=(self._process,), daemon=True)
        self._writer.start()

    @staticmethod
    def _write_silence(process: subprocess.Popen) -> None:
        # A full pipe blocks this writer while no client consumes the source.
        assert process.stdin is not None
        try:
            with process.stdin as stream:
                # BLOCK_BYTES is below PIPE_BUF, so each blocking write is atomic.
                while True:
                    stream.write(SILENCE)
        except BrokenPipeError:
            if process.wait() not in (0, -15, -9):
                log.warning("PipeWire stopped publishing %s (status %s)", SOURCE_LABEL, process.returncode)

    def close(self) -> None:
        if self._process is None:
            return
        self._process.terminate()
        try:
            self._process.wait(timeout=0.25)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()
        if self._writer is not None:
            self._writer.join()
        self._process = None
        self._writer = None
