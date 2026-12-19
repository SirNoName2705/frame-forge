"""Single-owner frame sources (Live V4L2 Camera & Sample Video Loop) + sample clip recorder."""

from __future__ import annotations

import os
import re
import tempfile
import threading
import time
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Protocol

import av
import cv2
import numpy as np

from frame_forge.config import (
    DEFAULT_CAMERA_BY_ID,
    DEFAULT_FPS,
    DEFAULT_HEIGHT,
    DEFAULT_WIDTH,
)
from frame_forge.devices.v4l2 import (
    V4L2Controller,
    list_capture_cameras,
    probe_v4l2_capture_free,
    resolve_camera_path,
)
from frame_forge.logger import get_logger
from frame_forge.opencv_logging import silence_opencv_native_logging
from frame_forge.presets import V4L2Settings
from frame_forge.sample_timing import clip_duration, clip_origin

log = get_logger("pipeline.sources")
silence_opencv_native_logging(cv2)

# Failed reads after which a previously live stream counts as lost (watchdog off: release FD, no reopen).
STREAM_LOST_FAILED_READS = 30
DEFAULT_SAMPLE_FILENAME = "sample.mkv"


def default_sample_path(samples_dir: Path) -> Path:
    current = samples_dir / DEFAULT_SAMPLE_FILENAME
    legacy = samples_dir / "sample.mp4"
    return legacy if not current.is_file() and legacy.is_file() else current


class FrameSource(Protocol):
    """Uniform frame source interface for pipeline input hot-swapping."""

    def open(self) -> None: ...
    def read(self) -> np.ndarray | None: ...
    def close(self) -> None: ...


