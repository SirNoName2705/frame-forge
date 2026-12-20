"""Preset binding shared by the live effect cards."""

from collections.abc import Iterable
from dataclasses import dataclass

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from frame_forge.presets import EffectsSettings
from frame_forge.ui.i18n import UiText, tr
from frame_forge.ui.widgets import ForgeCard, ForgeChoiceRow, ForgeSliderRow, ForgeToggle


@dataclass(frozen=True)
class EffectOption:
    label: UiText
    value: object
    wired: bool = True
    available: bool = True


def qualities(levels: Iterable[int]) -> list[tuple[UiText, int]]:
    return list(zip((tr("Low"), tr("Medium"), tr("High"), tr("Ultra")), levels, strict=True))


class EffectCard(ForgeCard):
    changed = Signal(dict)

    def __init__(
        self,
        card_id: str,
        title: UiText,
        enabled_field: str,
        *,
        advanced_title: UiText | None = None,
    ) -> None:
        super().__init__(card_id, title, advanced_title=advanced_title)
        self._settings = EffectsSettings()
        self._enabled_field = enabled_field
        self._bindings = []
        self._runtime_note: QLabel | None = None
        self.active_changed.connect(self._change_active)

    def _change_active(self, active: bool) -> None:
        self.changed.emit({self._enabled_field: active})

    def add_control(self, control: QWidget, *, advanced: bool = False) -> None:
        if advanced:
            self.add_advanced_widget(control)
        else:
            self.add_widget(control)

    def slider(
        self,
        field: str,
        label: UiText,
        low: int,
        high: int,
        *,
        factor: int = 1,
        suffix: str = "",
        advanced: bool = False,
        row_layout: QHBoxLayout | None = None,
    ) -> ForgeSliderRow:
        initial = round(getattr(self._settings, field) * factor)
        row = ForgeSliderRow(label, low, high, initial, formatter=lambda value: f"{value}{suffix}")
        row.value_changed.connect(
            lambda value: self.changed.emit({field: value if factor == 1 else value / factor})
        )
        self._bindings.append((field, row.set_value, factor))
        if row_layout is None:
            self.add_control(row, advanced=advanced)
        else:
            row_layout.addWidget(row, 1)
        return row

    def choice(
        self,
        field: str,
        label: UiText,
        choices,
        *,
        advanced: bool = False,
        row_layout: QHBoxLayout | None = None,
    ) -> ForgeChoiceRow:
        row = ForgeChoiceRow(label, choices, stacked=row_layout is not None)
        row.value_changed.connect(lambda value: self.changed.emit({field: value}))
        self._bindings.append((field, row.set_value, None))
        if row_layout is None:
            self.add_control(row, advanced=advanced)
        else:
            row_layout.addWidget(row, 1)
        return row

    def toggle(self, field: str, label: UiText, *, advanced: bool = False) -> ForgeToggle:
        widget = ForgeToggle(label)
        widget.active_changed.connect(lambda active: self.changed.emit({field: active}))
        self._bindings.append((field, widget.set_active, None))
        self.add_control(widget, advanced=advanced)
        return widget

    def sync(self, settings: EffectsSettings) -> None:
        self._settings = settings
        self.set_active(getattr(settings, self._enabled_field))
        self._sync_controls(settings)

    def _sync_controls(self, settings: EffectsSettings) -> None:
        for field, setter, factor in self._bindings:
            value = getattr(settings, field)
            setter(value if factor is None else round(value * factor))

    def show_runtime_note(self, message: str) -> None:
        if self._runtime_note is None:
            self._runtime_note = QLabel()
            self._runtime_note.setWordWrap(True)
            self.add_widget(self._runtime_note)
        self._runtime_note.setText(message)
        self._runtime_note.setVisible(bool(message))

    @staticmethod
    def show_options(
        row: ForgeChoiceRow, options: Iterable[EffectOption], current: object, debug: bool
    ) -> None:
        row.set_feature_choices(
            [(option.label, option.value, option.wired, option.available) for option in options],
            current=current,
            show_unavailable_debug=debug,
        )
