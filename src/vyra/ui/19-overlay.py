"""A small always-on-top hint that never gets in the way.

Two jobs: show how far a hold-to-click has got, and confirm a gesture with a
word when it fires. Both belong next to the pointer, because that is where the
person is looking.

The window is transparent, ignores the mouse entirely and never takes focus, so
it cannot swallow a click or steal a keystroke from whatever is underneath. That
matters more than usual here: this app exists to control the pointer.
"""

from __future__ import annotations

import sys
from typing import Optional

from PySide6.QtCore import QPoint, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QCursor, QGuiApplication, QPainter, QPen
from PySide6.QtWidgets import QWidget

from vyra.ui import theme

WIDTH = 280
HEIGHT = 132
#: Where the cursor sits inside the window, in window coordinates.
ANCHOR = (30, 30)


class CursorOverlay(QWidget):
    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)

        self.setWindowFlags(
            Qt.WindowType.Tool
            | Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.WindowTransparentForInput
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating, True)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        self.setFixedSize(WIDTH, HEIGHT)

        self._dwell = 0.0
        self._toast: Optional[str] = None
        self._toast_timer = QTimer(self)
        self._toast_timer.setSingleShot(True)
        self._toast_timer.setInterval(750)
        self._toast_timer.timeout.connect(self._clear_toast)

        self._click_through_applied = False

    # -- public -------------------------------------------------------------

    def update_state(self, dwell: float, toast: Optional[str]) -> None:
        """Called on every frame with the hold progress and any new message."""

        changed = False

        if abs(dwell - self._dwell) > 0.01:
            self._dwell = dwell
            changed = True

        if toast and toast != self._toast:
            self._toast = toast
            self._toast_timer.start()
            changed = True

        if self._dwell <= 0.0 and self._toast is None:
            if self.isVisible():
                self.hide()
            return

        self._reposition()
        if not self.isVisible():
            self.show()
        if changed:
            self.update()

    def _clear_toast(self) -> None:
        self._toast = None
        if self._dwell <= 0.0:
            self.hide()
        else:
            self.update()

    # -- placement ----------------------------------------------------------

    def _reposition(self) -> None:
        cursor = QCursor.pos()
        screen = QGuiApplication.screenAt(cursor) or QGuiApplication.primaryScreen()
        geometry = screen.availableGeometry()

        x = cursor.x() - ANCHOR[0]
        y = cursor.y() - ANCHOR[1]

        x = min(max(x, geometry.left()), geometry.right() - WIDTH)
        y = min(max(y, geometry.top()), geometry.bottom() - HEIGHT)

        self.move(QPoint(x, y))

    def showEvent(self, event) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        if not self._click_through_applied:
            self._click_through_applied = True
            self._apply_click_through()

    def _apply_click_through(self) -> None:
        """Belt and braces: Qt asks, and Windows is told as well."""

        if not sys.platform.startswith("win"):
            return
        try:  # pragma: no cover - Windows only
            import ctypes

            hwnd = int(self.winId())
            user32 = ctypes.windll.user32
            get_window_long = user32.GetWindowLongPtrW
            set_window_long = user32.SetWindowLongPtrW

            ex_style = get_window_long(hwnd, -20)
            ex_style |= 0x00000020  # WS_EX_TRANSPARENT
            ex_style |= 0x00080000  # WS_EX_LAYERED
            ex_style |= 0x08000000  # WS_EX_NOACTIVATE
            set_window_long(hwnd, -20, ex_style)
        except Exception:
            pass

    # -- painting -----------------------------------------------------------

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt naming
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)

        anchor = QRectF(ANCHOR[0] - 16, ANCHOR[1] - 16, 32, 32)

        if self._dwell > 0.0:
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(QPen(QColor(48, 208, 232, 60), 5))
            painter.drawEllipse(anchor)
            painter.setPen(QPen(QColor(theme.CYAN), 5))
            painter.drawArc(anchor, 90 * 16, -int(360 * 16 * self._dwell))

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(32, 120, 248, 190))
        painter.drawEllipse(QRectF(ANCHOR[0] - 4, ANCHOR[1] - 4, 8, 8))

        if self._toast:
            self._paint_toast(painter)

    def _paint_toast(self, painter: QPainter) -> None:
        text = self._toast or ""
        font = theme.ui_font(11, 600, spacing=40)
        painter.setFont(font)

        metrics = painter.fontMetrics()
        width = min(WIDTH - 56, metrics.horizontalAdvance(text) + 26)
        rect = QRectF(56, ANCHOR[1] - 15, width, 30)

        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(10, 16, 26, 236))
        painter.drawRoundedRect(rect, 15, 15)

        painter.setPen(QPen(QColor(theme.ACCENT), 1))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawRoundedRect(rect, 15, 15)

        painter.setPen(QColor(theme.TEXT))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
