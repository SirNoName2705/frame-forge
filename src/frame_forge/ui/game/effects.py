"""Game Forge's configurable VSR effect card."""

from dataclasses import replace

import numpy as np
from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from frame_forge.game.chain import (
    DEFAULTS,
    MAX_TARGET,
    MIN_TARGET,
    PROFILES,
    SAME_SIZE_QUALITIES,
    TITLES,
    Stage,
    Validation,
)
from frame_forge.presets import EffectsSettings
from frame_forge.ui.cards.base import EffectCard, qualities
from frame_forge.ui.cards.frame_generation import FrameGenerationCard
from frame_forge.ui.cards.super_resolution import vsr_quality_choices
from frame_forge.ui.game.crop import GameCropCard
from frame_forge.ui.widgets import ForgeChoiceRow, ForgeSliderRow


class GameSuperResolutionCard(EffectCard):
    def __init__(self, stage: Stage) -> None:
        super().__init__("game_super_resolution", "Super Resolution", "vsr_enabled")
        settings = stage.values
        labels = {
            "Standard": "Standard AI", "High Bitrate": "High Bitrate AI",
            "Streaming": "AI Streaming Enhancer", "Bicubic": "Bicubic",
        }
        self.profile = ForgeChoiceRow("Profile", [(labels[profile], profile) for profile in PROFILES])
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
            ("Width", self.target_width, settings["width"]), ("Height", self.target_height, settings["height"])
        ):
            box.setRange(MIN_TARGET, MAX_TARGET)
            box.setKeyboardTracking(False)
            box.setValue(value)
            form.addRow(name, box)
            box.valueChanged.connect(lambda _, box=box: self._resize_target(box))
        self.lock = QCheckBox("Lock aspect ratio")
        self.lock.setChecked(settings["lock_aspect"])
        self._ratio = settings["width"] / settings["height"]
        self.lock.toggled.connect(self._set_lock)
        form.addRow(self.lock)
        self.add_widget(resolution)
        self.sync(EffectsSettings(vsr_enabled=stage.enabled, vsr_strength=settings["strength"]))
        profile = next(profile for profile, levels in PROFILES.items() if settings["quality"] in levels)
        self.profile.set_value(profile)
        self._show_profile(profile, settings["quality"])
        self.set_expanded(stage.enabled)

    def _profile_changed(self, profile: str) -> None:
        quality = PROFILES[profile][0]
        self._show_profile(profile, quality)
        self.changed.emit({"vsr_quality": quality})

    def _show_profile(self, profile: str, selected: int) -> None:
        adjustable = profile != "Bicubic"
        self.quality.setVisible(adjustable)
        if adjustable:
            self.quality.set_choices(vsr_quality_choices(PROFILES[profile]))
            self.quality.set_value(selected)
        else:
            self.quality.set_choices([])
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


def _slider(card: EffectCard, stage: Stage, name: str, label: str, low: int, high: int) -> None:
    factor = 100 if isinstance(DEFAULTS[stage.kind][name], float) else 1
    control = ForgeSliderRow(label, low, high, round(stage.values[name] * factor))
    control.value_changed.connect(
        lambda value: card.changed.emit({name: value / factor if factor == 100 else value})
    )
    card.add_widget(control)


def _effect_card(stage: Stage) -> EffectCard:
    kind = stage.kind
    if kind == "vsr":
        return GameSuperResolutionCard(stage)
    if kind == "crop":
        return GameCropCard(stage)
    if kind == "vfg":
        card = FrameGenerationCard()
        card.sync(EffectsSettings(frame_generation_enabled=stage.enabled, **stage.values))
    else:
        card = EffectCard(f"game_{kind}", TITLES[kind], "enabled")
        if kind == "deinterlace":
            for key, label, choices in (
                ("mode", "Mode", [("Frame (1×)", 0), ("Field (2×)", 1)]),
                ("field_order", "Field order", [("Top field first", 0), ("Bottom field first", 1)]),
            ):
                control = ForgeChoiceRow(label, choices)
                control.set_value(stage.values[key])
                control.value_changed.connect(lambda value, key=key: card.changed.emit({key: value}))
                card.add_widget(control)
        elif kind == "tune":
            for name in ("brightness", "contrast", "saturation"):
                _slider(card, stage, name, name.capitalize(), -100, 100)
            _slider(card, stage, "sharpen_amount", "Sharpness", 0, 100)
        else:
            quality = ForgeChoiceRow("Quality", qualities(SAME_SIZE_QUALITIES[kind]))
            quality.set_value(stage.values["quality"])
            quality.value_changed.connect(lambda value: card.changed.emit({"quality": value}))
            card.add_widget(quality)
            _slider(card, stage, "strength", "Strength", 0, 100)
        card.set_active(stage.enabled)
    card.set_expanded(stage.enabled)
    return card


