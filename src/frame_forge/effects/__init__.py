"""Real-time GPU and software video effect modules (lazy-loaded so AR SDK preloads before cv2)."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from frame_forge.effects.base import EffectCapabilities, EffectChain
    from frame_forge.effects.blur import BackgroundBlurEffect
    from frame_forge.effects.eye_contact import EyeContactEffect, preload_eye_contact_session
    from frame_forge.effects.fault_sim import FaultSimEffect

__all__ = [
    "BackgroundBlurEffect",
    "EffectCapabilities",
    "EffectChain",
    "EyeContactEffect",
    "FaultSimEffect",
    "preload_eye_contact_session",
]


def __getattr__(name: str) -> Any:
    if name in {"EyeContactEffect", "preload_eye_contact_session"}:
        from frame_forge.effects import eye_contact

        return getattr(eye_contact, name)
    if name in {"EffectCapabilities", "EffectChain"}:
        from frame_forge.effects import base

        return getattr(base, name)
    if name == "BackgroundBlurEffect":
        from frame_forge.effects.blur import BackgroundBlurEffect

        return BackgroundBlurEffect
    if name == "FaultSimEffect":
        from frame_forge.effects.fault_sim import FaultSimEffect

        return FaultSimEffect
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
