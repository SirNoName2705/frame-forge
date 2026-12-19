"""Live capture, effects and a shared paced output for preview and virtual camera."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable
from contextlib import contextmanager
from dataclasses import dataclass, replace
from pathlib import Path

import cv2
import numpy as np

from frame_forge.config import RuntimeConfig
from frame_forge.devices.audio_hooks import apply_audio_hooks
from frame_forge.devices.camera_controls import CameraControl
from frame_forge.devices.mic_monitor import MicMonitor, SpeakingGate
from frame_forge.devices.v4l2 import V4L2Controller, VirtualCameraSink, fit_bgr_frame
from frame_forge.effects.base import EffectCapabilities, EffectChain, fault_active
from frame_forge.effects.frame_generation import VideoFrameGeneration
from frame_forge.logger import get_logger
from frame_forge.pipeline.av_sample import AvFrameTap, record_av_sample
from frame_forge.pipeline.output_pacer import OutputFrame, OutputPacer
from frame_forge.pipeline.sources import (
    DEFAULT_SAMPLE_FILENAME,
    FrameSource,
    LiveCameraSource,
    RawClipRecorder,
    SampleLoopSource,
    default_sample_path,
    record_standalone_sample_clip,
)
from frame_forge.pipeline.video_delay import VideoDelay
from frame_forge.pipeline_spec import VSR_SAME_SIZE_QUALITIES
from frame_forge.presets import CropRect, EffectsSettings, Preset, V4L2Settings
from frame_forge.sample_timing import VIDEO_LOOKAHEAD, SampleAudioLink, SampleClock, SampleTransport

log = get_logger("pipeline.controller")

PreviewCallback = Callable[[np.ndarray], None]


def apply_pre_crop(frame: np.ndarray, crop: CropRect) -> np.ndarray:
    """Stage 1 Pre-Crop: slice configured region before any AI/GPU effect runs."""
    h, w = frame.shape[:2]
    x, y, cw, ch = crop.clamp_to_frame(w, h)
    if x == 0 and y == 0 and cw == w and ch == h:
        return frame
    return np.ascontiguousarray(frame[y : y + ch, x : x + cw])


def compose_comparison(before: np.ndarray, after: np.ndarray, mode: str, ratio: float) -> np.ndarray:
    if mode == "before_hold":
        return before
    if mode != "split":
        return after
    width = after.shape[1]
    split = min(width - 1, max(1, round(width * ratio)))
    combined = after.copy()
    combined[:, :split] = before[:, :split]
    combined[:, split] = 255
    return combined


def _frame_generation_settings(effects: EffectsSettings) -> tuple[bool, int, int]:
    return (
        effects.frame_generation_enabled and not fault_active(effects),
        effects.frame_generation_multiplier,
        effects.frame_generation_mode,
    )


def _describe_sample_path(sample_path: Path | tuple[Path, ...]) -> str:
    if isinstance(sample_path, Path):
        return str(sample_path)
    return ", ".join(str(p) for p in sample_path)


@dataclass(frozen=True, slots=True)
class PipelineMetrics:
    """Live telemetry snapshot for GUI status bars and diagnostics."""

    active: bool
    source_mode: str
    frames_captured: int
    frames_written: int
    capture_fps: float
    process_ms: float
    eye_contact_available: bool
    blur_available: bool
    mic_level_db: float
    mic_speaking: bool
    relighting_available: bool = False
    camera_missing: bool = False
    vsr_available: bool = False
    vsr_fallback: str | None = None
    denoise_bypassed: bool = False
    deblur_fallback: str | None = None
    gpu_stage_ms: float = 0.0


class LastGoodFrameBuffer:
    """Thread-safe decoupling buffer ensuring /dev/video10 never starves on source switches or USB hiccups."""

    def __init__(self, width: int, height: int) -> None:
        self._lock = threading.Lock()
        standby = np.zeros((height, width, 3), dtype=np.uint8)
        standby[:, :] = (24, 24, 28)
        cv2.putText(
            standby,
            "Frame Forge Standby",
            (width // 2 - 220, height // 2),
            cv2.FONT_HERSHEY_SIMPLEX,
            1.2,
            (180, 180, 190),
            2,
            cv2.LINE_AA,
        )
        self._frame: np.ndarray = standby
        self._before_frame = standby
        self._raw_frame: np.ndarray = standby
        self._seq: int = 0
        self._generation = -1
        self._updated_at: float = time.monotonic()

    def update(
        self, raw_frame: np.ndarray, processed_frame: np.ndarray, *,
        before_frame: np.ndarray | None = None, generation: int = -1,
    ) -> int:
        with self._lock:
            self._before_frame = processed_frame if before_frame is None else before_frame
            self._raw_frame = raw_frame
            self._frame = processed_frame
            self._generation = generation
            self._seq += 1
            self._updated_at = time.monotonic()
            return self._seq

    def latest(self) -> tuple[np.ndarray, int]:
        with self._lock:
            return (self._frame, self._seq)

    def comparison_pair(self) -> tuple[np.ndarray, np.ndarray]:
        with self._lock:
            return self._before_frame, self._frame

    def comparison_for_generation(self, generation: int) -> tuple[np.ndarray, np.ndarray] | None:
        with self._lock:
            if self._generation != generation:
                return None
            return self._before_frame, self._frame

    def latest_raw(self) -> np.ndarray:
        with self._lock:
            return self._raw_frame


class PipelineController:
    """Single-owner video pipeline with 0 ms hot-swap for sources, crop, presets, and effects."""

    def __init__(
        self,
        config: RuntimeConfig,
        initial_preset: Preset | None = None,
    ) -> None:
        self.config = config
        self._preset = (initial_preset or Preset()).sanitized()
        self._crop: CropRect = self._preset.crop
        self._v4l2_settings: V4L2Settings = self._preset.v4l2
        self._usb_watchdog_enabled: bool = config.usb_watchdog_enabled
        self._mic_monitor = MicMonitor(self._set_mic_level)
        self._mic_gate = SpeakingGate()
        self._mic_lock = threading.Lock()
        self._mic_level_db = -100.0
        self._mic_speaking = False
        self._effective_eye_alpha = self._preset.effects.eye_contact_alpha

        self.frame_buffer = LastGoodFrameBuffer(width=config.width, height=config.height)
        self.vcam_sink = VirtualCameraSink(
            device=config.vcam_device,
            width=config.width,
            height=config.height,
        )
        self._output_size = (self.vcam_sink.width, self.vcam_sink.height)
        self._frame_generation = VideoFrameGeneration(config.paths.nvidia_dir, config.gpu_id)
        self._output_pacer = OutputPacer()
        self.effect_chain = EffectChain(
            nvidia_dir=config.paths.nvidia_dir,
            gpu_id=config.gpu_id,
            initial_settings=self._preset.effects,
            output_size=self._output_size,
            environments_dir=config.paths.environments_dir,
        )
        self.v4l2_controller = V4L2Controller(device=config.camera_device)

        self._comparison_lock = threading.Lock()
        self._vcam_comparison = ("processed", 0.5)
        self._video_delay: VideoDelay | None = None
        self._state_lock = threading.Lock()
        self._source_mode: str = "camera"
        self._sample_path: Path | tuple[Path, ...] = default_sample_path(config.paths.samples_dir)
        self._sample_audio: SampleAudioLink | None = None
        self.sample_transport = SampleTransport()
        self._pending_source_reload = threading.Event()
        self._active_source: FrameSource | None = None
        self._record_lock = threading.Lock()
        self._raw_recorder: RawClipRecorder | None = None
        self._av_recorder: AvFrameTap | None = None

        self._capture_stop = threading.Event()
        self._capture_thread: threading.Thread | None = None

        self._vcam_stop = threading.Event()
        self._vcam_thread: threading.Thread | None = None

        self._preview_callbacks: list[PreviewCallback] = []
        self._raw_preview_callbacks: list[PreviewCallback] = []

        # Telemetry counters
        self._frames_captured = 0
        self._frames_written = 0
        self._capture_fps = 0.0
        self._last_process_ms = self._last_gpu_stage_ms = 0.0

    @property
    def is_running(self) -> bool:
        return self._capture_thread is not None and self._capture_thread.is_alive()

    @property
    def is_active(self) -> bool:
        return self.vcam_sink.is_open and self._vcam_thread is not None and self._vcam_thread.is_alive()

    @property
    def capabilities(self) -> EffectCapabilities:
        return self._with_frame_generation(self.effect_chain.capabilities)

    def _with_frame_generation(self, caps: EffectCapabilities) -> EffectCapabilities:
        return replace(
            caps,
            frame_generation_available=self._frame_generation.available,
            frame_generation_bypassed=self._frame_generation.bypassed,
        )

    def reload_background_fallback(self) -> EffectCapabilities:
        return self._with_frame_generation(self.effect_chain.reload_background_fallback())

    def register_preview_callback(self, callback: PreviewCallback, raw: bool = False) -> None:
        """Register a callback invoked on every processed frame (or raw pre-crop frame for crop overlay)."""
        with self._state_lock:
            target = self._raw_preview_callbacks if raw else self._preview_callbacks
            target.append(callback)

    def _source_detail_unlocked(self) -> str:
        if self._source_mode == "sample_loop":
            return _describe_sample_path(self._sample_path)
        return self.config.camera_device

    def start_preview(
        self, source_mode: str | None = None, sample_path: Path | tuple[Path, ...] | None = None,
        *, sample_audio: bool = False,
    ) -> SampleAudioLink | None:
        """Start capture + effect processing loop (local preview) without opening /dev/video10 yet."""
        with self._state_lock:
            prev_mode = self._source_mode
            prev_sample = self._sample_path
            if source_mode is not None:
                self._source_mode = source_mode
            if sample_path is not None:
                self._sample_path = sample_path
            changed = self._source_mode != prev_mode or self._sample_path != prev_sample
            if changed:
                self._unlink_sample_audio_unlocked()
            if self._source_mode != prev_mode:
                self._switch_mic_gate_source()
            link = None
            if sample_audio and self._source_mode == "sample_loop" and (changed or self._sample_audio is None):
                link = self._link_sample_audio_unlocked(None)
            if self.is_running:
                if changed:
                    log.info(
                        "Source changed: '%s' -> '%s' (target=%s)",
                        prev_mode,
                        self._source_mode,
                        self._source_detail_unlocked(),
                    )
                if changed or link is not None:
                    self._pending_source_reload.set()
                    self._output_pacer.reset()
                return link

            self._capture_stop.clear()
            self._pending_source_reload.clear()
            thread = threading.Thread(target=self._capture_loop, name="ff-capture-pipeline", daemon=True)
            self._capture_thread = thread
            self._start_output_unlocked()
            thread.start()
            log.info(
                "Started capture pipeline (source=%s, target=%s, preset='%s', usb_watchdog=%s)",
                self._source_mode,
                self._source_detail_unlocked(),
                self._preset.name,
                "on" if self._usb_watchdog_enabled else "off",
            )
            return link

    def activate(self, source_mode: str | None = None, sample_path: Path | tuple[Path, ...] | None = None) -> None:
        """Activate /dev/video10 virtual camera output (opens once, 0 ms interruption until deactivate)."""
        self.start_preview(source_mode=source_mode, sample_path=sample_path)
        with self._state_lock:
            if self.is_active:
                return
            self.vcam_sink.open()
            self._start_output_unlocked()
            log.info("Activated virtual camera output on %s", self.config.vcam_device)

    def _start_output_unlocked(self) -> None:
        if self._vcam_thread is None or not self._vcam_thread.is_alive():
            self._vcam_stop.clear()
            self._vcam_thread = threading.Thread(target=self._vcam_writer_loop, name="ff-paced-output", daemon=True)
            self._vcam_thread.start()

    def _stop_output_if_idle(self) -> None:
        with self._state_lock:
            if self.is_running or self.vcam_sink.is_open:
                return
            self._vcam_stop.set()
            writer = self._vcam_thread
        if writer is not None:
            writer.join()
        with self._state_lock:
            if writer is self._vcam_thread:
                self._vcam_thread = None

    def deactivate(self, stop_preview: bool = False) -> None:
        """Deactivate /dev/video10 output cleanly while optionally keeping GUI preview running."""
        with self._comparison_lock:
            self.vcam_sink.close()
            if self._video_delay is not None:
                self._video_delay.clear()
        if stop_preview:
            self.stop_preview()
        else:
            self._stop_output_if_idle()

    def stop_preview(self) -> None:
        """Stop capture + effects thread and release active input source."""
        with self._state_lock:
            self._capture_stop.set()
            self._unlink_sample_audio_unlocked()
            self._output_pacer.reset()
            thread = self._capture_thread

        if thread is not None and thread.is_alive():
            thread.join()
        with self._state_lock:
            self._capture_thread = None
        self._stop_output_if_idle()

    def shutdown(self) -> None:
        """Full clean shutdown of virtual camera, capture source, and GPU effect contexts."""
        self.deactivate(stop_preview=True)
        self._mic_monitor.stop()
        self.effect_chain.close()
        log.info("PipelineController shut down cleanly")

    def set_source(
        self, source_mode: str, sample_path: Path | tuple[Path, ...] | None = None, *, sample_audio: bool = False,
    ) -> SampleAudioLink | None:
        """Hot-swap input between 'camera' and 'sample_loop' without closing /dev/video10."""
        if source_mode not in {"camera", "sample_loop"}:
            raise ValueError(f"Unsupported source_mode: {source_mode}")
        with self._state_lock:
            self._unlink_sample_audio_unlocked()
            prev_mode = self._source_mode
            self._source_mode = source_mode
            if source_mode != prev_mode:
                self._switch_mic_gate_source()
            if sample_path is not None:
                self._sample_path = sample_path
            link = None
            if sample_audio and source_mode == "sample_loop" and self.is_running:
                link = self._link_sample_audio_unlocked(None)
            target_detail = self._source_detail_unlocked()
            self._pending_source_reload.set()
            self._output_pacer.reset()
        log.info("Source changed: '%s' -> '%s' (target=%s)", prev_mode, source_mode, target_detail)
        return link

    def link_sample_audio(self, path: Path | None = None) -> SampleAudioLink | None:
        """Restart the selected video playlist on the same timeline as its audio."""
        with self._state_lock:
            if not self.is_running or self._source_mode != "sample_loop":
                return None
            link = self._link_sample_audio_unlocked(path)
            if link is not None:
                self._pending_source_reload.set()
                self._output_pacer.reset()
            return link

    def _link_sample_audio_unlocked(self, path: Path | None) -> SampleAudioLink | None:
        playlist = (self._sample_path,) if isinstance(self._sample_path, Path) else self._sample_path
        if not playlist or (path is not None and path not in playlist):
            return None
        self._unlink_sample_audio_unlocked()
        link = SampleAudioLink(path, playlist, SampleClock(audible=True, transport=self.sample_transport))
        self._sample_audio = link
        return link

    def unlink_sample_audio(self, link: SampleAudioLink) -> None:
        with self._state_lock:
            if link is self._sample_audio:
                self._unlink_sample_audio_unlocked()
                self._pending_source_reload.set()
                self._output_pacer.reset()

    def _unlink_sample_audio_unlocked(self) -> None:
        if self._sample_audio is not None:
            self._sample_audio.stop.set()
            self._sample_audio = None
            with self._mic_lock:
                self._close_mic_gate()

    def set_camera_device(self, camera_device: str) -> None:
        """Switch physical V4L2 camera device ('auto' or explicit /dev/... path) without closing /dev/video10."""
        cleaned = (camera_device or "auto").strip() or "auto"
        with self._state_lock:
            if cleaned == self.config.camera_device:
                return
            self.config = replace(self.config, camera_device=cleaned)
            self.v4l2_controller.device = cleaned
            self.v4l2_controller.reset()
            if self._source_mode == "camera":
                self._pending_source_reload.set()
                self._output_pacer.reset()
        log.info("Camera device changed to '%s'", cleaned)

    def set_usb_watchdog(self, enabled: bool, *, reason: str = "update") -> None:
        new_state = bool(enabled)
        with self._state_lock:
            prev_state = self._usb_watchdog_enabled
            self._usb_watchdog_enabled = new_state
            if isinstance(self._active_source, LiveCameraSource):
                self._active_source.usb_watchdog_enabled = new_state
        if new_state != prev_state:
            log.info(
                "USB watchdog state changed: %s -> %s (reason=%s)",
                "on" if prev_state else "off",
                "on" if new_state else "off",
                reason,
            )

    def update_crop(self, crop: CropRect) -> None:
        """Atomically update Stage-1 Pre-Crop rectangle (0 ms interruption)."""
        if self._crop != crop:
            self._crop = crop
            self._output_pacer.reset()

    def update_effects(self, effects: EffectsSettings) -> None:
        """Atomically update GPU & fault-sim effect settings (0 ms interruption)."""
        previous = self.effect_chain.get_settings()
        self.effect_chain.update_settings(effects)
        clean = self.effect_chain.get_settings()
        if (
            _frame_generation_settings(clean) != _frame_generation_settings(previous)
            or (clean != previous and self._output_pacer.sample_clock is not None)
        ):
            self._output_pacer.reset()
        self._sync_mic_monitor(clean)

    def _sync_mic_monitor(self, settings: EffectsSettings) -> None:
        gate_enabled = self._source_mode == "camera" and settings.eye_contact_enabled and settings.eye_contact_mic_gate
        if gate_enabled:
            self._mic_monitor.start()
        else:
            self._mic_monitor.stop()

    def _switch_mic_gate_source(self) -> None:
        with self._mic_lock:
            self._close_mic_gate()
        self._sync_mic_monitor(self.effect_chain.get_settings())

    def set_sample_paused(self, paused: bool) -> None:
        with self._mic_lock:
            self.sample_transport.set_paused(paused)
            if paused and self._source_mode == "sample_loop":
                self._close_mic_gate()

    def set_microphone_source(self, source: str) -> None:
        self._mic_monitor.set_target_source(source)

    def set_drop_late_generated_frames(self, enabled: bool) -> None:
        self._output_pacer.set_drop_late(enabled)

    def _selected_live_source(self) -> LiveCameraSource | None:
        source = self._active_source
        if (
            self._source_mode == "camera"
            and isinstance(source, LiveCameraSource)
            and source.preferred_device == self.config.camera_device
        ):
            return source
        return None

    @property
    def camera_control_specs(self) -> dict[str, CameraControl] | None:
        with self._state_lock:
            source = self._selected_live_source()
            if source is not None:
                return source.v4l2_controller.controls
            return self.v4l2_controller.controls

    def update_v4l2(self, v4l2: V4L2Settings, *, force: bool = False) -> bool:
        """Store the preset and send deltas, or explicitly apply the full hardware profile."""
        clean = v4l2.sanitized()
        with self._state_lock:
            self._v4l2_settings = clean
            source = self._selected_live_source()
            if source is not None:
                return source.set_v4l2_settings(clean, force=force)
            if force:
                return self.v4l2_controller.apply_settings(clean, force=True)
        return True

    def apply_preset(
        self, preset: Preset, run_audio_hooks: bool = True, *, allow_easyeffects: bool = False
    ) -> None:
        """Apply a complete Preset (Pre-Crop + Effects + V4L2 + optional Audio hooks) in 0 ms."""
        clean = preset.sanitized()
        prev_name = self._preset.name
        self._preset = clean
        effective_watchdog = clean.usb_auto_reconnect or self.config.usb_watchdog_enabled
        self.set_usb_watchdog(effective_watchdog, reason=f"preset:{clean.name}")
        self.update_crop(clean.crop)
        self.update_effects(clean.effects)
        if self._source_mode == "camera":
            self.update_v4l2(clean.v4l2)
        else:
            self._v4l2_settings = clean.v4l2
        if run_audio_hooks:
            hooks = clean.audio_hooks
            if not allow_easyeffects:
                hooks = replace(hooks, switch_easyeffects=False)
            apply_audio_hooks(hooks)
        log.info(
            "Applied preset '%s' (previous='%s', source=%s, usb_watchdog=%s, crop=%s, eye_contact=%s, blur=%s[%s], relight=%s, tune=%s, kaputt=%s)",
            clean.name,
            prev_name,
            self._source_mode,
            "on" if self._usb_watchdog_enabled else "off",
            "on" if clean.crop.enabled else "off",
            "on" if clean.effects.eye_contact_enabled else "off",
            "on" if clean.effects.blur_enabled else "off",
            clean.effects.blur_mode,
            "on" if clean.effects.relight_enabled else "off",
            "on" if clean.effects.image_tune_enabled else "off",
            "on" if clean.effects.fault_sim_enabled else "off",
        )

    def record_sample(self, duration_seconds: float = 10.0, filename: str = DEFAULT_SAMPLE_FILENAME,
                      progress: Callable[[int], None] | None = None,
                      cancel: threading.Event | None = None, *,
                      microphone: str | None = None) -> Path:
        if not self._record_lock.acquire(blocking=False):
            raise RuntimeError("A sample recording is already running")
        try:
            if microphone is not None:
                target = (self.config.paths.samples_dir / filename).with_suffix(".mkv")
                return record_av_sample(
                    target, microphone, duration_seconds, self._record_av_capture, progress, cancel
                )
            return self._record_sample(duration_seconds, filename, progress, cancel)
        finally:
            self._record_lock.release()

    @contextmanager
    def _record_av_capture(self, tap: AvFrameTap):
        with self._state_lock:
            active = self.is_running and self._source_mode == "camera"
            if active:
                self._av_recorder = tap
            else:
                camera = LiveCameraSource(
                    device=self.config.camera_device, width=self.config.width,
                    height=self.config.height, fps=self.config.fps, v4l2_settings=self._v4l2_settings,
                )
        if not active:
            thread = threading.Thread(
                target=self._capture_av_camera, args=(camera, tap), name="ff-sample-camera", daemon=True
            )
            thread.start()
        try:
            yield
        finally:
            tap.stopped.set()
            if active:
                with self._state_lock:
                    self._av_recorder = None
            else:
                thread.join()

    def _capture_av_camera(self, camera: LiveCameraSource, tap: AvFrameTap) -> None:
        try:
            camera.open()
            while not tap.stopped.is_set():
                frame = camera.read()
                if frame is None:
                    if tap.start_ns is not None:
                        tap.fail("Camera stopped delivering sample frames")
                    tap.stopped.wait(0.01)
                elif not self._push_av_frame(tap, camera, frame):
                    break
        except Exception as exc:  # noqa: BLE001 - delivered to the recording worker
            tap.fail(f"Camera capture failed: {exc}")
        finally:
            camera.close()

    def _push_av_frame(self, tap: AvFrameTap, camera: FrameSource, frame: np.ndarray) -> bool:
        timestamp_ns = getattr(camera, "capture_timestamp_ns", None) or time.monotonic_ns()
        fps = getattr(camera, "output_fps", self.config.fps)
        return tap.push(frame, timestamp_ns, fps)

    def _record_sample(self, duration_seconds, filename, progress, cancel) -> Path:
        target = self.config.paths.samples_dir / filename
        if self.is_running and self._source_mode == "camera":
            total_frames = max(1, round(duration_seconds * self.config.fps))
            recorder = RawClipRecorder(
                output_path=target,
                width=self.config.width,
                height=self.config.height,
                fps=float(self.config.fps),
                max_frames=total_frames, progress=progress,
            )
            with self._state_lock:
                self._raw_recorder = recorder
            deadline = time.monotonic() + duration_seconds + 5.0
            while not recorder.done_event.wait(0.05):
                if time.monotonic() >= deadline or (cancel and cancel.is_set()):
                    break
            recorder.close()
            with self._state_lock:
                if self._raw_recorder is recorder:
                    self._raw_recorder = None
            return recorder.result()

        return record_standalone_sample_clip(
            output_path=target, progress=progress, cancel=cancel,
            camera_device=self.config.camera_device,
            duration_seconds=duration_seconds,
            width=self.config.width,
            height=self.config.height,
            fps=self.config.fps,
            v4l2_settings=self._v4l2_settings,
        )

    def get_metrics(self) -> PipelineMetrics:
        caps = self.effect_chain.capabilities
        with self._mic_lock:
            mic_level_db = self._mic_level_db
            mic_speaking = self._mic_speaking
        return PipelineMetrics(
            active=self.is_active,
            source_mode=self._source_mode,
            frames_captured=self._frames_captured,
            frames_written=self._frames_written,
            capture_fps=self._capture_fps,
            process_ms=self._last_process_ms,
            gpu_stage_ms=self._last_gpu_stage_ms,
            eye_contact_available=caps.eye_contact_available,
            blur_available=caps.blur_available,
            mic_level_db=mic_level_db,
            mic_speaking=mic_speaking,
            camera_missing=self._source_mode == "camera" and getattr(self._active_source, "camera_missing", False),
            relighting_available=caps.relighting_available,
            vsr_available=caps.vsr_available,
            vsr_fallback=caps.vsr_fallback,
            denoise_bypassed=caps.denoise_bypassed,
            deblur_fallback=caps.deblur_fallback,
        )

    def _set_mic_level(self, level_db: float) -> None:
        settings = self.effect_chain.get_settings()
        with self._mic_lock:
            if self._source_mode == "camera":
                self._update_mic_gate(level_db, time.monotonic(), settings)

    def _update_mic_gate(self, level_db: float, now: float, settings: EffectsSettings) -> float:
        self._mic_level_db = level_db
        self._effective_eye_alpha, self._mic_speaking = self._mic_gate.update(
            level_db, now, settings.eye_contact_mic_threshold_db, settings.eye_contact_mic_hold_ms,
            settings.eye_contact_mic_ramp_ms, settings.eye_contact_alpha,
        )
        return self._effective_eye_alpha

    def _close_mic_gate(self) -> None:
        self._mic_gate.reset()
        self._mic_level_db = -100.0
        self._mic_speaking = False
        self._effective_eye_alpha = 0.0

    def _eye_gate_alpha(
        self, effects: EffectsSettings, source: FrameSource, sample_audio: SampleAudioLink | None,
    ) -> float:
        with self._mic_lock:
            if isinstance(source, SampleLoopSource):
                if self._source_mode != "sample_loop" or sample_audio is not self._sample_audio:
                    return 0.0
                level = sample_audio.mic_level_at(source.sample_path, source.clip_time) if sample_audio else None
                if source.starts_new_clip or level is None:
                    self._close_mic_gate()
                if level is None:
                    return 0.0
                # SpeakingGate uses zero as the sentinel for a timeline with no speech.
                return self._update_mic_gate(level, 1.0 + source.media_time, effects)
            if self._source_mode != "camera":
                return 0.0
            alpha = self._mic_gate.value(
                time.monotonic(), effects.eye_contact_mic_hold_ms,
                effects.eye_contact_mic_ramp_ms, effects.eye_contact_alpha,
            )
            self._effective_eye_alpha = alpha
            return alpha

    def _build_source(self) -> FrameSource:
        if self._source_mode == "sample_loop":
            return SampleLoopSource(
                sample_path=self._sample_path,
                target_fps=float(self.config.fps),
                realtime=False,
            )
        return LiveCameraSource(
            device=self.config.camera_device,
            width=self.config.width,
            height=self.config.height,
            fps=self.config.fps,
            v4l2_settings=self._v4l2_settings,
            usb_watchdog_enabled=self._usb_watchdog_enabled,
        )

    def _capture_loop(self) -> None:
        source: FrameSource | None = None
        fps_window_start = time.monotonic()
        fps_window_count = 0
        reset_temporal = True
        previous_crop: CropRect | None = None
        previous_shape: tuple[int, ...] | None = None
        previous_output: OutputFrame | None = None
        previous_generation = -1
        previous_pts = 0.0
        sample_clock: SampleClock | None = None
        sample_audio: SampleAudioLink | None = None

        try:
            while not self._capture_stop.is_set():
                settings = self.effect_chain.prepare_frame()
                if source is None or self._pending_source_reload.is_set():
                    self._output_pacer.set_sample_clock(None)
                    reset_temporal = True
                    if source is not None:
                        if self._av_recorder is not None:
                            self._av_recorder.fail("Camera source changed during sample recording")
                        source.close()
                        source = None
                        with self._state_lock:
                            self._active_source = None
                    try:
                        with self._state_lock:
                            self._pending_source_reload.clear()
                            opening_settings = self._v4l2_settings
                            candidate = self._build_source()
                            sample_audio = self._sample_audio
                        candidate.open()
                        source = candidate
                        sample_clock = None
                        if isinstance(source, SampleLoopSource):
                            sample_clock = (
                                sample_audio.clock if sample_audio is not None
                                else SampleClock(transport=self.sample_transport)
                            )
                            self._output_pacer.set_sample_clock(sample_clock)
                        with self._state_lock:
                            if isinstance(source, LiveCameraSource) and opening_settings != self._v4l2_settings:
                                source.set_v4l2_settings(self._v4l2_settings)
                            self._active_source = source
                    except Exception as exc:  # noqa: BLE001
                        log.error("Failed to open input source '%s': %s", self._source_mode, exc)
                        if sample_audio is not None:
                            self.unlink_sample_audio(sample_audio)
                        self._capture_stop.wait(0.5)
                        continue

                try:
                    raw_frame = source.read()
                except (OSError, ValueError, RuntimeError) as exc:
                    if not isinstance(source, SampleLoopSource):
                        raise
                    log.warning("Could not read sample %s: %s", source.sample_path, exc)
                    if sample_audio is not None:
                        self.unlink_sample_audio(sample_audio)
                    self._pending_source_reload.set()
                    self._capture_stop.wait(0.5)
                    continue
                if raw_frame is None:
                    av_recorder = self._av_recorder
                    if av_recorder is not None and av_recorder.start_ns is not None:
                        av_recorder.fail("Camera stopped delivering sample frames")
                    if not reset_temporal:
                        self._output_pacer.reset()
                    reset_temporal = True
                    self._capture_stop.wait(0.005)
                    continue

                sample_pts = 0.0
                if isinstance(source, SampleLoopSource):
                    assert sample_clock is not None
                    sample_pts = source.media_time
                    if sample_clock.audible:
                        lookahead = VIDEO_LOOKAHEAD
                    else:
                        lookahead = (2 / source.output_fps if _frame_generation_settings(settings)[0] else 0)
                    while (
                        (
                            (
                                settings.eye_contact_enabled and settings.eye_contact_mic_gate
                                and sample_audio is not None and sample_audio.mic_levels is None
                                and sample_clock.audible and not sample_audio.stop.is_set()
                            )
                            or (
                                sample_clock.video_ready.is_set()
                                and sample_pts > max(0.0, sample_clock.position(time.monotonic())) + lookahead
                            )
                        )
                        and not self._pending_source_reload.is_set()
                        and not self._capture_stop.wait(0.005)
                    ):
                        pass

                if self._pending_source_reload.is_set() or self._capture_stop.is_set():
                    continue

                # Optional tap for live raw-frame sample recording (pre-crop, pre-effects)
                recorder = self._raw_recorder
                if recorder is not None and isinstance(source, LiveCameraSource):
                    recorder.push(raw_frame)
                av_recorder = self._av_recorder
                if av_recorder is not None and isinstance(source, LiveCameraSource):
                    self._push_av_frame(av_recorder, source, raw_frame)

                t0 = time.monotonic()
                generation = self._output_pacer.generation
                crop = self._crop
                cropped = apply_pre_crop(raw_frame, crop)
                before = cropped.copy()
                effects = self.effect_chain.prepare_frame()
                if effects.eye_contact_mic_gate:
                    alpha = self._eye_gate_alpha(effects, source, sample_audio)
                    effects = replace(effects, eye_contact_alpha=alpha)
                discontinuity = (
                    reset_temporal
                    or crop != previous_crop
                    or raw_frame.shape != previous_shape
                    or (isinstance(source, SampleLoopSource) and source.starts_new_clip)
                )
                processed = self.effect_chain.process_with_settings(cropped, effects, reset_temporal=discontinuity)
                reset_temporal = False
                previous_crop = crop
                previous_shape = raw_frame.shape

                vfg_enabled, multiplier, mode = _frame_generation_settings(effects)
                vfg_enabled = vfg_enabled and self._frame_generation.available
                if (
                    effects.vsr_enabled and effects.vsr_quality not in VSR_SAME_SIZE_QUALITIES
                    and not fault_active(effects)
                ):
                    before = fit_bgr_frame(before, self._output_size, interpolation=cv2.INTER_CUBIC)
                    processed = fit_bgr_frame(processed, self._output_size)
                elif before.shape[:2] != processed.shape[:2]:
                    before = cv2.resize(before, (processed.shape[1], processed.shape[0]))
                output = OutputFrame(raw_frame, before, processed)

                geometry_changed = previous_output is not None and previous_output.processed.shape != processed.shape
                if sample_clock is not None:
                    self._last_gpu_stage_ms = self.effect_chain.gpu_stage_ms
                    sample_fps = self.config.fps
                    if previous_output is not None and previous_generation == generation:
                        intermediate = ()
                        if vfg_enabled and not discontinuity and not geometry_changed:
                            interpolation_start = time.monotonic()
                            intermediate = self._frame_generation.interpolate(
                                previous_output.processed, processed, mode=mode, multiplier=multiplier,
                            )
                            if intermediate:
                                self._last_gpu_stage_ms += (time.monotonic() - interpolation_start) * 1000
                        if vfg_enabled and not self._frame_generation.bypassed:
                            sample_fps *= multiplier
                        self._output_pacer.queue_sample(
                            previous_output, intermediate, pts=previous_pts,
                            duration=sample_pts - previous_pts, fps=sample_fps, generation=generation,
                        )
                    if not vfg_enabled:
                        self._output_pacer.queue_sample(
                            output, (), pts=sample_pts, duration=0, fps=self.config.fps, generation=generation,
                        )
                    if not vfg_enabled or (discontinuity and self._frame_generation.bypassed):
                        self._frame_generation.reset()
                elif not vfg_enabled:
                    self._frame_generation.reset()
                    previous_output = None
                elif discontinuity or geometry_changed or previous_generation != generation:
                    previous_output = None
                    if self._frame_generation.bypassed and discontinuity:
                        self._frame_generation.reset()
                    if (discontinuity or geometry_changed) and previous_generation == generation:
                        self._output_pacer.reset(keep_rate=True)
                        generation = self._output_pacer.generation

                if sample_clock is not None:
                    previous_pts = sample_pts
                elif previous_output is not None:
                    interpolation_start = time.monotonic()
                    intermediate = self._frame_generation.interpolate(
                        previous_output.processed, processed, mode=mode, multiplier=multiplier
                    )
                    completed = time.monotonic()
                    self._last_gpu_stage_ms = self.effect_chain.gpu_stage_ms
                    if intermediate:
                        self._last_gpu_stage_ms += (completed - interpolation_start) * 1000
                        self._output_pacer.queue_pair(
                            previous_output, intermediate,
                            input_fps=getattr(source, "output_fps", self.config.fps),
                            captured_at=t0, ready_at=completed, generation=generation,
                        )
                    elif generation == self._output_pacer.generation:
                        if self._output_pacer.fps:
                            self._output_pacer.reset()
                            generation = self._output_pacer.generation
                        self._publish_processed(output, generation)
                else:
                    self._last_gpu_stage_ms = self.effect_chain.gpu_stage_ms
                    if not vfg_enabled and generation == self._output_pacer.generation:
                        self._publish_processed(output, generation)
                previous_output = output if vfg_enabled else None
                previous_generation = generation
                self._last_process_ms = (time.monotonic() - t0) * 1000
                self._frames_captured += 1
                fps_window_count += 1

                now = time.monotonic()
                elapsed = now - fps_window_start
                if elapsed >= 0.5:
                    self._capture_fps = fps_window_count / elapsed
                    fps_window_count = 0
                    fps_window_start = now

                if sample_clock is None:
                    self._publish_raw(raw_frame)
        finally:
            if self._av_recorder is not None:
                self._av_recorder.fail("Camera capture stopped during sample recording")
            try:
                if source is not None:
                    source.close()
            finally:
                self._output_pacer.set_sample_clock(None)
                self._frame_generation.reset()
                self.effect_chain.release_vsr()
                self.effect_chain.release_background()
                with self._state_lock:
                    self._active_source = None

    def set_vcam_comparison(self, mode: str, split_ratio: float) -> None:
        with self._comparison_lock:
            self._vcam_comparison = (mode, split_ratio)

    def set_vcam_delay(self, milliseconds: int) -> None:
        with self._comparison_lock:
            self._video_delay = VideoDelay(milliseconds) if milliseconds > 0 else None

    def _publish_processed(self, frame: OutputFrame, generation: int) -> None:
        self.frame_buffer.update(
            raw_frame=frame.raw, processed_frame=frame.processed, before_frame=frame.before, generation=generation,
        )
        for callback in list(self._preview_callbacks):
            try:
                callback(frame.processed)
            except Exception as exc:  # noqa: BLE001
                log.debug("Preview callback error: %s", exc)

    def _publish_raw(self, frame: np.ndarray) -> None:
        for callback in list(self._raw_preview_callbacks):
            try:
                callback(frame)
            except Exception as exc:  # noqa: BLE001
                log.debug("Raw preview callback error: %s", exc)

    def _vcam_writer_loop(self) -> None:
        next_tick = time.monotonic()
        previous_fps = 0.0
        while not self._vcam_stop.is_set():
            fps = self._output_pacer.fps or max(1, self.config.fps)
            interval = 1.0 / fps
            now = time.monotonic()
            if fps != previous_fps:
                next_tick = now
                previous_fps = fps
            sample = self._output_pacer.sample_clock is not None
            if sample and (item := self._output_pacer.take(now)) is not None:
                frame, generation = item
                if generation == self._output_pacer.generation:
                    self._publish_raw(frame.raw)
                    self._publish_processed(frame, generation)
            if next_tick > now:
                self._vcam_stop.wait(min(next_tick - now, 0.003) if sample else next_tick - now)
                continue
            # Keep cadence without trying to write a burst after a stalled tick.
            if now - next_tick >= interval:
                next_tick = now
            tick = next_tick
            next_tick += interval

            self.vcam_sink.set_frame_rate(fps)
            if not sample and (item := self._output_pacer.take(now)) is not None:
                frame, generation = item
                if generation == self._output_pacer.generation:
                    self._publish_processed(frame, generation)

            if self._write_virtual_frame(tick, fps):
                self._frames_written += 1

    def _write_virtual_frame(self, tick: float, fps: float) -> bool:
        with self._comparison_lock:
            mode, ratio = self._vcam_comparison
            delay = self._video_delay
            if delay is not None:
                if not self.vcam_sink.is_open:
                    return False
                if self._source_mode == "camera":
                    generation = self._output_pacer.generation
                    pair = self.frame_buffer.comparison_for_generation(generation)
                    if pair is None:
                        delay.clear()
                        return False
                    frame = delay.advance(compose_comparison(*pair, mode, ratio), tick, fps, generation)
                    return frame is not None and self.vcam_sink.write_frame(frame)
                delay.clear()

        before, after = self.frame_buffer.comparison_pair()
        return self.vcam_sink.write_frame(compose_comparison(before, after, mode, ratio))