class LiveCameraSource:
    """Single-owner V4L2 MJPG 1080p@30 capture source with optional USB hot-reconnect watchdog."""

    def __init__(
        self,
        device: str = DEFAULT_CAMERA_BY_ID,
        width: int = DEFAULT_WIDTH,
        height: int = DEFAULT_HEIGHT,
        fps: int = DEFAULT_FPS,
        v4l2_settings: V4L2Settings | None = None,
        usb_watchdog_enabled: bool = False,
    ) -> None:
        self.preferred_device = device
        self._preferred_was_numbered = bool(re.fullmatch(r"/dev/video\d+", device))
        self._preferred_usb_identity = self._usb_identity(device) if self._preferred_was_numbered else None
        self.width = width
        self.height = height
        self.fps = fps
        self.output_fps = float(fps)
        self.capture_timestamp_ns: int | None = None
        self.v4l2_controller = V4L2Controller(device=device)
        self._v4l2_settings = (v4l2_settings or V4L2Settings()).sanitized()
        self.usb_watchdog_enabled = usb_watchdog_enabled

        self._cap: cv2.VideoCapture | None = None
        self._resolved_device: str = device
        self._consecutive_failures = 0
        self._has_received_frame = False
        self.camera_missing = False
        self._busy_warned = False
        self._last_reconnect_attempt = 0.0
        # USB identity of the camera opened last; lets the watchdog re-find the same device after re-plug.
        self._session_usb_identity: str | None = None
        self._stream_lost = False
        self._lock = threading.Lock()

    def set_v4l2_settings(self, settings: V4L2Settings, *, force: bool = False) -> bool:
        clean = settings.sanitized()
        with self._lock:
            self._v4l2_settings = clean
            if self._cap is None:
                return True  # Applied when this camera is opened again.
            return self.v4l2_controller.apply_settings(clean, force=force)

    def open(self) -> None:
        with self._lock:
            self._busy_warned = False
            self._open_unlocked()

    def _open_unlocked(self, *, quiet: bool = False) -> None:
        self._close_unlocked(quiet=quiet)
        if self.usb_watchdog_enabled and self._stream_lost and self._session_usb_identity is not None:
            resolved = self._find_camera_by_identity(self._session_usb_identity)
        elif self.usb_watchdog_enabled and self._preferred_was_numbered:
            resolved = self._resolve_same_usb_camera()
        else:
            resolved = resolve_camera_path(self.preferred_device, quiet=quiet)
        if resolved is None:
            self._wait_for_camera()
            return
        is_free, detail = probe_v4l2_capture_free(resolved)
        if detail.startswith("ENOENT"):
            self._wait_for_camera()
            return

        self.camera_missing = False
        self._resolved_device = resolved
        self.v4l2_controller.device = resolved
        if not is_free:
            if detail.startswith("EBUSY"):
                self._last_reconnect_attempt = time.monotonic()
                if not self._busy_warned:
                    self._busy_warned = True
                    log.warning(
                        "Camera %s is currently busy in another app (%s); "
                        "standing by and retrying automatically until released...",
                        resolved,
                        detail,
                    )
                return
            raise RuntimeError(f"V4L2 camera {resolved} unavailable ({detail})")

        match = re.fullmatch(r"/dev/video(\d+)", detail)
        open_target: int | str = int(match.group(1)) if match else detail
        cap = cv2.VideoCapture(open_target, cv2.CAP_V4L2)
        if not cap.isOpened():
            cap.release()
            raise RuntimeError(f"Failed to open V4L2 camera at {resolved} ({detail})")

        # Keep OpenCV's default V4L2 mmap ring buffer (4 buffers); setting BUFFERSIZE=1
        # starves uvcvideo during MJPG decode and drops 30 FPS down to 15 FPS.
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, float(self.width))
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, float(self.height))
        cap.set(cv2.CAP_PROP_FPS, float(self.fps))
        negotiated_fps = cap.get(cv2.CAP_PROP_FPS)
        self.output_fps = negotiated_fps if 0 < negotiated_fps < float("inf") else float(self.fps)

        self.v4l2_controller.apply_settings(self._v4l2_settings, force=True)
        self._cap = cap
        self._consecutive_failures = 0
        self._has_received_frame = False
        self._stream_lost = False
        self._session_usb_identity = self._usb_identity(detail) or self._session_usb_identity
        log.info(
            "Opened live V4L2 camera %s -> %s (%dx%d@%d MJPG)",
            resolved,
            detail,
            self.width,
            self.height,
            self.fps,
        )

    def _wait_for_camera(self) -> None:
        if not self.camera_missing:
            log.warning(
                "No physical V4L2 capture camera detected (%s). Connect a USB camera or select Sample Loop.",
                self.preferred_device,
            )
        self.camera_missing = True
        self._busy_warned = False
        self._last_reconnect_attempt = time.monotonic()

    def read(self) -> np.ndarray | None:
        with self._lock:
            if self._cap is not None:
                ok, frame = self._cap.read()
                if ok and frame is not None and frame.size > 0:
                    received_ns = time.monotonic_ns()
                    device_ms = self._cap.get(cv2.CAP_PROP_POS_MSEC)
                    device_ns = round(device_ms * 1_000_000) if np.isfinite(device_ms) else 0
                    # V4L2 normally reports a monotonic kernel timestamp. Some drivers do not.
                    self.capture_timestamp_ns = (
                        device_ns if 0 < device_ns and 0 <= received_ns - device_ns <= 1_000_000_000
                        else received_ns
                    )
                    if not self._has_received_frame:
                        self._has_received_frame = True
                        self._busy_warned = False
                        log.info(
                            "Camera %s streaming live frames (%dx%d)",
                            self._resolved_device,
                            frame.shape[1],
                            frame.shape[0],
                        )
                    self._consecutive_failures = 0
                    return frame
                self._consecutive_failures += 1
            else:
                self._consecutive_failures += 1

            # Once a previously live stream fails, release the stale descriptor. With the watchdog this
            # happens immediately; without it after STREAM_LOST_FAILED_READS (BL-0008: never keep a dead
            # V4L2 handle open until the next source switch). VCam keeps emitting LastGoodFrameBuffer.
            if self._has_received_frame and self._cap is not None:
                if self.usb_watchdog_enabled:
                    log.warning(
                        "USB watchdog: live camera read failed on %s; releasing capture handle immediately while VCam holds last good frame",
                        self._resolved_device,
                    )
                    self._mark_stream_lost_unlocked()
                elif self._consecutive_failures >= STREAM_LOST_FAILED_READS:
                    log.warning(
                        "Camera %s stopped delivering frames (%d failed reads); released dead capture handle. "
                        "Select Sample Loop or enable the USB watchdog (--usb-watchdog) to reconnect automatically.",
                        self._resolved_device,
                        self._consecutive_failures,
                    )
                    self._mark_stream_lost_unlocked()
            now = time.monotonic()

            # Lost stream without watchdog: stay closed, no automatic reopen.
            if self._stream_lost and not self.usb_watchdog_enabled:
                return None

            # Initial EBUSY recovery: V4L2 open(O_RDWR) succeeds even when a browser/app holds
            # VIDIOC_STREAMON. Retry reopening the selected camera once per second until free.
            if not self._has_received_frame and self._consecutive_failures >= 5:
                if (now - self._last_reconnect_attempt) >= 1.0:
                    self._last_reconnect_attempt = now
                    if self._cap is not None and not self._busy_warned:
                        self._busy_warned = True
                        log.warning(
                            "No frames received from %s (camera is likely busy in browser or another app); "
                            "retrying automatically until camera is released...",
                            self._resolved_device,
                        )
                    try:
                        self._open_unlocked(quiet=True)
                    except (OSError, RuntimeError, cv2.error) as exc:
                        log.debug("Camera reopen retry pending: %s", exc)
                return None

            if (
                self.usb_watchdog_enabled
                and self._consecutive_failures >= 3
                and (now - self._last_reconnect_attempt) >= 0.5
            ):
                self._last_reconnect_attempt = now
                log.warning(
                    "USB camera read failed %d times; attempting hot-reconnect via /dev/v4l/by-id...",
                    self._consecutive_failures,
                )
                try:
                    self._open_unlocked(quiet=True)
                except (OSError, RuntimeError, cv2.error) as exc:
                    log.debug("Hot-reconnect attempt pending device recovery: %s", exc)
            return None

    def _mark_stream_lost_unlocked(self) -> None:
        self._close_unlocked(quiet=True)
        self._has_received_frame = False
        self._stream_lost = True

    def close(self) -> None:
        with self._lock:
            self._close_unlocked()

    def _close_unlocked(self, *, quiet: bool = False) -> None:
        self.v4l2_controller.reset()
        if self._cap is not None:
            self._cap.release()
            self._cap = None
            if not quiet:
                log.info("Closed live V4L2 camera")

    @staticmethod
    def _usb_identity(device: str) -> str | None:
        """Return the stable USB sysfs path for a video node, if it is USB-backed."""
        try:
            node = Path(os.path.realpath(device)).name
        except OSError:
            node = Path(device).name
        sys_device = Path("/sys/class/video4linux") / node / "device"
        try:
            resolved = sys_device.resolve(strict=True)
        except OSError:
            return None
        for parent in (resolved, *resolved.parents):
            if (parent / "idVendor").is_file() and (parent / "idProduct").is_file():
                serial_file = parent / "serial"
                serial = serial_file.read_text(encoding="utf-8").strip() if serial_file.is_file() else ""
                vendor = (parent / "idVendor").read_text(encoding="utf-8").strip()
                product = (parent / "idProduct").read_text(encoding="utf-8").strip()
                return f"{vendor}:{product}:{serial}" if serial else f"{vendor}:{product}:{parent}"
        return None

    def _find_camera_by_identity(self, identity: str) -> str | None:
        for camera in list_capture_cameras():
            if self._usb_identity(camera.path) == identity:
                return camera.path
        return None

    def _resolve_same_usb_camera(self) -> str | None:
        if self._preferred_usb_identity is None:
            self._preferred_usb_identity = self._usb_identity(self.preferred_device)
        identity = self._preferred_usb_identity
        if identity is None:
            return None
        return self._find_camera_by_identity(identity)


