"""V4L2 camera discovery, hardware register control, and v4l2loopback virtual camera sink."""

from __future__ import annotations

import errno
import fcntl
import os
import re
import shutil
import struct
import subprocess
import threading
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np

from frame_forge.config import (
    DEFAULT_CAMERA_BY_ID,
    DEFAULT_HEIGHT,
    DEFAULT_VCAM_DEVICE,
    DEFAULT_WIDTH,
    MAX_SAFE_FOCUS_ABSOLUTE,
)
from frame_forge.logger import get_logger
from frame_forge.presets import V4L2Settings, clamp_int

log = get_logger("devices.v4l2")

# Linux x86_64 V4L2 constants (videodev2.h)
VIDIOC_S_FMT = 0xC0D05605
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


def resolve_camera_path(preferred: str = DEFAULT_CAMERA_BY_ID, exclude_devices: tuple[str, ...] = ()) -> str | None:
    """Resolve camera device path: 'auto' discovers the first physical USB/V4L2 capture camera."""
    cleaned = (preferred or "").strip()
    if cleaned.lower() not in {"", "auto"}:
        return cleaned

    cameras = list_capture_cameras(exclude_devices=exclude_devices)
    if cameras:
        cam = cameras[0]
        log.info("Auto-detected V4L2 camera: %s -> %s (%s)", cam.path, cam.real_device, cam.name)
        return cam.path
    return None


