"""Keep every desktop translation aligned with its English source."""

import ast
import re
from collections import Counter
from pathlib import Path
from string import Formatter

import pytest

from frame_forge.ui.i18n import _CATALOGS, SUPPORTED_LANGUAGES

SOURCE_ROOT = Path(__file__).resolve().parents[2] / "src" / "frame_forge"
FORMATTER = Formatter()


@pytest.fixture(scope="module")
def source_messages() -> set[str]:
    messages = set()
    for path in SOURCE_ROOT.rglob("*.py"):
        source = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        for node in ast.walk(source):
            if not isinstance(node, ast.Call):
                continue
            if not isinstance(node.func, ast.Name) or node.func.id != "tr":
                continue
            message = node.args[0] if node.args else next(
                (keyword.value for keyword in node.keywords if keyword.arg == "message"), None
            )
            if isinstance(message, ast.Constant) and isinstance(message.value, str):
                messages.add(message.value)
    return messages


def _placeholders(message: str) -> Counter[tuple[str, str, str | None]]:
    return Counter(
        (field, spec, conversion)
        for _, field, spec, conversion in FORMATTER.parse(message)
        if field is not None
    )


def test_registered_languages_have_catalogs() -> None:
    assert _CATALOGS.keys() == SUPPORTED_LANGUAGES.keys()


def test_translation_catalog_parity(source_messages: set[str]) -> None:
    for language in SUPPORTED_LANGUAGES:
        if language != "en":
            _check_catalog(language, source_messages)


def _check_catalog(language: str, source_messages: set[str]) -> None:
    catalog = _CATALOGS[language]
    # The German catalog also contains messages passed through variables in the UI.
    required_messages = source_messages | _CATALOGS["de"].keys()
    missing = required_messages - catalog.keys()
    assert not missing, f"{language} is missing translations: {sorted(missing)!r}"

    for message, translation in catalog.items():
        assert translation.strip(), f"{language}: empty translation for {message!r}"
        assert _placeholders(translation) == _placeholders(message), (
            f"{language}: different format placeholders for {message!r}"
        )
        assert Counter(re.findall(r"&&|&", translation)) == Counter(re.findall(r"&&|&", message)), (
            f"{language}: different Qt ampersands for {message!r}"
        )
