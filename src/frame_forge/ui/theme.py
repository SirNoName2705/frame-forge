"""Desktop color scheme selection for Qt Widgets."""

import os
from pathlib import Path

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

THEME_MODES = ("forge", "auto", "light", "dark")
DEFAULT_THEME = "forge"
_CHECKMARK_PATH = Path(__file__).resolve().parents[1] / "assets" / "checkbox-check.svg"

_WIDGET_STYLE = """
QTabBar[forgeCompactTabs="true"]::tab {
    background: palette(alternate-base);
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 5px 2px;
}
QTabBar#forgeModelTabs::tab { font-size: 11px; padding: 5px 3px; }
QTabBar[forgeCompactTabs="true"]::tab:hover,
QTabBar[forgeCompactTabs="true"]::tab:selected {
    background: palette(button);
}
QTabBar[forgeCompactTabs="true"]::tab:selected { border-bottom-color: palette(highlight); }
QTabBar[forgeCompactTabs="true"]::tab:focus { border-color: palette(highlight); }
*[forgeUnwired="true"] { border: 1px solid #D946EF; border-radius: 4px; }
QToolButton[forgeCardHeader="true"] {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 2px;
}
QToolButton[forgeCardHeader="true"]:hover { background: palette(alternate-base); }
QToolButton[forgeCardHeader="true"]:focus { border-color: palette(mid); }
QFrame#forgeEffectSectionRule {
    background: palette(mid);
    border: none;
}
"""

_FORGE_STYLE = """
QFrame#forgeMasterBar {
    background: #1C1D22;
    border-top: 1px solid #393D45;
}
QLabel#forgeBrand { font-weight: bold; }
QPushButton#forgeActivateCamera {
    background: #C94C12;
    border: 1px solid #EA580C;
    border-radius: 4px;
    color: #FFFFFF;
    font-weight: bold;
    padding: 0 16px;
}
QPushButton#forgeActivateCamera:hover, QPushButton#forgeActivateCamera:focus { background: #9D3609; }
QPushButton#forgeActivateCamera:checked {
    background: #EA580C;
    border-color: #F97316;
    color: #141518;
}
QPushButton#forgeActivateCamera:checked:hover,
QPushButton#forgeActivateCamera:checked:focus { background: #F97316; }
QComboBox#forgePreviewMode {
    background: #1C1D22;
    border: 1px solid #545864;
    border-radius: 4px;
    padding: 4px 8px;
}
QTabWidget#forgeNavigation QTabBar::tab:selected {
    border-bottom-color: #EA580C;
}
QFrame[forgeCard="true"] {
    background: #191A1E;
    border: 1px solid #2F333B;
    border-radius: 8px;
}
QFrame[forgeCard="true"][forgeUnwired="true"] { border-color: #D946EF; }
QFrame#forgeEffectSectionRule { background: #2F333B; }
QLabel#forgeEffectSection { color: #AEB4BF; }
QSlider[forgeSlider="true"]::groove:horizontal {
    background: #30343B;
    height: 4px;
    border-radius: 2px;
}
QSlider[forgeSlider="true"]::sub-page:horizontal {
    background: #EA580C;
    border-radius: 2px;
}
QSlider[forgeSlider="true"]::sub-page:horizontal:disabled { background: #535862; }
QSlider[forgeSlider="true"]::handle:horizontal {
    background: #B5BAC4;
    border: 1px solid #666C76;
    border-radius: 4px;
    width: 8px;
    margin: -3px 0;
}
QSlider[forgeSlider="true"]::handle:horizontal:focus { border-color: #FFAD85; }
QSlider[forgeSlider="true"]::handle:horizontal:disabled { background: #666C76; }
QCheckBox::indicator {
    width: 14px;
    height: 14px;
    border: 1px solid #7D8592;
    border-radius: 3px;
    background: #141518;
}
QCheckBox::indicator:checked { background: #EA580C; border-color: #EA580C; }
QCheckBox::indicator:focus { border-color: #FFAD85; }
QCheckBox::indicator:disabled { border-color: #545864; }
QCheckBox::indicator:checked:disabled { background: #7D8592; }
""" f"""
QCheckBox::indicator:checked {{ image: url("{_CHECKMARK_PATH.as_posix()}"); }}
"""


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
    stylesheet = _WIDGET_STYLE
    if mode == "forge":
        stylesheet += _FORGE_STYLE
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
            if app.styleSheet() != stylesheet:
                app.setStyleSheet(stylesheet)
            return
        dark = window.lightness() < 128
    elif mode == "forge":
        dark = True
        window = QColor("#141518")
    else:
        dark = mode == "dark"
        window = QColor("#202326" if dark else "#eff0f1")

    # The generic Linux platform plugin can ignore setColorScheme().
    if app.property("frameForgePlatformStyle") is None:
        app.setProperty("frameForgePlatformStyle", app.style().name())
    if app.style().name() != "fusion":
        app.setStyle("Fusion")
    palette = QPalette(window)
    role = QPalette.ColorRole
    accent = QColor("#3daee9" if dark else "#1769a0")
    base = QColor("#181b1e" if dark else "#ffffff")
    if mode == "forge":
        accent = QColor("#EA580C")
        base = QColor("#1C1D22")
        palette.setColor(role.Button, base)
    palette.setColor(role.Accent, accent)
    palette.setColor(role.Highlight, accent)
    palette.setColor(role.HighlightedText, QColor("#101316" if dark else "#ffffff"))
    palette.setColor(role.Link, accent)
    palette.setColor(role.Base, base)
    for text_role in (role.WindowText, role.Text, role.ButtonText):
        palette.setColor(QPalette.ColorGroup.Disabled, text_role, QColor("#92969a" if dark else "#72767a"))
    app.setPalette(palette)
    if app.styleSheet() != stylesheet:
        app.setStyleSheet(stylesheet)