class V4L2Controller:
    """Reads and writes V4L2 camera controls with UVC focus overcurrent safety guards."""

    def __init__(self, device: str = DEFAULT_CAMERA_BY_ID) -> None:
        self.device = device

    def resolved_device(self) -> str | None:
        return resolve_camera_path(self.device)

    def get_controls(self, names: list[str] | None = None) -> dict[str, int]:
        """Read current integer/bool/menu control values via v4l2-ctl."""
        v4l2_ctl = shutil.which("v4l2-ctl")
        dev = self.resolved_device()
        if not dev or not v4l2_ctl or not Path(dev).exists():
            return {}

        cmd = [v4l2_ctl, "-d", dev]
        if names:
            cmd.append(f"--get-ctrl={','.join(names)}")
        else:
            cmd.append("--list-ctrls")

        try:
            res = subprocess.run(cmd, capture_output=True, text=True, timeout=3.0, check=False)
        except (OSError, subprocess.SubprocessError) as exc:
            log.warning("v4l2-ctl read failed on %s: %s", dev, exc)
            return {}

        values: dict[str, int] = {}
        if names:
            for line in res.stdout.splitlines():
                if ":" in line:
                    k, v = line.split(":", 1)
                    try:
                        values[k.strip()] = int(v.strip().split()[0])
                    except ValueError:
                        continue
        else:
            ctrl_re = re.compile(r"^\s*([a-z0-9_]+)\s+0x[0-9a-fA-F]+.*?\bvalue=(-?\d+)")
            for line in res.stdout.splitlines():
                match = ctrl_re.match(line)
                if match:
                    values[match.group(1)] = int(match.group(2))
        return values

    def set_controls(self, controls: dict[str, int]) -> bool:
        """Set one or more V4L2 controls, enforcing focus_absolute <= 850 safety clamp."""
        if not controls:
            return True
        v4l2_ctl = shutil.which("v4l2-ctl")
        dev = self.resolved_device()
        if not dev or not v4l2_ctl or not Path(dev).exists():
            log.warning("Cannot set V4L2 controls; device %s or v4l2-ctl unavailable", dev)
            return False

        safe_items: list[tuple[str, int]] = []
        # Apply mode switches BEFORE dependent manual value registers!
        priority_order = [
            "auto_exposure",
            "exposure_dynamic_framerate",
            "exposure_time_absolute",
            "focus_automatic_continuous",
            "focus_absolute",
            "white_balance_automatic",
            "white_balance_temperature",
        ]
        ordered_keys = [k for k in priority_order if k in controls] + [
            k for k in controls if k not in priority_order
        ]

        for key in ordered_keys:
            val = int(controls[key])
            if key == "focus_absolute":
                val = clamp_int(val, 1, MAX_SAFE_FOCUS_ABSOLUTE)
            safe_items.append((key, val))

        # Apply mode controls first, then manual controls so UVC firmware accepts both in one call
        mode_keys = {"auto_exposure", "focus_automatic_continuous", "white_balance_automatic"}
        batches = [
            [(k, v) for k, v in safe_items if k in mode_keys],
            [(k, v) for k, v in safe_items if k not in mode_keys],
        ]

        ok = True
        for batch in batches:
            if not batch:
                continue
            spec = ",".join(f"{k}={v}" for k, v in batch)
            try:
                res = subprocess.run(
                    [v4l2_ctl, "-d", dev, f"--set-ctrl={spec}"],
                    capture_output=True,
                    text=True,
                    timeout=3.0,
                    check=False,
                )
                if res.returncode != 0:
                    log.warning("v4l2-ctl --set-ctrl=%s on %s returned %d: %s", spec, dev, res.returncode, res.stderr.strip())
                    ok = False
            except (OSError, subprocess.SubprocessError) as exc:
                log.warning("v4l2-ctl failed on %s (%s): %s", dev, spec, exc)
                ok = False
        return ok

    def apply_settings(self, settings: V4L2Settings) -> bool:
        """Apply full V4L2Settings dataclass to hardware."""
        clean = settings.sanitized()
        payload: dict[str, int] = {
            "auto_exposure": clean.auto_exposure,
            "exposure_dynamic_framerate": clean.exposure_dynamic_framerate,
            "focus_automatic_continuous": clean.focus_automatic_continuous,
            "white_balance_automatic": clean.white_balance_automatic,
            "brightness": clean.brightness,
            "contrast": clean.contrast,
            "saturation": clean.saturation,
            "hue": clean.hue,
            "gamma": clean.gamma,
            "gain": clean.gain,
            "sharpness": clean.sharpness,
            "backlight_compensation": clean.backlight_compensation,
            "power_line_frequency": clean.power_line_frequency,
        }
        if clean.auto_exposure == 1:
            payload["exposure_time_absolute"] = clean.exposure_time_absolute
        if clean.focus_automatic_continuous == 0:
            payload["focus_absolute"] = clean.focus_absolute
        if clean.white_balance_automatic == 0:
            payload["white_balance_temperature"] = clean.white_balance_temperature
        return self.set_controls(payload)

    def apply_30fps_profile(self) -> bool:
        """Lock Terra exposure registers so the sensor delivers true 30.0 FPS without frame drops."""
        return self.set_controls(
            {
                "auto_exposure": 1,
                "exposure_time_absolute": 175,
                "exposure_dynamic_framerate": 0,
            }
        )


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
        self._yuyv_buf = np.empty((self.height, self.width // 2, 4), dtype=np.uint8)

    @property
    def is_open(self) -> bool:
        return self._fd is not None

    def open(self) -> None:
        """Open /dev/video10 and configure YUYV422 output format once."""
        with self._lock:
            if self._fd is not None:
                return
            if not Path(self.device).exists():
                raise FileNotFoundError(
                    f"Virtual camera {self.device} does not exist. Run scripts/setup_v4l2loopback.sh first."
                )

            fd = os.open(self.device, os.O_RDWR)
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

    def write_frame(self, bgr_frame: np.ndarray) -> bool:
        """Write a BGR uint8 frame to /dev/video10, scaling to output dimensions if cropped."""
        with self._lock:
            if self._fd is None:
                return False

            h, w = bgr_frame.shape[:2]
            if (w, h) != (self.width, self.height):
                bgr_frame = cv2.resize(bgr_frame, (self.width, self.height), interpolation=cv2.INTER_LINEAR)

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
                log.info("Closed virtual camera sink %s", self.device)
