"""The pieces the windows are built from.

Small and deliberately plain: a card, a labelled slider, a toggle, a combo, the
binding table, the camera view and the little screen map. Everything is drawn
with the theme's colours so the two windows look like one product.
"""

from __future__ import annotations

from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np
from PySide6.QtCore import QPointF, QRectF, QSize, Qt, Signal
from PySide6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
)
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QSlider,
    QVBoxLayout,
    QWidget,
)

from vyra.gestures.bindings import (
    ACTION_LABELS,
    BINDABLE_GESTURES,
    GESTURE_LABELS,
    GestureBindings,
    PointerAction,
)
from vyra.gestures.classifier import Gesture
from vyra.core.geometry import HAND_CONNECTIONS
from vyra.ui import theme


class Card(QFrame):
    """A rounded panel with an optional small caps title."""

    def __init__(self, title: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setObjectName("Card")

        self.body = QVBoxLayout(self)
        self.body.setContentsMargins(16, 14, 16, 16)
        self.body.setSpacing(12)

        if title:
            label = QLabel(title.upper())
            label.setObjectName("CardTitle")
            label.setFont(theme.ui_font(9, 600, spacing=60))
            self.body.addWidget(label)


class LabeledValue(QWidget):
    """A row with a caption on the left and a value on the right."""

    def __init__(self, caption: str, value: str = "", parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self.caption = QLabel(caption)
        self.caption.setObjectName("Dim")
        self.value = QLabel(value)
        self.value.setObjectName("Value")
        self.value.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)

        layout.addWidget(self.caption)
        layout.addStretch(1)
        layout.addWidget(self.value)

    def set_value(self, text: str) -> None:
        self.value.setText(text)


class SliderRow(QWidget):
    """Caption, live value and a slider over a float range."""

    value_changed = Signal(float)

    def __init__(
        self,
        caption: str,
        minimum: float,
        maximum: float,
        value: float,
        formatter=None,
        hint: str = "",
        steps: int = 1000,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)

        self._minimum = float(minimum)
        self._maximum = float(maximum)
        self._formatter = formatter or (lambda v: f"{v:g}")
        self._steps = steps

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        top.setSpacing(8)

        self.caption = QLabel(caption)
        self.value_label = QLabel(self._formatter(value))
        self.value_label.setFont(theme.mono_font(12, 500))
        self.value_label.setStyleSheet(f"color: {theme.ACCENT};")

        top.addWidget(self.caption)
        top.addStretch(1)
        top.addWidget(self.value_label)

        self.slider = QSlider(Qt.Orientation.Horizontal)
        self.slider.setRange(0, steps)
        self.slider.setValue(self._to_steps(value))
        self.slider.setPageStep(steps // 20)
        self.slider.valueChanged.connect(self._on_change)

        layout.addLayout(top)
        layout.addWidget(self.slider)

        if hint:
            note = QLabel(hint)
            note.setObjectName("Hint")
            note.setWordWrap(True)
            layout.addWidget(note)

    def _to_steps(self, value: float) -> int:
        span = self._maximum - self._minimum
        if span <= 0:
            return 0
        return int(round((float(value) - self._minimum) / span * self._steps))

    def _from_steps(self, steps: int) -> float:
        span = self._maximum - self._minimum
        return self._minimum + (span * steps / self._steps)

    def _on_change(self, steps: int) -> None:
        value = self._from_steps(steps)
        self.value_label.setText(self._formatter(value))
        self.value_changed.emit(value)

    def value(self) -> float:
        return self._from_steps(self.slider.value())

    def set_value(self, value: float) -> None:
        self.slider.blockSignals(True)
        self.slider.setValue(self._to_steps(value))
        self.slider.blockSignals(False)
        self.value_label.setText(self._formatter(self.value()))


class ToggleRow(QWidget):
    """A switch with a caption and an optional explanation."""

    toggled = Signal(bool)

    def __init__(
        self,
        caption: str,
        checked: bool = False,
        hint: str = "",
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(10)

        label = QLabel(caption)
        self.check = QCheckBox()
        self.check.setChecked(bool(checked))
        self.check.toggled.connect(self.toggled)

        row.addWidget(label)
        row.addStretch(1)
        row.addWidget(self.check)
        layout.addLayout(row)

        if hint:
            note = QLabel(hint)
            note.setObjectName("Hint")
            note.setWordWrap(True)
            layout.addWidget(note)

    def is_checked(self) -> bool:
        return self.check.isChecked()

    def set_checked(self, value: bool) -> None:
        self.check.blockSignals(True)
        self.check.setChecked(bool(value))
        self.check.blockSignals(False)


class ComboRow(QWidget):
    """Caption and a drop-down of (label, value) pairs."""

    changed = Signal(object)

    def __init__(
        self,
        caption: str,
        options: Sequence[Tuple[str, object]],
        value: object = None,
        parent: Optional[QWidget] = None,
    ) -> None:
        super().__init__(parent)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(10)

        label = QLabel(caption)
        self.combo = QComboBox()
        for text, option_value in options:
            self.combo.addItem(text, option_value)

        if value is not None:
            index = self.combo.findData(value)
            if index >= 0:
                self.combo.setCurrentIndex(index)

        self.combo.currentIndexChanged.connect(
            lambda _: self.changed.emit(self.value())
        )

        layout.addWidget(label)
        layout.addStretch(1)
        layout.addWidget(self.combo)

    def value(self) -> object:
        return self.combo.currentData()

    def set_value(self, value: object) -> None:
        index = self.combo.findData(value)
        if index >= 0:
            self.combo.blockSignals(True)
            self.combo.setCurrentIndex(index)
            self.combo.blockSignals(False)


class BindingTable(QWidget):
    """One row per gesture, each with the action it fires."""

    changed = Signal()

    def __init__(self, bindings: GestureBindings, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)

        self._combos: Dict[Gesture, QComboBox] = {}
        actions = [(ACTION_LABELS[action], action.value) for action in PointerAction]

        for gesture in BINDABLE_GESTURES:
            row = QHBoxLayout()
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(12)

            name = QLabel(GESTURE_LABELS[gesture])
            name.setMinimumWidth(190)

            combo = QComboBox()
            for text, value in actions:
                combo.addItem(text, value)
            combo.setMinimumWidth(190)

            current = bindings.action_for(gesture)
            index = combo.findData(current.value)
            if index >= 0:
                combo.setCurrentIndex(index)
            combo.currentIndexChanged.connect(lambda _: self.changed.emit())

            row.addWidget(name)
            row.addStretch(1)
            row.addWidget(combo)
            layout.addLayout(row)

            self._combos[gesture] = combo

    def bindings(self) -> GestureBindings:
        mapping = {
            gesture: PointerAction(combo.currentData())
            for gesture, combo in self._combos.items()
        }
        return GestureBindings(mapping=mapping)

    def set_bindings(self, bindings: GestureBindings) -> None:
        for gesture, combo in self._combos.items():
            index = combo.findData(bindings.action_for(gesture).value)
            if index >= 0:
                combo.blockSignals(True)
                combo.setCurrentIndex(index)
                combo.blockSignals(False)


class StatusPill(QLabel):
    """A small capsule that says what the tracker is doing."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setFixedHeight(26)
        self.setMinimumWidth(92)
        self._state = ("", "", False)
        self.set_state("READY", theme.WARN)

    def set_state(self, text: str, colour: str, filled: bool = False) -> None:
        # Restyling a widget every frame is expensive, and at 30 frames a second
        # it is also pointless: the pill rarely changes.
        wanted = (text, colour, filled)
        if wanted == self._state:
            return
        self._state = wanted
        self.setText(text)
        self.setStyleSheet(theme.pill_stylesheet(colour, filled=filled))


class PreviewView(QWidget):
    """The camera frame with the tracked hand drawn over it."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(480, 360)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

        self._image: Optional[QImage] = None
        self._points: List[Tuple[float, float]] = []
        self._fingertip: Optional[Tuple[float, float]] = None
        self._show_region = True
        self._region = (0.15, 0.15, 0.85, 0.85)
        self._message = "waiting for the camera"

    def set_report(self, report) -> None:
        frame = getattr(report, "frame", None)
        if frame is not None and isinstance(frame, np.ndarray):
            height, width = frame.shape[:2]
            image = QImage(
                frame.data, width, height, frame.strides[0], QImage.Format.Format_BGR888
            )
            self._image = image.copy()

        pose = getattr(report, "pose", None)
        if pose is not None:
            aspect = pose.aspect or 1.0
            self._points = [
                (x / aspect, y) for x, y in pose.points
            ]
            self._fingertip = (
                pose.index_tip[0] / aspect,
                pose.index_tip[1],
            )
        else:
            self._points = []
            self._fingertip = None

        self.update()

    def set_message(self, message: str) -> None:
        self._message = message
        self.update()

    def clear(self) -> None:
        self._image = None
        self._points = []
        self._fingertip = None
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(self.rect())
        radius = 14.0
        clip = QPainterPath()
        clip.addRoundedRect(rect, radius, radius)
        painter.setClipPath(clip)

        painter.fillRect(rect, QColor(theme.BG_ALT))

        if self._image is not None:
            image = self._image.scaled(
                self.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            x = (self.width() - image.width()) / 2
            y = (self.height() - image.height()) / 2
            painter.drawImage(QPointF(x, y), image)

            if self._show_region:
                self._paint_region(painter, QRectF(x, y, image.width(), image.height()))
            self._paint_hand(painter, QRectF(x, y, image.width(), image.height()))
        else:
            self._paint_placeholder(painter, rect)

        painter.setClipping(False)
        painter.setPen(QPen(QColor(theme.LINE), 1))
        painter.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)

    def _paint_placeholder(self, painter: QPainter, rect: QRectF) -> None:
        painter.setPen(Qt.PenStyle.NoPen)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomRight())
        gradient.setColorAt(0.0, QColor(theme.PANEL))
        gradient.setColorAt(1.0, QColor(theme.BG_ALT))
        painter.setBrush(gradient)
        painter.drawRect(rect)

        ring = theme.ring_pixmap(64)
        painter.drawPixmap(
            int(rect.center().x() - 32), int(rect.center().y() - 54), ring
        )

        painter.setPen(QColor(theme.TEXT_DIM))
        painter.setFont(theme.ui_font(12))
        painter.drawText(
            rect.adjusted(0, 34, 0, 0),
            Qt.AlignmentFlag.AlignCenter,
            self._message,
        )

    def _paint_region(self, painter: QPainter, rect: QRectF) -> None:
        x0, y0, x1, y1 = self._region
        pen = QPen(QColor(255, 255, 255, 26), 1, Qt.PenStyle.DashLine)
        painter.setPen(pen)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRect(
            QRectF(
                rect.x() + x0 * rect.width(),
                rect.y() + y0 * rect.height(),
                (x1 - x0) * rect.width(),
                (y1 - y0) * rect.height(),
            )
        )

    def _paint_hand(self, painter: QPainter, rect: QRectF) -> None:
        if not self._points:
            return

        def to_screen(point: Tuple[float, float]) -> QPointF:
            return QPointF(
                rect.x() + point[0] * rect.width(),
                rect.y() + point[1] * rect.height(),
            )

        points = [to_screen(point) for point in self._points]

        pen = QPen(QColor(32, 120, 248, 220), 2.4)
        pen.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen)
        for start, end in HAND_CONNECTIONS:
            painter.drawLine(points[start], points[end])

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(240, 240, 248, 230))
        for point in points:
            painter.drawEllipse(point, 2.6, 2.6)

        if self._fingertip is not None:
            tip = to_screen(self._fingertip)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(48, 208, 232, 235), 2))
            painter.drawEllipse(tip, 11, 11)
            painter.setBrush(QColor(48, 208, 232, 60))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(tip, 6, 6)


