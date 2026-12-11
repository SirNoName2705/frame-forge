"""Scalar V4L2 controls exposed by the selected camera, shared by capture and Qt.

Implements the scalar V4L2 control UAPI (`<linux/videodev2.h>`) directly via
Python's standard library (`ctypes` + `fcntl.ioctl`) with zero external dependencies.
"""

from __future__ import annotations

import ctypes
import errno
import fcntl
import re
from collections.abc import Iterator
from dataclasses import dataclass
from enum import IntEnum, IntFlag

from frame_forge.config import MAX_SAFE_FOCUS_ABSOLUTE


def _iowr(ioc_type: str, nr: int, struct_type: type[ctypes.Structure]) -> int:
    """Compute Linux `_IOWR(type, nr, size)` ioctl request code."""
    return (3 << 30) | (ctypes.sizeof(struct_type) << 16) | (ord(ioc_type) << 8) | nr


class ControlType(IntEnum):
    """V4L2 `enum v4l2_ctrl_type` scalar & menu constants (`<linux/videodev2.h>`)."""

    INTEGER = 1
    BOOLEAN = 2
    MENU = 3
    BUTTON = 4
    INTEGER64 = 5
    CTRL_CLASS = 6
    STRING = 7
    BITMASK = 8
    INTEGER_MENU = 9


class ControlFlag(IntFlag):
    """V4L2 `V4L2_CTRL_FLAG_*` bitmask constants (`<linux/videodev2.h>`)."""

    DISABLED = 0x0001
    GRABBED = 0x0002
    READ_ONLY = 0x0004
    UPDATE = 0x0008
    INACTIVE = 0x0010
    SLIDER = 0x0020
    WRITE_ONLY = 0x0040
    VOLATILE = 0x0080
    HAS_PAYLOAD = 0x0100
    EXECUTE_ON_WRITE = 0x0200
    MODIFY_LAYOUT = 0x0400
    DYNAMIC_ARRAY = 0x0800
    HAS_WHICH_MIN_MAX = 0x1000


V4L2_CTRL_FLAG_NEXT_CTRL = 0x80000000
V4L2_CID_BASE = 0x00980900
V4L2_CID_LASTP1 = 0x0098092C
V4L2_CID_PRIVATE_BASE = 0x08000000


class V4L2Control(ctypes.Structure):
    """`struct v4l2_control` (8 bytes)."""

    _fields_ = [
        ("id", ctypes.c_uint32),
        ("value", ctypes.c_int32),
    ]


class V4L2QueryCtrl(ctypes.Structure):
    """`struct v4l2_queryctrl` (68 bytes)."""

    _fields_ = [
        ("id", ctypes.c_uint32),
        ("type", ctypes.c_uint32),
        ("name", ctypes.c_char * 32),
        ("minimum", ctypes.c_int32),
        ("maximum", ctypes.c_int32),
        ("step", ctypes.c_int32),
        ("default_value", ctypes.c_int32),
        ("flags", ctypes.c_uint32),
        ("reserved", ctypes.c_uint32 * 2),
    ]


class _V4L2QueryMenuUnion(ctypes.Union):
    _fields_ = [
        ("name", ctypes.c_char * 32),
        ("value", ctypes.c_int64),
    ]


class V4L2QueryMenu(ctypes.Structure):
    """`struct v4l2_querymenu` (`__attribute__((packed))`, 44 bytes)."""

    _pack_ = 1
    _anonymous_ = ("_u",)
    _fields_ = [
        ("id", ctypes.c_uint32),
        ("index", ctypes.c_uint32),
        ("_u", _V4L2QueryMenuUnion),
        ("reserved", ctypes.c_uint32),
    ]


VIDIOC_G_CTRL = _iowr("V", 27, V4L2Control)
VIDIOC_S_CTRL = _iowr("V", 28, V4L2Control)
VIDIOC_QUERYCTRL = _iowr("V", 36, V4L2QueryCtrl)
VIDIOC_QUERYMENU = _iowr("V", 37, V4L2QueryMenu)

_MODE_FLAGS = ControlFlag.UPDATE | ControlFlag.MODIFY_LAYOUT
_BLOCKED = ControlFlag.READ_ONLY | ControlFlag.INACTIVE | ControlFlag.GRABBED
_MENU_TYPES = {ControlType.MENU, ControlType.INTEGER_MENU}


def ioctl(fd: int, request: int, arg: ctypes.Structure) -> None:
    """Execute a mutating V4L2 `ioctl` syscall on an open device descriptor."""
    fcntl.ioctl(fd, request, arg, True)


