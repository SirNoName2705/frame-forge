"""Eye Contact settings including the live microphone gate."""

from PySide6.QtWidgets import QLabel

from frame_forge.ui.cards.base import EffectCard
from frame_forge.ui.i18n import tr
from frame_forge.ui.widgets import apply_feature_availability


class EyeContactCard(EffectCard):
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
        self.multi_person = self.toggle("eye_contact_multi_person", tr("Multi-person mode"))
        self.multi_person.set_backend_wired(True)
        self.sensitivity = self.slider(
            "eye_size_sensitivity", tr("Eye region sensitivity"), 2, 6, advanced=True
        )
        self.sensitivity.set_backend_wired(True)
        gate = self.toggle(
            "eye_contact_mic_gate", tr("Only while I am speaking (Mic Gate)"), advanced=True
        )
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
            self.multi_person,
            self.sensitivity,
            gate,
            self.mic_level,
            threshold,
            hold,
            ramp,
        )

    def set_runtime(self, available: bool, debug: bool) -> None:
        self.set_toggle_available(available, debug=debug)
        for widget in self._live_controls:
            apply_feature_availability(widget, available=available, show_unavailable_debug=debug)

    def show_mic_level(self, db: float, speaking: bool) -> None:
        state = tr("SPEAKING") if speaking else tr("quiet")
        self.mic_level.setText(f"{db:.1f} dB · {state}")
