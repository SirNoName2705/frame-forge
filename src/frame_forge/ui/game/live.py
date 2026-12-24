"""Presentation of the capture and VSR branches on the selected screen."""

import numpy as np
from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QKeyEvent, QMouseEvent, QPainter, QPen, QScreen
from PySide6.QtWidgets import QApplication, QLabel, QMenu, QPushButton, QWidget


def frame_rect(width: int, height: int, aspect: float, mode: str) -> QRectF:
    if mode == "Stretch" or not width or not height:
        return QRectF(0, 0, width, height)
    wider = width / height > aspect
    if wider == (mode == "Fit"):
        scaled_width, scaled_height = height * aspect, height
    else:
        scaled_width, scaled_height = width, width / aspect
    return QRectF((width - scaled_width) / 2, (height - scaled_height) / 2, scaled_width, scaled_height)


class LiveWindow(QWidget):
    closed = Signal()
    fullscreen_changed = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Game Forge · Live Window")
        self.resize(960, 540)
        self._frame = None
        self._image = QImage()
        self._before = None
        self._before_image = QImage()
        self._slider = 0.5
        self._dragging = False
        self.setMouseTracking(True)
        self._mode = "Fit"
        self._aspect = 16 / 9
        self._status = "No input signal"
        self._monitor: QScreen | None = None
        self._fullscreen_button = QPushButton("Fullscreen (F11)", self)
        self._fullscreen_button.clicked.connect(lambda: self.set_fullscreen(True))
        self._exit_hint = QLabel("Exit fullscreen with Esc or F11", self)
        self._exit_hint.setStyleSheet("background: #181a20; color: white; padding: 6px;")
        self._exit_hint.hide()
        self._hint_timer = QTimer(self, singleShot=True, interval=3000)
        self._hint_timer.timeout.connect(self._exit_hint.hide)

    @staticmethod
    def _to_image(frame: np.ndarray | None) -> QImage:
        if frame is None:
            return QImage()
        height, width = frame.shape[:2]
        return QImage(frame.data, width, height, frame.strides[0], QImage.Format.Format_BGR888)

    def present(
        self, frame: np.ndarray | None, aspect: float, mode: str, status: str, *, before: np.ndarray | None = None,
    ) -> None:
        if (frame is self._frame and before is self._before
                and (aspect, mode, status) == (self._aspect, self._mode, self._status)):
            return
        if frame is not self._frame:
            self._image = self._to_image(frame)
            self._frame = frame
        if before is not self._before:
            self._before_image = self._to_image(before)
            self._before = before
        if before is None:
            self._dragging = False
            self.unsetCursor()
        self._aspect, self._mode, self._status = aspect, mode, status
        self.update()

    def _display_rect(self) -> QRectF:
        return frame_rect(self.width(), self.height(), self._aspect, self._mode)

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.GlobalColor.black)
        if self._image.isNull():
            painter.setPen(Qt.GlobalColor.white)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self._status)
            return
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        target = self._display_rect()
        painter.drawImage(target, self._image)
        if self._before is not None:
            visible = target.intersected(QRectF(self.rect()))
            split = visible.left() + visible.width() * self._slider
            painter.save()
            painter.setClipRect(QRectF(visible.left(), visible.top(), split - visible.left(), visible.height()))
            painter.drawImage(target, self._before_image)
            painter.restore()
            painter.setPen(QPen(Qt.GlobalColor.white, 2))
            painter.drawLine(round(split), round(visible.top()), round(split), round(visible.bottom()))

    def _move_split(self, event: QMouseEvent) -> None:
        visible = self._display_rect().intersected(QRectF(self.rect()))
        if visible.width() > 0:
            ratio = (event.position().x() - visible.left()) / visible.width()
            self._slider = min(0.99, max(0.01, ratio))
            self.update()

    def mousePressEvent(self, event: QMouseEvent) -> None:
        visible = self._display_rect().intersected(QRectF(self.rect()))
        if (self._before is not None and event.button() == Qt.MouseButton.LeftButton
                and visible.contains(event.position())):
            self._dragging = True
            self.setCursor(Qt.CursorShape.SplitHCursor)
            self._move_split(event)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent) -> None:
        if self._dragging:
            self._move_split(event)
        else:
            visible = self._display_rect().intersected(QRectF(self.rect()))
            if self._before is not None and visible.contains(event.position()):
                self.setCursor(Qt.CursorShape.SplitHCursor)
            else:
                self.unsetCursor()

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._dragging and event.button() == Qt.MouseButton.LeftButton:
            self._move_split(event)
            self._dragging = False
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def set_monitor(self, screen: QScreen) -> None:
        if self._monitor is not None:
            self._monitor.availableGeometryChanged.disconnect(self._constrain)
        self._monitor = screen
        self._monitor.availableGeometryChanged.connect(self._constrain)
        self.winId()
        self.windowHandle().setScreen(screen)
        self._constrain()

    def _constrain(self) -> None:
        screen = self._monitor or QApplication.primaryScreen()
        if screen is None or self.isFullScreen():
            return
        available = screen.availableGeometry()
        margins = self.windowHandle().frameMargins() if self.windowHandle() else None
        decorations = QSize(
            margins.left() + margins.right(), margins.top() + margins.bottom()
        ) if margins is not None else QSize(0, 0)
        size = (available.size() - decorations).expandedTo(QSize(1, 1))
        self.setMaximumSize(size)
        self.resize(self.size().boundedTo(size))
        if not available.contains(self.frameGeometry()):
            self.move(available.topLeft())

    def open(self, fullscreen: bool = False) -> None:
        self.set_fullscreen(fullscreen)
        self.raise_()
        self.activateWindow()

    def set_fullscreen(self, active: bool) -> None:
        if active:
            if self._monitor and self.windowHandle().screen() is not self._monitor:
                self.windowHandle().setScreen(self._monitor)
            self.setMaximumSize(16777215, 16777215)
            self.showFullScreen()
        else:
            self.showNormal()
            self._constrain()
        self._place_fullscreen_controls()
        if active:
            self._exit_hint.show()
            self._hint_timer.start()
        else:
            self._hint_timer.stop()
            self._exit_hint.hide()
        self.fullscreen_changed.emit(active)

    def _place_fullscreen_controls(self) -> None:
        self._fullscreen_button.setVisible(not self.isFullScreen() and self.width() >= 320)
        self._fullscreen_button.adjustSize()
        self._fullscreen_button.move(self.width() - self._fullscreen_button.width() - 8, 8)
        self._exit_hint.adjustSize()
        self._exit_hint.move((self.width() - self._exit_hint.width()) // 2, 8)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._place_fullscreen_controls()

    def contextMenuEvent(self, event) -> None:
        menu = QMenu(self)
        active = self.isFullScreen()
        action = menu.addAction("Exit fullscreen (Esc or F11)" if active else "Enter fullscreen (F11)")
        if menu.exec(event.globalPos()) is action:
            self.set_fullscreen(not active)
        menu.deleteLater()

    def showEvent(self, event) -> None:
        super().showEvent(event)
        QTimer.singleShot(0, self, self._constrain)

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_Escape and self.isFullScreen():
            self.set_fullscreen(False)
        elif event.key() == Qt.Key.Key_F11:
            self.set_fullscreen(not self.isFullScreen())
        else:
            super().keyPressEvent(event)

    def closeEvent(self, event) -> None:
        self.closed.emit()
        super().closeEvent(event)
