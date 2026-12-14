"""Local media discovery and folder actions for the effect-card pickers."""

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

from frame_forge.config import AppPaths
from frame_forge.presets import RELIGHT_HDR_CHOICES, list_available_relight_hdrs
from frame_forge.ui.i18n import UiText, tr


def open_folder(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(directory)))


def installed_hdr_choices(paths: AppPaths) -> list[tuple[UiText, str]]:
    choices = {}
    for directory in (paths.vfxsdk_dir / "hdr", paths.hdr_dir):
        for slug, (label, filename) in list_available_relight_hdrs(directory).items():
            stem = filename.rpartition("_")[0]
            is_installed = (directory / filename).is_file()
            if slug in RELIGHT_HDR_CHOICES:
                is_installed |= any(directory.glob(f"{stem}_*.hdr"))
            if is_installed:
                choices[slug] = tr(label) if slug in RELIGHT_HDR_CHOICES else UiText(label)
    return [(label, slug) for slug, label in choices.items()]
