"""YAML preset schema and Portable-First storage in ./local/presets/."""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any

import yaml

from frame_forge.config import (
    DEFAULT_HEIGHT,
    DEFAULT_WIDTH,
    MAX_SAFE_FOCUS_ABSOLUTE,
)
from frame_forge.environments import find_hdr_file, list_environment_files, read_hdri_manifest
from frame_forge.logger import get_logger
from frame_forge.pipeline_spec import VSR_DEBLUR_QUALITIES, VSR_DENOISE_QUALITIES, VSR_QUALITIES

log = get_logger("presets")


def clamp_int(value: int, low: int, high: int) -> int:
    return max(low, min(high, int(value)))


def clamp_float(value: float, low: float, high: float) -> float:
    return max(low, min(high, float(value)))


@dataclass(slots=True)
class V4L2Settings:
    """Hardware V4L2 controls tuned for Terra HD1080PC 30-FPS stability."""

    auto_exposure: int = 1
    exposure_time_absolute: int = 175
    exposure_dynamic_framerate: int = 0
    focus_automatic_continuous: int = 0
    focus_absolute: int = 1
    white_balance_automatic: int = 0
    white_balance_temperature: int = 3296
    brightness: int = -23
    contrast: int = 52
    saturation: int = 84
    hue: int = 22
    gamma: int = 179
    gain: int = 0
    sharpness: int = 4
    backlight_compensation: int = 1
    power_line_frequency: int = 0

    # Additional scalar controls are saved only after an explicit edit.
    extra: dict[str, int] = field(default_factory=dict)

    def control_values(self) -> dict[str, int]:
        known = {item.name: getattr(self, item.name) for item in fields(self) if item.name != "extra"}
        return {**self.extra, **known}

    def sanitized(self) -> V4L2Settings:
        """Keep portable preset values until the selected camera supplies its bounds."""
        values = {item.name: int(getattr(self, item.name)) for item in fields(self) if item.name != "extra"}
        values["focus_absolute"] = clamp_int(values["focus_absolute"], 1, MAX_SAFE_FOCUS_ABSOLUTE)
        return V4L2Settings(**values, extra={key: int(value) for key, value in self.extra.items()})


@dataclass(slots=True)
class CropRect:
    """Stage-1 Pre-Crop rectangle applied immediately after capture decode."""

    enabled: bool = False
    x: int = 0
    y: int = 0
    width: int = DEFAULT_WIDTH
    height: int = DEFAULT_HEIGHT
    lock_aspect: bool = True

    @staticmethod
    def locked_size(width: float, max_width: int, max_height: int) -> tuple[int, int]:
        # 32 × 18 is the smallest 16:9 rectangle with two even dimensions.
        limit = min(max_width // 32, max_height // 18)
        if limit == 0:
            return (max(1, max_width - max_width % 2), max(1, max_height - max_height % 2))
        units = min(limit, max(4, round(width / 32)))
        return (32 * units, 18 * units)

    def clamp_to_frame(self, frame_width: int, frame_height: int) -> tuple[int, int, int, int]:
        """Clamp crop rectangle to valid even-sized bounds inside (frame_width, frame_height)."""
        if not self.enabled:
            return (0, 0, frame_width, frame_height)
        min_w = min(64, frame_width)
        min_h = min(64, frame_height)
        w = clamp_int(self.width, min_w, frame_width)
        h = clamp_int(self.height, min_h, frame_height)
        # Keep dimensions even for YUYV422 chroma subsampling compatibility
        if self.lock_aspect:
            w, h = self.locked_size(min(w, h * 16 / 9), frame_width, frame_height)
        else:
            w = max(1, w - (w % 2))
            h = max(1, h - (h % 2))
        x = clamp_int(self.x, 0, frame_width - w)
        y = clamp_int(self.y, 0, frame_height - h)
        return (x, y, w, h)


BLUR_MODE_CHOICES: tuple[tuple[str, str], ...] = (
    ("bokeh", "Bokeh Blur"),
    ("studio_dim", "Studio Dim (Dark + Blur)"),
    ("chroma", "Chroma Key (Green Screen)"),
    ("custom", "Custom Image / Video"),
    ("hdri", "3D Projected HDRI"),
)

DEFAULT_CHROMA_COLOR = "#00FF00"
DEFAULT_BLUR_STRENGTH = 0.65
MEDIA_BACKGROUND_MODES = frozenset({"custom", "hdri"})

DEFAULT_RELIGHT_HDR = "glasshouse"

RELIGHT_HDR_CHOICES: dict[str, tuple[str, str]] = {
    # Commented out (BL-0076): visually unflattering default lighting environments.
    # "wooden_studio": ("Warm Studio (Wooden)", "wooden_studio_13_1k.hdr"),
    "glasshouse": ("Daylight (Glasshouse)", "glasshouse_interior_1k.hdr"),
    # "aft_lounge": ("Soft Lounge (Indoor)", "aft_lounge_1k.hdr"),
    # "eiffel_tower": ("Outdoor Golden Sky", "little_paris_eiffel_tower_1k.hdr"),
    "street_night": ("Warm Night Street", "cobblestone_street_night_1k.hdr"),
}

_BUILTIN_HDR_ASSET_IDS: dict[str, str] = {
    "glasshouse": "glasshouse_interior",
    "street_night": "cobblestone_street_night",
}
_LEGACY_REMOVED_HDR_SLUGS = frozenset({"wooden_studio", "eiffel_tower"})
_LEGACY_LEFTOVER_4K_FILES = frozenset(
    {
        "wooden_studio_13_4k.hdr",
        "aft_lounge_4k.hdr",
        "little_paris_eiffel_tower_4k.hdr",
    }
)
_HDR_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9_-]{0,79}$")
_HDR_STEM_RES_RE = re.compile(r"^([a-z0-9][a-z0-9_-]*?)_(1k|2k|4k|8k|16k)$", re.IGNORECASE)


