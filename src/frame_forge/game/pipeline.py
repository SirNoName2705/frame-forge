"""Latest-frame UVC capture and ordered processing for the Game Forge windows."""

from collections import deque
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from threading import Condition, Event, Thread
from time import monotonic

import cv2
import numpy as np

from frame_forge.devices.capture_modes import CaptureMode
from frame_forge.devices.v4l2 import (
    capture_timestamp_ns,
    open_capture_stream,
    probe_v4l2_capture_free,
)
from frame_forge.effects.deinterlacing import VideoDeinterlacing
from frame_forge.effects.frame_generation import VideoFrameGeneration
from frame_forge.effects.image_tune import ImageTuneEffect
from frame_forge.effects.vsr import VideoSuperResolution
from frame_forge.effects.vsr_worker import IsolatedDenoise
from frame_forge.game.audio import AudioRequest
from frame_forge.game.chain import SAME_SIZE_QUALITIES, TITLES, Stage, StageSize, validate_chain
from frame_forge.game.samples import record_game_sample
from frame_forge.logger import get_logger
from frame_forge.pipeline.av_sample import AvFrameTap
from frame_forge.pipeline.sources import SampleLoopSource

log = get_logger("game.pipeline")


@dataclass(frozen=True, slots=True)
class PipelineView:
    original: np.ndarray | None
    processed: np.ndarray | None
    signal: CaptureMode | None
    input_status: str
    effect_status: str
    comparison_original: np.ndarray | None
    recording: bool
    recording_status: str
    crop_input: np.ndarray | None


def _crop_prefix(stages: tuple[Stage, ...]) -> tuple[Stage, ...] | None:
    for index, stage in enumerate(stages):
        if stage.kind == "crop":
            return stages[:index]
    return None


