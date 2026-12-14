"""Native same-size lens deblur controls."""

from frame_forge.pipeline_spec import VSR_DEBLUR_QUALITIES
from frame_forge.ui.cards.base import EffectCard, qualities
from frame_forge.ui.i18n import tr


class LensDeblurCard(EffectCard):
    def __init__(self) -> None:
        super().__init__("lens_deblur", tr("Lens Deblur (1:1)"), "deblur_enabled")
        self.choice("deblur_quality", tr("Quality"), qualities(VSR_DEBLUR_QUALITIES))
        self.slider("deblur_strength", tr("Strength"), 0, 100, factor=100, suffix="%")