class SampleLoopSource:
    """Decode a local playlist in presentation order, retaining the container timestamps."""

    def __init__(
        self,
        sample_path: Path | tuple[Path, ...],
        target_fps: float | None = None,
        realtime: bool = True,
    ) -> None:
        self.paths = (sample_path,) if isinstance(sample_path, Path) else tuple(sample_path)
        if not self.paths:
            raise ValueError("No sample clips selected")
        self.index = 0
        self.sample_path = self.paths[0]
        self.starts_new_clip = False
        self.target_fps = target_fps
        self.realtime = realtime
        self.output_fps = float(target_fps or DEFAULT_FPS)
        self.media_time = 0.0
        self.clip_time = 0.0
        self._clip: av.container.InputContainer | None = None
        self._frames: Iterator[av.VideoFrame] | None = None
        self._clip_start = 0.0
        self._duration = 0.0
        self._origin = 0.0
        self._native_period = 1 / DEFAULT_FPS
        self._last_pts: float | None = None
        self._epoch: float | None = None
        self._lock = threading.Lock()

    def open(self) -> None:
        with self._lock:
            self._close_unlocked()
            self.index = 0
            self._clip_start = 0.0
            self._epoch = None
            self._open_clip(initial=True)

    def _open_clip(self, initial: bool = False) -> None:
        self.sample_path = self.paths[self.index]
        if not self.sample_path.is_file():
            raise FileNotFoundError(f"Sample video not found: {self.sample_path}")
        clip = av.open(str(self.sample_path))
        if not clip.streams.video:
            clip.close()
            raise RuntimeError(f"No video track in sample: {self.sample_path}")
        stream = clip.streams.video[0]
        native_fps = float(stream.average_rate or stream.guessed_rate or DEFAULT_FPS)
        self.output_fps = float(self.target_fps or native_fps)
        self._native_period = 1 / native_fps
        self._clip = clip
        self._frames = clip.decode(stream)
        self._origin = clip_origin(clip)
        self._duration = clip_duration(clip)
        self._last_pts = None
        if initial or len(self.paths) > 1:
            (log.info if initial else log.debug)("Opened sample loop %s (%.2f FPS)", self.sample_path, native_fps)

    def read(self) -> np.ndarray | None:
        with self._lock:
            self.starts_new_clip = False
            for _ in range(len(self.paths) + 1):
                frame = next(self._frames, None) if self._frames is not None else None
                if frame is not None:
                    if frame.pts is not None and frame.time_base is not None:
                        pts = max(0.0, float(frame.pts * frame.time_base) - self._origin)
                    else:
                        pts = 0.0 if self._last_pts is None else self._last_pts + self._native_period
                    self._last_pts = pts
                    self.clip_time = pts
                    self.media_time = self._clip_start + pts
                    result = frame.to_ndarray(format="bgr24")
                    if self.realtime:
                        if self._epoch is None:
                            self._epoch = time.monotonic()
                        time.sleep(max(0.0, self._epoch + self.media_time - time.monotonic()))
                    return result

                if self._last_pts is not None:
                    duration = self._duration or self._last_pts + self._native_period
                    self._clip_start += max(duration, self._last_pts + 1e-6)
                self.index = (self.index + 1) % len(self.paths)
                self._close_unlocked(clip_change=True)
                try:
                    self._open_clip()
                except (OSError, ValueError, RuntimeError) as exc:
                    log.warning("Skipping sample: %s", exc)
                self.starts_new_clip = True
            return None

    def close(self) -> None:
        with self._lock:
            self._close_unlocked()

    def _close_unlocked(self, *, clip_change: bool = False) -> None:
        if self._clip is not None:
            self._frames = None
            self._clip.close()
            self._clip = None
            self._last_pts = None
            if not clip_change or len(self.paths) > 1:
                (log.debug if clip_change else log.info)("Closed sample loop %s", self.sample_path)


