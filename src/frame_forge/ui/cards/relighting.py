"""Live lighting controls backed by locally installed HDRIs."""

from PySide6.QtWidgets import QPushButton

from frame_forge.config import AppPaths
from frame_forge.environments import hdr_library_dirs
from frame_forge.presets import EffectsSettings, list_installed_relight_hdrs
from frame_forge.ui.cards.base import EffectCard
from frame_forge.ui.environment_assets import installed_hdr_choices, open_folder
from frame_forge.ui.i18n import tr
from frame_forge.ui.widgets import AssetPickerRow


class RelightingCard(EffectCard):
    def __init__(self, paths: AppPaths) -> None:
        super().__init__("relighting", tr("AI Video Relighting"), "relight_enabled")
        self._paths = paths
        self.asset = AssetPickerRow(tr("Environment HDRI"))
        self.asset.refresh_requested.connect(self.refresh_assets)
        self.asset.open_folder_requested.connect(lambda: open_folder(paths.environments_dir))
        self.asset.value_changed.connect(lambda slug: self.changed.emit({"relight_hdr": slug}))
        self.add_widget(self.asset)
        self.slider("relight_alpha", tr("Relight mix"), 0, 100, factor=100, suffix="%")
        self.slider("relight_pan_deg", tr("Light angle (pan)"), -180, 180, suffix="°")
        self.slider("relight_brightness", tr("Subject brightness"), 50, 200, factor=100, suffix="%")
        reset = QPushButton(tr("Restore Defaults"))
        reset.clicked.connect(self._reset)
        self.add_widget(reset)
        self.refresh_assets()

    def refresh_assets(self) -> None:
        self._legacy_filenames = {
            slug: path.name
            for slug, (_, path) in list_installed_relight_hdrs(
                *hdr_library_dirs(self._paths.environments_dir, self._paths.nvidia_dir)
            ).items()
        }
        self.asset.set_choices(installed_hdr_choices(self._paths))
        self._sync_asset(self._settings.relight_hdr)

    def sync(self, settings: EffectsSettings) -> None:
        super().sync(settings)
        self._sync_asset(settings.relight_hdr)

    def _sync_asset(self, selection: str) -> None:
        self.asset.set_value(self._legacy_filenames.get(selection, selection))

    def _reset(self) -> None:
        defaults = EffectsSettings()
        self.changed.emit(
            {
                "relight_enabled": defaults.relight_enabled,
                "relight_alpha": defaults.relight_alpha,
                "relight_pan_deg": defaults.relight_pan_deg,
                "relight_brightness": defaults.relight_brightness,
                "relight_hdr": defaults.relight_hdr,
            }
        )
