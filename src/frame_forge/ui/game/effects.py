"""Game Forge's configurable VSR effect card."""

from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QCheckBox, QFormLayout, QSpinBox, QWidget

from frame_forge.game.settings import MAX_TARGET, MIN_TARGET, PROFILES, GameSettings
from frame_forge.presets import EffectsSettings
from frame_forge.ui.cards.base import EffectCard
from frame_forge.ui.widgets import ForgeChoiceRow


class GameSuperResolutionCard(EffectCard):
    def __init__(self, settings: GameSettings) -> None:
        super().__init__("game_super_resolution", "Super Resolution", "vsr_enabled")
        self.profile = ForgeChoiceRow("Profile", [(profile, profile) for profile in PROFILES])
        self.profile.value_changed.connect(self._profile_changed)
        self.add_widget(self.profile)
        self.quality = ForgeChoiceRow("Quality")
        self.quality.value_changed.connect(lambda quality: self.changed.emit({"vsr_quality": quality}))
        self.add_widget(self.quality)
        self.strength = self.slider("vsr_strength", "Strength", 0, 100, factor=100, suffix="%")

        resolution = QWidget()
        form = QFormLayout(resolution)
        form.setContentsMargins(0, 0, 0, 0)
        self.target_width, self.target_height = QSpinBox(), QSpinBox()
        for name, box, value in (
            ("Width", self.target_width, settings.width), ("Height", self.target_height, settings.height)
        ):
            box.setRange(MIN_TARGET, MAX_TARGET)
            box.setKeyboardTracking(False)
            box.setValue(value)
            form.addRow(name, box)
            box.valueChanged.connect(lambda _, box=box: self._resize_target(box))
        self.lock = QCheckBox("Lock aspect ratio")
        self.lock.setChecked(settings.lock_aspect)
        self._ratio = settings.width / settings.height
        self.lock.toggled.connect(self._set_lock)
        form.addRow(self.lock)
        self.add_widget(resolution)
        self.sync(EffectsSettings(vsr_enabled=settings.vsr_enabled, vsr_strength=settings.vsr_strength))
        profile = next(profile for profile, levels in PROFILES.items() if settings.vsr_quality in levels)
        self.profile.set_value(profile)
        self._show_profile(profile, settings.vsr_quality)
        self.set_expanded(True)

    def _profile_changed(self, profile: str) -> None:
        quality = PROFILES[profile][0]
        self._show_profile(profile, quality)
        self.changed.emit({"vsr_quality": quality})

    def _show_profile(self, profile: str, selected: int) -> None:
        self.quality.set_choices([(str(level), level) for level in PROFILES[profile]])
        self.quality.set_value(selected)
        self.strength.setEnabled(profile != "Bicubic")

    def _set_lock(self, enabled: bool) -> None:
        if enabled:
            self._ratio = self.target_width.value() / self.target_height.value()
        self.changed.emit({"lock_aspect": enabled})

    def _resize_target(self, changed: QSpinBox) -> None:
        if self.lock.isChecked():
            is_width = changed is self.target_width
            other = self.target_height if is_width else self.target_width
            factor = 1 / self._ratio if is_width else self._ratio
            with QSignalBlocker(other), QSignalBlocker(changed):
                other.setValue(round(changed.value() * factor))
                changed.setValue(round(other.value() / factor))
        self.changed.emit({"width": self.target_width.value(), "height": self.target_height.value()})