class RawClipRecorder:
    """Thread-safe raw-frame tap recorder writing video-only MKV samples."""

    def __init__(self, output_path: Path, width: int, height: int, fps: float, max_frames: int,
                 progress: Callable[[int], None] | None = None) -> None:
        self.output_path = output_path.with_suffix(".mkv")
        self.width = width
        self.height = height
        self.max_frames = max(1, max_frames)
        self.frames_written = 0
        self.progress = progress
        self.error: Exception | None = None
        self.done_event = threading.Event()
        self._lock = threading.Lock()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fd, name = tempfile.mkstemp(prefix=".recording-", suffix=".mkv", dir=output_path.parent)
        os.close(fd)
        self._temporary = Path(name)
        try:
            self._writer = cv2.VideoWriter(name, cv2.VideoWriter_fourcc(*"mp4v"), fps, (width, height))
            if not self._writer.isOpened():
                raise RuntimeError(f"Failed to open VideoWriter for {self.output_path}")
        except Exception:
            self._temporary.unlink(missing_ok=True)
            raise

    def push(self, frame: np.ndarray) -> bool:
        with self._lock:
            if self.done_event.is_set():
                return False
            try:
                if (frame.shape[1], frame.shape[0]) != (self.width, self.height):
                    frame = cv2.resize(frame, (self.width, self.height))
                self._writer.write(frame)
                self.frames_written += 1
                if self.progress:
                    self.progress(100 * self.frames_written // self.max_frames)
                if self.frames_written < self.max_frames:
                    return True
                self._publish()
            except Exception as exc:  # noqa: BLE001 - deliver writer errors to the recording worker
                self.error = exc
            self._finish()
            return False

    def _publish(self) -> None:
        self._writer.release()
        clip = cv2.VideoCapture(str(self._temporary))
        try:
            if not clip.isOpened() or int(clip.get(cv2.CAP_PROP_FRAME_COUNT)) != self.max_frames:
                raise RuntimeError("Encoder produced an incomplete sample")
        finally:
            clip.release()
        self.output_path = publish_sample(self._temporary, self.output_path)
        log.info("Saved %d-frame sample clip to %s", self.frames_written, self.output_path)

    def _finish(self) -> None:
        self._writer.release()
        self._temporary.unlink(missing_ok=True)
        self.done_event.set()

    def close(self) -> None:
        with self._lock:
            if not self.done_event.is_set():
                self.error = RuntimeError(f"Incomplete recording ({self.frames_written}/{self.max_frames} frames)")
                self._finish()

    def result(self) -> Path:
        self.close()
        if self.error:
            raise self.error
        return self.output_path


def publish_sample(temporary: Path, output_path: Path) -> Path:
    """Atomically publish a verified clip without overwriting an existing file."""
    target = output_path
    index = 1
    while True:
        try:
            os.link(temporary, target)
            return target
        except FileExistsError:
            index += 1
            target = output_path.with_stem(f"{output_path.stem}-{index}")


def record_standalone_sample_clip(
    output_path: Path,
    camera_device: str = DEFAULT_CAMERA_BY_ID,
    duration_seconds: float = 10.0,
    width: int = DEFAULT_WIDTH,
    height: int = DEFAULT_HEIGHT,
    fps: int = DEFAULT_FPS,
    v4l2_settings: V4L2Settings | None = None,
    progress: Callable[[int], None] | None = None,
    cancel: threading.Event | None = None,
) -> Path:
    """Record a standalone reference sample clip directly from the V4L2 camera."""
    src = LiveCameraSource(
        device=camera_device,
        width=width,
        height=height,
        fps=fps,
        v4l2_settings=v4l2_settings,
    )
    total_frames = max(1, round(duration_seconds * fps))
    recorder = RawClipRecorder(output_path=output_path, width=width, height=height, fps=fps, max_frames=total_frames, progress=progress)
    try:
        src.open()
        deadline = time.monotonic() + duration_seconds + 5.0
        while not recorder.done_event.is_set() and time.monotonic() < deadline:
            if cancel and cancel.is_set():
                break
            frame = src.read()
            if frame is not None:
                recorder.push(frame)
            else:
                time.sleep(0.01)
    finally:
        recorder.close()
        src.close()
    return recorder.result()
