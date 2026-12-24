"""Portable YAML persistence for desktop application preferences."""

import os
from contextlib import suppress
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path
from tempfile import NamedTemporaryFile

import yaml
from PySide6.QtCore import QSettings, QSize

from frame_forge.afx_settings import AfxSettings
from frame_forge.logger import get_logger
from frame_forge.ui.i18n import SUPPORTED_LANGUAGES
from frame_forge.ui.theme import DEFAULT_THEME, THEME_MODES

log = get_logger("app_settings")
DEFAULT_WINDOW_SIZE = (1360, 860)
MIN_WINDOW_SIZE = (640, 480)
AV_SYNC_LIMIT_MS = 500
AV_SYNC_STEP_MS = 10


@dataclass(frozen=True, slots=True)
class AppSettings:
    language: str = "en"
    theme: str = DEFAULT_THEME
    window_width: int = DEFAULT_WINDOW_SIZE[0]
    window_height: int = DEFAULT_WINDOW_SIZE[1]
    send_comparison_to_vcam: bool = False
    show_unavailable_features: bool = False
    hide_image_tune: bool = False
    hide_kaputt: bool = False
    drop_late_generated_frames: bool = True
    microphone_source: str = ""
    internal_live_audio: bool | None = None
    afx: AfxSettings = field(default_factory=AfxSettings)
    av_sync_offset_ms: int = 0

    @classmethod
    def from_mapping(cls, raw: object) -> "AppSettings":
        if not isinstance(raw, dict):
            return cls()
        language = raw.get("language")
        theme = raw.get("theme")
        width = raw.get("window_width")
        height = raw.get("window_height")
        microphone = raw.get("microphone_source")
        internal_audio = raw.get("internal_live_audio")
        offset = raw.get("av_sync_offset_ms")
        return cls(
            afx=AfxSettings.from_mapping(raw.get("afx")),
            av_sync_offset_ms=offset if (
                type(offset) is int and abs(offset) <= AV_SYNC_LIMIT_MS and offset % AV_SYNC_STEP_MS == 0
            ) else 0,
            send_comparison_to_vcam=raw.get("send_comparison_to_vcam") is True,
            show_unavailable_features=raw.get("show_unavailable_features") is True,
            hide_image_tune=raw.get("hide_image_tune") is True,
            hide_kaputt=raw.get("hide_kaputt") is True,
            drop_late_generated_frames=raw.get("drop_late_generated_frames") is not False,
            microphone_source=microphone.strip() if isinstance(microphone, str) else "",
            internal_live_audio=internal_audio if isinstance(internal_audio, bool) else None,
            language=language if isinstance(language, str) and language in SUPPORTED_LANGUAGES else "en",
            theme=theme if theme in THEME_MODES else DEFAULT_THEME,
            window_width=width if type(width) is int and width >= MIN_WINDOW_SIZE[0] else DEFAULT_WINDOW_SIZE[0],
            window_height=height if type(height) is int and height >= MIN_WINDOW_SIZE[1] else DEFAULT_WINDOW_SIZE[1],
        )


class AppSettingsStore:
    def __init__(self, path: Path) -> None:
        self.path = path

    def load(self) -> AppSettings:
        try:
            return AppSettings.from_mapping(yaml.safe_load(self.path.read_text(encoding="utf-8")))
        except FileNotFoundError:
            return self._migrate()
        except (OSError, UnicodeError, yaml.YAMLError) as exc:
            log.warning("Could not read application settings from %s: %s", self.path, exc)
            return AppSettings()

    def _migrate(self) -> AppSettings:
        legacy = QSettings("Frame Forge", "Frame Forge")
        raw = {"language": legacy.value("language")}
        size = legacy.value("window_size")
        if legacy.contains("language") or legacy.contains("window_size"):
            raw["theme"] = "auto"
        if isinstance(size, QSize):
            raw.update(window_width=size.width(), window_height=size.height())
        settings = AppSettings.from_mapping(raw)
        self.save(settings)
        return settings

    def update(self, **changes: str | int | AfxSettings | None) -> None:
        self.save(replace(self.load(), **changes))

    def save(self, settings: AppSettings) -> None:
        save_yaml_settings(self.path, asdict(settings))


def save_yaml_settings(path: Path, values: dict) -> None:
    temporary_path = None
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent, delete=False) as temporary:
            temporary_path = Path(temporary.name)
            yaml.safe_dump(values, temporary, sort_keys=False)
        os.replace(temporary_path, path)
    except OSError as exc:
        log.warning("Could not save application settings to %s: %s", path, exc)
    finally:
        if temporary_path is not None:
            with suppress(OSError):
                temporary_path.unlink(missing_ok=True)
