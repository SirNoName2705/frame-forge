"""Preset controls for live AI Video Frame Generation."""

from frame_forge.ui.cards.base import EffectCard
from frame_forge.ui.i18n import tr


class FrameGenerationCard(EffectCard):
    def __init__(self) -> None:
        super().__init__("frame_generation", tr("AI Video Frame Generation"), "frame_generation_enabled")
        self.set_backend_wired(True)
        self.multiplier = self.choice(
            "frame_generation_multiplier",
            tr("Frame multiplier"),
            [(tr("2×"), 2), (tr("3×"), 3), (tr("4×"), 4)],
        )
        self.quality = self.choice(
            "frame_generation_mode",
            tr("Quality"),
            [(tr("Low"), 0), (tr("Medium"), 1), (tr("High"), 2)],
        )