def normalize_relight_hdr_slug(raw_slug: str) -> str:
    """Preserve exact filenames and normalize legacy lighting environment IDs."""
    selection = str(raw_slug or "")
    path = Path(selection)
    if path.name == selection and path.suffix.lower() == ".hdr":
        return selection
    cleaned = selection.strip().lower()
    if cleaned in RELIGHT_HDR_CHOICES:
        return cleaned
    if not cleaned or cleaned in _LEGACY_REMOVED_HDR_SLUGS or not _HDR_SLUG_RE.match(cleaned):
        return DEFAULT_RELIGHT_HDR
    return cleaned


def list_available_relight_hdrs(hdr_dir: Path | None = None) -> dict[str, tuple[str, str]]:
    """Return built-in HDRI choices plus any locally installed custom `.hdr` files."""
    choices: dict[str, tuple[str, str]] = dict(RELIGHT_HDR_CHOICES)
    if hdr_dir is None or not hdr_dir.is_dir():
        return choices

    covered_files = {filename for _, filename in choices.values()}
    for asset_id in _BUILTIN_HDR_ASSET_IDS.values():
        for res in ("1k", "2k", "4k", "8k"):
            covered_files.add(f"{asset_id}_{res}.hdr")

    hdr_files = list_environment_files(hdr_dir, hdr=True)
    hdr_names = {path.name for path in hdr_files}
    for slug, meta in read_hdri_manifest(hdr_dir).items():
        norm = str(slug or "").strip().lower()
        if not _HDR_SLUG_RE.match(norm) or not isinstance(meta, dict):
            continue
        filename = str(meta.get("filename") or "").strip()
        label = str(meta.get("label") or norm.replace("_", " ").title()).strip()
        if filename in hdr_names:
            choices[norm] = (label, filename)
            covered_files.add(filename)

    for hdr_file in hdr_files:
        name = hdr_file.name
        if name in covered_files or name in _LEGACY_LEFTOVER_4K_FILES:
            continue
        stem = hdr_file.stem
        match = _HDR_STEM_RES_RE.match(stem)
        if match:
            slug = match.group(1).lower()
            res_tag = match.group(2).upper()
            label = f"{slug.replace('_', ' ').title()} ({res_tag})"
        else:
            slug = re.sub(r"[^a-z0-9_-]+", "_", stem.lower()).strip("_")
            label = stem.replace("_", " ").title()
        if _HDR_SLUG_RE.match(slug) and slug not in choices:
            choices[slug] = (label, name)
            covered_files.add(name)

    return choices


