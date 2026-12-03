"""Scalar V4L2 controls exposed by the selected camera, shared by capture and Qt."""

from __future__ import annotations

import errno
import re
from dataclasses import dataclass

from linuxpy.ioctl import ioctl
from linuxpy.video import raw
from linuxpy.video.device import ControlFlag, ControlType, get_control, iter_read_controls

from frame_forge.config import MAX_SAFE_FOCUS_ABSOLUTE

_MODE_FLAGS = ControlFlag.UPDATE | ControlFlag.MODIFY_LAYOUT
_BLOCKED = ControlFlag.READ_ONLY | ControlFlag.INACTIVE | ControlFlag.GRABBED
_MENU_TYPES = {ControlType.MENU, ControlType.INTEGER_MENU}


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
        item = raw.v4l2_querymenu(id=info.id, index=index)
        try:
            ioctl(fd, raw.IOC.QUERYMENU, item)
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
