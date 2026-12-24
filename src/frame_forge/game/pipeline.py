"""Latest-frame UVC capture and ordered processing for the Game Forge windows."""

from dataclasses import dataclass
from pathlib import Path
from threading import Condition, Thread
from time import monotonic

import cv2
import numpy as np

from frame_forge.devices.capture_modes import CaptureMode
from frame_forge.devices.v4l2 import open_capture_stream, probe_v4l2_capture_free
from frame_forge.effects.frame_generation import VideoFrameGeneration
from frame_forge.effects.image_tune import ImageTuneEffect
from frame_forge.effects.vsr import VideoSuperResolution
from frame_forge.effects.vsr_worker import IsolatedDenoise
from frame_forge.game.chain import SAME_SIZE_QUALITIES, TITLES, Stage, StageSize, validate_chain
from frame_forge.logger import get_logger

log = get_logger("game.pipeline")


@dataclass(frozen=True, slots=True)
class PipelineView:
    original: np.ndarray | None
    processed: np.ndarray | None
    signal: CaptureMode | None
    input_status: str
    effect_status: str


class _EffectChain:
    def __init__(self, sizes: tuple[StageSize, ...], nvidia_dir: Path, gpu_id: int) -> None:
        self._sizes = sizes
        self._nvidia_dir, self._gpu_id = nvidia_dir, gpu_id
        self._vsr = {}
        self._vfg = None
        self._previous = None
        self._tune = ImageTuneEffect()

    def process(self, frame: np.ndarray) -> tuple[np.ndarray, ...]:
        batch = (frame,)
        for size in self._sizes:
            kind = size.stage.kind
            values = size.stage.values
            try:
                if kind == "vfg":
                    batch = self._interpolate(batch[0], values)
                else:
                    batch = tuple(self._apply(image, size) for image in batch)
            except (AttributeError, OSError, RuntimeError, ValueError, cv2.error) as exc:
                name = "VSR" if kind == "vsr" else TITLES[kind]
                raise RuntimeError(f"{name} unavailable ({exc})") from exc
        return batch

    def _apply(self, frame: np.ndarray, size: StageSize) -> np.ndarray:
        kind, values = size.stage.kind, size.stage.values
        assert size.target is not None
        width, height = size.target
        if kind == "crop":
            x, y = values["left"], values["top"]
            return frame[y:y + height, x:x + width].copy()
        if kind == "tune":
            return self._tune.apply(
                frame, enabled=True, brightness=values["brightness"] / 100,
                contrast=values["contrast"] / 100, saturation=values["saturation"] / 100,
                sharpen_amount=values["sharpen_amount"],
            )
        if kind == "vsr" and values["quality"] == 0:
            return cv2.resize(frame, size.target, interpolation=cv2.INTER_CUBIC)
        if kind not in self._vsr:
            engine = IsolatedDenoise if kind in SAME_SIZE_QUALITIES else VideoSuperResolution
            self._vsr[kind] = engine(
                width, height, quality=values["quality"], strength=values["strength"],
                nvidia_dir=self._nvidia_dir, gpu_id=self._gpu_id,
            )
        return self._vsr[kind].process(frame)

    def _interpolate(self, frame: np.ndarray, values: dict) -> tuple[np.ndarray, ...]:
        previous, self._previous = self._previous, frame
        if previous is None:
            return (frame,)
        if self._vfg is None:
            self._vfg = VideoFrameGeneration(self._nvidia_dir, self._gpu_id)
        intermediate = self._vfg.interpolate(
            previous, frame, mode=values["frame_generation_mode"],
            multiplier=values["frame_generation_multiplier"],
        )
        if self._vfg.bypassed:
            raise RuntimeError("The NVIDIA SDK could not generate intermediate frames.")
        return (previous, *intermediate)

    def close(self) -> None:
        releases = [engine.close for engine in self._vsr.values()]
        if self._vfg is not None:
            releases.append(self._vfg.reset)
        for release in releases:
            try:
                release()
            except (OSError, RuntimeError) as exc:
                log.warning("Could not release Game effect: %s", exc)