class MiniScreen(QWidget):
    """A miniature of the screen showing where the pointer is."""

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumHeight(150)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        self._pointer: Optional[Tuple[float, float]] = None
        self._dwell = 0.0
        self._paused = False

    def set_pointer(
        self, pointer: Optional[Tuple[int, int]], screen: Tuple[int, int]
    ) -> None:
        if pointer is None or not screen or screen[0] <= 0 or screen[1] <= 0:
            self._pointer = None
        else:
            self._pointer = (
                pointer[0] / screen[0],
                pointer[1] / screen[1],
            )
        self.update()

    def set_dwell(self, progress: float) -> None:
        self._dwell = max(0.0, min(1.0, float(progress)))
        self.update()

    def set_paused(self, paused: bool) -> None:
        self._paused = bool(paused)
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802 - Qt naming
        return QSize(280, 158)

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = QPainterPath()
        path.addRoundedRect(rect, 10, 10)

        painter.fillPath(path, QColor(theme.BG_ALT))
        painter.setPen(QPen(QColor(theme.LINE), 1))
        painter.drawPath(path)

        grid_pen = QPen(QColor(255, 255, 255, 12), 1)
        painter.setPen(grid_pen)
        for fraction in (0.33, 0.66):
            painter.drawLine(
                QPointF(rect.x() + rect.width() * fraction, rect.y() + 6),
                QPointF(rect.x() + rect.width() * fraction, rect.bottom() - 6),
            )
            painter.drawLine(
                QPointF(rect.x() + 6, rect.y() + rect.height() * fraction),
                QPointF(rect.right() - 6, rect.y() + rect.height() * fraction),
            )

        if self._pointer is None:
            painter.setPen(QColor(theme.TEXT_FAINT))
            painter.setFont(theme.ui_font(11))
            painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, "no pointer yet")
            return

        x = rect.x() + self._pointer[0] * rect.width()
        y = rect.y() + self._pointer[1] * rect.height()
        centre = QPointF(x, y)

        if self._paused:
            colour = QColor(theme.DANGER)
        else:
            colour = QColor(theme.CYAN)

        if self._dwell > 0.0:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(48, 208, 232, 70), 4))
            painter.drawEllipse(centre, 14, 14)
            painter.setPen(QPen(QColor(theme.CYAN), 4))
            painter.drawArc(
                QRectF(x - 14, y - 14, 28, 28), 90 * 16, -int(360 * 16 * self._dwell)
            )

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(colour.red(), colour.green(), colour.blue(), 60))
        painter.drawEllipse(centre, 9, 9)
        painter.setBrush(colour)
        painter.drawEllipse(centre, 4, 4)
