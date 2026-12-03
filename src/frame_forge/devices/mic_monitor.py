"""Read-only PipeWire/Pulse microphone level monitor and speaking-gate ramp."""

from __future__ import annotations

import math
import shutil
import struct
import subprocess
import threading
from collections.abc import Callable

from frame_forge.devices.audio_hooks import (
    list_pipewire_devices,
    resolve_pipewire_node_id,
    utf8_subprocess_env,
)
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
    """Capture raw PCM from the default or selected PipeWire source without altering system routing."""

    def __init__(self, callback: Callable[[float], None], target_source: str = "") -> None:
        self.callback = callback
        self._target_lock = threading.Lock()
        self._target_source = target_source.strip()
        self._stop = threading.Event()
        self._reload_target = threading.Event()
        self._thread: threading.Thread | None = None
        self._process: subprocess.Popen[bytes] | None = None

    @property
    def running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    @property
    def target_source(self) -> str:
        with self._target_lock:
            return self._target_source

    def set_target_source(self, target_source: str) -> None:
        """Select a specific PipeWire input source (or '' for system default) with live hot-swap."""
        clean = target_source.strip()
        with self._target_lock:
            if clean == self._target_source:
                return
            self._target_source = clean
            self._reload_target.set()
            proc = self._process
        if proc is not None and proc.poll() is None:
            proc.terminate()

    def start(self, target_source: str | None = None) -> None:
        if target_source is not None:
            self.set_target_source(target_source)
        if self.running:
            return
        self._stop.clear()
        self._reload_target.clear()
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

    def _build_commands(self, target_spec: str) -> list[list[str]]:
        commands: list[list[str]] = []
        pw_cat = shutil.which("pw-cat")
        parec = shutil.which("parec")

        target_args_pw: list[str] = []
        if target_spec:
            _, sources = list_pipewire_devices()
            node_id = resolve_pipewire_node_id(target_spec, kind="source", candidates=sources)
            if node_id is None:
                log.debug("Selected Mic Gate source '%s' not currently present in PipeWire", target_spec)
                return []
            # pw-cat targets a node name or object serial. wpctl IDs can refer
            # to a different object, silently routing capture to the default.
            target = next(node.target_name for node in sources if node.node_id == node_id)
            if not target:
                log.debug("PipeWire target name unavailable for '%s'", target_spec)
                return []
            target_args_pw = ["--target", target]

        if pw_cat:
            commands.append(
                [
                    pw_cat,
                    "--record",
                    *target_args_pw,
                    "--rate",
                    "16000",
                    "--channels",
                    "1",
                    "--format",
                    "s16",
                    "-",
                ]
            )
        if parec and not target_spec:
            commands.append([parec, "--raw", "--rate=16000", "--channels=1", "--format=s16le"])
        return commands

    def _run(self) -> None:
        if not shutil.which("pw-cat") and not shutil.which("parec"):
            log.warning("Neither pw-cat nor parec is available; microphone gate remains silent")
            return

        warned = False
        while not self._stop.is_set():
            self._reload_target.clear()
            target_spec = self.target_source
            commands = self._build_commands(target_spec)
            if not commands:
                self._stop.wait(0.5)
                continue

            received_audio = False
            for command in commands:
                if self._stop.is_set() or self._reload_target.is_set():
                    break
                try:
                    self._process = subprocess.Popen(
                        command,
                        stdout=subprocess.PIPE,
                        stderr=subprocess.DEVNULL,
                        env=utf8_subprocess_env(),
                    )
                    assert self._process.stdout is not None
                    listening = False
                    while not self._stop.is_set() and not self._reload_target.is_set():
                        chunk = self._process.stdout.read(3200)
                        if not chunk:
                            break
                        usable = len(chunk) - (len(chunk) % 2)
                        if usable:
                            if not listening:
                                log.info("MicMonitor listening on %s", target_spec or "system default microphone")
                                listening = received_audio = True
                                warned = False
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
            if not self._reload_target.is_set() and not self._stop.is_set():
                if not received_audio and not warned:
                    log.warning("No microphone audio received. Retrying in one second.")
                    warned = True
                self._stop.wait(0.25 if received_audio else 1.0)
