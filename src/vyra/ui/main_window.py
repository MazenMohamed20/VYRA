"""The window he looks at while it works.

Everything here answers "what is it doing and why": the camera with the hand
drawn on it, the gesture it is reading, the action that gesture fires, and a
small map of the screen showing where the pointer is and how far a hold-to-click
has got.
"""

from __future__ import annotations

import sys
from typing import Optional

from PySide6.QtCore import QTimer, Signal
from PySide6.QtGui import QCloseEvent, QShowEvent
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from vyra import __version__
from vyra.gestures.bindings import ACTION_LABELS, GESTURE_LABELS
from vyra.gestures.classifier import Gesture
from vyra.runtime.engine import FrameReport
from vyra.ui import theme
from vyra.ui.widgets import Card, LabeledValue, MiniScreen, PreviewView, StatusPill


class MainWindow(QMainWindow):
    settings_requested = Signal()
    calibrate_requested = Signal()
    quit_requested = Signal()
    pause_requested = Signal()
    hidden_to_tray = Signal()

    def __init__(self, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)

        self.setWindowTitle("VYRA")
        self.setMinimumSize(1040, 660)
        self.resize(1180, 720)

        self._tray_available = False
        self._last_report: Optional[FrameReport] = None
        self._paused = False
        self._stale = QTimer(self)
        self._stale.setInterval(1200)
        self._stale.setSingleShot(True)
        self._stale.timeout.connect(self._on_stale)

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)

        outer = QVBoxLayout(root)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        outer.addWidget(self._build_header())
        outer.addWidget(self._build_body(), 1)
        outer.addWidget(self._build_footer())

        self._stale.start()

    # -- construction -------------------------------------------------------

    def _build_header(self) -> QWidget:
        header = QFrame()
        header.setObjectName("Header")
        header.setFixedHeight(74)

        layout = QHBoxLayout(header)
        layout.setContentsMargins(22, 0, 22, 0)
        layout.setSpacing(14)

        logo = QLabel()
        logo.setPixmap(theme.ring_pixmap(34))
        logo.setFixedSize(34, 34)

        names = QVBoxLayout()
        names.setContentsMargins(0, 0, 0, 0)
        names.setSpacing(1)

        wordmark = QLabel("VYRA")
        wordmark.setObjectName("Wordmark")
        wordmark.setFont(theme.ui_font(17, 700, spacing=40))

        tagline = QLabel("YOUR HANDS. YOUR COMMANDS.")
        tagline.setObjectName("Tagline")
        tagline.setFont(theme.ui_font(8, 600, spacing=180))

        names.addWidget(wordmark)
        names.addWidget(tagline)

        self.status_pill = StatusPill()
        self.fps_label = QLabel("-- fps")
        self.fps_label.setObjectName("Hint")
        self.fps_label.setFont(theme.mono_font(11))

        version = QLabel(f"v{__version__}")
        version.setObjectName("Hint")

        layout.addWidget(logo)
        layout.addLayout(names)
        layout.addSpacing(6)
        layout.addWidget(version)
        layout.addStretch(1)
        layout.addWidget(self.fps_label)
        layout.addWidget(self.status_pill)

        return header

    def _build_body(self) -> QWidget:
        body = QWidget()
        layout = QHBoxLayout(body)
        layout.setContentsMargins(22, 18, 22, 8)
        layout.setSpacing(18)

        self.preview = PreviewView()
        layout.addWidget(self.preview, 1)

        column = QWidget()
        column.setFixedWidth(320)
        column_layout = QVBoxLayout(column)
        column_layout.setContentsMargins(0, 0, 0, 0)
        column_layout.setSpacing(14)

        gesture_card = Card("Reading")
        self.gesture_label = QLabel("No hand")
        self.gesture_label.setObjectName("BigValue")
        self.gesture_label.setFont(theme.ui_font(20, 600))
        self.action_label = QLabel("nothing bound")
        self.action_label.setObjectName("Dim")
        self.action_label.setWordWrap(True)

        gesture_card.body.addWidget(self.gesture_label)
        gesture_card.body.addWidget(self.action_label)
        column_layout.addWidget(gesture_card)

        pointer_card = Card("Pointer")
        self.mini_screen = MiniScreen()
        self.dwell_hint = QLabel("")
        self.dwell_hint.setObjectName("Hint")
        self.dwell_hint.setWordWrap(True)
        pointer_card.body.addWidget(self.mini_screen)
        pointer_card.body.addWidget(self.dwell_hint)
        column_layout.addWidget(pointer_card)

        session_card = Card("This session")
        self.fps_row = LabeledValue("Frames", "0")
        self.clicks_row = LabeledValue("Clicks", "0")
        self.drags_row = LabeledValue("Drags", "0")
        self.scroll_row = LabeledValue("Scroll", "0")
        for row in (self.fps_row, self.clicks_row, self.drags_row, self.scroll_row):
            session_card.body.addWidget(row)
        column_layout.addWidget(session_card)

        column_layout.addStretch(1)
        layout.addWidget(column)

        return body

    def _build_footer(self) -> QWidget:
        footer = QWidget()
        footer.setFixedHeight(70)

        layout = QHBoxLayout(footer)
        layout.setContentsMargins(22, 12, 22, 16)
        layout.setSpacing(10)

        self.pause_button = QPushButton("Pause")
        self.pause_button.setObjectName("Primary")
        self.pause_button.clicked.connect(self.pause_requested)

        settings_button = QPushButton("Settings")
        settings_button.clicked.connect(self.settings_requested)

        calibrate_button = QPushButton("Calibrate")
        calibrate_button.setObjectName("Ghost")
        calibrate_button.clicked.connect(self.calibrate_requested)

        quit_button = QPushButton("Quit")
        quit_button.setObjectName("Danger")
        quit_button.clicked.connect(self.quit_requested)

        hint = QLabel("Ctrl + Alt + Q stops VYRA from anywhere")
        hint.setObjectName("Hint")

        layout.addWidget(self.pause_button)
        layout.addWidget(settings_button)
        layout.addWidget(calibrate_button)
        layout.addStretch(1)
        layout.addWidget(hint)
        layout.addWidget(quit_button)

        return footer

    # -- state --------------------------------------------------------------

    def set_tray_available(self, available: bool) -> None:
        self._tray_available = available

    def set_paused(self, paused: bool) -> None:
        paused = bool(paused)
        if paused == self._paused:
            return
        self._paused = paused
        self.pause_button.setText("Resume" if paused else "Pause")
        self.mini_screen.set_paused(paused)
        self.status_pill.set_state(
            "PAUSED" if paused else "CONTROL",
            theme.DANGER if paused else theme.GOOD,
            filled=paused,
        )

    def set_status(self, text: str, colour: str) -> None:
        self.status_pill.set_state(text, colour)

    def show_message(self, message: str) -> None:
        self.preview.set_message(message)

    def _on_stale(self) -> None:
        self.preview.set_message("no frames arriving")
        self.status_pill.set_state("NO CAMERA", theme.DANGER)

    def update_report(self, report: FrameReport) -> None:
        self._last_report = report
        self._stale.start()

        self.preview.set_report(report)

        state = report.state
        if state is not None:
            self.set_paused(state.paused)
            self.status_pill.set_state(
                "PAUSED" if state.paused else "CONTROL",
                theme.DANGER if state.paused else theme.GOOD,
                filled=state.paused,
            )

        gesture = report.stable
        if gesture in GESTURE_LABELS:
            self.gesture_label.setText(GESTURE_LABELS[gesture])
        elif gesture is Gesture.NONE:
            self.gesture_label.setText("No hand")
        else:
            self.gesture_label.setText(gesture.label.capitalize())

        action = report.action
        self.action_label.setText(f"\u2192 {ACTION_LABELS[action]}")

        self.fps_label.setText(f"{report.fps:4.1f} fps")
        self.mini_screen.set_pointer(report.target, report.screen)

        dwell = getattr(state, "dwell_progress", 0.0) if state is not None else 0.0
        self.mini_screen.set_dwell(dwell)
        if dwell > 0.02:
            self.dwell_hint.setText(f"holding still: {int(dwell * 100)}% to a click")
        else:
            self.dwell_hint.setText(
                "Hold the pointer still to click, or pinch."
            )

        stats = report.stats
        if stats is not None:
            self.fps_row.set_value(f"{stats.frames:,}")
            self.clicks_row.set_value(str(stats.clicks))
            self.drags_row.set_value(str(stats.drags))
            self.scroll_row.set_value(str(stats.scroll_ticks))

        if state is not None and state.last_event:
            self.status_pill.setToolTip(state.last_event)

    # -- window behaviour ---------------------------------------------------

    def showEvent(self, event: QShowEvent) -> None:  # noqa: N802 - Qt naming
        super().showEvent(event)
        self._apply_dark_title_bar()

    def _apply_dark_title_bar(self) -> None:
        if not sys.platform.startswith("win"):
            return
        try:  # pragma: no cover - Windows only
            import ctypes

            value = ctypes.c_int(1)
            hwnd = int(self.winId())
            ctypes.windll.dwmapi.DwmSetWindowAttribute(
                hwnd, 20, ctypes.byref(value), ctypes.sizeof(value)
            )
        except Exception:
            pass

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt naming
        if self._tray_available:
            event.ignore()
            self.hide()
            self.hidden_to_tray.emit()
            return
        event.accept()
        self.quit_requested.emit()