def get_control(fd: int, control_id: int) -> int:
    """Read a scalar 32-bit V4L2 control value via `VIDIOC_G_CTRL`."""
    ctrl = V4L2Control(id=control_id)
    ioctl(fd, VIDIOC_G_CTRL, ctrl)
    return int(ctrl.value)


def set_control(fd: int, control_id: int, value: int) -> None:
    """Write a scalar 32-bit V4L2 control value via `VIDIOC_S_CTRL`."""
    ctrl = V4L2Control(id=control_id, value=int(value))
    ioctl(fd, VIDIOC_S_CTRL, ctrl)


def iter_read_controls(fd: int) -> Iterator[V4L2QueryCtrl]:
    """Enumerate V4L2 controls via `VIDIOC_QUERYCTRL` (`NEXT_CTRL` with legacy fallback)."""
    next_id = V4L2_CTRL_FLAG_NEXT_CTRL
    yielded = False
    prev_id = 0
    while True:
        query = V4L2QueryCtrl(id=next_id)
        try:
            ioctl(fd, VIDIOC_QUERYCTRL, query)
        except OSError as exc:
            if exc.errno == errno.EINVAL:
                break
            raise
        if yielded and query.id <= prev_id:
            break
        yielded = True
        prev_id = query.id
        yield query
        next_id = query.id | V4L2_CTRL_FLAG_NEXT_CTRL

    if yielded:
        return

    for cid in range(V4L2_CID_BASE, V4L2_CID_LASTP1):
        query = V4L2QueryCtrl(id=cid)
        try:
            ioctl(fd, VIDIOC_QUERYCTRL, query)
        except OSError as exc:
            if exc.errno == errno.EINVAL:
                continue
            raise
        yield query

    for cid in range(V4L2_CID_PRIVATE_BASE, V4L2_CID_PRIVATE_BASE + 1024):
        query = V4L2QueryCtrl(id=cid)
        try:
            ioctl(fd, VIDIOC_QUERYCTRL, query)
        except OSError as exc:
            if exc.errno == errno.EINVAL:
                break
            raise
        yield query


@dataclass(frozen=True, slots=True)
class CameraControl:
    id: int
    label: str
    minimum: int
    maximum: int
    step: int
    current: int
    flags: ControlFlag
    choices: tuple[tuple[int, str], ...] = ()

    @property
    def writable(self) -> bool:
        return not self.flags & _BLOCKED and self.minimum <= self.maximum

    @property
    def changes_layout(self) -> bool:
        return bool(self.flags & _MODE_FLAGS)

    def normalize(self, value: int) -> int:
        if self.choices:
            return min(self.choices, key=lambda item: abs(item[0] - value))[0]
        bounded = max(self.minimum, min(self.maximum, value))
        return bounded - (bounded - self.minimum) % self.step


def _menu_items(fd: int, info) -> tuple[tuple[int, str], ...]:
    items = []
    for index in range(info.minimum, info.maximum + 1):
        item = V4L2QueryMenu(id=info.id, index=index)
        try:
            ioctl(fd, VIDIOC_QUERYMENU, item)
        except OSError as exc:
            if exc.errno == errno.EINVAL:  # V4L2 menus may have holes.
                continue
            raise
        label = item.name.decode(errors="replace") if info.type == ControlType.MENU else str(item.value)
        items.append((index, label))
    return tuple(items)


def discover_controls(fd: int) -> dict[str, CameraControl]:
    controls = {}
    for info in iter_read_controls(fd):
        flags = ControlFlag(info.flags)
        if flags & (ControlFlag.DISABLED | ControlFlag.WRITE_ONLY | ControlFlag.HAS_PAYLOAD):
            continue
        if info.type not in {ControlType.INTEGER, ControlType.BOOLEAN, *_MENU_TYPES}:
            continue
        label = info.name.decode(errors="replace")
        key = re.sub(r"[^a-z0-9]+", "_", label.lower()).strip("_")
        try:
            choices = _menu_items(fd, info) if info.type in _MENU_TYPES else ()
            if info.type in _MENU_TYPES and not choices:
                continue
            current = get_control(fd, info.id)
        except OSError:
            # One unreadable vendor control must not hide the rest of the camera.
            continue
        maximum = min(info.maximum, MAX_SAFE_FOCUS_ABSOLUTE) if key == "focus_absolute" else info.maximum
        controls[key] = CameraControl(
            info.id, label, info.minimum, maximum, max(1, info.step), current, flags, choices
        )
    return controls
