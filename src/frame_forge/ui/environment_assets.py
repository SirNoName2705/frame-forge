"""Local media discovery and folder actions for the environment controls."""

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

from frame_forge.config import AppPaths
from frame_forge.environments import hdr_library_dirs
from frame_forge.presets import RELIGHT_HDR_CHOICES, list_installed_relight_hdrs
from frame_forge.ui.i18n import UiText, tr


def open_folder(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(directory)))


def installed_hdr_choices(paths: AppPaths) -> list[tuple[UiText, str]]:
    choices = list_installed_relight_hdrs(*hdr_library_dirs(paths.environments_dir, paths.nvidia_dir))
    return [
        (tr(label) if slug in RELIGHT_HDR_CHOICES else UiText(label), slug)
        for slug, (label, _) in choices.items()
    ]
