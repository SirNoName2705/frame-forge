"""Game effect configuration and size validation shared by the editor and worker."""

from dataclasses import dataclass, field
from math import isfinite

from frame_forge.effects.deinterlacing import deinterlacing_size_error
from frame_forge.pipeline_spec import VSR_DEBLUR_QUALITIES, VSR_DENOISE_QUALITIES

PROFILES = {
    "Standard": (1, 2, 3, 4),
    "High Bitrate": (16, 17, 18, 19),
    "Streaming": (21, 23),
    "Bicubic": (0,),
}
QUALITIES = tuple(level for levels in PROFILES.values() for level in levels)
MIN_TARGET = 2
MAX_TARGET = 8192
TITLES = {
    "crop": "Pre-Crop",
    "deinterlace": "Deinterlacing",
    "denoise": "Denoise",
    "deblur": "Deblur",
    "vsr": "Super Resolution",
    "tune": "Image Tune",
    "vfg": "Frame Generation",
}
MODEL_NAMES = {
    "deinterlace": "AI Video Deinterlacing",
    "denoise": "AI Video Super Resolution",
    "deblur": "AI Video Super Resolution",
    "vsr": "AI Video Super Resolution",
    "vfg": "AI Video Frame Generation",
}
SAME_SIZE_QUALITIES = {"denoise": VSR_DENOISE_QUALITIES, "deblur": VSR_DEBLUR_QUALITIES}
DEFAULTS = {
    "deinterlace": {"mode": 1, "field_order": 0},
    "crop": {"left": 0, "top": 0, "right": 0, "bottom": 0},
    "denoise": {"quality": 9, "strength": 1.0},
    "deblur": {"quality": 13, "strength": 1.0},
    "vsr": {"quality": 3, "strength": 1.0, "width": 1920, "height": 1080, "lock_aspect": False},
    "tune": {"brightness": 0, "contrast": 0, "saturation": 0, "sharpen_amount": 0.0},
    "vfg": {"frame_generation_mode": 1, "frame_generation_multiplier": 2},
}


@dataclass(frozen=True, slots=True)
class Stage:
    kind: str
    enabled: bool = True
    params: dict = field(default_factory=dict)

    @property
    def values(self) -> dict:
        return DEFAULTS[self.kind] | self.params

    @classmethod
    def from_mapping(cls, raw: object) -> "Stage | None":
        if not isinstance(raw, dict):
            return None
        kind = raw.get("kind")
        if not isinstance(kind, str) or kind not in DEFAULTS:
            return None
        params = raw.get("params")
        clean = {}
        if isinstance(params, dict):
            for name, default in DEFAULTS[kind].items():
                value = params.get(name, default)
                if type(default) is float:
                    if type(value) not in (int, float) or not isfinite(value):
                        continue
                elif type(value) is not type(default):
                    continue
                clean[name] = value
        if _parameter_error(kind, DEFAULTS[kind] | clean):
            clean = DEFAULTS[kind].copy()
        return cls(kind, raw.get("enabled") is not False, clean)


@dataclass(frozen=True, slots=True)
class StageSize:
    stage: Stage
    source: tuple[int, int] | None
    target: tuple[int, int] | None


@dataclass(frozen=True, slots=True)
class Validation:
    state: str
    message: str
    sizes: tuple[StageSize, ...] = ()


def _parameter_error(kind: str, values: dict) -> str:
    if kind == "vsr":
        if values["quality"] not in QUALITIES:
            return "Unsupported quality."
        if any(not MIN_TARGET <= values[axis] <= MAX_TARGET for axis in ("width", "height")):
            return f"Target width and height must be between {MIN_TARGET} and {MAX_TARGET}."
    if kind in SAME_SIZE_QUALITIES and values["quality"] not in SAME_SIZE_QUALITIES[kind]:
        return "Unsupported quality."
    if "strength" in values and not 0 <= values["strength"] <= 1:
        return "Strength must be between 0 and 100%."
    if kind == "crop" and any(not 0 <= value <= MAX_TARGET for value in values.values()):
        return f"Crop margins must be between 0 and {MAX_TARGET} pixels."
    if kind == "tune":
        if any(not -100 <= values[name] <= 100 for name in ("brightness", "contrast", "saturation")):
            return "Brightness, contrast and saturation must be between −100 and 100."
        if not 0 <= values["sharpen_amount"] <= 1:
            return "Sharpness must be between 0 and 100%."
    if kind == "deinterlace" and (values["mode"] not in (0, 1) or values["field_order"] not in (0, 1)):
        return "Unsupported mode or field order."
    if kind == "vfg" and (
        values["frame_generation_mode"] not in (0, 1, 2)
        or values["frame_generation_multiplier"] not in (2, 3, 4)
    ):
        return "Unsupported quality or frame multiplier."
    return ""


def validate_chain(
    stages: tuple[Stage, ...], source: tuple[int, int] | None, unavailable: dict[str, str],
) -> Validation:
    sizes = []
    warnings = []
    seen = set()
    active = set()
    for stage in stages:
        kind = stage.kind
        title = TITLES[kind]
        if kind in seen:
            return Validation("Error", f"{title} can only be added once.")
        seen.add(kind)
        if not stage.enabled:
            continue
        values = stage.values
        error = _parameter_error(kind, values)
        if error:
            return Validation("Error", f"{title} · {error}")
        native = kind in MODEL_NAMES and (kind != "vsr" or values["quality"] != 0)
        if native and kind in unavailable:
            return Validation("Error", f"{title} · {unavailable[kind]}")
        if kind == "deinterlace":
            if "vfg" in active:
                return Validation("Error", f"{title} · Move it before Frame Generation to preserve the original fields.")
            if source and (error := deinterlacing_size_error(*source)):
                return Validation("Error", f"{title} · {error}")
            if "vsr" in active:
                warnings.append(f"{title} · Put it before Super Resolution to preserve the original field lines.")
            warnings.append(f"{title} · Use woven interlaced video only. Verify the source scan type and field order.")
        active.add(kind)
        target = source
        if kind == "crop" and source:
            width, height = source
            target = width - values["left"] - values["right"], height - values["top"] - values["bottom"]
            if min(target) < MIN_TARGET:
                return Validation("Error", f"{title} · The margins leave less than {MIN_TARGET} pixels per axis.")
        if kind == "vsr":
            target = values["width"], values["height"]
            if source and any(out < inp for inp, out in zip(source, target, strict=True)):
                return Validation("Error", f"{title} · Cannot downscale {source[0]}×{source[1]} to {target[0]}×{target[1]}.")
        if native and source:
            if min(source) < MIN_TARGET or max(source) > MAX_TARGET:
                return Validation("Error", f"{title} · Input dimensions must be between {MIN_TARGET} and {MAX_TARGET}.")
            if kind not in ("vfg", "deinterlace") and source[1] < 360:
                warnings.append(f"{title} · NVIDIA recommends at least 360 input lines.")
        sizes.append(StageSize(stage, source, target))
        source = target
    if sizes and sizes[0].source is None:
        warnings.append("Sizes will be checked against the negotiated input when video arrives.")
    if warnings:
        return Validation("Warning", " ".join(warnings), tuple(sizes))
    return Validation("Valid", "", tuple(sizes))
