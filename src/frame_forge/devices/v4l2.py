"""V4L2 camera discovery, hardware register control, and v4l2loopback virtual camera sink."""

from __future__ import annotations

import errno
import fcntl
import os
import struct
import threading
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from time import monotonic_ns

import cv2
import numpy as np

from frame_forge.config import (
    DEFAULT_CAMERA_BY_ID,
    DEFAULT_HEIGHT,
    DEFAULT_VCAM_DEVICE,
    DEFAULT_WIDTH,
)
from frame_forge.devices.camera_controls import CameraControl, discover_controls, set_control
from frame_forge.logger import get_logger
from frame_forge.presets import V4L2Settings

log = get_logger("devices.v4l2")

# Linux x86_64 V4L2 constants (videodev2.h)
VIDIOC_S_FMT = 0xC0D05605
VIDIOC_S_PARM = 0xC0CC5616
VIDIOC_REQBUFS = 0xC0145608
V4L2_BUF_TYPE_VIDEO_CAPTURE = 1
V4L2_BUF_TYPE_VIDEO_OUTPUT = 2
V4L2_MEMORY_MMAP = 1
V4L2_PIX_FMT_YUYV = struct.unpack("<I", b"YUYV")[0]
V4L2_FIELD_NONE = 1
V4L2_COLORSPACE_SRGB = 8
V4L2_FORMAT_STRUCT_SIZE = 208


def probe_v4l2_capture_free(device_path: str) -> tuple[bool, str]:
    """Check via non-destructive VIDIOC_REQBUFS(count=0) whether a V4L2 capture node is free or EBUSY.

    Probing in pure Python before calling cv2.VideoCapture avoids an OpenCV C++ exception
    unwind crash when NVIDIA AR SDK shared libraries are loaded in the same process.
    """
    try:
        real_path = str(Path(device_path).resolve())
        fd = os.open(real_path, os.O_RDWR | os.O_NONBLOCK)
    except OSError as exc:
        code = errno.errorcode.get(exc.errno, str(exc.errno)) if exc.errno else "OS_ERROR"
        return False, f"{code}: {exc.strerror or exc}"
    try:
        req = bytearray(
            struct.pack("<IIIII", 0, V4L2_BUF_TYPE_VIDEO_CAPTURE, V4L2_MEMORY_MMAP, 0, 0)
        )
        fcntl.ioctl(fd, VIDIOC_REQBUFS, req)
        return True, real_path
    except OSError as exc:
        code = errno.errorcode.get(exc.errno, str(exc.errno)) if exc.errno else "IOCTL_ERROR"
        return False, f"{code}: {exc.strerror or exc}"
    finally:
        os.close(fd)


@dataclass(frozen=True, slots=True)
class CameraDeviceInfo:
    """Discovered physical V4L2 capture camera."""

    path: str
    real_device: str
    name: str


def _is_loopback_or_virtual(label: str, entry_name: str = "") -> bool:
    haystack = f"{label} {entry_name}".lower()
    return any(tok in haystack for tok in ("frame forge", "frame_forge", "loopback", "dummy"))


def list_capture_cameras(exclude_devices: tuple[str, ...] = ()) -> list[CameraDeviceInfo]:
    """Discover physical USB/V4L2 capture cameras, preferring /dev/v4l/by-id/*-video-index0."""
    devices: list[CameraDeviceInfo] = []
    seen_real: set[str] = set()
    excluded_real: set[str] = set()
    for ex in exclude_devices:
        if not ex:
            continue
        excluded_real.add(ex)
        try:
            excluded_real.add(str(Path(ex).resolve()))
        except OSError:
            pass

    by_id_dir = Path("/dev/v4l/by-id")
    if by_id_dir.is_dir():
        for entry in sorted(by_id_dir.iterdir()):
            if not entry.name.endswith("-video-index0"):
                continue
            try:
                real_path = str(entry.resolve())
            except OSError:
                continue
            if not Path(real_path).exists() or str(entry) in excluded_real or real_path in excluded_real:
                continue
            sys_name_file = Path("/sys/class/video4linux") / Path(real_path).name / "name"
            label = sys_name_file.read_text(encoding="utf-8").strip() if sys_name_file.is_file() else entry.name
            if _is_loopback_or_virtual(label, entry.name):
                continue
            seen_real.add(real_path)
            devices.append(CameraDeviceInfo(path=str(entry), real_device=real_path, name=label))

    sys_v4l = Path("/sys/class/video4linux")
    if sys_v4l.is_dir():
        for node in sorted(sys_v4l.iterdir()):
            dev_path = f"/dev/{node.name}"
            if not Path(dev_path).exists() or dev_path in seen_real or dev_path in excluded_real:
                continue
            name_file = node / "name"
            label = name_file.read_text(encoding="utf-8").strip() if name_file.is_file() else node.name
            if _is_loopback_or_virtual(label, node.name):
                continue
            index_file = node / "index"
            if index_file.is_file() and index_file.read_text(encoding="utf-8").strip() != "0":
                continue
            devices.append(CameraDeviceInfo(path=dev_path, real_device=dev_path, name=label))

    return devices


