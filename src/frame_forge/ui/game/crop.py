"""Interactive editor for the margins at the input to the Game Pre-Crop stage."""

from time import monotonic

import numpy as np
from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QFormLayout, QLabel, QPushButton, QSpinBox, QWidget

from frame_forge.game.chain import DEFAULTS, MAX_TARGET, MIN_TARGET, Stage
from frame_forge.game.crop import black_borders
from frame_forge.presets import CropRect
from frame_forge.ui.cards.base import EffectCard
from frame_forge.ui.preview_widget import PreviewWidget


class GameCropCard(EffectCard):
    def __init__(self, stage: Stage) -> None:
        super().__init__("game_crop", "Pre-Crop", "enabled")
        self.preview = PreviewWidget(pixel_exact=True)
        self.preview.setAccessibleName("Uncropped Pre-Crop stage input")
        self.preview.crop_changed.connect(self._commit_rect)
        self.preview.crop_draft_changed.connect(lambda rect: self._sync_boxes(self._margins(rect)))
        self.add_widget(self.preview)
        help_label = QLabel(
            "Drag the outline or edit the pixels removed from each edge of the stage input. "
            "The shaded area is removed."
        )
        help_label.setWordWrap(True)
        self.add_widget(help_label)
        widget = QWidget()
        form = QFormLayout(widget)
        form.setContentsMargins(0, 0, 0, 0)
        self.margins = stage.values
        self.boxes = {}
        for margin, value in self.margins.items():
            box = QSpinBox()
            box.setRange(0, MAX_TARGET)
            box.setSuffix(" px")
            box.setKeyboardTracking(False)
            box.setValue(value)
            box.valueChanged.connect(lambda value, name=margin: self._commit({name: value}))
            form.addRow(margin.capitalize(), box)
            self.boxes[margin] = box
        self.add_widget(widget)
        self.detect = QPushButton("Find Black Borders")
        self.detect.setEnabled(False)
        self.detect.clicked.connect(self._detect_borders)
        self.add_widget(self.detect)
        reset = QPushButton("Reset Crop")
        reset.clicked.connect(lambda: self._commit(DEFAULTS["crop"]))
        self.add_widget(reset)
        self.status = QLabel()
        self.status.setWordWrap(True)
        self.add_widget(self.status)
        self._size = None
        self._last_frame = 0.0
        self.set_active(stage.enabled)
        self.set_expanded(stage.enabled)

    def present_input(self, frame: np.ndarray | None) -> None:
        if not self.preview.isVisible():
            frame = None
        if frame is self.preview.current_frame:
            return
        size = (frame.shape[1], frame.shape[0]) if frame is not None else None
        now = monotonic()
        if size == self._size and now - self._last_frame < 1 / 15:
            return
        self._last_frame = now
        if size != self._size:
            self.preview.set_frame(None)
            self._size = size
            self._sync_boxes(self.margins)
            self._sync_preview()
            self.detect.setEnabled(size is not None and min(size) >= MIN_TARGET)
        self.preview.set_frame(frame)

    def _sync_preview(self) -> None:
        if self._size is None:
            self.preview.set_source_message("Waiting for the Pre-Crop stage input…")
            return
        width, height = self._size
        left, top, right, bottom = (self.margins[edge] for edge in ("left", "top", "right", "bottom"))
        crop_width, crop_height = width - left - right, height - top - bottom
        valid = min(crop_width, crop_height) >= MIN_TARGET
        crop = CropRect(valid, left, top, crop_width, crop_height, lock_aspect=False)
        self.preview.set_source_message("")
        self.preview.set_crop(crop, min(self._size) >= MIN_TARGET)
        if valid:
            self.status.setText(f"Kept area · {crop_width}×{crop_height}")
        else:
            self.status.setText("The margins exceed the stage input. Drag a new outline or reset the crop.")

    def _margins(self, rect: CropRect) -> dict[str, int]:
        width, height = self._size
        return {
            "left": rect.x, "top": rect.y, "right": width - rect.x - rect.width, "bottom": height - rect.y - rect.height,
        }

    def _sync_boxes(self, values: dict[str, int]) -> None:
        for edge, value in values.items():
            with QSignalBlocker(self.boxes[edge]):
                self.boxes[edge].setValue(value)

    def _commit_rect(self, rect: CropRect) -> None:
        self._commit(self._margins(rect))

    def _commit(self, changes: dict[str, int]) -> None:
        self.margins = self.margins | changes
        self._sync_boxes(changes)
        self._sync_preview()
        self.changed.emit(changes)

    def _detect_borders(self) -> None:
        frame = self.preview.current_frame
        if frame is None:
            return
        margins = black_borders(frame)
        if margins is None:
            self.status.setText("No clear black borders found. The crop is unchanged.")
            return
        self._commit(margins)
        self.status.setText(self.status.text() + " · Detected black borders. Adjust the outline or pixel values.")