class GamePipeline:
    """Capture and process on separate workers, replacing queued frames with the latest input."""

    def __init__(self, nvidia_dir: Path, gpu_id: int, excluded_devices: tuple[str, ...]) -> None:
        self._nvidia_dir = nvidia_dir
        self._gpu_id = gpu_id
        self._excluded_devices = excluded_devices
        self._condition = Condition()
        self._closed = False
        self._capture_request = ("", None)
        self._effect_request: tuple[Stage, ...] = ()
        self._unavailable: dict[str, str] = {}
        self._source_generation = 0
        self._effect_generation = 0
        self._original = self._processed = None
        self._pending_presentation = None
        self._presentation: tuple[tuple[np.ndarray, ...], float, float] | None = None
        self._signal = None
        self._input_status = "No capture device selected"
        self._effect_status = "Original"
        self._capture_thread = Thread(target=self._capture_loop, name="game-capture")
        self._effect_thread = Thread(target=self._effect_loop, name="game-effects")
        self._capture_thread.start()
        self._effect_thread.start()

    def select_input(self, device: str, mode: CaptureMode | None) -> None:
        with self._condition:
            if self._capture_request != (device, mode):
                self._capture_request = device, mode
                self._source_generation += 1
                self._input_status = "Opening capture device…" if device else "No capture device selected"
                self._signal = self._original = self._processed = self._presentation = self._pending_presentation = None
                self._condition.notify_all()

    def configure(self, stages: tuple[Stage, ...], unavailable: dict[str, str]) -> None:
        active = tuple(stage for stage in stages if stage.enabled)
        with self._condition:
            changed = active != self._effect_request or unavailable != self._unavailable
            self._effect_request, self._unavailable = active, unavailable
            if changed:
                self.reload_effect()

    def reload_effect(self) -> None:
        with self._condition:
            self._effect_generation += 1
            self._processed = self._presentation = self._pending_presentation = None
            self._effect_status = "Waiting for input" if self._effect_request else "Original"
            self._condition.notify_all()

    def snapshot(self) -> PipelineView:
        with self._condition:
            now = monotonic()
            if self._pending_presentation is not None and now >= self._pending_presentation[1]:
                self._presentation, self._pending_presentation = self._pending_presentation, None
            if self._presentation is not None:
                frames, start, interval = self._presentation
                index = max(0, int((now - start) / interval))
                self._processed = frames[min(index, len(frames) - 1)]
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
                    self._signal = self._original = self._processed = self._presentation = self._pending_presentation = None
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
        chain = None
        active_generation = (-1, -1)
        previous = None
        active_size = None
        status = "Original"
        try:
            while True:
                with self._condition:
                    self._condition.wait_for(
                        lambda active_generation=active_generation, previous=previous: self._closed
                        or active_generation != (self._source_generation, self._effect_generation)
                        or (bool(self._effect_request) and self._original is not previous)
                    )
                    if self._closed:
                        return
                    generation = self._source_generation, self._effect_generation
                    stages, unavailable = self._effect_request, self._unavailable
                    frame, signal = self._original, self._signal
                previous = frame
                size = (frame.shape[1], frame.shape[0]) if frame is not None else None
                if generation != active_generation or size != active_size:
                    if chain:
                        chain.close()
                    active_generation, active_size = generation, size
                    chain = None
                    if not stages or size is None:
                        continue
                    validation = validate_chain(stages, size, unavailable)
                    if validation.state == "Error":
                        status = f"Original · {validation.message}"
                    else:
                        chain = _EffectChain(validation.sizes, self._nvidia_dir, self._gpu_id)
                        status = " → ".join(TITLES[stage.kind] for stage in stages)
                elif chain is None:
                    continue

                batch = ()
                if chain is not None:
                    try:
                        batch = chain.process(frame)
                    except (AttributeError, OSError, RuntimeError, ValueError, cv2.error) as exc:
                        chain.close()
                        chain = None
                        log.warning("Game effect chain failed: %s", exc)
                        status = f"Original · {exc}"

                with self._condition:
                    if active_generation != (self._source_generation, self._effect_generation):
                        continue
                    self._effect_status = status
                    if not batch:
                        self._processed = self._presentation = self._pending_presentation = None
                    elif len(batch) == 1:
                        self._processed = batch[0]
                        self._presentation = self._pending_presentation = None
                    else:
                        fps = signal.fps if 0 < signal.fps <= 1000 else 30
                        now = monotonic()
                        start = now
                        if self._presentation is not None:
                            old_frames, old_start, interval = self._presentation
                            start = max(start, old_start + len(old_frames) * interval)
                            if start > now + 1 / fps:
                                start = now
                        self._pending_presentation = batch, start, 1 / (fps * len(batch))
        finally:
            if chain:
                chain.close()
