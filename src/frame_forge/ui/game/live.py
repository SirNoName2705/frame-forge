"""Presentation of the capture and VSR branches on the selected screen."""

import numpy as np
from PySide6.QtCore import QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QImage, QKeyEvent, QPainter, QScreen
from PySide6.QtWidgets import QApplication, QWidget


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
        self._mode = "Fit"
        self._aspect = 16 / 9
        self._status = "No input signal"
        self._monitor: QScreen | None = None

    def present(self, frame: np.ndarray | None, aspect: float, mode: str, status: str) -> None:
        if frame is self._frame and (aspect, mode, status) == (self._aspect, self._mode, self._status):
            return
        if frame is not self._frame:
            self._image = QImage()
            self._frame = frame
            if frame is not None:
                height, width = frame.shape[:2]
                self._image = QImage(frame.data, width, height, frame.strides[0], QImage.Format.Format_BGR888)
        self._aspect, self._mode, self._status = aspect, mode, status
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), Qt.GlobalColor.black)
        if self._image.isNull():
            painter.setPen(Qt.GlobalColor.white)
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter | Qt.TextFlag.TextWordWrap, self._status)
            return
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.drawImage(frame_rect(self.width(), self.height(), self._aspect, self._mode), self._image)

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
        self.fullscreen_changed.emit(active)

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
