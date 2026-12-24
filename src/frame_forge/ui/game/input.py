"""Device selection and format negotiation controls for Game Forge."""

from pathlib import Path

from PySide6.QtCore import QSize, Signal
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget

from frame_forge.devices.capture_modes import CaptureMode, list_capture_modes
from frame_forge.devices.v4l2 import list_capture_cameras
from frame_forge.game.samples import list_samples
from frame_forge.game.settings import GameSettings
from frame_forge.ui.widgets import ForgeChoiceRow


class VideoInput(QWidget):
    selected = Signal(str, object)
    sample_selected = Signal(object)

    def __init__(self, settings: GameSettings, excluded_devices: tuple[str, ...], samples_root: Path) -> None:
        super().__init__()
        self._excluded_devices = excluded_devices
        self._samples_root = samples_root
        self._samples = ()
        self.source = ForgeChoiceRow("Video source", [("Live capture card", "")])
        self.source.value_changed.connect(self._select_source)
        self._device = settings.device
        self._modes: list[CaptureMode] = []
        self._devices = None
        self._preferred = CaptureMode(
            settings.mode_fourcc, settings.mode_width, settings.mode_height, settings.mode_fps
        )
        self.device = ForgeChoiceRow("Capture device")
        self.pixel_format = ForgeChoiceRow("Pixel format")
        self.resolution = ForgeChoiceRow("Input resolution")
        self.rate = ForgeChoiceRow("Frame rate")
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.parameters = QLabel()
        layout = QVBoxLayout(self)
        for widget in (self.source, self.device, self.pixel_format, self.resolution, self.rate, self.status, self.parameters):
            layout.addWidget(widget)
        layout.addStretch()
        self.device.value_changed.connect(self._select_device)
        self.pixel_format.value_changed.connect(self._populate_sizes)
        self.resolution.value_changed.connect(self._populate_rates)
        self.rate.value_changed.connect(self._publish)

    def refresh(self) -> None:
        samples = list_samples(self._samples_root)
        if samples != self._samples:
            self._samples = samples
            self.source.set_choices([
                ("Live capture card", ""),
                *((f"Game sample · {path.parent.name}", str(path)) for path in samples),
            ], emit=True)
        try:
            devices = list_capture_cameras(self._excluded_devices)
        except OSError:
            return  # The device may disappear while sysfs is being inspected.
        if self._devices == devices:
            return
        self._devices = devices
        choices = [("Select a capture device", "")]
        choices.extend((f"{device.name} ({device.real_device})", device.path) for device in devices)
        present = any(value == self._device for _, value in choices)
        if not present:
            choices.append((f"{self._device} (disconnected)", self._device))
        self.device.set_choices(choices)
        self.device.set_value(self._device)
        self._load_modes(present)

    @property
    def sample(self) -> Path | None:
        path = self.source.get_value()
        return Path(path) if path else None

    def _select_source(self) -> None:
        sample = self.sample
        for widget in (self.device, self.pixel_format, self.resolution, self.rate):
            widget.setVisible(sample is None)
        if sample is None:
            self._publish()
        else:
            self.sample_selected.emit(sample)

    def _select_device(self, device: str) -> None:
        self._device = device
        self._load_modes(any(camera.path == device for camera in self._devices))

    def _load_modes(self, present: bool) -> None:
        self._modes = []
        if self._device and present:
            try:
                self._modes = list_capture_modes(self._device)
            except OSError:
                pass  # The pipeline reports the current open/disconnect error.
        formats = list(dict.fromkeys(mode.fourcc for mode in self._modes))
        self.pixel_format.set_choices([(fourcc, fourcc) for fourcc in formats])
        if self._preferred.fourcc in formats:
            self.pixel_format.set_value(self._preferred.fourcc)
        self._populate_sizes()

    def _populate_sizes(self) -> None:
        sizes = list(dict.fromkeys(
            (mode.width, mode.height) for mode in self._modes if mode.fourcc == self.pixel_format.get_value()
        ))
        self.resolution.set_choices([(f"{width}×{height}", QSize(width, height)) for width, height in sizes])
        preferred_size = self._preferred.width, self._preferred.height
        if preferred_size in sizes:
            self.resolution.set_value(QSize(*preferred_size))
        self._populate_rates()

    def _populate_rates(self) -> None:
        size = self.resolution.get_value()
        rates = sorted({
            mode.fps for mode in self._modes
            if mode.fourcc == self.pixel_format.get_value()
            and QSize(mode.width, mode.height) == size
        }, reverse=True)
        self.rate.set_choices([(f"{fps:g} FPS", fps) for fps in rates])
        if self._preferred.fps in rates:
            self.rate.set_value(self._preferred.fps)
        self._publish()

    def _publish(self) -> None:
        fourcc, size, fps = self.pixel_format.get_value(), self.resolution.get_value(), self.rate.get_value()
        mode = CaptureMode(fourcc, *size.toTuple(), fps) if fourcc and size and fps else None
        if mode is not None:
            self._preferred = mode
        if self.sample is None:
            self.selected.emit(self._device, mode)
