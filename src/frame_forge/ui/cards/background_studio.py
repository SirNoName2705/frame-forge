"""Background Studio with live modes and interactive previews of future modes."""

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QPushButton

from frame_forge.config import AppPaths
from frame_forge.presets import BLUR_MODE_CHOICES, EffectsSettings
from frame_forge.ui.cards.assets import installed_hdr_choices, open_folder
from frame_forge.ui.cards.base import EffectCard, EffectOption
from frame_forge.ui.i18n import UiText, tr
from frame_forge.ui.widgets import (
    AssetPickerRow,
    ForgeCard,
    ForgeChoiceRow,
    ForgeSliderRow,
    ForgeToggle,
)

_FUTURE_MODES = ("chroma", "custom", "hdri")


class BackgroundStudioCard(EffectCard):
    def __init__(self, paths: AppPaths) -> None:
        super().__init__("background_studio", tr("Background Studio"), "blur_enabled")
        self._paths = paths
        self._preview_mode: str | None = None
        self._preview_active = False
        self._available = False
        self._debug = False
        self.mode = ForgeChoiceRow(tr("Background mode"))
        self.mode.value_changed.connect(self._mode_changed)
        self.add_widget(self.mode)
        self.blur = self.slider(
            "blur_strength", tr("Blur strength"), 0, 100, factor=100, suffix="%"
        )
        self.darkness = self.slider(
            "studio_dim_darkness", tr("Dim darkness"), 0, 85, factor=100, suffix="%"
        )

        self.color = ForgeChoiceRow(
            tr("Chroma color"),
            [(tr("Green"), "#00FF00"), (tr("Blue"), "#0000FF"), (tr("Custom…"), "custom")],
            backend_wired=False,
        )
        self._custom_color = QColor("#00FF00")
        self._color_button = QPushButton(self._custom_color.name().upper())
        self._color_button.clicked.connect(self._choose_color)
        self.color.add_button(self._color_button)
        self.color.value_changed.connect(
            lambda value: self._color_button.setVisible(value == "custom")
        )
        self._color_button.hide()
        self.add_widget(self.color)

        self.media = AssetPickerRow(tr("Image / Video"), backend_wired=False)
        self.media.refresh_requested.connect(self._refresh_media)
        self.media.open_folder_requested.connect(
            lambda: open_folder(paths.local_dir / "environments")
        )
        self.add_widget(self.media)
        self.hdri = AssetPickerRow(tr("Environment HDRI"), backend_wired=False)
        self.hdri.refresh_requested.connect(self._refresh_hdri)
        self.hdri.open_folder_requested.connect(lambda: open_folder(paths.hdr_dir))
        self.same_hdri = ForgeToggle(
            tr("Use same HDRI as Relighting"), active=True, backend_wired=False
        )
        self.same_hdri.active_changed.connect(lambda same: self.hdri.setEnabled(not same))
        self.hdri.setEnabled(False)
        self.bg_gain = ForgeSliderRow(
            tr("Background brightness (BgGain)"),
            50,
            200,
            100,
            formatter=lambda value: f"{value}%",
            backend_wired=False,
        )
        self.fov = ForgeSliderRow(
            tr("Camera FOV"),
            35,
            90,
            60,
            formatter=lambda value: f"{value}°",
            backend_wired=False,
        )
        self.preview_blur = ForgeSliderRow(
            tr("Blur strength"),
            0,
            100,
            65,
            formatter=lambda value: f"{value}%",
            backend_wired=False,
        )
        self.preview_dim = ForgeSliderRow(
            tr("Dim darkness"),
            0,
            85,
            45,
            formatter=lambda value: f"{value}%",
            backend_wired=False,
        )
        for widget in (
            self.same_hdri,
            self.hdri,
            self.bg_gain,
            self.fov,
            self.preview_blur,
            self.preview_dim,
        ):
            self.add_widget(widget)

        mask = ForgeCard(
            "background_mask", tr("Mask Settings"), toggleable=False, backend_wired=False
        )
        mask.set_expanded(False)
        mask.add_widget(ForgeToggle(tr("Hide office chair"), active=True, backend_wired=False))
        mask.add_widget(
            ForgeChoiceRow(
                tr("Mask precision"),
                [(tr("Quality"), "quality"), (tr("Performance"), "performance")],
                backend_wired=False,
            )
        )
        self.add_widget(mask)
        self._refresh_options()

    def _choose_color(self) -> None:
        color = QColorDialog.getColor(self._custom_color, self, tr("Chroma color"))
        if color.isValid():
            self._custom_color = color
            self._color_button.setText(color.name().upper())

    def _refresh_media(self) -> None:
        media_dir = self._paths.local_dir / "environments"
        extensions = {".png", ".jpg", ".jpeg", ".webp", ".mp4", ".webm"}
        self.media.set_choices(
            (UiText(path.name), path)
            for path in sorted(media_dir.glob("*"))
            if path.is_file() and path.suffix.lower() in extensions
        )

    def _refresh_hdri(self) -> None:
        self.hdri.set_choices(installed_hdr_choices(self._paths))

    def _mode_changed(self, mode: str) -> None:
        if mode in _FUTURE_MODES:
            self._preview_mode = mode
            if mode == "custom":
                self._refresh_media()
            elif mode == "hdri":
                self._refresh_hdri()
        elif mode is not None:
            self._preview_mode = None
            if mode != self._settings.blur_mode:
                self.changed.emit({"blur_mode": mode})
        self._refresh_options()
        self.set_expanded(True)

    def _change_active(self, active: bool) -> None:
        if self._preview_mode is None:
            super()._change_active(active)
        else:
            self._preview_active = active

    def sync(self, settings: EffectsSettings) -> None:
        self._settings = settings
        self._sync_controls(settings)
        self._refresh_options()

    def reset_preview_mode(self) -> None:
        self._preview_mode = None
        self._preview_active = False

    def set_runtime(self, available: bool, debug: bool) -> None:
        self._available, self._debug = available, debug
        self._refresh_options()

    def _refresh_options(self) -> None:
        mode = self._preview_mode or self._settings.blur_mode
        self.show_options(
            self.mode,
            [
                *(
                    EffectOption(tr(label), slug, available=self._available)
                    for slug, label in BLUR_MODE_CHOICES
                ),
                EffectOption(tr("Chroma Key (Green Screen)"), "chroma", wired=False),
                EffectOption(tr("Custom Image / Video"), "custom", wired=False),
                EffectOption(tr("3D Projected HDRI"), "hdri", wired=False),
            ],
            mode,
            self._debug,
        )
        previewing = self._preview_mode is not None
        self.set_toggle_backend_wired(not previewing)
        self.set_toggle_available(previewing or self._available, debug=self._debug)
        self.set_active(self._preview_active if previewing else self._settings.blur_enabled)
        for widget, visible, enabled in (
            (self.blur, not previewing and (self._available or self._debug), self._available),
            (
                self.darkness,
                mode == "studio_dim" and (self._available or self._debug),
                self._available,
            ),
        ):
            widget.setVisible(visible)
            widget.setEnabled(enabled)
        self.color.setVisible(mode == "chroma")
        self.media.setVisible(mode == "custom")
        for widget in (self.same_hdri, self.hdri, self.bg_gain, self.fov):
            widget.setVisible(mode == "hdri")
        self.preview_blur.setVisible(mode in ("custom", "hdri"))
        self.preview_dim.setVisible(mode in ("custom", "hdri"))
