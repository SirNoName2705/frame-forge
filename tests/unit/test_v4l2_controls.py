"""Driver-level regression for the HP camera's missing focus and restricted controls."""

from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import Mock

from linuxpy.video.device import ControlFlag, ControlType

from frame_forge.devices import camera_controls, v4l2
from frame_forge.presets import V4L2Settings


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
