"""Translate English desktop UI messages using the selected catalog."""

from typing import NewType

from frame_forge.ui.locales import ar, de, es, fr, hi, it, ja, ko, nl, pl, pt, ru, zh_hans
from frame_forge.ui.locales import tr as tr_catalog

UiText = NewType("UiText", str)

SUPPORTED_LANGUAGES: dict[str, str] = {
    "en": "English",
    "de": "Deutsch",
    "fr": "Français",
    "es": "Español",
    "it": "Italiano",
    "pt": "Português",
    "nl": "Nederlands",
    "pl": "Polski",
    "zh-Hans": "简体中文",
    "ja": "日本語",
    "ko": "한국어",
    "ru": "Русский",
    "hi": "हिन्दी",
    "tr": "Türkçe",
    "ar": "العربية",
}

_CATALOGS: dict[str, dict[str, str]] = {
    "en": {},
    "de": de.MESSAGES,
    "fr": fr.MESSAGES,
    "es": es.MESSAGES,
    "it": it.MESSAGES,
    "pt": pt.MESSAGES,
    "nl": nl.MESSAGES,
    "pl": pl.MESSAGES,
    "zh-Hans": zh_hans.MESSAGES,
    "ja": ja.MESSAGES,
    "ko": ko.MESSAGES,
    "ru": ru.MESSAGES,
    "hi": hi.MESSAGES,
    "tr": tr_catalog.MESSAGES,
    "ar": ar.MESSAGES,
}

_language = "en"


def set_language(language: str) -> None:
    global _language
    if language not in SUPPORTED_LANGUAGES:
        raise ValueError(f"Unsupported UI language: {language}")
    _language = language


def current_language() -> str:
    return _language


def tr(message: str) -> UiText:
    return UiText(_CATALOGS[_language].get(message, message))
