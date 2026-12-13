"""Fit the active region to how the user actually moves their hand.

Four targets, in order. Hold the fingertip on each one until it fills, and the
box that maps to the screen is fitted to where the hand really reached, instead
of the default middle of the frame.

It runs on the frames the engine is already producing, so the camera is never
opened twice and nothing else has to stop.
"""

from __future__ import annotations

from typing import List, Optional, Tuple

import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QColor, QImage, QPainter, QPen
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from vyra.core.mapping import region_from_points
from vyra.ui import theme

TARGETS: Tuple[Tuple[float, float, str], ...] = (
    (0.22, 0.22, "top left"),
    (0.78, 0.22, "top right"),
    (0.78, 0.78, "bottom right"),
    (0.22, 0.78, "bottom left"),
)

#: Fingertip distance from the target that counts as "on it", in widget pixels.
HIT_RADIUS = 42
#: Frames the fingertip has to stay on target before it is recorded.
FRAMES_TO_CONFIRM = 12


class TargetView(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)
        self.setMinimumSize(560, 420)
        self._image: Optional[QImage] = None
        self._tip: Optional[Tuple[float, float]] = None
        self._target: Optional[Tuple[float, float]] = None
        self._progress = 0.0

    def set_frame(self, frame, tip, target, progress: float) -> None:
        if isinstance(frame, np.ndarray):
            height, width = frame.shape[:2]
            image = QImage(
                frame.data, width, height, frame.strides[0], QImage.Format.Format_BGR888
            )
            self._image = image.copy()
        self._tip = tip
        self._target = target
        self._progress = progress
        self.update()

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        rect = QRectF(self.rect())
        painter.fillRect(rect, QColor(theme.BG_ALT))

        if self._image is not None:
            image = self._image.scaled(
                self.size(),
                Qt.AspectRatioMode.KeepAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
            painter.drawImage(
                QPointF(
                    (self.width() - image.width()) / 2,
                    (self.height() - image.height()) / 2,
                ),
                image,
            )

        if self._target is not None:
            centre = QPointF(
                self._target[0] * self.width(), self._target[1] * self.height()
            )
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(48, 208, 232, 90), 2))
            painter.drawEllipse(centre, HIT_RADIUS, HIT_RADIUS)
            painter.setPen(QPen(QColor(theme.CYAN), 3))
            painter.drawArc(
                QRectF(centre.x() - 26, centre.y() - 26, 52, 52),
                90 * 16,
                -int(360 * 16 * self._progress),
            )
            painter.setBrush(QColor(theme.CYAN))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.drawEllipse(centre, 5, 5)

        if self._tip is not None:
            tip = QPointF(self._tip[0] * self.width(), self._tip[1] * self.height())
            painter.setBrush(QColor(theme.ACCENT))
            painter.setPen(QPen(QColor(255, 255, 255, 200), 2))
            painter.drawEllipse(tip, 7, 7)


class CalibrationDialog(QDialog):
    region_ready = Signal(object)

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)

        self.setWindowTitle("VYRA calibration")
        self.setMinimumSize(760, 560)
        self.setStyleSheet(theme.STYLESHEET)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)

        self._index = 0
        self._streak = 0
        self._samples: List[Tuple[float, float]] = []
        self._done = False

        outer = QVBoxLayout(self)
        outer.setContentsMargins(20, 18, 20, 18)
        outer.setSpacing(14)

        self.instruction = QLabel("Point at the top left dot and hold your finger on it.")
        self.instruction.setFont(theme.ui_font(15, 600))
        self.instruction.setWordWrap(True)

        self.view = TargetView()
        outer.addWidget(self.instruction)
        outer.addWidget(self.view, 1)

        footer = QHBoxLayout()
        self.status = QLabel("0 of 4 recorded")
        self.status.setObjectName("Hint")

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)
        footer.addWidget(self.status)
        footer.addStretch(1)
        footer.addWidget(cancel)

        outer.addLayout(footer)

    # -- fed by the app -----------------------------------------------------

    def feed(self, report) -> None:
        if self._done:
            return

        pose = getattr(report, "pose", None)
        frame = getattr(report, "frame", None)

        tip = None
        if pose is not None:
            aspect = pose.aspect or 1.0
            tip = (pose.index_tip[0] / aspect, pose.index_tip[1])

        target = TARGETS[self._index]
        progress = min(1.0, self._streak / FRAMES_TO_CONFIRM)

        if tip is not None:
            distance = (
                (tip[0] - target[0]) ** 2 + (tip[1] - target[1]) ** 2
            ) ** 0.5
            if distance < 0.09:
                self._streak += 1
            else:
                self._streak = max(0, self._streak - 1)

            if self._streak >= FRAMES_TO_CONFIRM:
                self._samples.append(tip)
                self._streak = 0
                self._advance()

        self.view.set_frame(frame, tip, (target[0], target[1]), progress)

    def _advance(self) -> None:
        self._index += 1
        self.status.setText(f"{len(self._samples)} of 4 recorded")

        if self._index >= len(TARGETS):
            self._finish()
            return

        name = TARGETS[self._index][2]
        self.instruction.setText(f"Now the {name} dot, and hold.")

    def _finish(self) -> None:
        self._done = True
        try:
            region = region_from_points(self._samples)
        except ValueError:
            self.instruction.setText("Not enough data, nothing saved.")
            return

        self.region_ready.emit(region)
        self.accept()
