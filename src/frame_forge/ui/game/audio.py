"""Capture-card playback controls on the Video Input page."""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QLabel

from frame_forge.game.audio import AudioSource
from frame_forge.game.settings import GameSettings
from frame_forge.ui.widgets import ForgeCard, ForgeChoiceRow, ForgeSliderRow, ForgeToggle


class CaptureAudioCard(ForgeCard):
    changed = Signal(dict)

    def __init__(self, settings: GameSettings) -> None:
        super().__init__("game_capture_audio", "Capture Audio", active=settings.audio_enabled)
        self.active_changed.connect(lambda enabled: self.changed.emit({"audio_enabled": enabled}))
        self.source = ForgeChoiceRow("Audio source")
        self.source.value_changed.connect(lambda name: self.changed.emit({"audio_source": name}))
        self.volume = ForgeSliderRow(
            "Volume", 0, 100, settings.audio_volume, formatter=lambda value: f"{value}%",
        )
        self.volume.value_changed.connect(lambda volume: self.changed.emit({"audio_volume": volume}))
        self.mute = ForgeToggle("Mute", active=settings.audio_muted)
        self.mute.active_changed.connect(lambda muted: self.changed.emit({"audio_muted": muted}))
        self.status = QLabel("Audio off")
        self.status.setWordWrap(True)
        for widget in (self.source, self.volume, self.mute, self.status):
            self.add_widget(widget)
        self._choices = None
        self.set_expanded(True)

    def present(self, sources: tuple[AudioSource, ...], status: str, selected: str) -> None:
        choices = [("Auto-match video device", ""), *((source.label, source.name) for source in sources)]
        if selected and all(name != selected for _, name in choices):
            choices.append((f"Unavailable · {selected}", selected))
        if choices != self._choices:
            self.source.set_choices(choices)
            self._choices = choices
        if self.source.get_value() != selected:
            self.source.set_value(selected)
        if self.status.text() != status:
            self.status.setText(status)
