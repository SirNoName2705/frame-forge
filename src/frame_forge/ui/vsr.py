"""Live NVIDIA Video Super Resolution controls in the desktop effect pipeline."""

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from frame_forge.pipeline_spec import VSR_QUALITIES, VSR_SAME_SIZE_QUALITIES
from frame_forge.presets import EffectsSettings
from frame_forge.ui.i18n import tr


def quality_label(level: int) -> str:
    if level == 0:
        return tr("Bicubic")
    if level in (21, 23):
        return tr("Streaming") + " · " + (tr("Medium") if level == 21 else tr("Ultra"))
    for start, label in (
        (1, tr("Upscale")),
        (8, tr("Denoise (1:1)")),
        (12, tr("Deblur (1:1)")),
        (16, tr("High bitrate")),
    ):
        if start <= level < start + 4:
            return label + " · " + (tr("Low"), tr("Medium"), tr("High"), tr("Ultra"))[level - start]
    raise ValueError(f"Unknown VSR quality {level}")


class VsrTab(QWidget):
    changed = Signal(dict)

    def __init__(self, width: int, height: int) -> None:
        super().__init__()
        layout = QVBoxLayout(self)
        self.availability = QLabel()
        self.availability.setWordWrap(True)
        layout.addWidget(self.availability)

        self.denoise = QGroupBox(tr("Webcam denoise (after crop)"))
        self.denoise.setCheckable(True)
        layout.addWidget(self.denoise)
        denoise_form = QFormLayout(self.denoise)
        self._denoise_form = denoise_form
        self.method = QComboBox()
        self.method.addItem(tr("VSR denoise"), "vsr")
        self.method.addItem(tr("NVIDIA Webcam Denoising (temporal)"), "webcam")
        denoise_form.addRow(tr("Filter"), self.method)
        self.webcam_strength = QComboBox()
        self.webcam_strength.addItem(tr("Preserve texture"), 0)
        self.webcam_strength.addItem(tr("Stronger denoising"), 1)
        denoise_form.addRow(tr("Strength"), self.webcam_strength)
        self.denoise_quality = QComboBox()
        for level, label in enumerate((tr("Low"), tr("Medium"), tr("High"), tr("Ultra")), 8):
            self.denoise_quality.addItem(label, level)
        denoise_form.addRow(tr("Quality"), self.denoise_quality)
        self.denoise_strength = self._percent()
        denoise_form.addRow(tr("Strength"), self.denoise_strength)

        self.vsr = QGroupBox(tr("Video Super Resolution"))
        self.vsr.setCheckable(True)
        layout.addWidget(self.vsr)
        form = QFormLayout(self.vsr)
        self.position = QComboBox()
        self.position.addItem(tr("Early · before Eye Contact and background"), "early")
        self.position.addItem(tr("Late · after background and relighting"), "late")
        form.addRow(tr("Position"), self.position)
        self.quality = QComboBox()
        for level in VSR_QUALITIES:
            self.quality.addItem(f"{quality_label(level)} ({level})", level)
        form.addRow(tr("Mode and quality"), self.quality)
        self.strength = self._percent()
        form.addRow(tr("Strength"), self.strength)
        self._target = width, height
        self.scale_info = QLabel()
        form.addRow(tr("Crop → scaled image"), self.scale_info)
        form.addRow(tr("Output canvas"), QLabel(f"{width} × {height}"))
        layout.addStretch()

        self.method.currentIndexChanged.connect(self._show_method_controls)
        self.vsr.toggled.connect(lambda on: self.changed.emit({"vsr_enabled": on}))
        self.denoise.toggled.connect(lambda on: self.changed.emit({"denoise_enabled": on}))
        for combo, key in (
            (self.method, "denoise_method"),
            (self.webcam_strength, "webcam_denoise_strength"),
            (self.position, "vsr_position"),
            (self.quality, "vsr_quality"),
            (self.denoise_quality, "denoise_quality"),
        ):
            combo.currentIndexChanged.connect(
                lambda _, w=combo, k=key: self.changed.emit({k: w.currentData()})
            )
        for box, key in (
            (self.strength, "vsr_strength"),
            (self.denoise_strength, "denoise_strength"),
        ):
            box.valueChanged.connect(lambda value, k=key: self.changed.emit({k: value / 100}))

    @staticmethod
    def _percent() -> QSpinBox:
        box = QSpinBox()
        box.setRange(0, 100)
        box.setSuffix("%")
        box.setKeyboardTracking(False)
        return box

    def sync(self, settings: EffectsSettings) -> None:
        for group, enabled in (
            (self.vsr, settings.vsr_enabled),
            (self.denoise, settings.denoise_enabled),
        ):
            with QSignalBlocker(group):
                group.setChecked(enabled)
        for combo, value in (
            (self.method, settings.denoise_method),
            (self.webcam_strength, settings.webcam_denoise_strength),
            (self.position, settings.vsr_position),
            (self.quality, settings.vsr_quality),
            (self.denoise_quality, settings.denoise_quality),
        ):
            with QSignalBlocker(combo):
                combo.setCurrentIndex(combo.findData(value))
        for box, strength in (
            (self.strength, settings.vsr_strength),
            (self.denoise_strength, settings.denoise_strength),
        ):
            with QSignalBlocker(box):
                box.setValue(round(strength * 100))

        self._show_method_controls()

    def _show_method_controls(self) -> None:
        webcam = self.method.currentData() == "webcam"
        self._denoise_form.setRowVisible(self.webcam_strength, webcam)
        self._denoise_form.setRowVisible(self.denoise_quality, not webcam)
        self._denoise_form.setRowVisible(self.denoise_strength, not webcam)

    def show_scale(self, width: int, height: int) -> None:
        factor = min(self._target[0] / width, self._target[1] / height)
        if self.quality.currentData() in VSR_SAME_SIZE_QUALITIES:
            factor = 1.0
        out_width = max(1, round(width * factor))
        out_height = max(1, round(height * factor))
        self.scale_info.setText(f"{width} × {height} → {out_width} × {out_height} ({factor:.2f}×)")

    def set_runtime_status(
        self, available: bool, fallback: str | None, denoise_bypassed: bool
    ) -> None:
        notes = []
        if not available:
            notes.append(
                tr("Install NVIDIA Video Super Resolution in Models & Setup for GPU processing.")
            )
        if fallback == "bicubic":
            notes.append(tr("VSR is using bicubic scaling. See the session log for details."))
        elif fallback == "bypass":
            notes.append(tr("The selected VSR mode is bypassed. See the session log for details."))
        if denoise_bypassed:
            notes.append(tr("Denoise after crop is bypassed."))
        self.availability.setText(" ".join(notes))
        self.availability.setVisible(bool(notes))
