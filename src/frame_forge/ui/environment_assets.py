"""Local media discovery and folder actions for the environment controls."""

from pathlib import Path

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices

from frame_forge.config import AppPaths
from frame_forge.environments import hdr_library_dirs, list_environment_files
from frame_forge.ui.i18n import UiText


def open_folder(directory: Path) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    QDesktopServices.openUrl(QUrl.fromLocalFile(str(directory)))


def installed_hdr_choices(paths: AppPaths) -> list[tuple[UiText, str]]:
    filenames = {
        path.name
        for directory in hdr_library_dirs(paths.environments_dir, paths.nvidia_dir)
        for path in list_environment_files(directory, hdr=True)
    }
    return [(UiText(filename), filename) for filename in sorted(filenames)]