def list_installed_relight_hdrs(*directories: Path) -> dict[str, tuple[str, Path]]:
    """Return selectable HDRIs, preferring earlier directories for duplicate slugs."""
    installed: dict[str, tuple[str, Path]] = {}
    for directory in directories:
        for slug, (label, filename) in list_available_relight_hdrs(directory).items():
            path = directory / filename
            asset_id = _BUILTIN_HDR_ASSET_IDS.get(slug)
            if not path.is_file() and asset_id:
                legacy_4k = directory / f"{asset_id}_4k.hdr"
                matches = sorted(directory.glob(f"{asset_id}_*.hdr"))
                path = legacy_4k if legacy_4k.is_file() else next(
                    (match for match in matches if match.is_file()), path
                )
            if path.is_file():
                installed.setdefault(slug, (label, path))
    return installed


def resolve_relight_hdr_path(
    hdr_dir: Path, hdr_slug: str, *legacy_dirs: Path, fallback: bool = True
) -> tuple[str, Path] | None:
    """Prefer the selected HDRI in the shared library, then try older libraries."""
    directories = (hdr_dir, *legacy_dirs)
    exact = find_hdr_file(directories, hdr_slug)
    if exact is not None:
        return hdr_slug, exact
    installed = list_installed_relight_hdrs(*directories)
    for slug in (hdr_slug, DEFAULT_RELIGHT_HDR) if fallback else (hdr_slug,):
        if slug in installed:
            return slug, installed[slug][1]
    if not fallback:
        return None

    slug = DEFAULT_RELIGHT_HDR
    candidates = [
        path for directory in directories for path in list_environment_files(directory, hdr=True)
    ]
    for path in candidates:
        if path.name not in _LEGACY_LEFTOVER_4K_FILES:
            return slug, path
    return (slug, candidates[0]) if candidates else None


