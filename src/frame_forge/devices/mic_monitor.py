"""Read-only PipeWire/Pulse microphone level monitor and speaking-gate ramp."""

from __future__ import annotations

import math
import shutil
import struct
import subprocess
import threading
from collections.abc import Callable

from frame_forge.logger import get_logger

log = get_logger("devices.mic_monitor")


class SpeakingGate:
    """Threshold, hold and linear alpha ramp, isolated from audio capture."""

    def __init__(self) -> None:
        self._last_speech = 0.0
        self._alpha = 0.0
        self._last_update = 0.0

    def update(
        self, level_db: float, now: float, threshold_db: float, hold_ms: int, ramp_ms: int, target: float
    ) -> tuple[float, bool]:
        speaking = level_db >= threshold_db
        if speaking:
            self._last_speech = now
        return self.value(now, hold_ms, ramp_ms, target), speaking

    def value(self, now: float, hold_ms: int, ramp_ms: int, target: float) -> float:
        desired = target if self._last_speech and (now - self._last_speech) * 1000 < hold_ms else 0.0
        elapsed_ms = max(0.0, (now - self._last_update) * 1000.0) if self._last_update else 0.0
        self._last_update = now
        step = target if ramp_ms <= 0 else target * elapsed_ms / ramp_ms
        if self._alpha < desired:
            self._alpha = min(desired, self._alpha + step)
        elif self._alpha > desired:
            self._alpha = max(desired, self._alpha - step)
        return self._alpha


class MicMonitor:
    """Capture raw PCM from the default source without changing PipeWire routing."""

    def __init__(self, callback: Callable[[float], None]) -> None:
        self.callback = callback
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._process: subprocess.Popen[bytes] | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self) -> None:
        if self.running:
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="ff-mic-monitor", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        process = self._process
        if process is not None and process.poll() is None:
            process.terminate()
        thread = self._thread
        if thread is not None and thread.is_alive():
            thread.join(timeout=2.0)
        self._thread = None

    def _run(self) -> None:
        commands: list[list[str]] = []
        pw_cat = shutil.which("pw-cat")
        parec = shutil.which("parec")
        if pw_cat:
            commands.append([pw_cat, "--record", "--raw", "--rate", "16000", "--channels", "1", "--format", "s16", "-"])
        if parec:
            commands.append([parec, "--raw", "--rate=16000", "--channels=1", "--format=s16le"])
        if not commands:
            log.warning("Neither pw-cat nor parec is available; microphone gate remains silent")
            return
        while not self._stop.is_set():
            for command in commands:
                if self._stop.is_set():
                    return
                try:
                    self._process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
                    assert self._process.stdout is not None
                    while not self._stop.is_set():
                        chunk = self._process.stdout.read(3200)
                        if not chunk:
                            break
                        usable = len(chunk) - (len(chunk) % 2)
                        if usable:
                            samples = struct.unpack(f"<{usable // 2}h", chunk[:usable])
                            rms = math.sqrt(sum(value * value for value in samples) / len(samples))
                            db = 20.0 * math.log10(max(rms / 32768.0, 1e-6))
                            self.callback(db)
                    if self._process.poll() is None:
                        self._process.terminate()
                    self._process.wait(timeout=1.0)
                    self._process = None
                except (OSError, subprocess.SubprocessError) as exc:
                    log.debug("Microphone monitor command failed (%s): %s", command[0], exc)
                    self._process = None
            self._stop.wait(0.25)
