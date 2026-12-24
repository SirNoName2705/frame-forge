"""Portable preferences for the Game Forge control and live windows."""

import math
from dataclasses import asdict, dataclass, fields
from pathlib import Path

import yaml

from frame_forge.app_settings import save_yaml_settings
from frame_forge.game.chain import MAX_TARGET, MIN_TARGET, QUALITIES, Stage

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
    split_enabled: bool = False
    vsr_enabled: bool = False
    vsr_quality: int = 3
    vsr_strength: float = 1.0
    width: int = 1920
    height: int = 1080
    lock_aspect: bool = False

    effects: tuple[Stage, ...] | None = None
    audio_source: str = ""
    audio_enabled: bool = False
    audio_volume: int = 100
    audio_muted: bool = False

    @property
    def stages(self) -> tuple[Stage, ...]:
        if self.effects is not None:
            return self.effects
        if not self.vsr_enabled:
            return ()
        return (Stage("vsr", params={
            "width": self.width, "height": self.height, "quality": self.vsr_quality,
            "strength": self.vsr_strength, "lock_aspect": self.lock_aspect,
        }),)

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
        if isinstance(raw.get("effects"), list):
            stages = {}
            for entry in raw["effects"]:
                stage = Stage.from_mapping(entry)
                if stage is not None:
                    stages.setdefault(stage.kind, stage)
            values["effects"] = tuple(stages.values())
        settings = cls(**values)
        return cls(**{
            **values,
            "audio_volume": min(100, max(0, settings.audio_volume)),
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