class GameEffects(QWidget):
    changed = Signal(tuple)

    def __init__(self, stages: tuple[Stage, ...]) -> None:
        super().__init__()
        self.stages = stages
        self.cards = {}
        self._rows = {}
        self._unavailable = {}
        layout = QVBoxLayout(self)
        self._input = QLabel("Video Input")
        layout.addWidget(self._input)
        self._chain = QVBoxLayout()
        layout.addLayout(self._chain)
        self.add = QPushButton("+ Add Effect")
        self.add.setMenu(QMenu(self.add))
        self.add.menu().aboutToShow.connect(self._populate_menu)
        layout.addWidget(self.add)
        self._output = QLabel("Live Output")
        layout.addWidget(self._output)
        self.validation = QLabel()
        self.validation.setWordWrap(True)
        layout.addWidget(self.validation)
        layout.addStretch()
        for stage in stages:
            self._create_card(stage)
        self._arrange()

    def present_crop_input(self, frame: np.ndarray | None) -> None:
        crop = self.cards.get("crop")
        if crop is not None:
            crop.present_input(frame)

    def set_availability(self, unavailable: dict[str, str]) -> None:
        self._unavailable = unavailable
        for kind, card in self.cards.items():
            card.show_runtime_note(unavailable.get(kind, ""))

    def show_validation(self, result: Validation, source: tuple[int, int] | None) -> None:
        self.validation.setText(f"{result.state} · {result.message}" if result.message else result.state)
        self._input.setText("Video Input" + (f" · {source[0]}×{source[1]}" if source else ""))
        target = result.sizes[-1].target if result.sizes else source
        if result.state == "Error":
            target = None
        self._output.setText("Live Output" + (f" · {target[0]}×{target[1]}" if target else ""))
        sizes = {size.stage.kind: size for size in result.sizes}
        for kind, (_, _, _, label) in self._rows.items():
            size = sizes.get(kind)
            if size is not None and size.source and size.target:
                label.setText(f"{size.source[0]}×{size.source[1]} → {size.target[0]}×{size.target[1]}")
            else:
                label.clear()

    def _populate_menu(self) -> None:
        menu = self.add.menu()
        menu.clear()
        for kind, title in TITLES.items():
            added = kind in self.cards
            if added:
                title += " · Added"
            if kind in self._unavailable:
                title += " · " + self._unavailable[kind]
            action = menu.addAction(title)
            action.setEnabled(not added)
            action.triggered.connect(lambda _, kind=kind: self.add_stage(kind))

    def add_stage(self, kind: str) -> None:
        if kind in self.cards:
            return
        stage = Stage(kind, enabled=kind not in self._unavailable, params=DEFAULTS[kind].copy())
        self.stages += (stage,)
        self._create_card(stage)
        self._changed()

    def _create_card(self, stage: Stage) -> None:
        kind = stage.kind
        card = _effect_card(stage)
        card.changed.connect(lambda changes: self._edit(kind, changes))
        card.show_runtime_note(self._unavailable.get(kind, ""))
        row = QWidget()
        layout = QVBoxLayout(row)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(card)
        actions = QHBoxLayout()
        label = QLabel()
        actions.addWidget(label, 1)
        up = QPushButton("↑")
        up.setAccessibleName(f"Move {TITLES[kind]} up")
        up.clicked.connect(lambda: self.move_stage(kind, -1))
        down = QPushButton("↓")
        down.setAccessibleName(f"Move {TITLES[kind]} down")
        down.clicked.connect(lambda: self.move_stage(kind, 1))
        remove = QPushButton("Remove")
        remove.setAccessibleName(f"Remove {TITLES[kind]}")
        remove.clicked.connect(lambda: self.remove_stage(kind))
        for button in (up, down, remove):
            actions.addWidget(button)
        layout.addLayout(actions)
        self.cards[kind] = card
        self._rows[kind] = row, up, down, label

    def _edit(self, kind: str, changes: dict) -> None:
        translations = {
            "vsr_enabled": "enabled", "vsr_quality": "quality", "vsr_strength": "strength",
            "frame_generation_enabled": "enabled",
        }
        params = {translations.get(name, name): value for name, value in changes.items()}
        updated = []
        for stage in self.stages:
            if stage.kind == kind:
                enabled = params.pop("enabled", stage.enabled)
                stage = replace(stage, enabled=enabled, params=stage.values | params)
            updated.append(stage)
        self.stages = tuple(updated)
        self.changed.emit(self.stages)

    def remove_stage(self, kind: str) -> None:
        self.stages = tuple(stage for stage in self.stages if stage.kind != kind)
        row, _, _, _ = self._rows.pop(kind)
        self._chain.removeWidget(row)
        row.hide()
        row.deleteLater()
        del self.cards[kind]
        self._changed()

    def move_stage(self, kind: str, offset: int) -> None:
        stages = list(self.stages)
        index = next(i for i, stage in enumerate(stages) if stage.kind == kind)
        target = index + offset
        if 0 <= target < len(stages):
            stages.insert(target, stages.pop(index))
            self.stages = tuple(stages)
            self._changed()

    def _changed(self) -> None:
        self._arrange()
        self.changed.emit(self.stages)

    def _arrange(self) -> None:
        for index, stage in enumerate(self.stages):
            row, up, down, _ = self._rows[stage.kind]
            self._chain.removeWidget(row)
            self._chain.insertWidget(index, row)
            up.setEnabled(index > 0)
            down.setEnabled(index < len(self.stages) - 1)