@dataclass(slots=True)
class EffectsSettings:
    """Real-time GPU & software effect parameters (0 ms hot-swappable)."""

    eye_contact_enabled: bool = False
    eye_contact_alpha: float = 1.0
    eye_contact_lookaway: bool = True
    eye_contact_multi_person: bool = False
    eye_contact_mic_gate: bool = False
    eye_contact_mic_source: str = ""
    eye_contact_mic_threshold_db: float = -38.0
    eye_contact_mic_hold_ms: int = 2000
    eye_contact_mic_ramp_ms: int = 200
    eye_size_sensitivity: int = 3
    blur_enabled: bool = False
    blur_mode: str = "bokeh"
    blur_strength: float = DEFAULT_BLUR_STRENGTH
    studio_dim_darkness: float = 0.45
    chroma_color: str = DEFAULT_CHROMA_COLOR
    hide_office_chair: bool = True
    mask_precision: str = "quality"
    background_asset: str = ""
    background_hdri: str = ""
    background_same_hdri: bool = True
    background_pan_deg: int = 0
    background_fov_deg: int = 60
    background_gain: float = 1.0
    relight_enabled: bool = False
    relight_alpha: float = 0.65
    relight_hdr: str = DEFAULT_RELIGHT_HDR
    relight_pan_deg: int = 0
    relight_brightness: float = 1.0
    image_tune_enabled: bool = False
    shadow_lift: float = 0.0
    color_temp: float = 0.0
    sharpen_amount: float = 0.0
    fault_sim_enabled: bool = False
    fault_sim_mode: str = "artifact_storm"
    fault_sim_intensity: float = 0.85
    fault_sim_fps_cap: float = 5.0
    frame_generation_enabled: bool = False
    frame_generation_multiplier: int = 2
    frame_generation_mode: int = 1
    vsr_enabled: bool = False
    vsr_position: str = "late"
    vsr_quality: int = 3
    vsr_strength: float = 1.0
    denoise_enabled: bool = False
    denoise_method: str = "vsr"
    webcam_denoise_strength: int = 0
    denoise_quality: int = 10
    denoise_strength: float = 1.0
    deblur_enabled: bool = False
    deblur_position: str = "early"
    deblur_quality: int = 12
    deblur_strength: float = 1.0

    def sanitized(self) -> EffectsSettings:
        valid_blur_modes = {slug for slug, _ in BLUR_MODE_CHOICES}
        vsr_quality = int(self.vsr_quality)
        denoise_quality = int(self.denoise_quality)
        deblur_quality = int(self.deblur_quality)
        chroma_color = str(self.chroma_color).strip().upper()
        return EffectsSettings(
            eye_contact_enabled=bool(self.eye_contact_enabled),
            eye_contact_alpha=clamp_float(self.eye_contact_alpha, 0.0, 1.0),
            eye_contact_lookaway=bool(self.eye_contact_lookaway),
            eye_contact_multi_person=bool(self.eye_contact_multi_person),
            eye_contact_mic_gate=bool(self.eye_contact_mic_gate),
            eye_contact_mic_source=str(self.eye_contact_mic_source).strip(),
            eye_contact_mic_threshold_db=clamp_float(self.eye_contact_mic_threshold_db, -80.0, 0.0),
            eye_contact_mic_hold_ms=clamp_int(self.eye_contact_mic_hold_ms, 0, 10000),
            eye_contact_mic_ramp_ms=clamp_int(self.eye_contact_mic_ramp_ms, 0, 5000),
            eye_size_sensitivity=clamp_int(self.eye_size_sensitivity, 2, 6),
            blur_enabled=bool(self.blur_enabled),
            blur_mode=self.blur_mode if self.blur_mode in valid_blur_modes else "bokeh",
            blur_strength=clamp_float(self.blur_strength, 0.0, 1.0),
            studio_dim_darkness=clamp_float(self.studio_dim_darkness, 0.0, 0.85),
            chroma_color=(
                chroma_color if re.fullmatch(r"#[0-9A-F]{6}", chroma_color) else DEFAULT_CHROMA_COLOR
            ),
            hide_office_chair=bool(self.hide_office_chair),
            mask_precision=(
                self.mask_precision if self.mask_precision in ("quality", "performance") else "quality"
            ),
            background_asset=str(self.background_asset or ""),
            background_hdri=str(self.background_hdri or ""),
            background_same_hdri=bool(self.background_same_hdri),
            background_pan_deg=clamp_int(self.background_pan_deg, -180, 180),
            background_fov_deg=clamp_int(self.background_fov_deg, 35, 90),
            background_gain=clamp_float(self.background_gain, 0.5, 2.0),
            relight_enabled=bool(self.relight_enabled),
            relight_alpha=clamp_float(self.relight_alpha, 0.0, 1.0),
            relight_hdr=normalize_relight_hdr_slug(self.relight_hdr),
            relight_pan_deg=clamp_int(self.relight_pan_deg, -180, 180),
            relight_brightness=clamp_float(self.relight_brightness, 0.5, 2.0),
            image_tune_enabled=bool(self.image_tune_enabled),
            shadow_lift=clamp_float(self.shadow_lift, 0.0, 1.0),
            color_temp=clamp_float(self.color_temp, -1.0, 1.0),
            sharpen_amount=clamp_float(self.sharpen_amount, 0.0, 1.0),
            fault_sim_enabled=bool(self.fault_sim_enabled),
            fault_sim_mode=self.fault_sim_mode
            if self.fault_sim_mode in {"freeze_glitch", "heavy_pixelation", "artifact_storm"}
            else "artifact_storm",
            fault_sim_intensity=clamp_float(self.fault_sim_intensity, 0.0, 1.0),
            fault_sim_fps_cap=clamp_float(self.fault_sim_fps_cap, 1.0, 30.0),
            frame_generation_enabled=bool(self.frame_generation_enabled),
            frame_generation_multiplier=max(2, min(4, int(self.frame_generation_multiplier))),
            frame_generation_mode=max(0, min(2, int(self.frame_generation_mode))),
            vsr_enabled=bool(self.vsr_enabled),
            vsr_position=self.vsr_position if self.vsr_position in ("early", "late") else "late",
            vsr_quality=vsr_quality if vsr_quality in VSR_QUALITIES else 3,
            vsr_strength=clamp_float(self.vsr_strength, 0.0, 1.0),
            denoise_enabled=bool(self.denoise_enabled),
            denoise_method="webcam" if self.denoise_method == "webcam" else "vsr",
            webcam_denoise_strength=clamp_int(self.webcam_denoise_strength, 0, 1),
            denoise_quality=denoise_quality if denoise_quality in VSR_DENOISE_QUALITIES else 10,
            denoise_strength=clamp_float(self.denoise_strength, 0.0, 1.0),
            deblur_enabled=bool(self.deblur_enabled),
            deblur_position=(
                self.deblur_position if self.deblur_position in ("early", "late") else "early"
            ),
            deblur_quality=deblur_quality if deblur_quality in VSR_DEBLUR_QUALITIES else 12,
            deblur_strength=clamp_float(self.deblur_strength, 0.0, 1.0),
        )


