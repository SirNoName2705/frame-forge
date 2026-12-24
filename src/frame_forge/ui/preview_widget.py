"""Aspect-preserving video preview canvas and interactive Stage-1 crop editor."""

from __future__ import annotations

from dataclasses import replace

import numpy as np
from PySide6.QtCore import QRect, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QSizePolicy, QWidget

from frame_forge.presets import CropRect, clamp_int
from frame_forge.ui.i18n import tr

HANDLE_MARGIN = 10


class PreviewWidget(QWidget):
    """Aspect-preserving preview widget with live draw, move, edge/corner resize, and arrow nudge."""

    crop_changed = Signal(object)
    crop_draft_changed = Signal(object)
    split_ratio_changed = Signal(float)

    def __init__(self, *, pixel_exact: bool = False) -> None:
        super().__init__()
        self._pixel_exact = pixel_exact
        self.setMinimumSize(320, 180)
        policy = QSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Preferred)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self._current_frame: np.ndarray | None = None
        self._pixmap: QPixmap | None = None
        self._crop = CropRect()
        self._draft_crop: CropRect | None = None
        self._editing = False
        self._drag_mode: str | None = None
        self._drag_origin_widget: tuple[float, float] | None = None
        self._drag_origin_source: tuple[int, int] | None = None
        self._drag_base_bounds: tuple[int, int, int, int] | None = None
        self._split_enabled = False
        self._split_ratio = 0.5
        self._dragging_split = False
        self._badge_text: str = ""
        self._source_message = ""

    def heightForWidth(self, width: int) -> int:
        return round(width * 9 / 16)

    def set_overlay(self, overlay: QWidget) -> None:
        overlay.setParent(self)
        overlay.adjustSize()
        overlay.move(10, 10)
        overlay.raise_()

    def set_source_message(self, message: str) -> None:
        if message != self._source_message:
            self._source_message = message
            self.update()

    @property
    def split_ratio(self) -> float:
        return self._split_ratio

    def set_split_mode(self, enabled: bool, badge_text: str = "") -> None:
        if self._split_enabled == enabled and self._badge_text == badge_text:
            return
        self._split_enabled = enabled
        self._badge_text = badge_text
        if not enabled:
            self._dragging_split = False
            if not self._editing:
                self.unsetCursor()
        self.update()

    @property
    def current_frame(self) -> np.ndarray | None:
        return self._current_frame

    @property
    def active_crop(self) -> CropRect:
        return self._draft_crop if self._draft_crop is not None else self._crop

    @property
    def is_dragging(self) -> bool:
        return self._drag_mode is not None

    def set_frame(self, frame: np.ndarray | None) -> None:
        self._current_frame = frame
        if frame is None:
            self._pixmap = None
            self._clear_drag()
            self.update()
            return
        h, w, _ = frame.shape
        image = QImage(frame.data, w, h, int(frame.strides[0]), QImage.Format.Format_BGR888).copy()
        self._pixmap = QPixmap.fromImage(image)
        self.update()

    def set_crop(self, crop: CropRect, editing: bool) -> None:
        self._crop = crop
        self._editing = editing
        if not editing:
            self._clear_drag()
            self.unsetCursor()
        self.update()

    def _clear_drag(self) -> None:
        self._draft_crop = None
        self._drag_mode = None
        self._drag_origin_widget = None
        self._drag_origin_source = None
        self._drag_base_bounds = None

    def _image_rect(self) -> QRect:
        if self._pixmap is None:
            return self.rect()
        viewport = self.size()
        viewport.setHeight(min(viewport.height(), self.heightForWidth(viewport.width())))
        scaled = self._pixmap.size().scaled(viewport, Qt.AspectRatioMode.KeepAspectRatio)
        return QRect(
            (viewport.width() - scaled.width()) // 2,
            (viewport.height() - scaled.height()) // 2,
            scaled.width(),
            scaled.height(),
        )

    def _widget_to_source(self, wx: float, wy: float) -> tuple[int, int]:
        assert self._pixmap is not None
        rect = self._image_rect()
        src_w, src_h = self._pixmap.width(), self._pixmap.height()
        rw = max(1, rect.width())
        rh = max(1, rect.height())
        clamped_wx = max(float(rect.x()), min(float(rect.x() + rw), float(wx)))
        clamped_wy = max(float(rect.y()), min(float(rect.y() + rh), float(wy)))
        sx = clamp_int(round((clamped_wx - rect.x()) * src_w / rw), 0, src_w)
        sy = clamp_int(round((clamped_wy - rect.y()) * src_h / rh), 0, src_h)
        return (sx, sy)

    def _crop_bounds(self, crop: CropRect, width: int, height: int) -> tuple[int, int, int, int]:
        if self._pixel_exact:
            return (crop.x, crop.y, crop.width, crop.height) if crop.enabled else (0, 0, width, height)
        return crop.clamp_to_frame(width, height)

    def _crop_to_widget_rect(self, crop: CropRect) -> QRect:
        assert self._pixmap is not None
        rect = self._image_rect()
        src_w, src_h = self._pixmap.width(), self._pixmap.height()
        x, y, cw, ch = self._crop_bounds(crop, src_w, src_h)
        wx = rect.x() + round(x * rect.width() / max(1, src_w))
        wy = rect.y() + round(y * rect.height() / max(1, src_h))
        ww = max(2, round(cw * rect.width() / max(1, src_w)))
        wh = max(2, round(ch * rect.height() / max(1, src_h)))
        return QRect(wx, wy, ww, wh)

    def _hit_test_mode(self, wx: float, wy: float) -> str:
        if not self._crop.enabled or self._pixmap is None:
            return "create"
        overlay = self._crop_to_widget_rect(self._crop)
        left = float(overlay.x())
        right = float(overlay.x() + overlay.width())
        top = float(overlay.y())
        bottom = float(overlay.y() + overlay.height())
        if (
            wx < left - HANDLE_MARGIN
            or wx > right + HANDLE_MARGIN
            or wy < top - HANDLE_MARGIN
            or wy > bottom + HANDLE_MARGIN
        ):
            return "create"

        mx = float(min(HANDLE_MARGIN, max(4, overlay.width() // 4)))
        my = float(min(HANDLE_MARGIN, max(4, overlay.height() // 4)))
        near_w = abs(wx - left) <= mx
        near_e = abs(wx - right) <= mx
        near_n = abs(wy - top) <= my
        near_s = abs(wy - bottom) <= my

        if near_n and near_w:
            return "resize_nw"
        if near_n and near_e:
            return "resize_ne"
        if near_s and near_w:
            return "resize_sw"
        if near_s and near_e:
            return "resize_se"
        if near_n and (left - mx <= wx <= right + mx):
            return "resize_n"
        if near_s and (left - mx <= wx <= right + mx):
            return "resize_s"
        if near_w and (top - my <= wy <= bottom + my):
            return "resize_w"
        if near_e and (top - my <= wy <= bottom + my):
            return "resize_e"
        if left < wx < right and top < wy < bottom:
            return "move"
        return "create"

    def _update_hover_cursor(self, wx: float, wy: float) -> None:
        mode = self._hit_test_mode(wx, wy)
        cursors = {
            "resize_nw": Qt.CursorShape.SizeFDiagCursor,
            "resize_se": Qt.CursorShape.SizeFDiagCursor,
            "resize_ne": Qt.CursorShape.SizeBDiagCursor,
            "resize_sw": Qt.CursorShape.SizeBDiagCursor,
            "resize_n": Qt.CursorShape.SizeVerCursor,
            "resize_s": Qt.CursorShape.SizeVerCursor,
            "resize_w": Qt.CursorShape.SizeHorCursor,
            "resize_e": Qt.CursorShape.SizeHorCursor,
            "move": Qt.CursorShape.SizeAllCursor,
            "create": Qt.CursorShape.CrossCursor,
        }
        self.setCursor(cursors.get(mode, Qt.CursorShape.CrossCursor))

    def _compute_drag_crop(self, wx: float, wy: float) -> CropRect:
        assert self._pixmap is not None
        assert self._drag_mode is not None
        assert self._drag_origin_source is not None
        assert self._drag_base_bounds is not None

        src_w, src_h = self._pixmap.width(), self._pixmap.height()
        minimum = 2 if self._pixel_exact else 64
        raw_min_w = min(minimum, src_w)
        raw_min_h = min(minimum, src_h)
        min_w = max(2, raw_min_w - (raw_min_w % 2))
        min_h = max(2, raw_min_h - (raw_min_h % 2))

        sx, sy = self._widget_to_source(wx, wy)
        ox, oy = self._drag_origin_source
        dx, dy = sx - ox, sy - oy
        mode = self._drag_mode
        x0, y0, w0, h0 = self._drag_base_bounds
        if self._crop.lock_aspect and mode != "move":
            if mode == "create":
                handle = ("s" if dy >= 0 else "n") + ("e" if dx >= 0 else "w")
                anchor_x, anchor_y = ox, oy
                width = max(abs(dx), abs(dy) * 16 / 9)
            else:
                handle = mode.removeprefix("resize_")
                anchor_x = x0 + (w0 if "w" in handle else 0)
                anchor_y = y0 + (h0 if "n" in handle else 0)
                horizontal = dx if "e" in handle else -dx
                vertical = (dy if "s" in handle else -dy) * 16 / 9
                if handle in ("n", "s") or (len(handle) == 2 and abs(vertical) > abs(horizontal)):
                    width = w0 + vertical
                else:
                    width = w0 + horizontal

            max_w = anchor_x if "w" in handle else src_w - anchor_x if "e" in handle else src_w
            max_h = anchor_y if "n" in handle else src_h - anchor_y if "s" in handle else src_h
            # At the frame boundary allow the minimum rectangle to shift inwards.
            w, h = CropRect.locked_size(width, min(src_w, max(128, max_w)), min(src_h, max(72, max_h)))
            x = anchor_x - w if "w" in handle else anchor_x
            y = anchor_y - h if "n" in handle else anchor_y
            if handle in ("n", "s"):
                x = x0 + (w0 - w) // 2
            if handle in ("e", "w"):
                y = y0 + (h0 - h) // 2
            return CropRect(True, clamp_int(x, 0, src_w - w), clamp_int(y, 0, src_h - h), w, h)

        if mode == "create":
            left, right = sorted((ox, sx))
            top, bottom = sorted((oy, sy))
            w = clamp_int(right - left, min_w, src_w)
            h = clamp_int(bottom - top, min_h, src_h)
            if not self._pixel_exact:
                w = max(2, w - (w % 2))
                h = max(2, h - (h % 2))
            x = clamp_int(left, 0, src_w - w)
            y = clamp_int(top, 0, src_h - h)
            return CropRect(enabled=True, x=x, y=y, width=w, height=h, lock_aspect=False)

        if mode == "move":
            nx = clamp_int(x0 + dx, 0, src_w - w0)
            ny = clamp_int(y0 + dy, 0, src_h - h0)
            return replace(self._crop, x=nx, y=ny, width=w0, height=h0)

        left, top, right, bottom = x0, y0, x0 + w0, y0 + h0
        suffix = mode.removeprefix("resize_")
        if "w" in suffix:
            left = clamp_int(x0 + dx, 0, right - min_w)
            if not self._pixel_exact and (right - left) % 2 != 0:
                left = left - 1 if left > 0 else min(right - min_w, left + 1)
        if "e" in suffix:
            right = clamp_int(x0 + w0 + dx, left + min_w, src_w)
            if not self._pixel_exact and (right - left) % 2 != 0:
                right = right + 1 if right < src_w else max(left + min_w, right - 1)
        if "n" in suffix:
            top = clamp_int(y0 + dy, 0, bottom - min_h)
            if not self._pixel_exact and (bottom - top) % 2 != 0:
                top = top - 1 if top > 0 else min(bottom - min_h, top + 1)
        if "s" in suffix:
            bottom = clamp_int(y0 + h0 + dy, top + min_h, src_h)
            if not self._pixel_exact and (bottom - top) % 2 != 0:
                bottom = bottom + 1 if bottom < src_h else max(top + min_h, bottom - 1)

        return CropRect(enabled=True, x=left, y=top, width=right - left, height=bottom - top, lock_aspect=False)

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.GlobalColor.black)
        if self._pixmap is None or self._source_message:
            painter.setPen(Qt.GlobalColor.lightGray)
            painter.drawText(
                self.rect().adjusted(16, 0, -16, 0),
                Qt.AlignmentFlag.AlignCenter.value | Qt.TextFlag.TextWordWrap.value,
                self._source_message or tr("Waiting for video…"),
            )
            return
        rect = self._image_rect()
        painter.drawPixmap(rect, self._pixmap)

        badge_y = rect.bottom() - 34
        if self._split_enabled and not self._editing and rect.width() > 40:
            pill_bg = QColor(16, 18, 22, 185)
            painter.fillRect(QRect(rect.x() + 10, badge_y, 74, 24), pill_bg)
            painter.fillRect(QRect(rect.x() + rect.width() - 84, badge_y, 74, 24), pill_bg)
            painter.setPen(QColor(235, 238, 245))
            painter.drawText(QRect(rect.x() + 10, badge_y, 74, 24), Qt.AlignmentFlag.AlignCenter, tr("BEFORE"))
            painter.drawText(
                QRect(rect.x() + rect.width() - 84, badge_y, 74, 24), Qt.AlignmentFlag.AlignCenter, tr("AFTER")
            )
        elif self._badge_text and not self._editing:
            pill_bg = QColor(16, 18, 22, 195)
            painter.fillRect(QRect(rect.x() + 10, badge_y, 140, 26), pill_bg)
            painter.setPen(QColor(255, 215, 110))
            painter.drawText(
                QRect(rect.x() + 10, badge_y, 140, 26), Qt.AlignmentFlag.AlignCenter, self._badge_text
            )

        shown = self.active_crop
        if self._editing and shown.enabled:
            overlay = self._crop_to_widget_rect(shown)
            shade = QColor(0, 0, 0, 110)
            # Dim non-selected exterior bands inside the letterboxed image rect
            if overlay.y() > rect.y():
                painter.fillRect(QRect(rect.x(), rect.y(), rect.width(), overlay.y() - rect.y()), shade)
            bottom_y = overlay.y() + overlay.height()
            rect_bottom = rect.y() + rect.height()
            if bottom_y < rect_bottom:
                painter.fillRect(QRect(rect.x(), bottom_y, rect.width(), rect_bottom - bottom_y), shade)
            if overlay.x() > rect.x():
                painter.fillRect(QRect(rect.x(), overlay.y(), overlay.x() - rect.x(), overlay.height()), shade)
            right_x = overlay.x() + overlay.width()
            rect_right = rect.x() + rect.width()
            if right_x < rect_right:
                painter.fillRect(QRect(right_x, overlay.y(), rect_right - right_x, overlay.height()), shade)

            accent = QColor(40, 230, 90)
            painter.setPen(QPen(accent, 2))
            painter.drawRect(QRect(overlay.x(), overlay.y(), max(1, overlay.width() - 1), max(1, overlay.height() - 1)))

            # Draw corner and edge handles
            cx = overlay.x() + overlay.width() // 2
            cy = overlay.y() + overlay.height() // 2
            rx = overlay.x() + overlay.width()
            by = overlay.y() + overlay.height()
            for hx, hy in (
                (overlay.x(), overlay.y()),
                (cx, overlay.y()),
                (rx, overlay.y()),
                (overlay.x(), cy),
                (rx, cy),
                (overlay.x(), by),
                (cx, by),
                (rx, by),
            ):
                painter.fillRect(QRect(hx - 3, hy - 3, 6, 6), accent)

    def _update_split_from_x(self, wx: float) -> None:
        rect = self._image_rect()
        if rect.width() <= 1:
            return
        ratio = (wx - rect.x()) / float(rect.width())
        self._split_ratio = max(0.08, min(0.92, ratio))
        self.split_ratio_changed.emit(self._split_ratio)
        self.update()

    def mousePressEvent(self, event) -> None:
        if self._editing and event.button() == Qt.MouseButton.LeftButton and self._pixmap is not None:
            self.setFocus()
            wx, wy = float(event.position().x()), float(event.position().y())
            src_w, src_h = self._pixmap.width(), self._pixmap.height()
            self._drag_mode = self._hit_test_mode(wx, wy)
            self._drag_origin_widget = (wx, wy)
            self._drag_origin_source = self._widget_to_source(wx, wy)
            self._drag_base_bounds = (
                self._crop_bounds(self._crop, src_w, src_h) if self._crop.enabled else (0, 0, src_w, src_h)
            )
            self._draft_crop = None
            event.accept()
            return
        if self._split_enabled and not self._editing and event.button() == Qt.MouseButton.LeftButton:
            self._dragging_split = True
            self._update_split_from_x(float(event.position().x()))
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:
        if self._split_enabled and not self._editing:
            if self._dragging_split:
                self._update_split_from_x(float(event.position().x()))
                event.accept()
                return
            self.setCursor(Qt.CursorShape.SplitHCursor)
            super().mouseMoveEvent(event)
            return
        if not self._editing or self._pixmap is None:
            super().mouseMoveEvent(event)
            return
        wx, wy = float(event.position().x()), float(event.position().y())
        if self._drag_mode is not None:
            self._draft_crop = self._compute_drag_crop(wx, wy)
            self.crop_draft_changed.emit(self._draft_crop)
            self.update()
            event.accept()
            return
        self._update_hover_cursor(wx, wy)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:
        if self._dragging_split and event.button() == Qt.MouseButton.LeftButton:
            self._dragging_split = False
            event.accept()
            return
        if (
            not self._editing
            or self._drag_mode is None
            or self._pixmap is None
            or event.button() != Qt.MouseButton.LeftButton
        ):
            super().mouseReleaseEvent(event)
            return
        wx, wy = float(event.position().x()), float(event.position().y())
        assert self._drag_origin_widget is not None
        ox, oy = self._drag_origin_widget
        if self._drag_mode == "create" and abs(wx - ox) < 3.0 and abs(wy - oy) < 3.0 and self._draft_crop is None:
            self._clear_drag()
            event.accept()
            return
        self._crop = self._compute_drag_crop(wx, wy)
        self._clear_drag()
        self.update()
        self.crop_changed.emit(self._crop)
        event.accept()

    def keyPressEvent(self, event) -> None:
        if self._editing and self._crop.enabled and self._pixmap is not None:
            step = 10 if (event.modifiers() & Qt.KeyboardModifier.ShiftModifier) else 1 if self._pixel_exact else 2
            deltas = {
                Qt.Key.Key_Left: (-step, 0),
                Qt.Key.Key_Right: (step, 0),
                Qt.Key.Key_Up: (0, -step),
                Qt.Key.Key_Down: (0, step),
            }
            if event.key() in deltas:
                dx, dy = deltas[event.key()]
                src_w, src_h = self._pixmap.width(), self._pixmap.height()
                x0, y0, w0, h0 = self._crop_bounds(self._crop, src_w, src_h)
                nx = clamp_int(x0 + dx, 0, src_w - w0)
                ny = clamp_int(y0 + dy, 0, src_h - h0)
                self._crop = replace(self._crop, x=nx, y=ny, width=w0, height=h0)
                self._draft_crop = None
                self.update()
                self.crop_changed.emit(self._crop)
                event.accept()
                return
        super().keyPressEvent(event)
