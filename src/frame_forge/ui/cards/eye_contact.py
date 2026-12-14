"""Eye Contact settings including the live microphone gate."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel, QPushButton

from frame_forge.devices.audio_hooks import clean_pipewire_device_label
from frame_forge.presets import EffectsSettings
from frame_forge.ui.cards.base import EffectCard
from frame_forge.ui.i18n import UiText, tr
from frame_forge.ui.widgets import (
    ForgeChoiceRow,
    ForgeSliderRow,
    ForgeToggle,
    apply_feature_availability,
)


class EyeContactCard(EffectCard):
    mic_refresh_requested = Signal()

    def __init__(self) -> None:
        super().__init__(
            "eye_contact",
            tr("Eye Contact"),
            "eye_contact_enabled",
            advanced_title=tr("Advanced / Mic Gate"),
        )
        self.strength = self.slider(
            "eye_contact_alpha", tr("Eye Contact strength"), 0, 100, factor=100, suffix="%"
        )
        self.lookaway = self.toggle("eye_contact_lookaway", tr("Allow natural lookaway"))
        self.multi_person = ForgeToggle(tr("Multi-person mode"), backend_wired=False)
        self.add_widget(self.multi_person)
        self.sensitivity = ForgeSliderRow(
            tr("Eye region sensitivity"), 2, 6, 3, backend_wired=False
        )
        self.add_advanced_widget(self.sensitivity)
        gate = self.toggle(
            "eye_contact_mic_gate", tr("Only while I am speaking (Mic Gate)"), advanced=True
        )
        self.mic_source = ForgeChoiceRow(tr("Mic Gate device"))
        self.mic_source.value_changed.connect(
            lambda value: self.changed.emit({"eye_contact_mic_source": str(value or "")})
        )
        refresh = QPushButton("↻")
        refresh.setToolTip(tr("Refresh PipeWire microphones"))
        refresh.clicked.connect(self.mic_refresh_requested)
        self.mic_source.add_button(refresh)
        self.add_advanced_widget(self.mic_source)
        self.mic_level = QLabel(tr("Mic: —"))
        self.add_advanced_widget(self.mic_level)
        threshold = self.slider(
            "eye_contact_mic_threshold_db",
            tr("Mic threshold"),
            -70,
            -10,
            suffix=" dB",
            advanced=True,
        )
        hold = self.slider(
            "eye_contact_mic_hold_ms", tr("Speaking hold"), 0, 10000, suffix=" ms", advanced=True
        )
        ramp = self.slider(
            "eye_contact_mic_ramp_ms", tr("Alpha ramp"), 0, 2000, suffix=" ms", advanced=True
        )
        self._live_controls = (
            self.strength,
            self.lookaway,
            gate,
            self.mic_source,
            self.mic_level,
            threshold,
            hold,
            ramp,
        )
        self._mic_choices: list[tuple[UiText, str]] = [(tr("System Default Microphone"), "")]
        self._sensitivity_preset: int | None = None

    def sync(self, settings: EffectsSettings) -> None:
        super().sync(settings)
        self._sync_mics(settings.eye_contact_mic_source)
        if self._sensitivity_preset != settings.eye_size_sensitivity:
            self._sensitivity_preset = settings.eye_size_sensitivity
            self.sensitivity.set_value(settings.eye_size_sensitivity)

    def reset_preview(self) -> None:
        self._sensitivity_preset = None
        self.multi_person.set_active(False)

    def set_mic_sources(self, sources) -> None:
        self._mic_choices = [(tr("System Default Microphone"), "")]
        for node in sources:
            suffix = tr(" (default)") if node.is_default else ""
            self._mic_choices.append((UiText(f"{node.name}{suffix}"), node.name))
        self._sync_mics(self._settings.eye_contact_mic_source)

    def _sync_mics(self, selected: str) -> None:
        target = clean_pipewire_device_label(selected)
        choices = self._mic_choices.copy()
        match = next((name for _, name in choices if name.casefold() == target.casefold()), None)
        if match is None:
            match = target
            choices.append((UiText(target), target))
        self.mic_source.set_choices(choices)
        self.mic_source.set_value(match)

    def set_runtime(self, available: bool, debug: bool) -> None:
        self.set_toggle_available(available, debug=debug)
        for widget in self._live_controls:
            apply_feature_availability(widget, available=available, show_unavailable_debug=debug)

    def show_mic_level(self, db: float, speaking: bool) -> None:
        state = tr("SPEAKING") if speaking else tr("quiet")
        self.mic_level.setText(f"{db:.1f} dB · {state}")