@dataclass(slots=True)
class AudioHookSettings:
    """Optional audio side-effects triggered only when explicitly enabled per preset."""

    switch_easyeffects: bool = False
    easyeffects_output_preset: str = ""
    easyeffects_input_preset: str = ""
    switch_default_devices: bool = False
    default_audio_source: str = ""
    default_audio_sink: str = ""


@dataclass(slots=True)
class Preset:
    """Complete Frame Forge studio preset."""

    name: str = "Normal Meeting"
    v4l2: V4L2Settings = field(default_factory=V4L2Settings)
    crop: CropRect = field(default_factory=CropRect)
    effects: EffectsSettings = field(default_factory=EffectsSettings)
    audio_hooks: AudioHookSettings = field(default_factory=AudioHookSettings)
    usb_auto_reconnect: bool = False

    def sanitized(self) -> Preset:
        return Preset(
            name=self.name.strip() or "Unnamed Preset",
            v4l2=self.v4l2.sanitized(),
            crop=CropRect(
                enabled=bool(self.crop.enabled),
                x=int(self.crop.x),
                y=int(self.crop.y),
                width=int(self.crop.width),
                height=int(self.crop.height),
                lock_aspect=self.crop.lock_aspect,
            ),
            effects=self.effects.sanitized(),
            audio_hooks=AudioHookSettings(
                switch_easyeffects=bool(self.audio_hooks.switch_easyeffects),
                easyeffects_output_preset=str(self.audio_hooks.easyeffects_output_preset),
                easyeffects_input_preset=str(self.audio_hooks.easyeffects_input_preset),
                switch_default_devices=bool(self.audio_hooks.switch_default_devices),
                default_audio_source=str(self.audio_hooks.default_audio_source),
                default_audio_sink=str(self.audio_hooks.default_audio_sink),
            ),
            usb_auto_reconnect=bool(self.usb_auto_reconnect),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self.sanitized())

    @classmethod
    def from_dict(cls, raw: dict[str, Any]) -> Preset:
        v4l2_raw = raw.get("v4l2") or {}
        crop_raw = raw.get("crop") or {}
        effects_raw = raw.get("effects") or {}
        audio_raw = raw.get("audio_hooks") or {}

        v4l2 = V4L2Settings(
            **{k: v for k, v in v4l2_raw.items() if k in V4L2Settings.__dataclass_fields__}
        )
        crop = CropRect(
            **{k: v for k, v in crop_raw.items() if k in CropRect.__dataclass_fields__}
        )
        if "lock_aspect" not in crop_raw and crop.enabled:
            # Keep the framing of existing free-form presets.
            crop.lock_aspect = int(crop.width) * 9 == int(crop.height) * 16
        effects = EffectsSettings(
            **{k: v for k, v in effects_raw.items() if k in EffectsSettings.__dataclass_fields__}
        )
        if int(effects.vsr_quality) in VSR_DEBLUR_QUALITIES and "deblur_enabled" not in effects_raw:
            effects.deblur_enabled = effects.vsr_enabled
            effects.deblur_position = effects.vsr_position
            effects.deblur_quality = effects.vsr_quality
            effects.deblur_strength = effects.vsr_strength
            effects.vsr_enabled = False
            effects.vsr_quality = 3
        audio = AudioHookSettings(
            **{k: v for k, v in audio_raw.items() if k in AudioHookSettings.__dataclass_fields__}
        )
        return cls(
            name=str(raw.get("name", "Unnamed Preset")),
            v4l2=v4l2,
            crop=crop,
            effects=effects,
            audio_hooks=audio,
            usb_auto_reconnect=bool(raw.get("usb_auto_reconnect", False)),
        ).sanitized()


