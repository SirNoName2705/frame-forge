"""Single-owner frame sources (Live V4L2 Camera & Sample Video Loop) + sample clip recorder."""

from __future__ import annotations

import threading
import time
from pathlib import Path
from typing import Protocol

import cv2
import numpy as np

from frame_forge.config import (
    DEFAULT_CAMERA_BY_ID,
    DEFAULT_FPS,
    DEFAULT_HEIGHT,
    DEFAULT_WIDTH,
)
from frame_forge.devices.v4l2 import V4L2Controller, resolve_camera_path
from frame_forge.logger import get_logger
from frame_forge.presets import V4L2Settings

log = get_logger("pipeline.sources")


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
        self.width = width
        self.height = height
        self.fps = fps
        self.v4l2_controller = V4L2Controller(device=device)
        self._v4l2_settings = (v4l2_settings or V4L2Settings()).sanitized()
        self.usb_watchdog_enabled = usb_watchdog_enabled

        self._cap: cv2.VideoCapture | None = None
        self._consecutive_failures = 0
        self._last_reconnect_attempt = 0.0
        self._lock = threading.Lock()

    def set_v4l2_settings(self, settings: V4L2Settings) -> bool:
        clean = settings.sanitized()
        self._v4l2_settings = clean
        return self.v4l2_controller.apply_settings(clean)

    def open(self) -> None:
        with self._lock:
            self._open_unlocked()

    def _open_unlocked(self) -> None:
        self._close_unlocked()
        resolved = resolve_camera_path(self.preferred_device)
        self.v4l2_controller.device = resolved

        cap = cv2.VideoCapture(resolved, cv2.CAP_V4L2)
        if not cap.isOpened():
            cap.release()
            raise RuntimeError(f"Failed to open V4L2 camera at {resolved}")

        cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, float(self.width))
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, float(self.height))
        cap.set(cv2.CAP_PROP_FPS, float(self.fps))

        self.v4l2_controller.apply_settings(self._v4l2_settings)
        self._cap = cap
        self._consecutive_failures = 0
        log.info("Opened live V4L2 camera %s (%dx%d@%d MJPG)", resolved, self.width, self.height, self.fps)

    def read(self) -> np.ndarray | None:
        with self._lock:
            if self._cap is not None:
                ok, frame = self._cap.read()
                if ok and frame is not None and frame.size > 0:
                    self._consecutive_failures = 0
                    return frame
                self._consecutive_failures += 1
            else:
                self._consecutive_failures += 1

            if self.usb_watchdog_enabled and self._consecutive_failures >= 3:
                now = time.monotonic()
                if (now - self._last_reconnect_attempt) >= 0.5:
                    self._last_reconnect_attempt = now
                    log.warning(
                        "USB camera read failed %d times; attempting hot-reconnect via /dev/v4l/by-id...",
                        self._consecutive_failures,
                    )
                    try:
                        self._open_unlocked()
                    except (OSError, RuntimeError, cv2.error) as exc:
                        log.debug("Hot-reconnect attempt pending device recovery: %s", exc)
            return None

    def close(self) -> None:
        with self._lock:
            self._close_unlocked()

    def _close_unlocked(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
            log.info("Closed live V4L2 camera")


class SampleLoopSource:
    """Loops a local video file from ./local/samples/ at steady real-time FPS."""

    def __init__(
        self,
        sample_path: Path,
        target_fps: float | None = None,
        realtime: bool = True,
    ) -> None:
        self.sample_path = sample_path
        self.target_fps = target_fps
        self.realtime = realtime
        self._cap: cv2.VideoCapture | None = None
        self._frame_interval = 1.0 / float(target_fps or DEFAULT_FPS)
        self._next_deadline: float = 0.0
        self._lock = threading.Lock()

    def open(self) -> None:
        with self._lock:
            self._close_unlocked()
            if not self.sample_path.is_file():
                raise FileNotFoundError(f"Sample video not found: {self.sample_path}")
            cap = cv2.VideoCapture(str(self.sample_path))
            if not cap.isOpened():
                cap.release()
                raise RuntimeError(f"Failed to decode sample video: {self.sample_path}")

            native_fps = cap.get(cv2.CAP_PROP_FPS)
            effective_fps = float(self.target_fps) if self.target_fps else (native_fps if native_fps > 1.0 else 30.0)
            self._frame_interval = 1.0 / effective_fps
            self._next_deadline = time.monotonic()
            self._cap = cap
            log.info("Opened sample loop %s (%.2f FPS)", self.sample_path, effective_fps)

    def read(self) -> np.ndarray | None:
        with self._lock:
            if self._cap is None:
                return None

            if self.realtime:
                now = time.monotonic()
                sleep_s = self._next_deadline - now
                if sleep_s > 0.0005:
                    time.sleep(sleep_s)
                now_after = time.monotonic()
                if now_after - self._next_deadline > 0.25:
                    self._next_deadline = now_after + self._frame_interval
                else:
                    self._next_deadline += self._frame_interval

            ok, frame = self._cap.read()
            if not ok or frame is None:
                self._cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = self._cap.read()
                if not ok or frame is None:
                    return None
            return frame

    def close(self) -> None:
        with self._lock:
            self._close_unlocked()

    def _close_unlocked(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
            log.info("Closed sample loop %s", self.sample_path)


class RawClipRecorder:
    """Thread-safe raw-frame tap recorder writing reference clips to ./local/samples/."""

    def __init__(self, output_path: Path, width: int, height: int, fps: float, max_frames: int) -> None:
        self.output_path = output_path
        self.width = width
        self.height = height
        self.max_frames = max(1, max_frames)
        self.frames_written = 0
        self.done_event = threading.Event()
        output_path.parent.mkdir(parents=True, exist_ok=True)
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        self._writer = cv2.VideoWriter(str(output_path), fourcc, float(fps), (width, height))
        if not self._writer.isOpened():
            raise RuntimeError(f"Failed to open VideoWriter for {output_path}")

    def push(self, raw_bgr: np.ndarray) -> bool:
        """Write one raw frame; returns True while still recording, False once finished."""
        if self.done_event.is_set():
            return False
        frame = raw_bgr
        if (frame.shape[1], frame.shape[0]) != (self.width, self.height):
            frame = cv2.resize(frame, (self.width, self.height), interpolation=cv2.INTER_LINEAR)
        self._writer.write(frame)
        self.frames_written += 1
        if self.frames_written >= self.max_frames:
            self.close()
            return False
        return True

    def close(self) -> None:
        if not self.done_event.is_set():
            self._writer.release()
            self.done_event.set()
            log.info("Saved %d-frame sample clip to %s", self.frames_written, self.output_path)


def record_standalone_sample_clip(
    output_path: Path,
    camera_device: str = DEFAULT_CAMERA_BY_ID,
    duration_seconds: float = 10.0,
    width: int = DEFAULT_WIDTH,
    height: int = DEFAULT_HEIGHT,
    fps: int = DEFAULT_FPS,
    v4l2_settings: V4L2Settings | None = None,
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
    src.open()
    recorder = RawClipRecorder(output_path=output_path, width=width, height=height, fps=fps, max_frames=total_frames)
    try:
        deadline = time.monotonic() + duration_seconds + 5.0
        while not recorder.done_event.is_set() and time.monotonic() < deadline:
            frame = src.read()
            if frame is not None:
                recorder.push(frame)
            else:
                time.sleep(0.01)
    finally:
        recorder.close()
        src.close()
    return output_path