class _EffectChain:
    def __init__(self, sizes: tuple[StageSize, ...], nvidia_dir: Path, gpu_id: int) -> None:
        self._sizes = sizes
        self._nvidia_dir, self._gpu_id = nvidia_dir, gpu_id
        self._vsr = {}
        self._vfg = None
        self._deinterlacer = None
        self._woven: deque[tuple[np.ndarray, np.ndarray]] = deque(maxlen=3)
        self.rate_multiplier = 1
        for size in sizes:
            if size.stage.kind == "deinterlace":
                self.rate_multiplier *= 1 + size.stage.values["mode"]
            elif size.stage.kind == "vfg":
                self.rate_multiplier *= size.stage.values["frame_generation_multiplier"]
        self.comparison_originals: tuple[np.ndarray, ...] = ()
        self._previous = None
        self._tune = ImageTuneEffect()
        self.crop_input = None

    def process(self, frame: np.ndarray, *, crop_index: int | None = None) -> tuple[np.ndarray, ...]:
        batch = (frame,)
        self.crop_input = None
        self.comparison_originals = ()
        original = frame
        for index, size in enumerate(self._sizes):
            if index == crop_index:
                self.crop_input = batch[0]
            kind = size.stage.kind
            values = size.stage.values
            try:
                if kind == "deinterlace":
                    batch, original = self._deinterlace(batch[0], frame, values)
                elif kind == "vfg":
                    outputs, originals = [], []
                    for image in batch:
                        generated, before = self._interpolate(image, original, values)
                        outputs.extend(generated)
                        originals.extend([before] * len(generated))
                    batch = tuple(outputs)
                    self.comparison_originals = tuple(originals)
                else:
                    batch = tuple(self._apply(image, size) for image in batch)
                if not batch:
                    return ()
            except (AttributeError, OSError, RuntimeError, ValueError, cv2.error) as exc:
                name = "VSR" if kind == "vsr" else TITLES[kind]
                raise RuntimeError(f"{name} unavailable ({exc})") from exc
        if crop_index == len(self._sizes):
            self.crop_input = batch[0]
        if not self.comparison_originals:
            self.comparison_originals = (original,) * len(batch)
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

    def start_clip(self) -> None:
        self._previous = None
        self._woven.clear()

    def _deinterlace(
        self, frame: np.ndarray, original: np.ndarray, values: dict,
    ) -> tuple[tuple[np.ndarray, ...], np.ndarray]:
        if self._deinterlacer is None:
            height, width = frame.shape[:2]
            self._deinterlacer = VideoDeinterlacing(self._nvidia_dir, self._gpu_id, width, height, **values)
        if not self._woven:
            self._woven.extend(((frame, original), (frame, original)))
            return (), original
        self._woven.append((frame, original))
        (previous, _), (current, comparison), (following, _) = self._woven
        return self._deinterlacer.process(previous, current, following), comparison

    def _interpolate(
        self, frame: np.ndarray, original: np.ndarray, values: dict,
    ) -> tuple[tuple[np.ndarray, ...], np.ndarray]:
        prior, self._previous = self._previous, (frame, original)
        if prior is None:
            return (() if self._deinterlacer is not None else (frame,)), original
        previous, comparison = prior
        if self._vfg is None:
            self._vfg = VideoFrameGeneration(self._nvidia_dir, self._gpu_id)
        intermediate = self._vfg.interpolate(
            previous, frame, mode=values["frame_generation_mode"],
            multiplier=values["frame_generation_multiplier"],
        )
        if self._vfg.bypassed:
            raise RuntimeError("The NVIDIA SDK could not generate intermediate frames.")
        return (previous, *intermediate), comparison

    def close(self) -> None:
        releases = [engine.close for engine in self._vsr.values()]
        if self._vfg is not None:
            releases.append(self._vfg.reset)
        if self._deinterlacer is not None:
            releases.append(self._deinterlacer.close)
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
        self._original = self._processed = self._crop_input = None
        self._pending_presentation = None
        self._presentation: tuple[tuple[np.ndarray, ...], float, float, tuple[np.ndarray, ...]] | None = None
        self._comparison_original = None
        self._clip_generation = 0
        self._record_thread: Thread | None = None
        self._record_stop = Event()
        self._recording = False
        self._recording_status = ""
        self._record_tap: AvFrameTap | None = None
        self._record_mode: CaptureMode | None = None
        self._signal = None
        self._input_status = "No capture device selected"
        self._effect_status = "Original"
        self._capture_thread = Thread(target=self._capture_loop, name="game-capture")
        self._effect_thread = Thread(target=self._effect_loop, name="game-effects")
        self._capture_thread.start()
        self._effect_thread.start()

    def select_input(self, device: str, mode: CaptureMode | None) -> None:
        self._select_source(device, mode, "Opening capture device…" if device else "No capture device selected")

    def select_sample(self, path: Path) -> None:
        self._select_source(path, None, "Opening Game sample…")

    def _select_source(self, source: str | Path, mode: CaptureMode | None, status: str) -> None:
        with self._condition:
            if self._capture_request != (source, mode):
                if self._record_tap is not None:
                    self._record_tap.fail("Video input changed during recording")
                self._capture_request = source, mode
                self._source_generation += 1
                self._input_status = status
                self._signal = self._original = self._crop_input = None
                self._clear_processed()
                self._condition.notify_all()

    def _clear_processed(self) -> None:
        self._processed = self._comparison_original = self._presentation = self._pending_presentation = None

    def start_recording(self, root: Path, aspect: float, audio: AudioRequest) -> None:
        with self._condition:
            mode = self._signal
            if (self._closed or self._recording or not isinstance(self._capture_request[0], str)
                    or mode is None or self._original is None):
                return
            self._recording = True
            self._recording_status = "Preparing recording…"
            self._record_stop.clear()
            self._record_thread = Thread(
                target=self._record, args=(root, mode, aspect, audio, self._source_generation),
                name="game-recording",
            )
            self._record_thread.start()

    def stop_recording(self) -> None:
        with self._condition:
            if self._recording and not self._record_stop.is_set():
                self._recording_status = "Saving recording…"
                self._record_stop.set()

    def _record(self, root: Path, mode: CaptureMode, aspect: float, audio: AudioRequest, generation: int) -> None:
        status = "Recording failed"
        try:
            path = record_game_sample(
                root, mode, aspect, audio, lambda tap: self._tap_capture(tap, mode, generation, audio.enabled), self._record_stop
            )
            status = f"Saved Game sample · {path.parent.name}"
        except (OSError, RuntimeError, ValueError, KeyError) as exc:
            status = f"Recording failed · {exc}"
            log.warning("%s", status)
        finally:
            with self._condition:
                self._recording_status = status
                self._recording = False

    @contextmanager
    def _tap_capture(self, tap: AvFrameTap, mode: CaptureMode, generation: int, with_audio: bool):
        with self._condition:
            if not self._capture_current(generation) or self._signal != mode:
                raise RuntimeError("Capture signal changed before recording started")
            self._record_tap, self._record_mode = tap, mode
            if not self._record_stop.is_set():
                self._recording_status = "Recording original video" + (" and capture audio" if with_audio else "")
        try:
            yield
        finally:
            with self._condition:
                self._record_tap, self._record_mode = None, None

    def configure(self, stages: tuple[Stage, ...], unavailable: dict[str, str]) -> None:
        active = tuple(stage for stage in stages if stage.enabled or stage.kind == "crop")
        with self._condition:
            changed = active != self._effect_request or unavailable != self._unavailable
            if changed:
                clear_crop = _crop_prefix(active) != _crop_prefix(self._effect_request) or unavailable != self._unavailable
                self._effect_request, self._unavailable = active, unavailable
                self.reload_effect(clear_crop=clear_crop)

    def reload_effect(self, *, clear_crop: bool = True) -> None:
        with self._condition:
            self._effect_generation += 1
            if clear_crop:
                self._crop_input = None
            self._clear_processed()
            self._effect_status = "Waiting for input" if self._effect_request else "Original"
            self._condition.notify_all()

    def snapshot(self) -> PipelineView:
        with self._condition:
            now = monotonic()
            if self._pending_presentation is not None and now >= self._pending_presentation[1]:
                self._presentation, self._pending_presentation = self._pending_presentation, None
            if self._presentation is not None:
                frames, start, interval, originals = self._presentation
                index = min(max(0, int((now - start) / interval)), len(frames) - 1)
                self._processed = frames[index]
                self._comparison_original = originals[index]
            return PipelineView(
                self._original, self._processed, self._signal, self._input_status, self._effect_status,
                self._comparison_original, self._recording, self._recording_status, self._crop_input,
            )

    def close(self) -> None:
        self.stop_recording()
        if self._record_thread is not None:
            self._record_thread.join()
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
            status = (
                self._play_sample(device, generation) if isinstance(device, Path)
                else self._capture(device, mode, generation)
            )
            with self._condition:
                if self._capture_current(generation):
                    self._input_status = status
                    if self._original is not None:
                        self._effect_generation += 1
                        self._effect_status = "Waiting for input" if self._effect_request else "Original"
                    if self._record_tap is not None:
                        self._record_tap.fail(status)
                    self._signal = self._original = self._crop_input = None
                    self._clear_processed()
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
            cap = (open_capture_stream(detail, mode.fourcc, mode.width, mode.height, mode.fps)
                   if mode else open_capture_stream(detail))
            size = None
            while self._capture_current(generation):
                ok, frame = cap.read()
                if not ok or frame is None or not frame.size:
                    return "No input signal" if path.exists() else "Capture device disconnected"
                if frame.shape[:2] != size:
                    # Read negotiated properties after the stream has started.
                    size = frame.shape[:2]
                    code = cap.get(cv2.CAP_PROP_FOURCC)
                    fourcc = ""
                    if np.isfinite(code) and -(1 << 31) <= code < 1 << 32:
                        fourcc = (int(code) & 0xFFFFFFFF).to_bytes(4, "little").decode("ascii", errors="replace")
                    fourcc = fourcc if fourcc and fourcc.isascii() and fourcc.isprintable() else "Unknown format"
                    fps = cap.get(cv2.CAP_PROP_FPS)
                self._publish_frame(frame, fourcc, fps, generation, "Signal active", timestamp=capture_timestamp_ns(cap))
            return ""
        except (OSError, RuntimeError, cv2.error, ValueError, OverflowError) as exc:
            return f"Capture device unavailable ({exc})" if Path(device).exists() else "Capture device disconnected"
        finally:
            if cap is not None:
                cap.release()

    def _play_sample(self, path: Path, generation: int) -> str:
        source = SampleLoopSource(path)
        try:
            source.open()
            while self._capture_current(generation):
                frame = source.read()
                if frame is None:
                    return "Sample loop has no video frames"
                self._publish_frame(
                    np.ascontiguousarray(frame), "H264", source.output_fps, generation, "Game sample loop active",
                    new_clip=source.starts_new_clip,
                )
            return ""
        except (OSError, RuntimeError, ValueError) as exc:
            return f"Sample loop unavailable ({exc})"
        finally:
            source.close()

    def _publish_frame(self, frame, fourcc, fps, generation, status, *, timestamp=None, new_clip=False) -> None:
        height, width = frame.shape[:2]
        signal = CaptureMode(fourcc, width, height, fps if 0 < fps <= 1000 else 0.0)
        with self._condition:
            if not self._capture_current(generation):
                return
            if self._record_tap is not None and timestamp is not None:
                if signal == self._record_mode:
                    self._record_tap.push(frame, timestamp, signal.fps or 30.0)
                else:
                    self._record_tap.fail("Capture format changed during recording")
            self._clip_generation += int(new_clip)
            self._original, self._signal, self._input_status = frame, signal, status
            self._condition.notify_all()

    def _effect_loop(self) -> None:
        chain = None
        active_generation = (-1, -1)
        previous = None
        active_size = None
        active_clip = -1
        crop_index = None
        valid = True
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
                    frame, signal, clip = self._original, self._signal, self._clip_generation
                previous = frame
                size = (frame.shape[1], frame.shape[0]) if frame is not None else None
                if generation != active_generation or size != active_size:
                    if chain:
                        chain.close()
                    active_generation, active_size = generation, size
                    chain = None
                    if not stages or size is None:
                        continue
                    crop_prefix = _crop_prefix(stages)
                    crop_index = len(crop_prefix) if crop_prefix is not None else None
                    validation = validate_chain(stages, size, unavailable)
                    valid = validation.state != "Error"
                    status = " → ".join(TITLES[stage.kind] for stage in stages if stage.enabled) or "Original"
                    if not valid:
                        status = f"Original · {validation.message}"
                        if crop_prefix is not None:
                            validation = validate_chain(crop_prefix, size, unavailable)
                    if validation.state != "Error":
                        chain = _EffectChain(validation.sizes, self._nvidia_dir, self._gpu_id)
                elif chain is None:
                    continue

                batch = ()
                crop_input = None
                originals = ()
                if chain is not None:
                    if clip != active_clip:
                        chain.start_clip()
                    active_clip = clip
                    try:
                        batch = chain.process(frame, crop_index=crop_index)
                        crop_input = chain.crop_input
                        originals = chain.comparison_originals
                        if not valid or not any(stage.enabled for stage in stages):
                            batch = ()
                    except (AttributeError, OSError, RuntimeError, ValueError, cv2.error) as exc:
                        crop_input = chain.crop_input
                        chain.close()
                        chain = None
                        if crop_input is not None and crop_prefix is not None and valid:
                            # Keep the stage input available if a subsequent effect fails.
                            prefix = validate_chain(crop_prefix, size, unavailable)
                            chain = _EffectChain(prefix.sizes, self._nvidia_dir, self._gpu_id)
                            valid = False
                        log.warning("Game effect chain failed: %s", exc)
                        status = f"Original · {exc}"

                with self._condition:
                    if active_generation != (self._source_generation, self._effect_generation):
                        continue
                    self._effect_status = status
                    self._crop_input = crop_input
                    if not batch:
                        self._clear_processed()
                    elif len(batch) == 1:
                        self._processed = batch[0]
                        self._comparison_original = originals[0]
                        self._presentation = self._pending_presentation = None
                    else:
                        fps = signal.fps if 0 < signal.fps <= 1000 else 30
                        now = monotonic()
                        start = now
                        if self._presentation is not None:
                            old_frames, old_start, interval, _ = self._presentation
                            start = max(start, old_start + len(old_frames) * interval)
                            if start > now + 1 / fps:
                                start = now
                        self._pending_presentation = batch, start, 1 / (fps * chain.rate_multiplier), originals
        finally:
            if chain:
                chain.close()
