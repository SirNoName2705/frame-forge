"""Controls for the crop frame edited in the preview."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QPushButton

from frame_forge.presets import CropRect
from frame_forge.ui.i18n import tr
from frame_forge.ui.widgets import ForgeCard, ForgeToggle


class PreCropCard(ForgeCard):
    lock_changed = Signal(bool)
    reset_requested = Signal()

    def __init__(self) -> None:
        super().__init__("pre_crop", tr("Pre-Crop"))
        self.lock = ForgeToggle(tr("Lock 16:9 aspect ratio"), active=True)
        self.lock.active_changed.connect(self.lock_changed)
        self.readout = QLabel()
        self.readout.setAccessibleName(tr("Crop rectangle"))
        reset = QPushButton(tr("Reset Crop"))
        reset.clicked.connect(self.reset_requested)
        for widget in (self.lock, self.readout, reset):
            self.add_widget(widget)

    def sync(self, crop: CropRect) -> None:
        self.set_active(crop.enabled)
        self.lock.set_active(crop.lock_aspect)
        self.readout.setText(f"x={crop.x}, y={crop.y}, {crop.width}×{crop.height}")
