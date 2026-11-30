"""Aspect-preserving video preview canvas and interactive Stage-1 crop overlay."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtGui import QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QWidget

from frame_forge.presets import CropRect


class PreviewWidget(QWidget):
    """Aspect-preserving preview widget with normalized source-frame crop overlay."""

    crop_changed = Signal(object)

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(480, 320)
        self._current_frame: np.ndarray | None = None
        self._pixmap: QPixmap | None = None
        self._crop = CropRect()
        self._editing = False
        self._drag_start: tuple[int, int] | None = None

    @property
    def current_frame(self) -> np.ndarray | None:
        return self._current_frame

    def set_frame(self, frame: np.ndarray) -> None:
        self._current_frame = frame
        h, w, _ = frame.shape
        image = QImage(frame.data, w, h, int(frame.strides[0]), QImage.Format.Format_BGR888).copy()
        self._pixmap = QPixmap.fromImage(image)
        self.update()

    def set_crop(self, crop: CropRect, editing: bool) -> None:
        self._crop = crop
        self._editing = editing
        self.update()

    def _image_rect(self) -> QRect:
        if self._pixmap is None:
            return self.rect()
        scaled = self._pixmap.size().scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        return QRect(
            (self.width() - scaled.width()) // 2,
            (self.height() - scaled.height()) // 2,
            scaled.width(),
            scaled.height(),
        )

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.GlobalColor.black)
        if self._pixmap is None:
            painter.setPen(Qt.GlobalColor.lightGray)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "Waiting for video…")
            return
        rect = self._image_rect()
        painter.drawPixmap(rect, self._pixmap)
        if self._editing and self._crop.enabled:
            source = self._pixmap.size()
            crop = self._crop
            overlay = QRect(
                rect.x() + round(crop.x * rect.width() / source.width()),
                rect.y() + round(crop.y * rect.height() / source.height()),
                round(crop.width * rect.width() / source.width()),
                round(crop.height * rect.height() / source.height()),
            )
            painter.setPen(QPen(Qt.GlobalColor.green, 2))
            painter.drawRect(overlay)

    def mousePressEvent(self, event) -> None:
        if self._editing and event.button() == Qt.MouseButton.LeftButton:
            self._drag_start = (int(event.position().x()), int(event.position().y()))

    def mouseReleaseEvent(self, event) -> None:
        if not self._editing or self._drag_start is None or self._pixmap is None:
            return
        rect = self._image_rect()
        a = self._drag_start
        b = (int(event.position().x()), int(event.position().y()))
        rx0, ry0 = rect.x(), rect.y()
        rx1, ry1 = rx0 + max(1, rect.width()), ry0 + max(1, rect.height())
        left, right = sorted((max(rx0, min(rx1, a[0])), max(rx0, min(rx1, b[0]))))
        top, bottom = sorted((max(ry0, min(ry1, a[1])), max(ry0, min(ry1, b[1]))))
        w, h = self._pixmap.width(), self._pixmap.height()
        x = round((left - rx0) * w / max(1, rect.width()))
        y = round((top - ry0) * h / max(1, rect.height()))
        cw = max(64, round((right - left) * w / max(1, rect.width())))
        ch = max(64, round((bottom - top) * h / max(1, rect.height())))
        x = min(x, max(0, w - 2))
        y = min(y, max(0, h - 2))
        self._crop = CropRect(True, x, y, min(cw, w - x), min(ch, h - y))
        self._drag_start = None
        self.update()
        self.crop_changed.emit(self._crop)
