"""Own a PipeWire source that initially publishes silent 48 kHz mono PCM."""

from __future__ import annotations

import fcntl
import os
import subprocess
import time
from collections import deque
from select import select
from threading import Lock, Thread

from frame_forge.logger import get_logger

log = get_logger("virtual_microphone")
SOURCE_NAME = "frame_forge_mic"
SOURCE_LABEL = "Frame Forge Mic"
SAMPLE_RATE = 48_000
BLOCK_BYTES = SAMPLE_RATE // 100 * 2
SILENCE = bytes(BLOCK_BYTES)
MAX_PENDING_BLOCKS = 2
MAX_BLOCK_AGE = 0.050


class VirtualMicrophone:
    """Keep the virtual source independent of capture, processing and the UI thread."""

    def __init__(self) -> None:
        self._process: subprocess.Popen | None = None
        self._drain_fd: int | None = None
        self._writer: Thread | None = None
        self._closing = False
        self._lock = Lock()
        self._pending: deque[tuple[float, bytes]] = deque(maxlen=MAX_PENDING_BLOCKS)

    @property
    def running(self) -> bool:
        process = self._process
        return process is not None and process.poll() is None

    def submit(self, pcm: bytes) -> None:
        if len(pcm) != BLOCK_BYTES:
            raise ValueError(f"Expected {BLOCK_BYTES} bytes of 48 kHz mono PCM")
        with self._lock:
            self._pending.append((time.monotonic(), pcm))

    def discard(self) -> None:
        with self._lock:
            self._pending.clear()
            if self._drain_fd is not None:
                # The writer shares this lock, so the pipe cannot refill here.
                try:
                    while os.read(self._drain_fd, 4096):
                        pass
                except BlockingIOError:
                    pass

    def start(self) -> None:
        if self.running:
            return
        self.close()
        # Keep draining PCM without a receiver so an idle graph cannot replay
        # a previous live block when a client connects after mute.
        properties = (
            f'{{ media.class=Audio/Source node.name={SOURCE_NAME} '
            f'node.description="{SOURCE_LABEL}" node.virtual=true node.always-process=true '
            'node.pause-on-idle=false priority.session=1 }'
        )
        try:
            read_fd, write_fd = os.pipe()
            try:
                fcntl.fcntl(write_fd, fcntl.F_SETPIPE_SZ, 4096)
                os.set_blocking(write_fd, False)
                # Reopen the read end so draining does not make pw-cat's stdin nonblocking.
                self._drain_fd = os.open(f"/proc/self/fd/{read_fd}", os.O_RDONLY | os.O_NONBLOCK)
                # Disable stdio read-ahead so the pipe owns the pending PCM.
                self._process = subprocess.Popen(
                    [
                        "stdbuf", "-i0", "pw-cat", "--playback", "--raw", "--target", "0",
                        "--rate", str(SAMPLE_RATE), "--channels", "1", "--format", "s16",
                        "--latency", "10ms", "--properties", properties, "-",
                    ],
                    stdin=read_fd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                )
            except OSError:
                os.close(write_fd)
                self._close_drain()
                raise
            finally:
                os.close(read_fd)
        except OSError as exc:
            log.warning("Could not start %s: %s", SOURCE_LABEL, exc)
            return
        self._closing = False
        self._writer = Thread(target=self._write, args=(self._process, write_fd), daemon=True)
        self._writer.start()

    def _write(self, process: subprocess.Popen, fd: int) -> None:
        try:
            while process.poll() is None:
                if not select([], [fd], [], 0.1)[1]:
                    continue
                with self._lock:
                    now = time.monotonic()
                    while self._pending and now - self._pending[0][0] > MAX_BLOCK_AGE:
                        self._pending.popleft()
                    # A nonblocking pipe write below PIPE_BUF is atomic.
                    pcm = self._pending[0][1] if self._pending else SILENCE
                    try:
                        os.write(fd, pcm)
                    except BlockingIOError:
                        continue
                    if self._pending:
                        self._pending.popleft()
        except BrokenPipeError:
            pass
        finally:
            os.close(fd)
        if process.wait() not in (0, -15, -9) and not self._closing:
            log.warning("PipeWire stopped publishing %s (status %s)", SOURCE_LABEL, process.returncode)

    def _close_drain(self) -> None:
        with self._lock:
            if self._drain_fd is not None:
                os.close(self._drain_fd)
                self._drain_fd = None

    def close(self) -> None:
        self._closing = True
        self.discard()
        if self._process is None:
            return
        if self._process.poll() is None:
            self._process.terminate()
        try:
            self._process.wait(timeout=0.25)
        except subprocess.TimeoutExpired:
            self._process.kill()
            self._process.wait()
        if self._writer is not None:
            self._writer.join()
        self._close_drain()
        self._process = None
        self._writer = None