def slugify_preset_name(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    return slug or "preset"


class PresetStore:
    """Manages YAML preset files inside ./local/presets/."""

    def __init__(self, presets_dir: Path) -> None:
        self.presets_dir = presets_dir
        self.presets_dir.mkdir(parents=True, exist_ok=True)

    def path_for(self, name_or_slug: str) -> Path:
        direct = self.presets_dir / f"{name_or_slug}.yaml"
        if direct.is_file():
            return direct
        return self.presets_dir / f"{slugify_preset_name(name_or_slug)}.yaml"

    def save(self, preset: Preset) -> Path:
        clean = preset.sanitized()
        target = self.presets_dir / f"{slugify_preset_name(clean.name)}.yaml"
        payload = yaml.safe_dump(clean.to_dict(), sort_keys=False, allow_unicode=True)
        target.write_text(payload, encoding="utf-8")
        log.info("Saved preset '%s' to %s", clean.name, target)
        return target

    def load(self, name_or_slug: str) -> Preset:
        target = self.path_for(name_or_slug)
        if not target.is_file():
            for candidate in sorted(self.presets_dir.glob("*.y*ml")):
                loaded = self.load_file(candidate)
                if loaded.name.lower() == name_or_slug.strip().lower():
                    return loaded
            raise FileNotFoundError(f"Preset '{name_or_slug}' not found in {self.presets_dir}")
        return self.load_file(target)

    @staticmethod
    def load_file(path: Path) -> Preset:
        raw = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        if not isinstance(raw, dict):
            raise TypeError(f"Invalid YAML preset structure in {path}")
        return Preset.from_dict(raw)

    def list_presets(self) -> list[Preset]:
        presets: list[Preset] = []
        for path in sorted(self.presets_dir.glob("*.y*ml")):
            try:
                presets.append(self.load_file(path))
            except (OSError, yaml.YAMLError, TypeError, ValueError) as exc:
                log.warning("Skipping malformed preset file %s: %s", path, exc)
        return presets

    def ensure_defaults(self) -> list[Preset]:
        """Seed local/presets/ with default presets if empty (strictly gitignored)."""
        existing = self.list_presets()
        if existing:
            return existing

        defaults = [
            Preset(
                name="Normal Meeting",
                effects=EffectsSettings(
                    eye_contact_enabled=False,
                    blur_enabled=True,
                    blur_strength=0.55,
                    fault_sim_enabled=False,
                ),
            ),
            Preset(
                name="Fancy Eyes",
                effects=EffectsSettings(
                    eye_contact_enabled=True,
                    eye_contact_alpha=1.0,
                    eye_contact_lookaway=True,
                    blur_enabled=True,
                    blur_strength=0.65,
                    fault_sim_enabled=False,
                ),
            ),
            Preset(
                name="Studio Relight",
                effects=EffectsSettings(
                    eye_contact_enabled=True,
                    eye_contact_alpha=0.95,
                    eye_contact_lookaway=True,
                    blur_enabled=True,
                    blur_strength=0.60,
                    blur_mode="studio_dim",
                    studio_dim_darkness=0.45,
                    relight_enabled=True,
                    relight_alpha=0.55,
                    relight_hdr=DEFAULT_RELIGHT_HDR,
                    relight_pan_deg=-25,
                    relight_brightness=1.05,
                    fault_sim_enabled=False,
                ),
            ),
            Preset(
                name="Kaputt",
                effects=EffectsSettings(
                    eye_contact_enabled=False,
                    blur_enabled=False,
                    fault_sim_enabled=True,
                    fault_sim_intensity=0.88,
                    fault_sim_fps_cap=4.0,
                ),
            ),
        ]
        for preset in defaults:
            self.save(preset)
        return defaults
