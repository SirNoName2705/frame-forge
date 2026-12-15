"""Preset-bound controls for the five Background Studio modes."""

from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QPushButton

from frame_forge.config import AppPaths
from frame_forge.environments import list_environment_files
from frame_forge.presets import (
    BLUR_MODE_CHOICES,
    DEFAULT_CHROMA_COLOR,
    MEDIA_BACKGROUND_MODES,
    EffectsSettings,
)
from frame_forge.ui.cards.base import EffectCard, EffectOption
from frame_forge.ui.environment_assets import installed_hdr_choices, open_folder
from frame_forge.ui.i18n import UiText, tr
from frame_forge.ui.widgets import (
    AssetPickerRow,
    ForgeCard,
    ForgeChoiceRow,
    ForgeToggle,
)

_CHROMA_BLUE = "#0000FF"


class BackgroundStudioCard(EffectCard):
    def __init__(self, paths: AppPaths) -> None:
        super().__init__("background_studio", tr("Background Studio"), "blur_enabled")
        self._paths = paths
        self._available = False
        self._vfx_available = False
        self._projection_available = False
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
            [(tr("Green"), DEFAULT_CHROMA_COLOR), (tr("Blue"), _CHROMA_BLUE), (tr("Custom…"), "custom")],
        )
        self._custom_color = DEFAULT_CHROMA_COLOR
        self._color_button = QPushButton(self._custom_color)
        self._color_button.clicked.connect(self._choose_color)
        self.color.add_button(self._color_button)
        self.color.value_changed.connect(self._color_changed)
        self._color_button.hide()
        self.add_widget(self.color)

        self.media = AssetPickerRow(tr("Image / Video"), backend_wired=False)
        self.media.refresh_requested.connect(self._refresh_media)
        self.media.open_folder_requested.connect(lambda: open_folder(paths.environments_dir))
        self.media.value_changed.connect(lambda value: self.changed.emit({"background_asset": value or ""}))
        self.media.set_backend_wired(True)
        self.add_widget(self.media)

        self.same_hdri = ForgeToggle(tr("Use same HDRI as Relighting"), active=True, backend_wired=False)
        self.same_hdri.active_changed.connect(self._same_hdri_changed)
        self.same_hdri.set_backend_wired(True)
        self.add_widget(self.same_hdri)
        self.hdri = AssetPickerRow(tr("Environment HDRI"), backend_wired=False)
        self.hdri.refresh_requested.connect(self.refresh_hdri_assets)
        self.hdri.open_folder_requested.connect(lambda: open_folder(paths.environments_dir))
        self.hdri.value_changed.connect(lambda value: self.changed.emit({"background_hdri": value or ""}))
        self.hdri.set_backend_wired(True)
        self.add_widget(self.hdri)
        self.pan = self.slider("background_pan_deg", tr("Background angle (pan)"), -180, 180, suffix="°")
        self.bg_gain = self.slider(
            "background_gain", tr("Background brightness (BgGain)"), 50, 200, factor=100, suffix="%"
        )
        self.fov = self.slider("background_fov_deg", tr("Camera FOV"), 35, 90, suffix="°")

        self.mask = ForgeCard("background_mask", tr("Mask Settings"), toggleable=False)
        self.mask.set_expanded(False)
        self.hide_office_chair = ForgeToggle(tr("Hide office chair"), active=True)
        self.mask_precision = ForgeChoiceRow(
            tr("Mask precision"),
            [(tr("Quality"), "quality"), (tr("Performance"), "performance")],
        )
        self.hide_office_chair.active_changed.connect(
            lambda active: self.changed.emit({"hide_office_chair": active})
        )
        self.mask_precision.value_changed.connect(
            lambda value: self.changed.emit({"mask_precision": value})
        )
        self.mask.add_widget(self.hide_office_chair)
        self.mask.add_widget(self.mask_precision)
        self.add_widget(self.mask)
        self._refresh_media()
        self.refresh_hdri_assets()
        self._refresh_options()

    def _color_changed(self, value: str) -> None:
        custom = value == "custom"
        self._color_button.setVisible(custom)
        self.changed.emit({"chroma_color": self._custom_color if custom else value})

    def _choose_color(self) -> None:
        color = QColorDialog.getColor(QColor(self._custom_color), self, tr("Chroma color"))
        if color.isValid():
            self._custom_color = color.name().upper()
            self._color_button.setText(self._custom_color)
            self.changed.emit({"chroma_color": self._custom_color})

    def _refresh_media(self) -> None:
        files = list_environment_files(self._paths.environments_dir, hdr=False)
        choices = [(UiText(path.name), path.name) for path in files]
        self._refresh_assets(self.media, self._settings.background_asset, choices)

    def refresh_hdri_assets(self) -> None:
        self._refresh_assets(self.hdri, self._settings.background_hdri, installed_hdr_choices(self._paths))

    def _refresh_assets(self, picker: AssetPickerRow, selected: str, choices: list[tuple[UiText, str]]) -> None:
        if selected and all(value != selected for _, value in choices):
            choices.insert(0, (tr("Missing: {filename}").format(filename=selected), selected))
        if not selected:
            choices.insert(0, (tr("Select a file"), ""))
        picker.set_choices(choices)
        picker.set_value(selected)

    def _mode_changed(self, mode: str | None) -> None:
        if mode is not None and mode != self._settings.blur_mode:
            self.changed.emit({"blur_mode": mode})
        self.set_expanded(True)

    def _same_hdri_changed(self, same: bool) -> None:
        self._set_independent_controls(same)
        self.changed.emit({"background_same_hdri": same})

    def _set_independent_controls(self, same: bool) -> None:
        self.hdri.setEnabled(not same and self._projection_available)
        self.pan.setEnabled(not same and self._projection_available)

    def sync(self, settings: EffectsSettings) -> None:
        previous = self._settings
        super().sync(settings)
        self.same_hdri.set_active(settings.background_same_hdri)
        if settings.blur_mode == "custom" and (
            settings.blur_mode != previous.blur_mode or settings.background_asset != previous.background_asset
        ):
            self._refresh_media()
        if settings.blur_mode == "hdri" and (
            settings.blur_mode != previous.blur_mode or settings.background_hdri != previous.background_hdri
        ):
            self.refresh_hdri_assets()
        self.hide_office_chair.set_active(settings.hide_office_chair)
        self.mask_precision.set_value(settings.mask_precision)
        value = settings.chroma_color
        if value not in (DEFAULT_CHROMA_COLOR, _CHROMA_BLUE) or (
            self.color.get_value() == "custom" and value == self._custom_color
        ):
            self._custom_color = value
            self._color_button.setText(value)
            value = "custom"
        self.color.set_value(value)
        self._color_button.setVisible(value == "custom")
        self._refresh_options()

    def set_runtime(
        self, available: bool, debug: bool, *, vfx_available: bool = False,
        projection_available: bool = False, fallback: str | None = None,
    ) -> None:
        notes = {
            "media_unavailable": tr("Background media is unavailable. Using Bokeh Blur."),
            "projection_unavailable": tr("HDRI projection is unavailable. Using Bokeh Blur."),
            "full_frame_blur": tr("Background replacement is unavailable. Blurring the whole frame."),
        }
        self.show_runtime_note(notes.get(fallback, ""))
        # A note change alone must not replace the items in an open mode menu.
        availability = (available, debug, vfx_available, projection_available)
        if availability == (self._available, self._debug, self._vfx_available, self._projection_available):
            return
        self._available, self._debug, self._vfx_available, self._projection_available = availability
        self._refresh_options()

    def _refresh_options(self) -> None:
        mode = self._settings.blur_mode
        self.show_options(
            self.mode,
            [
                EffectOption(tr(label), slug, available=self._projection_available if slug == "hdri" else self._available)
                for slug, label in BLUR_MODE_CHOICES
            ],
            mode,
            self._debug,
        )
        can_disable_fallback = self._settings.blur_enabled and mode in MEDIA_BACKGROUND_MODES
        self.set_toggle_available(self._available or can_disable_fallback, debug=self._debug)
        self.set_active(self._settings.blur_enabled)
        visible = self._available or self._debug
        self.blur.setVisible(mode != "chroma" and visible)
        self.darkness.setVisible((mode == "studio_dim" or mode in MEDIA_BACKGROUND_MODES) and visible)
        self.color.setVisible(mode == "chroma" and visible)
        for widget in (self.blur, self.darkness, self.color, self.media):
            widget.setEnabled(self._available)
        self.mask.setVisible(self._vfx_available)
        self.media.setVisible(mode == "custom" and visible)
        for widget in (self.same_hdri, self.hdri, self.pan, self.bg_gain, self.fov):
            widget.setVisible(mode == "hdri" and visible)
            widget.setEnabled(self._projection_available)
        self._set_independent_controls(self._settings.background_same_hdri)