def resolve_camera_path(
    preferred: str = DEFAULT_CAMERA_BY_ID,
    exclude_devices: tuple[str, ...] = (),
    *,
    quiet: bool = False,
) -> str | None:
    """Resolve camera device path: 'auto' discovers the first physical USB/V4L2 capture camera."""
    cleaned = (preferred or "").strip()
    if cleaned.lower() not in {"", "auto"}:
        return cleaned

    cameras = list_capture_cameras(exclude_devices=exclude_devices)
    if cameras:
        cam = cameras[0]
        if not quiet:
            log.info("Auto-detected V4L2 camera: %s -> %s (%s)", cam.path, cam.real_device, cam.name)
        return cam.path
    return None


class V4L2Controller:
    """Apply supported scalar controls to one camera, in firmware dependency order."""

    MODE_KEYS = ("auto_exposure", "focus_automatic_continuous", "white_balance_automatic")

    def __init__(self, device: str = DEFAULT_CAMERA_BY_ID) -> None:
        self.device = device
        self.controls: dict[str, CameraControl] | None = None
        self._applied: dict[str, int] = {}
        self._requested: dict[str, int] = {}
        self._device_identity: tuple[int, int] | None = None

    def reset(self) -> None:
        self.controls = None
        self._applied.clear()
        self._requested.clear()
        self._device_identity = None

    def resolved_device(self) -> str | None:
        return resolve_camera_path(self.device)

    def _load(self, fd: int) -> None:
        node = os.fstat(fd)
        identity = (node.st_rdev, node.st_ino)
        if self.controls is None or identity != self._device_identity:
            self.reset()
            self.controls = discover_controls(fd)
            self._device_identity = identity

    def _read_specs(self) -> dict[str, CameraControl] | None:
        dev = self.resolved_device()
        if dev:
            try:
                with open(dev, "rb", buffering=0) as camera:
                    return discover_controls(camera.fileno())
            except OSError as exc:
                log.debug("Cannot inspect controls on %s: %s", dev, exc)
        return None

    def inspect(self) -> None:
        """Refresh the camera-tab snapshot when there is no capture stream."""
        self.reset()
        self.controls = self._read_specs()

    def get_controls(self, names: list[str] | None = None) -> dict[str, int]:
        return {
            key: spec.current
            for key, spec in (self._read_specs() or {}).items()
            if not names or key in names
        }

    def set_controls(self, controls: dict[str, int], *, force: bool = False) -> bool:
        if not controls:
            return True
        dev = self.resolved_device()
        if not dev:
            return False
        try:
            with open(dev, "r+b", buffering=0) as camera:
                fd = camera.fileno()
                self._load(fd)
                return self._write(fd, controls, force)
        except OSError as exc:
            self.reset()
            log.warning("Cannot apply V4L2 controls on %s: %s", dev, exc)
            return False

    def _write(self, fd: int, values: dict[str, int], force: bool) -> bool:
        specs = self.controls or {}
        modes = [
            key for key in values
            if key in specs and (key in self.MODE_KEYS or specs[key].changes_layout)
        ]
        changed = {key for key, value in values.items() if self._requested.get(key) != value}
        # A repeated request can retry a failure. A new slider edit touches only its delta.
        selected = set(values) if force or not changed else changed
        self._requested.update(values)
        refresh = False
        success = True
        for group in (modes, [key for key in values if key not in modes]):
            if refresh:
                updated = discover_controls(fd)
                for key, spec in updated.items():
                    if spec.writable and (key not in specs or not specs[key].writable):
                        selected.add(key)
                        self._applied.pop(key, None)
                self.controls = specs = updated
            for key in group:
                spec = specs.get(key)
                if key not in selected or spec is None or not spec.writable:
                    continue
                value = spec.normalize(values[key])
                if not force and self._applied.get(key) == value:
                    continue
                try:
                    set_control(fd, spec.id, value)
                except OSError as exc:
                    self._applied.pop(key, None)
                    log.warning("V4L2 %s=%s on %s failed: %s", key, value, self.device, exc)
                    success = False
                else:
                    self._applied[key] = value
                    if key in modes:
                        refresh = True
        return success

    def apply_settings(self, settings: V4L2Settings, *, force: bool = False) -> bool:
        return self.set_controls(settings.sanitized().control_values(), force=force)


