"""Device selection and format negotiation controls for Game Forge."""

from math import isclose
from pathlib import Path

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QPushButton, QVBoxLayout, QWidget

from frame_forge.devices.capture_modes import CaptureMode, list_capture_modes
from frame_forge.devices.v4l2 import list_capture_cameras
from frame_forge.game.samples import list_samples
from frame_forge.game.settings import ASPECT_RATIOS, FRAMING_MODES, GameSettings
from frame_forge.ui.widgets import ForgeChoiceRow

RESOLUTION_HINTS = {
    (640, 480): "4:3 raster",
    (720, 480): "SD · may carry 4:3 or 16:9",
    (720, 576): "SD · may carry 4:3 or 16:9",
    (1280, 720): "HD · 16:9 raster",
    (1920, 1080): "Full HD · 16:9 raster",
    (3840, 2160): "UHD · 16:9 raster",
}
FORMAT_HINTS = {"MJPG": "compressed", "YUYV": "uncompressed"}


def _mode_label(mode: CaptureMode) -> str:
    hint = RESOLUTION_HINTS.get((mode.width, mode.height))
    transport = FORMAT_HINTS.get(mode.fourcc)
    details = " · ".join(item for item in (hint, transport) if item)
    return f"{mode} ({details})" if details else str(mode)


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
        self._preferred = CaptureMode(
            settings.mode_fourcc, settings.mode_width, settings.mode_height, settings.mode_fps
        )
        self.device = ForgeChoiceRow("Capture device")
        self.mode = ForgeChoiceRow("Capture mode")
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
        guide = QLabel(
            "The console sets its output. Check 4:3 or 16:9 if shapes look stretched. "
            "For comb-like edges in motion, check whether the console offers progressive output "
            "(480p instead of interlaced 480i or 576i). A 720×480 raster alone identifies neither setting.\n"
            "The adapter or card may resize the signal. A larger capture raster cannot restore console detail. "
            "Super Resolution has its own output size in Effects.\n"
            "MJPG compresses frames to save USB bandwidth. Uncompressed YUYV needs more bandwidth "
            "and may offer fewer modes."
        )
        framing_help = QLabel(
            "Auto uses the capture raster or saved sample aspect. Fit shows the full image with bars as needed. "
            "Fill covers the window and clips edges. Stretch covers the window by changing proportions."
        )
        for label in (self.status, self.parameters, self.negotiation, guide, framing_help):
            label.setWordWrap(True)
        for widget in (
            self.source, self.device, self.mode, self.status, self.parameters, self.negotiation, guide,
            self.aspect, self.framing, framing_help, self.show_live,
        ):
            layout.addWidget(widget)
        layout.addStretch()
        self.device.value_changed.connect(self._select_device)
        self.mode.value_changed.connect(self._publish)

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
        for widget in (self.device, self.mode):
            widget.setVisible(sample is None)
        if sample is None:
            self._publish()
        else:
            self.sample_selected.emit(sample)

    def _select_device(self, device: str) -> None:
        self._device = device
        self._load_modes(any(camera.path == device for camera in self._devices))

    def _load_modes(self, present: bool) -> None:
        modes = []
        if self._device and present:
            try:
                modes = list_capture_modes(self._device)
            except OSError:
                pass  # The pipeline reports the current open/disconnect error.
        self.mode.set_choices([(_mode_label(mode), mode) for mode in modes])
        if self._preferred in modes:
            self.mode.set_value(modes[modes.index(self._preferred)])
        self._publish()

    def _publish(self) -> None:
        mode = self.mode.get_value()
        if mode is not None:
            self._preferred = mode
        if self.sample is None:
            self.selected.emit(self._device, mode)

    def present_mode(self, signal: CaptureMode | None, requested: CaptureMode | None) -> None:
        sample = self.sample is not None
        parameters = ""
        if signal:
            label = "Sample playback" if sample else "Active capture"
            parameters = f"{label} · {signal}"
        details = []
        if not sample and self._device:
            details.append(f"Requested · {requested}" if requested else "Using capture device defaults")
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
                details.append("Console scan type, aspect ratio and original frame rate are unknown.")
                if signal.fps:
                    details.append("Capture FPS is reported by the driver.")
        if self.parameters.text() != parameters:
            self.parameters.setText(parameters)
        text = "\n".join(details)
        if self.negotiation.text() != text:
            self.negotiation.setText(text)
