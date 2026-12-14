"""Effect card registry in display order."""

from frame_forge.ui.cards.background_studio import BackgroundStudioCard
from frame_forge.ui.cards.denoise import DenoiseCard
from frame_forge.ui.cards.eye_contact import EyeContactCard
from frame_forge.ui.cards.frame_generation import FrameGenerationCard
from frame_forge.ui.cards.image_tune import ImageTuneCard
from frame_forge.ui.cards.kaputt import KaputtCard
from frame_forge.ui.cards.lens_deblur import LensDeblurCard
from frame_forge.ui.cards.pre_crop import PreCropCard
from frame_forge.ui.cards.relighting import RelightingCard
from frame_forge.ui.cards.super_resolution import SuperResolutionCard

__all__ = [
    "EFFECT_CARD_ORDER",
    "BackgroundStudioCard",
    "DenoiseCard",
    "EyeContactCard",
    "FrameGenerationCard",
    "ImageTuneCard",
    "KaputtCard",
    "LensDeblurCard",
    "PreCropCard",
    "RelightingCard",
    "SuperResolutionCard",
]

EFFECT_CARD_ORDER = (
    ("FRAMING & REPAIR", ("pre_crop", "denoise", "lens_deblur")),
    ("AI STUDIO", ("eye_contact",)),
    ("ENVIRONMENT", ("background_studio", "relighting")),
    ("UPSCALE & OUTPUT", ("super_resolution", "image_tune", "frame_generation", "kaputt")),
)
