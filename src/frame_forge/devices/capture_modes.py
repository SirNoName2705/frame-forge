"""Enumerate the discrete UVC capture modes advertised by a V4L2 device."""

import errno
import fcntl
import os
import struct
from collections.abc import Iterator
from dataclasses import dataclass
from fractions import Fraction
from itertools import count

from frame_forge.devices.v4l2 import V4L2_BUF_TYPE_VIDEO_CAPTURE

VIDIOC_ENUM_FMT = 0xC0405602
VIDIOC_ENUM_FRAMESIZES = 0xC02C564A
VIDIOC_ENUM_FRAMEINTERVALS = 0xC034564B
DISCRETE = 1


@dataclass(frozen=True, slots=True)
class CaptureMode:
    fourcc: str
    width: int
    height: int
    fps: float

    def __str__(self) -> str:
        fps = f"{self.fps:.3f}".rstrip("0").rstrip(".") + " FPS" if self.fps else "FPS unknown"
        return f"{self.fourcc} · {self.width}×{self.height} · {fps}"


def _enumerate(fd: int, request: int, size: int, *fields: int) -> Iterator[bytearray]:
    for index in count():
        data = bytearray(size)
        struct.pack_into(f"={len(fields) + 1}I", data, 0, index, *fields)
        try:
            fcntl.ioctl(fd, request, data)
        except OSError as exc:
            if exc.errno == errno.EINVAL:
                return
            raise
        yield data


def list_capture_modes(device: str) -> list[CaptureMode]:
    fd = os.open(device, os.O_RDONLY | os.O_NONBLOCK)
    try:
        modes = []
        for fmt in _enumerate(fd, VIDIOC_ENUM_FMT, 64, V4L2_BUF_TYPE_VIDEO_CAPTURE):
            fourcc = bytes(fmt[44:48]).decode("ascii", errors="replace")
            code, = struct.unpack_from("=I", fmt, 44)
            for size in _enumerate(fd, VIDIOC_ENUM_FRAMESIZES, 44, code):
                kind, width, height = struct.unpack_from("=III", size, 8)
                if kind != DISCRETE:
                    break
                rates = []
                for interval in _enumerate(fd, VIDIOC_ENUM_FRAMEINTERVALS, 52, code, width, height):
                    kind, numerator, denominator = struct.unpack_from("=III", interval, 16)
                    if kind != DISCRETE:
                        break
                    if numerator and denominator:
                        rates.append(float(Fraction(denominator, numerator)))
                modes.extend(CaptureMode(fourcc, width, height, fps) for fps in rates or [0.0])
        return list(dict.fromkeys(modes))
    finally:
        os.close(fd)