def bgr_to_yuyv422(bgr: np.ndarray, out_yuyv: np.ndarray | None = None) -> np.ndarray:
    """Convert contiguous HxWx3 BGR uint8 image to V4L2 BT.601 YUYV422 packed buffer (~2.1 ms @ 1080p)."""
    h, w, _ = bgr.shape
    if w % 2 != 0:
        bgr = bgr[:, : w - 1]
        w -= 1
    ycrcb = cv2.cvtColor(bgr, cv2.COLOR_BGR2YCrCb)
    if out_yuyv is None or out_yuyv.shape != (h, w // 2, 4):
        out_yuyv = np.empty((h, w // 2, 4), dtype=np.uint8)
    out_yuyv[:, :, 0] = ycrcb[:, 0::2, 0]  # Y0
    out_yuyv[:, :, 1] = ycrcb[:, 0::2, 2]  # Cb (U)
    out_yuyv[:, :, 2] = ycrcb[:, 1::2, 0]  # Y1
    out_yuyv[:, :, 3] = ycrcb[:, 0::2, 1]  # Cr (V)
    return out_yuyv


def fit_bgr_frame(
    frame: np.ndarray, size: tuple[int, int], *, interpolation: int = cv2.INTER_LINEAR
) -> np.ndarray:
    """Center the image in the output frame while preserving its aspect ratio."""
    h, w = frame.shape[:2]
    width, height = size
    if (w, h) == size:
        return frame
    scale = min(width / w, height / h)
    fitted = max(1, round(w * scale)), max(1, round(h * scale))
    if fitted != (w, h):
        frame = cv2.resize(frame, fitted, interpolation=interpolation)
    pad_x, pad_y = width - fitted[0], height - fitted[1]
    return cv2.copyMakeBorder(
        frame,
        pad_y // 2, pad_y - pad_y // 2,
        pad_x // 2, pad_x - pad_x // 2,
        cv2.BORDER_CONSTANT,
        value=0,
    )


class VirtualCameraUnavailableError(OSError):
    """The output device is missing or cannot be opened for writing."""


class VirtualCameraSink:
    """Direct V4L2 loopback output writer keeping /dev/video10 continuously open while active."""

    def __init__(
        self,
        device: str = DEFAULT_VCAM_DEVICE,
        width: int = DEFAULT_WIDTH,
        height: int = DEFAULT_HEIGHT,
    ) -> None:
        self.device = device
        self.width = width - (width % 2)
        self.height = height - (height % 2)
        self._fd: int | None = None
        self._lock = threading.Lock()
        self._last_fps: float | None = None
        self._yuyv_buf = np.empty((self.height, self.width // 2, 4), dtype=np.uint8)

    @property
    def is_open(self) -> bool:
        return self._fd is not None

    def open(self) -> None:
        """Open /dev/video10 and configure YUYV422 output format once."""
        with self._lock:
            if self._fd is not None:
                return
            try:
                fd = os.open(self.device, os.O_RDWR)
            except OSError as exc:
                if exc.errno not in (errno.ENOENT, errno.ENODEV, errno.ENXIO, errno.EACCES, errno.EPERM, errno.EROFS):
                    raise
                raise VirtualCameraUnavailableError(exc.errno, exc.strerror, self.device) from exc
            try:
                fmt = bytearray(V4L2_FORMAT_STRUCT_SIZE)
                bytes_per_line = self.width * 2
                size_image = bytes_per_line * self.height
                struct.pack_into(
                    "<I4xIIIIIII",
                    fmt,
                    0,
                    V4L2_BUF_TYPE_VIDEO_OUTPUT,
                    self.width,
                    self.height,
                    V4L2_PIX_FMT_YUYV,
                    V4L2_FIELD_NONE,
                    bytes_per_line,
                    size_image,
                    V4L2_COLORSPACE_SRGB,
                )
                fcntl.ioctl(fd, VIDIOC_S_FMT, fmt)
            except Exception:
                os.close(fd)
                raise

            self._fd = fd
            log.info("Opened virtual camera sink %s (%dx%d YUYV422)", self.device, self.width, self.height)

    def set_frame_rate(self, fps: float) -> None:
        """Advertise the live output rate on the existing descriptor."""
        with self._lock:
            if self._fd is None or fps == self._last_fps:
                return
            self._last_fps = fps
            period = (1 / Fraction(fps)).limit_denominator(100_000)
            parm = bytearray(204)
            struct.pack_into(
                "<IIIII", parm, 0, V4L2_BUF_TYPE_VIDEO_OUTPUT, 0, 0, period.numerator, period.denominator
            )
            try:
                fcntl.ioctl(self._fd, VIDIOC_S_PARM, parm)
            except OSError as exc:
                log.warning("Could not advertise %.2f FPS on %s: %s", fps, self.device, exc)
                return
            numerator, denominator = struct.unpack_from("<II", parm, 12)
            if numerator and denominator and abs(denominator / numerator - fps) > 0.05:
                log.warning("%s reports %.2f FPS after requesting %.2f FPS", self.device, denominator / numerator, fps)

    def write_frame(self, bgr_frame: np.ndarray) -> bool:
        """Write a BGR uint8 frame to /dev/video10, scaling to output dimensions if cropped."""
        with self._lock:
            if self._fd is None:
                return False

            bgr_frame = fit_bgr_frame(bgr_frame, (self.width, self.height))
            bgr_to_yuyv422(bgr_frame, out_yuyv=self._yuyv_buf)
            try:
                os.write(self._fd, memoryview(self._yuyv_buf))
                return True
            except OSError as exc:
                log.error("Write to virtual camera %s failed: %s", self.device, exc)
                return False

    def close(self) -> None:
        """Close virtual camera file descriptor on explicit Deactivate."""
        with self._lock:
            if self._fd is not None:
                try:
                    os.close(self._fd)
                except OSError as exc:
                    log.debug("Closing %s raised %s", self.device, exc)
                self._fd = None
                self._last_fps = None
                log.info("Closed virtual camera sink %s", self.device)


def capture_timestamp_ns(cap: cv2.VideoCapture) -> int:
    received_ns = monotonic_ns()
    device_ms = cap.get(cv2.CAP_PROP_POS_MSEC)
    device_ns = round(device_ms * 1_000_000) if np.isfinite(device_ms) else 0
    # V4L2 normally reports a monotonic kernel timestamp. Some drivers do not.
    return device_ns if 0 < device_ns and 0 <= received_ns - device_ns <= 1_000_000_000 else received_ns


def open_capture_stream(
    device: str | int, fourcc: str = "", width: int = 0, height: int = 0, fps: float = 0.0
) -> cv2.VideoCapture:
    """Open and configure an OpenCV V4L2 capture stream with the driver's default ring size."""
    cap = cv2.VideoCapture(device, cv2.CAP_V4L2)
    try:
        if not cap.isOpened():
            raise RuntimeError(f"Failed to open V4L2 camera at {device}")
        if fourcc:
            cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*fourcc))
            cap.set(cv2.CAP_PROP_FRAME_WIDTH, float(width))
            cap.set(cv2.CAP_PROP_FRAME_HEIGHT, float(height))
        if fps:
            cap.set(cv2.CAP_PROP_FPS, float(fps))
        return cap
    except BaseException:
        cap.release()
        raise
