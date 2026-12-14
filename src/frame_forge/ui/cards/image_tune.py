"""CPU image grading and post-crop sharpening."""

from PySide6.QtWidgets import QPushButton

from frame_forge.ui.cards.base import EffectCard
from frame_forge.ui.i18n import tr


class ImageTuneCard(EffectCard):
    def __init__(self) -> None:
        super().__init__("image_tune", tr("Image Tune"), "image_tune_enabled")
        self.slider("shadow_lift", tr("Shadow / Backlight lift"), 0, 100, factor=100, suffix="%")
        self.slider("color_temp", tr("Color temp (Cool↔Warm)"), -100, 100, factor=100)
        self.slider("sharpen_amount", tr("Post-crop sharpen"), 0, 100, factor=100, suffix="%")
        reset = QPushButton(tr("Restore Defaults"))
        reset.clicked.connect(self._reset)
        self.add_widget(reset)

    def _reset(self) -> None:
        self.changed.emit(
            {
                "image_tune_enabled": False,
                "shadow_lift": 0.0,
                "color_temp": 0.0,
                "sharpen_amount": 0.0,
            }
        )
