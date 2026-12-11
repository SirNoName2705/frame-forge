"""Driver-level regression for V4L2 UAPI struct layout, missing focus, and restricted controls."""

import ctypes
import errno
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from frame_forge.devices import camera_controls, v4l2
from frame_forge.devices.camera_controls import (
    V4L2_CTRL_FLAG_NEXT_CTRL,
    VIDIOC_G_CTRL,
    VIDIOC_QUERYCTRL,
    VIDIOC_QUERYMENU,
    VIDIOC_S_CTRL,
    ControlFlag,
    ControlType,
    V4L2Control,
    V4L2QueryCtrl,
    V4L2QueryMenu,
)
from frame_forge.presets import V4L2Settings


def test_v4l2_uapi_struct_sizes_and_ioctl_numbers():
    assert ctypes.sizeof(V4L2Control) == 8
    assert ctypes.sizeof(V4L2QueryCtrl) == 68
    assert ctypes.sizeof(V4L2QueryMenu) == 44
    assert V4L2QueryMenu.name.offset == 8
    assert V4L2QueryMenu.value.offset == 8
    assert VIDIOC_G_CTRL == 0xC008561B
    assert VIDIOC_S_CTRL == 0xC008561C
    assert VIDIOC_QUERYCTRL == 0xC0445624
    assert VIDIOC_QUERYMENU == 0xC02C5625


def test_discover_controls_next_ctrl_integer_menu_and_compound_skip(monkeypatch):
    def fake_ioctl(_fd, request, arg):
        if request == VIDIOC_QUERYCTRL:
            if arg.id == V4L2_CTRL_FLAG_NEXT_CTRL:
                arg.id = 0x00980900
                arg.type = ControlType.INTEGER
                arg.name = b"Brightness"
                arg.minimum, arg.maximum, arg.step, arg.flags = -64, 64, 1, 0
                return
            if arg.id == (0x00980900 | V4L2_CTRL_FLAG_NEXT_CTRL):
                arg.id = 0x009A0919
                arg.type = ControlType.INTEGER_MENU
                arg.name = b"ISO Sensitivity"
                arg.minimum, arg.maximum, arg.step, arg.flags = 0, 2, 1, 0
                return
            if arg.id == (0x009A0919 | V4L2_CTRL_FLAG_NEXT_CTRL):
                # Compound ROI rect control (0x0107) as seen on Terra UVC firmware.
                arg.id = 0x009A1900
                arg.type = 0x0107
                arg.name = b"Region of Interest"
                arg.flags = int(ControlFlag.HAS_PAYLOAD)
                return
            raise OSError(errno.EINVAL, "End of controls")
        if request == VIDIOC_QUERYMENU:
            if arg.index == 0:
                arg.value = 100
                return
            if arg.index == 2:
                arg.value = 400
                return
            raise OSError(errno.EINVAL, "Menu hole")
        if request == VIDIOC_G_CTRL:
            arg.value = -23 if arg.id == 0x00980900 else 2
            return
        if request == VIDIOC_S_CTRL:
            return
        raise AssertionError(f"Unexpected ioctl 0x{request:08x}")

    monkeypatch.setattr(camera_controls, "ioctl", fake_ioctl)
    discovered = camera_controls.discover_controls(99)
    assert set(discovered) == {"brightness", "iso_sensitivity"}
    assert discovered["brightness"].current == -23
    assert discovered["iso_sensitivity"].choices == ((0, "100"), (2, "400"))
    assert discovered["iso_sensitivity"].current == 2


def test_iter_read_controls_propagates_usb_disconnect_enodev(monkeypatch):
    def disconnected_ioctl(_fd, _request, _arg):
        raise OSError(errno.ENODEV, "No such device")

    monkeypatch.setattr(camera_controls, "ioctl", disconnected_ioctl)
    with pytest.raises(OSError) as exc_info:
        list(camera_controls.iter_read_controls(99))
    assert exc_info.value.errno == errno.ENODEV


def test_camera_ranges_and_single_register_deltas(tmp_path, monkeypatch):
    camera = tmp_path / "camera"
    camera.touch()
    controller = v4l2.V4L2Controller(str(camera))
    hardware = {1: 3, 2: 312, 3: 0, 4: 1}

    def control(number, name, maximum, *, minimum=0, step=1, flags=0, kind=ControlType.INTEGER):
        return SimpleNamespace(
            id=number, name=name.encode(), minimum=minimum, maximum=maximum,
            step=step, flags=flags, type=kind,
        )

    def enumerate_controls(_fd):
        return [
            control(1, "Auto Exposure", 3, kind=ControlType.MENU),
            control(2, "Exposure Time, Absolute", 10000, minimum=40, step=4,
                    flags=ControlFlag.INACTIVE if hardware[1] == 3 else 0),
            control(3, "Gain", 4),
            control(4, "Privacy", 1, flags=ControlFlag.READ_ONLY, kind=ControlType.BOOLEAN),
        ]

    def menu_ioctl(_fd, _request, item):
        if item.index not in (1, 3):
            raise OSError(22, "Unsupported menu index")
        item.name = b"Manual" if item.index == 1 else b"Aperture priority"

    discover = Mock(side_effect=enumerate_controls)
    write = Mock(side_effect=lambda _fd, key, value: hardware.update({key: value}))
    monkeypatch.setattr(camera_controls, "iter_read_controls", discover)
    monkeypatch.setattr(camera_controls, "ioctl", menu_ioctl)
    monkeypatch.setattr(camera_controls, "get_control", lambda _fd, key: hardware[key])
    monkeypatch.setattr(v4l2, "set_control", write)

    settings = V4L2Settings(auto_exposure=3, exposure_time_absolute=8003, gain=8, extra={"privacy": 0})
    assert controller.apply_settings(settings, force=True)
    assert [call.args[1:] for call in write.call_args_list] == [(1, 3), (3, 4)]
    assert controller.controls["auto_exposure"].choices == ((1, "Manual"), (3, "Aperture priority"))

    discover.reset_mock()
    write.reset_mock()
    settings = replace(settings, gain=2)
    assert controller.apply_settings(settings)
    assert controller.apply_settings(settings)
    assert [call.args[1:] for call in write.call_args_list] == [(3, 2)]
    discover.assert_not_called()

    write.reset_mock()
    settings = replace(settings, auto_exposure=1)
    assert controller.apply_settings(settings)
    assert [call.args[1:] for call in write.call_args_list] == [(1, 1), (2, 8000)]
    assert controller.controls["exposure_time_absolute"].writable

    controller.reset()
    write.reset_mock()
    assert controller.apply_settings(settings)
    assert [call.args[1:] for call in write.call_args_list] == [(1, 1), (2, 8000), (3, 2)]
