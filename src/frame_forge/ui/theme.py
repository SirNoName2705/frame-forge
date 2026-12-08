"""Desktop color scheme selection for Qt Widgets."""

import os
from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication


def _kde_window_color() -> QColor | None:
    config = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    settings = QSettings(str(config / "kdeglobals"), QSettings.Format.IniFormat)
    rgb = settings.value("Colors:Window/BackgroundNormal")
    if isinstance(rgb, list) and len(rgb) == 3:
        try:
            channels = [int(value) for value in rgb]
        except (ValueError, TypeError):
            return None
        if all(0 <= value <= 255 for value in channels):
            return QColor(*channels)
    return None


def apply_theme(app: QApplication, mode: str) -> None:
    hints = app.styleHints()
    if mode == "auto":
        if hints.colorScheme() != Qt.ColorScheme.Unknown:
            window = None  # Qt already follows desktop color scheme changes.
        else:
            window = _kde_window_color()
        if window is None:
            platform_style = app.property("frameForgePlatformStyle")
            if platform_style is not None:
                app.setStyle(platform_style)
                app.setPalette(QPalette())
            return
        dark = window.lightness() < 128
    else:
        dark = mode == "dark"
        window = QColor("#202326" if dark else "#eff0f1")

    # The generic Linux platform plugin can ignore setColorScheme().
    if app.property("frameForgePlatformStyle") is None:
        app.setProperty("frameForgePlatformStyle", app.style().name())
    app.setStyle("Fusion")
    palette = QPalette(window)
    role = QPalette.ColorRole
    accent = QColor("#3daee9" if dark else "#1769a0")
    palette.setColor(role.Accent, accent)
    palette.setColor(role.Highlight, accent)
    palette.setColor(role.HighlightedText, QColor("#101316" if dark else "#ffffff"))
    palette.setColor(role.Link, accent)
    palette.setColor(role.Base, QColor("#181b1e" if dark else "#ffffff"))
    for text_role in (role.WindowText, role.Text, role.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, text_role, QColor("#92969a" if dark else "#72767a"))
    app.setPalette(palette)
