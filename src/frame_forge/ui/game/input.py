"""Device selection and format negotiation controls for Game Forge."""

from math import isclose
from pathlib import Path

from PySide6.QtCore import QSize, Signal
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from frame_forge.devices.capture_modes import CaptureMode, list_capture_modes
from frame_forge.devices.v4l2 import list_capture_cameras
from frame_forge.game.samples import list_samples
from frame_forge.game.settings import ASPECT_RATIOS, FRAMING_MODES, GameSettings
from frame_forge.ui.widgets import ForgeChoiceRow, ForgeToggle

INTERLACED_HEIGHTS = {480, 576, 1080}
ANAMORPHIC_SD = {(720, 480), (720, 576), (704, 480), (704, 576)}
FILTER_RATIOS = {"4:3": 4 / 3, "16:9": 16 / 9}
FORMAT_HINTS = {"MJPG": "compressed", "YUYV": "uncompressed"}


def _raster_ratios(width: int, height: int) -> tuple[str, ...]:
    if (width, height) in ANAMORPHIC_SD:
        return tuple(FILTER_RATIOS)
    return tuple(name for name, ratio in FILTER_RATIOS.items() if isclose(width / height, ratio, rel_tol=0.005))


def _resolution_label(width: int, height: int) -> str:
    label = f"{width}×{height}"
    ratios = _raster_ratios(width, height)
    if len(ratios) == 2:
        return f"{label} (SD · 4:3 or 16:9)"
    return f"{label} ({ratios[0]} raster)" if ratios else label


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
        self._devices = None
        self._modes: list[CaptureMode] = []
        self._filtered_modes: list[CaptureMode] = []
        self._selected_mode: CaptureMode | None = None
        self._preferred = CaptureMode(
            settings.mode_fourcc, settings.mode_width, settings.mode_height, settings.mode_fps
        )
        self.device = ForgeChoiceRow("Capture device")
        self.ratio_filter = ForgeChoiceRow(
            "Capture ratio filter", [("All ratios", ""), *((ratio, ratio) for ratio in FILTER_RATIOS)]
        )
        self.interlaced = ForgeToggle("Interlaced?")
        self.pixel_format = ForgeChoiceRow("Pixel format")
        self.resolution = ForgeChoiceRow("Input resolution")
        self.rate = ForgeChoiceRow("Frame rate")
        self.filter_hint = QLabel()
        self.filter_hint.setWordWrap(True)
        self.capture_controls = QWidget()
        capture_layout = QVBoxLayout(self.capture_controls)
        capture_layout.setContentsMargins(0, 0, 0, 0)
        for widget in (
            self.device, self.ratio_filter, self.interlaced, self.pixel_format,
            self.resolution, self.rate, self.filter_hint,
        ):
            capture_layout.addWidget(widget)
        self.status = QLabel()
        self.parameters = QLabel()
        active_font = self.parameters.font()
        active_font.setBold(True)
        self.parameters.setFont(active_font)
        self.negotiation = QLabel()
        self.aspect = ForgeChoiceRow("Input aspect ratio", [(ratio, ratio) for ratio in ASPECT_RATIOS])
        self.aspect.set_value(settings.aspect)
        self.framing = ForgeChoiceRow("Display framing", [(mode, mode) for mode in FRAMING_MODES])
        self.framing.set_value(settings.framing)
        self.show_live = QPushButton("Open Live Window")
        layout = QVBoxLayout(self)
        framing_help = QLabel(
            "Auto uses the capture raster or saved sample aspect. Fit shows the full image with bars as needed. "
            "Fill covers the window and clips edges. Stretch covers the window by changing proportions."
        )
        for label in (self.status, self.parameters, self.negotiation, framing_help):
            label.setWordWrap(True)
        for widget in (
            self.source, self.capture_controls, self.status, self.parameters, self.negotiation,
            self.aspect, self.framing, framing_help, self.show_live,
        ):
            layout.addWidget(widget)
        layout.addStretch()
        self.device.value_changed.connect(self._select_device)
        self.ratio_filter.value_changed.connect(self._filter_modes)
        self.interlaced.active_changed.connect(self._filter_modes)
        self.pixel_format.value_changed.connect(self._populate_sizes)
        self.resolution.value_changed.connect(self._populate_rates)
        self.rate.value_changed.connect(self._apply_mode)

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
        self.capture_controls.setVisible(sample is None)
        if sample is None:
            self._publish()
        else:
            self.sample_selected.emit(sample)

    def _select_device(self, device: str) -> None:
        self._device = device
        self._selected_mode = None
        self._load_modes(any(camera.path == device for camera in self._devices or ()))

    def _load_modes(self, present: bool) -> None:
        self._modes = []
        if self._device and present:
            try:
                self._modes = list_capture_modes(self._device)
            except OSError:
                pass  # The pipeline reports the current open/disconnect error.
        self._filter_modes()
        if not self._filtered_modes:
            self._publish()

    def _filter_modes(self) -> None:
        ratio = self.ratio_filter.get_value()
        interlaced = self.interlaced.is_active()
        self._filtered_modes = [
            mode for mode in self._modes
            if (not ratio or ratio in _raster_ratios(mode.width, mode.height))
            and (not interlaced or mode.height in INTERLACED_HEIGHTS)
        ]
        hints = []
        if interlaced:
            hints.append("480, 576 and 1080-line candidates may carry progressive or interlaced video.")
        if self._modes and not self._filtered_modes:
            hints.append("No advertised modes match these filters.")
        self.filter_hint.setText(" ".join(hints))
        self.filter_hint.setVisible(bool(hints))
        formats = list(dict.fromkeys(mode.fourcc for mode in self._filtered_modes))
        self.pixel_format.set_choices([
            (f"{fourcc} ({FORMAT_HINTS[fourcc]})" if fourcc in FORMAT_HINTS else fourcc, fourcc)
            for fourcc in formats
        ])
        if self._preferred.fourcc in formats:
            self.pixel_format.set_value(self._preferred.fourcc)
        self._populate_sizes()

    def _populate_sizes(self) -> None:
        sizes = list(dict.fromkeys(
            (mode.width, mode.height) for mode in self._filtered_modes if mode.fourcc == self.pixel_format.get_value()
        ))
        self.resolution.set_choices([(_resolution_label(width, height), QSize(width, height)) for width, height in sizes])
        preferred_size = self._preferred.width, self._preferred.height
        if preferred_size in sizes:
            self.resolution.set_value(QSize(*preferred_size))
        self._populate_rates()

    def _populate_rates(self) -> None:
        size = self.resolution.get_value()
        rates = sorted({
            mode.fps for mode in self._filtered_modes
            if mode.fourcc == self.pixel_format.get_value()
            and QSize(mode.width, mode.height) == size
        }, reverse=True)
        self.rate.set_choices([
            (f"{fps:.3f}".rstrip("0").rstrip(".") + " FPS" if fps else "FPS unknown", fps)
            for fps in rates
        ])
        if self._preferred.fps in rates:
            self.rate.set_value(self._preferred.fps)
        self._apply_mode()

    def _apply_mode(self) -> None:
        fourcc, size, fps = self.pixel_format.get_value(), self.resolution.get_value(), self.rate.get_value()
        if fourcc and size is not None and fps is not None:
            self._selected_mode = self._preferred = CaptureMode(fourcc, *size.toTuple(), fps)
            self._publish()

    def _publish(self) -> None:
        if self.sample is None:
            self.selected.emit(self._device, self._selected_mode)

    def present_mode(self, signal: CaptureMode | None, requested: CaptureMode | None) -> None:
        sample = self.sample is not None
        parameters = ""
        if signal:
            label = "Sample playback" if sample else "Active USB capture"
            parameters = f"{label} · {signal}"
        details = []
        if not sample and self._device:
            details.append(f"Requested USB mode · {requested}" if requested else "Using capture device defaults")
            if signal:
                differences = []
                if requested:
                    if signal.fourcc != "Unknown format" and signal.fourcc != requested.fourcc:
                        differences.append("pixel format")
                    if (signal.width, signal.height) != (requested.width, requested.height):
                        differences.append("resolution")
                    if signal.fps and requested.fps and not isclose(signal.fps, requested.fps, abs_tol=0.005):
                        differences.append("frame rate")
                if differences:
                    details.append("Active mode differs in " + ", ".join(differences) + ".")
            details.append("HDMI / console · scan type, aspect ratio and source FPS unknown.")
        if self.parameters.text() != parameters:
            self.parameters.setText(parameters)
        text = "\n".join(details)
        if self.negotiation.text() != text:
            self.negotiation.setText(text)
