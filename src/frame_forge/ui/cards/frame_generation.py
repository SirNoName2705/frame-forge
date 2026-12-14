"""Interactive preview for AI Video Frame Generation."""

from frame_forge.ui.i18n import tr
from frame_forge.ui.widgets import ForgeCard, ForgeChoiceRow


class FrameGenerationCard(ForgeCard):
    def __init__(self) -> None:
        super().__init__("frame_generation", tr("AI Video Frame Generation"), backend_wired=False)
        self.set_toggle_backend_wired(False)
        self.multiplier = ForgeChoiceRow(
            tr("Frame multiplier"),
            [(tr("2×"), 2), (tr("3×"), 3), (tr("4×"), 4)],
            backend_wired=False,
        )
        self.quality = ForgeChoiceRow(
            tr("Quality"),
            [(tr("Low"), "low"), (tr("Medium"), "medium"), (tr("High"), "high")],
            backend_wired=False,
        )
        self.quality.set_value("medium")
        self.add_widget(self.multiplier)
        self.add_widget(self.quality)
