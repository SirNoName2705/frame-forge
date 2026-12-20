"""Reusable controls for the desktop effect cards and settings."""

from collections.abc import Callable, Iterable

from PySide6.QtCore import QPoint, QRectF, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPaintEvent, QPalette, QPen
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QSlider,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from frame_forge.ui.i18n import UiText, tr


def apply_feature_availability(
    widget: QWidget, *, available: bool, show_unavailable_debug: bool
) -> None:
    widget.setEnabled(available)
    widget.setVisible(available or show_unavailable_debug)


def _set_backend_wired(widget: QWidget, wired: bool) -> None:
    unwired = not wired
    if bool(widget.property("forgeUnwired")) == unwired:
        return
    widget.setProperty("forgeUnwired", unwired)
    style = widget.style()
    style.unpolish(widget)
    style.polish(widget)
    widget.update()


class ForgeToggle(QCheckBox):
    active_changed = Signal(bool)

    def __init__(
        self,
        label: UiText | None = None,
        *,
        active: bool = False,
        backend_wired: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._pill = label is None
        if self._pill:
            self.setFixedSize(36, 20)
        else:
            self.setText(label)
        self.toggled.connect(self._on_toggled)
        self.set_active(active)
        self.set_backend_wired(backend_wired)

    def is_active(self) -> bool:
        return self.isChecked()

    def set_active(self, on: bool, *, emit: bool = False) -> None:
        if emit:
            self.setChecked(on)
        else:
            with QSignalBlocker(self):
                self.setChecked(on)
        self.update()

    def set_backend_wired(self, wired: bool) -> None:
        _set_backend_wired(self, wired)

    def _on_toggled(self, on: bool) -> None:
        self.active_changed.emit(on)

    def hitButton(self, pos: QPoint) -> bool:
        if self._pill:
            return self.rect().contains(pos)
        return super().hitButton(pos)

    def paintEvent(self, event: QPaintEvent) -> None:
        if not self._pill:
            super().paintEvent(event)
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        palette = self.palette()
        accent = palette.color(QPalette.ColorRole.Accent)
        track = accent if self.isChecked() else palette.color(QPalette.ColorRole.Mid)
        if not self.isEnabled():
            painter.setOpacity(0.55)
        if self.isDown():
            track = track.darker(125)
        outline = QPen(Qt.PenStyle.NoPen)
        if self.property("forgeUnwired"):
            outline = QPen(QColor("#D946EF"))
        elif self.hasFocus() or self.underMouse():
            outline = QPen(palette.color(QPalette.ColorRole.WindowText))
        painter.setPen(outline)
        painter.setBrush(track)
        painter.drawRoundedRect(QRectF(1, 1, 34, 18), 9, 9)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(palette.color(QPalette.ColorRole.BrightText))
        painter.drawEllipse(QRectF(19 if self.isChecked() else 3, 3, 14, 14))


class ForgeSliderRow(QFrame):
    value_changed = Signal(int)

    def __init__(
        self,
        label: UiText,
        minimum: int,
        maximum: int,
        value: int,
        *,
        formatter: Callable[[int], str] | None = None,
        backend_wired: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._formatter = formatter or str
        self._slider = QSlider(Qt.Orientation.Horizontal)
        self._slider.setProperty("forgeSlider", True)
        self._slider.setRange(minimum, maximum)
        title = QLabel(label)
        title.setBuddy(self._slider)
        self._readout = QLabel()
        self._readout.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(2)
        caption = QHBoxLayout()
        caption.addWidget(title, 1)
        caption.addWidget(self._readout)
        layout.addLayout(caption)
        layout.addWidget(self._slider)
        self._slider.valueChanged.connect(self._on_value_changed)
        self.set_value(value)
        self.set_backend_wired(backend_wired)

    def get_value(self) -> int:
        return self._slider.value()

    def set_value(self, value: int, *, emit: bool = False) -> None:
        if emit:
            self._slider.setValue(value)
        else:
            with QSignalBlocker(self._slider):
                self._slider.setValue(value)
        self._update_readout()

    def set_backend_wired(self, wired: bool) -> None:
        _set_backend_wired(self, wired)

    def _on_value_changed(self, value: int) -> None:
        self._update_readout()
        self.value_changed.emit(value)

    def _update_readout(self) -> None:
        self._readout.setText(self._formatter(self.get_value()))


class ForgeChoiceRow(QFrame):
    value_changed = Signal(object)

    def __init__(
        self,
        label: UiText,
        choices: Iterable[tuple[UiText, object]] = (),
        *,
        backend_wired: bool = True,
        stacked: bool = False,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._combo = QComboBox()
        self._combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self._combo.setMinimumContentsLength(8)
        title = QLabel(label)
        title.setBuddy(self._combo)
        self._layout = QVBoxLayout(self) if stacked else QHBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        if stacked:
            self._layout.setSpacing(2)
        self._layout.addWidget(title)
        self._layout.addWidget(self._combo, 1)
        self._combo.currentIndexChanged.connect(self._on_index_changed)
        self.set_choices(choices)
        self.set_backend_wired(backend_wired)

    def get_value(self) -> object:
        return self._combo.currentData()

    def set_value(self, value: object, *, emit: bool = False) -> None:
        index = self._combo.findData(value)
        if emit:
            self._combo.setCurrentIndex(index)
        else:
            with QSignalBlocker(self._combo):
                self._combo.setCurrentIndex(index)

    def set_choices(
        self, choices: Iterable[tuple[UiText, object]], *, emit: bool = False
    ) -> None:
        had_selection = self._combo.currentIndex() >= 0
        previous = self.get_value()
        with QSignalBlocker(self._combo):
            self._combo.clear()
            for label, value in choices:
                self._combo.addItem(label, value)
            if had_selection:
                index = self._combo.findData(previous)
                if index >= 0:
                    self._combo.setCurrentIndex(index)
        if emit and self.get_value() != previous:
            self.value_changed.emit(self.get_value())

    def set_feature_choices(
        self,
        choices: Iterable[tuple[UiText, object, bool, bool]],
        *,
        current: object,
        show_unavailable_debug: bool,
    ) -> None:
        """Show wired choices by runtime availability and always show unwired choices."""
        visible = [
            (label, value, wired, available)
            for label, value, wired, available in choices
            if not wired or available or show_unavailable_debug
        ]
        self.set_choices((label, value) for label, value, _, _ in visible)
        model = self._combo.model()
        for index, (_, _, wired, available) in enumerate(visible):
            item = model.item(index)
            item.setEnabled(available or not wired)
            if not wired:
                item.setForeground(QBrush(QColor("#D946EF")))
        self.set_value(current)
        self.set_backend_wired(all(wired for _, value, wired, _ in visible if value == current))
        usable = sum(available or not wired for _, _, wired, available in visible)
        self.setVisible(len(visible) > 1 if show_unavailable_debug else usable > 1)

    def add_button(self, button: QPushButton) -> None:
        self._layout.addWidget(button)

    def set_backend_wired(self, wired: bool) -> None:
        _set_backend_wired(self, wired)

    def _on_index_changed(self, _index: int) -> None:
        self.value_changed.emit(self.get_value())


class AssetPickerRow(ForgeChoiceRow):
    refresh_requested = Signal()
    open_folder_requested = Signal()

    def __init__(
        self,
        label: UiText,
        choices: Iterable[tuple[UiText, object]] = (),
        *,
        backend_wired: bool = True,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(label, choices, backend_wired=backend_wired, parent=parent)
        refresh = QPushButton("↻")
        refresh.setToolTip(tr("Refresh"))
        refresh.setAccessibleName(tr("Refresh"))
        refresh.clicked.connect(self.refresh_requested)
        self._layout.addWidget(refresh)
        open_folder = QPushButton(tr("Open Folder"))
        open_folder.clicked.connect(self.open_folder_requested)
        self._layout.addWidget(open_folder)


class ForgeCard(QFrame):
    active_changed = Signal(bool)

    def __init__(
        self,
        card_id: str,
        title: UiText,
        *,
        active: bool = False,
        backend_wired: bool = True,
        toggleable: bool = True,
        advanced_title: UiText | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.card_id = card_id
        self.setProperty("forgeCard", True)
        self.setObjectName(card_id)
        self._advanced_title = advanced_title
        self._advanced: ForgeCard | None = None
        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        header_layout = QHBoxLayout()
        self._header = QToolButton()
        self._header.setProperty("forgeCardHeader", True)
        self._header.setText(title)
        self._header.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self._header.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self._header.setCheckable(True)
        self._header.setAutoRaise(True)
        self._header.toggled.connect(self.set_expanded)
        header_layout.addWidget(self._header, 1)
        self._toggle = ForgeToggle(active=active or not toggleable)
        self._toggle.setAccessibleName(title)
        self._toggle.active_changed.connect(self._on_active_changed)
        self._toggle.setVisible(toggleable)
        header_layout.addWidget(self._toggle)
        layout.addLayout(header_layout)
        self._body = QWidget()
        self._body_layout = QVBoxLayout(self._body)
        self._body_layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._body)
        self.set_expanded(not toggleable)
        self.set_backend_wired(backend_wired)

    def add_widget(self, widget: QWidget) -> None:
        index = self._body_layout.indexOf(self._advanced) if self._advanced is not None else -1
        self._body_layout.insertWidget(index, widget)

    def add_advanced_widget(self, widget: QWidget) -> None:
        if self._advanced is None:
            title = self._advanced_title if self._advanced_title is not None else tr("Advanced")
            self._advanced = ForgeCard(f"{self.card_id}_advanced", title, toggleable=False)
            self._advanced.set_expanded(False)
            self._body_layout.addWidget(self._advanced)
        self._advanced.add_widget(widget)

    def set_toggle_available(self, available: bool, *, debug: bool) -> None:
        apply_feature_availability(self._toggle, available=available, show_unavailable_debug=debug)

    def set_toggle_backend_wired(self, wired: bool) -> None:
        self._toggle.set_backend_wired(wired)

    def is_active(self) -> bool:
        return self._toggle.is_active()

    def set_active(self, on: bool, *, emit: bool = False) -> None:
        if self.is_active() == on:
            return
        self._toggle.set_active(on)
        if emit:
            self.active_changed.emit(on)

    def is_expanded(self) -> bool:
        return self._header.isChecked()

    def set_expanded(self, expanded: bool) -> None:
        with QSignalBlocker(self._header):
            self._header.setChecked(expanded)
        arrow = Qt.ArrowType.DownArrow if expanded else Qt.ArrowType.RightArrow
        self._header.setArrowType(arrow)
        self._body.setVisible(expanded)

    def set_backend_wired(self, wired: bool) -> None:
        _set_backend_wired(self, wired)

    def _on_active_changed(self, on: bool) -> None:
        self.set_expanded(on)
        self.active_changed.emit(on)
