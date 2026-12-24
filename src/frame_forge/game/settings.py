"""Portable preferences for the Game Forge control and live windows."""

import math
from dataclasses import asdict, dataclass, fields
from pathlib import Path

import yaml

from frame_forge.app_settings import save_yaml_settings

PROFILES = {
    "Standard": (1, 2, 3, 4),
    "High Bitrate": (16, 17, 18, 19),
    "Streaming": (21, 23),
    "Bicubic": (0,),
}
QUALITIES = tuple(level for levels in PROFILES.values() for level in levels)
MIN_TARGET = 2
MAX_TARGET = 8192
FRAMING_MODES = ("Fit", "Fill", "Stretch")
ASPECT_RATIOS = ("Auto", "4:3", "16:9")
ASPECT_VALUES = {"4:3": 4 / 3, "16:9": 16 / 9}


@dataclass(frozen=True, slots=True)
class GameSettings:
    device: str = ""
    mode_fourcc: str = ""
    mode_width: int = 0
    mode_height: int = 0
    mode_fps: float = 0.0
    monitor: str = ""
    fullscreen: bool = False
    framing: str = "Fit"
    aspect: str = "Auto"
    vsr_enabled: bool = False
    vsr_quality: int = 3
    vsr_strength: float = 1.0
    width: int = 1920
    height: int = 1080
    lock_aspect: bool = False

    @classmethod
    def from_mapping(cls, raw: object) -> "GameSettings":
        if not isinstance(raw, dict):
            return cls()
        defaults = cls()
        values = {}
        for field in fields(cls):
            default = getattr(defaults, field.name)
            value = raw.get(field.name, default)
            if type(default) is float:
                if type(value) not in (int, float) or not math.isfinite(value):
                    continue
            elif type(value) is not type(default):
                continue
            values[field.name] = value
        settings = cls(**values)
        return cls(**{
            **values,
            "framing": settings.framing if settings.framing in FRAMING_MODES else defaults.framing,
            "aspect": settings.aspect if settings.aspect in ASPECT_RATIOS else defaults.aspect,
            "vsr_quality": settings.vsr_quality if settings.vsr_quality in QUALITIES else defaults.vsr_quality,
            "vsr_strength": min(1.0, max(0.0, settings.vsr_strength)),
            "width": settings.width if MIN_TARGET <= settings.width <= MAX_TARGET else defaults.width,
            "height": settings.height if MIN_TARGET <= settings.height <= MAX_TARGET else defaults.height,
        })


class GameSettingsStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> GameSettings:
        try:
            return GameSettings.from_mapping(yaml.safe_load(self.path.read_text(encoding="utf-8")))
        except (OSError, UnicodeError, yaml.YAMLError):
            return GameSettings()

    def save(self, settings: GameSettings) -> None:
        save_yaml_settings(self.path, asdict(settings))
