"""Latest-frame UVC capture and VSR processing for the Game Forge windows."""

from dataclasses import dataclass
from pathlib import Path
from threading import Condition, Thread

import cv2
import numpy as np

from frame_forge.devices.capture_modes import CaptureMode
from frame_forge.devices.v4l2 import open_capture_stream, probe_v4l2_capture_free
from frame_forge.effects.vsr import VideoSuperResolution
from frame_forge.logger import get_logger

log = get_logger("game.pipeline")


@dataclass(frozen=True, slots=True)
class EffectConfig:
    width: int
    height: int
    quality: int
    strength: float


@dataclass(frozen=True, slots=True)
class PipelineView:
    original: np.ndarray | None
    processed: np.ndarray | None
    signal: CaptureMode | None
    input_status: str
    effect_status: str


class GamePipeline:
    """Capture and process on separate workers, replacing queued frames with the latest input."""

    def __init__(self, nvidia_dir: Path, gpu_id: int, excluded_devices: tuple[str, ...]) -> None:
        self._nvidia_dir = nvidia_dir
        self._gpu_id = gpu_id
        self._excluded_devices = excluded_devices
        self._condition = Condition()
        self._closed = False
        self._capture_request = ("", None)
        self._effect_request: EffectConfig | None = None
        self._source_generation = 0
        self._effect_generation = 0
        self._original = self._processed = None
        self._signal = None
        self._input_status = "No capture device selected"
        self._effect_status = "Original"
        self._capture_thread = Thread(target=self._capture_loop, name="game-capture")
        self._effect_thread = Thread(target=self._effect_loop, name="game-vsr")
        self._capture_thread.start()
        self._effect_thread.start()

    def select_input(self, device: str, mode: CaptureMode | None) -> None:
        with self._condition:
            if self._capture_request != (device, mode):
                self._capture_request = device, mode
                self._source_generation += 1
                self._input_status = "Opening capture device…" if device else "No capture device selected"
                self._signal = self._original = self._processed = None
                self._condition.notify_all()

    def configure(self, config: EffectConfig | None) -> None:
        with self._condition:
            if self._effect_request != config:
                self._effect_request = config
                self._effect_generation += 1
                self._effect_status = "Waiting for input" if config else "Original"
                self._processed = None
                self._condition.notify_all()

    def reload_effect(self) -> None:
        with self._condition:
            self._effect_generation += 1
            self._processed = None
            self._effect_status = "Waiting for input" if self._effect_request else "Original"
            self._condition.notify_all()

    def snapshot(self) -> PipelineView:
        with self._condition:
            return PipelineView(
                self._original, self._processed, self._signal, self._input_status, self._effect_status
            )

    def close(self) -> None:
        with self._condition:
            self._closed = True
            self._condition.notify_all()
        self._effect_thread.join()
        self._capture_thread.join()

    def _capture_current(self, generation: int) -> bool:
        return not self._closed and generation == self._source_generation

    def _capture_loop(self) -> None:
        while True:
            with self._condition:
                self._condition.wait_for(lambda: self._closed or self._capture_request[0])
                if self._closed:
                    return
                device, mode = self._capture_request
                generation = self._source_generation
            status = self._capture(device, mode, generation)
            with self._condition:
                if self._capture_current(generation):
                    self._input_status = status
                    if self._original is not None:
                        self._effect_generation += 1
                        self._effect_status = "Waiting for input" if self._effect_request else "Original"
                    self._signal = self._original = self._processed = None
                    self._condition.notify_all()
                    self._condition.wait_for(lambda generation=generation: not self._capture_current(generation), timeout=0.75)

    def _capture(self, device: str, mode: CaptureMode | None, generation: int) -> str:
        cap = None
        try:
            path = Path(device).resolve()
            if any(path == Path(excluded).resolve() for excluded in self._excluded_devices):
                return "Select a physical capture device"
            if not path.exists():
                return "Capture device disconnected"
            free, detail = probe_v4l2_capture_free(str(path))
            if not free:
                return f"Capture device unavailable ({detail})"
            requested = mode or CaptureMode("MJPG", 1280, 720, 60.0)
            cap = open_capture_stream(detail, requested.fourcc, requested.width, requested.height, requested.fps)
            code = int(cap.get(cv2.CAP_PROP_FOURCC))
            fourcc = code.to_bytes(4, "little", signed=True).decode("ascii", errors="replace")
            fourcc = fourcc if fourcc.isprintable() else "Unknown format"
            fps = cap.get(cv2.CAP_PROP_FPS)
            while self._capture_current(generation):
                ok, frame = cap.read()
                if not ok or frame is None or not frame.size:
                    return "No input signal" if path.exists() else "Capture device disconnected"
                height, width = frame.shape[:2]
                with self._condition:
                    if self._capture_current(generation):
                        self._original = frame
                        self._signal = CaptureMode(fourcc, width, height, fps)
                        self._input_status = "Signal active"
                        self._condition.notify_all()
            return ""
        except (OSError, RuntimeError, cv2.error, ValueError, OverflowError) as exc:
            return f"Capture device unavailable ({exc})" if Path(device).exists() else "Capture device disconnected"
        finally:
            if cap is not None:
                cap.release()

    def _effect_loop(self) -> None:
        engine = None
        active_generation = (-1, -1)
        previous = None
        failed_size = None
        try:
            while True:
                with self._condition:
                    self._condition.wait_for(
                        lambda active_generation=active_generation, previous=previous: self._closed
                        or active_generation != (self._source_generation, self._effect_generation)
                        or (self._effect_request is not None and self._original is not previous)
                    )
                    if self._closed:
                        return
                    generation = self._source_generation, self._effect_generation
                    config, frame = self._effect_request, self._original
                if generation != active_generation:
                    self._release_engine(engine)
                    engine, failed_size, active_generation = None, None, generation
                previous = frame
                if config is None or frame is None or frame.shape[:2] == failed_size:
                    continue

                try:
                    if config.quality == 0:
                        output = cv2.resize(frame, (config.width, config.height), interpolation=cv2.INTER_CUBIC)
                        status = "Bicubic"
                    else:
                        if engine is None:
                            engine = VideoSuperResolution(
                                config.width, config.height, quality=config.quality, strength=config.strength,
                                nvidia_dir=self._nvidia_dir, gpu_id=self._gpu_id,
                            )
                        output = engine.process(frame)
                        status = "NVIDIA Video Super Resolution"
                except (AttributeError, OSError, RuntimeError, ValueError, cv2.error) as exc:
                    self._release_engine(engine)
                    engine, output, failed_size = None, None, frame.shape[:2]
                    log.warning("Game VSR failed: %s", exc)
                    status = f"Original · VSR unavailable ({exc})"

                with self._condition:
                    if active_generation == (self._source_generation, self._effect_generation) and self._original is not None:
                        self._processed, self._effect_status = output, status
        finally:
            self._release_engine(engine)

    @staticmethod
    def _release_engine(engine: VideoSuperResolution | None) -> None:
        if engine is not None:
            try:
                engine.close()
            except (OSError, RuntimeError) as exc:
                log.warning("Could not release Game VSR: %s", exc)
