"""Live fault simulation controls."""

from frame_forge.ui.cards.base import EffectCard
from frame_forge.ui.i18n import tr


class KaputtCard(EffectCard):
    def __init__(self) -> None:
        super().__init__("kaputt", tr("Fault simulation (Kaputt)"), "fault_sim_enabled")
        self.choice(
            "fault_sim_mode",
            tr("Fault mode"),
            [(tr(mode), mode) for mode in ("artifact_storm", "heavy_pixelation", "freeze_glitch")],
        )
        self.slider("fault_sim_intensity", tr("Fault intensity"), 0, 100, factor=100, suffix="%")
        self.slider("fault_sim_fps_cap", tr("Stutter FPS cap"), 1, 30, suffix=" FPS")
