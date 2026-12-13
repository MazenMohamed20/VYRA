"""The first run.

Three screens, and none of them is an empty window with no explanation: pick the
camera while watching it, try the three gestures that matter, then start. The
camera preview is live throughout, so "it is not detecting me" turns into "my
hand is out of frame" before the app is even running.
"""

from __future__ import annotations

from types import SimpleNamespace
from typing import Optional

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from vyra.config import Config
from vyra.gestures.classifier import Gesture, GestureClassifier
from vyra.gestures.hands import best_pose
from vyra.input.camera import Camera, list_cameras
from vyra.ui import theme
from vyra.ui.widgets import Card, ComboRow, PreviewView

STEPS = (
    (Gesture.POINT, "Point with your index finger", "The cursor follows the tip."),
    (Gesture.PINCH, "Pinch thumb and index", "A quick pinch clicks."),
    (Gesture.PALM, "Open palm, held for a second", "Pauses and resumes control."),
)


class OnboardingWindow(QDialog):
    finished_setup = Signal(object)

    def __init__(self, config: Config, parent: Optional[QWidget] = None) -> None:
        super().__init__(parent)

        self._config = config
        self._capture: Optional[Camera] = None
        self._detector = None
        self._classifier = GestureClassifier()
        self._last_gesture = Gesture.NONE
        self._streak = 0
        self._completed: set[Gesture] = set()

        self.setWindowTitle("VYRA setup")
        self.setMinimumSize(820, 640)
        self.resize(880, 680)
        self.setStyleSheet(theme.STYLESHEET)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        outer.addWidget(self._build_header())

        self.stack = QStackedWidget()
        self.stack.addWidget(self._build_camera_page())
        self.stack.addWidget(self._build_gesture_page())
        self.stack.addWidget(self._build_ready_page())
        outer.addWidget(self.stack, 1)

        outer.addWidget(self._build_footer())

        self._timer = QTimer(self)
        self._timer.setInterval(33)
        self._timer.timeout.connect(self._tick)

    # -- pages --------------------------------------------------------------

    def _build_header(self) -> QWidget:
        header = QFrame()
        header.setObjectName("Header")
        header.setFixedHeight(72)

        layout = QHBoxLayout(header)
        layout.setContentsMargins(22, 0, 22, 0)
        layout.setSpacing(12)

        logo = QLabel()
        logo.setPixmap(theme.ring_pixmap(28))
        logo.setFixedSize(28, 28)

        title = QLabel("First run")
        title.setFont(theme.ui_font(16, 600))

        self.step_label = QLabel("Step 1 of 3")
        self.step_label.setObjectName("Hint")

        layout.addWidget(logo)
        layout.addWidget(title)
        layout.addStretch(1)
        layout.addWidget(self.step_label)
        return header

    def _build_camera_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("Root")
        layout = QHBoxLayout(page)
        layout.setContentsMargins(22, 20, 22, 10)
        layout.setSpacing(18)

        self.preview = PreviewView()
        layout.addWidget(self.preview, 1)

        side = Card("Camera")
        heading = QLabel("Choose the camera\nVYRA should use.")
        heading.setFont(theme.ui_font(17, 600))
        heading.setWordWrap(True)

        devices = [(label, index) for index, label in self._scan()]
        self.camera_combo = ComboRow("Device", devices, self._config.camera_index)

        note = QLabel(
            "Sit so your hand is inside the frame at about arm's length. "
            "Good light on the palm matters more than a good camera."
        )
        note.setObjectName("Hint")
        note.setWordWrap(True)

        self.camera_state = QLabel("")
        self.camera_state.setObjectName("Dim")

        side.body.addWidget(heading)
        side.body.addWidget(self.camera_combo)
        side.body.addWidget(note)
        side.body.addStretch(1)
        side.body.addWidget(self.camera_state)
        side.setFixedWidth(300)

        layout.addWidget(side)
        return page

    def _build_gesture_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("Root")
        layout = QHBoxLayout(page)
        layout.setContentsMargins(22, 20, 22, 10)
        layout.setSpacing(18)

        self.gesture_preview = PreviewView()
        layout.addWidget(self.gesture_preview, 1)

        side = Card("Try these three")
        self.step_rows = {}
        side.body.setSpacing(14)
        for gesture, title, detail in STEPS:
            row = QWidget()
            row_layout = QVBoxLayout(row)
            row_layout.setContentsMargins(0, 0, 0, 0)
            row_layout.setSpacing(2)

            name = QLabel(title)
            name.setFont(theme.ui_font(13, 600))
            description = QLabel(detail)
            description.setObjectName("Hint")
            description.setWordWrap(True)

            row_layout.addWidget(name)
            row_layout.addWidget(description)
            side.body.addWidget(row)

            self.step_rows[gesture] = name

        hint = QLabel("Detected gestures tick green. You can skip any of them.")
        hint.setObjectName("Hint")
        hint.setWordWrap(True)
        side.body.addStretch(1)
        side.body.addWidget(hint)
        side.setFixedWidth(300)

        layout.addWidget(side)
        return page

    def _build_ready_page(self) -> QWidget:
        page = QWidget()
        page.setObjectName("Root")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(60, 40, 60, 20)
        layout.setSpacing(14)

        ring = QLabel()
        ring.setPixmap(theme.ring_pixmap(72))
        ring.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        title = QLabel("You are ready.")
        title.setFont(theme.ui_font(24, 600))
        title.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        body = QLabel(
            "VYRA starts with control live. The preview window shows what it is "
            "reading at any moment; the tray icon pauses it.\n\n"
            "Ctrl + Alt + Q stops it from anywhere, even when the window is not "
            "in front. If the pointer ever feels wrong, press it and start again."
        )
        body.setObjectName("Dim")
        body.setWordWrap(True)
        body.setAlignment(Qt.AlignmentFlag.AlignHCenter)

        layout.addStretch(1)
        layout.addWidget(ring)
        layout.addWidget(title)
        layout.addWidget(body)
        layout.addStretch(1)
        return page

    def _build_footer(self) -> QWidget:
        footer = QWidget()
        footer.setFixedHeight(74)

        layout = QHBoxLayout(footer)
        layout.setContentsMargins(22, 10, 22, 18)
        layout.setSpacing(10)

        self.back_button = QPushButton("Back")
        self.back_button.setObjectName("Ghost")
        self.back_button.clicked.connect(self._go_back)

        self.skip_button = QPushButton("Skip the test")
        self.skip_button.setObjectName("Ghost")
        self.skip_button.clicked.connect(lambda: self.stack.setCurrentIndex(2))

        self.next_button = QPushButton("Continue")
        self.next_button.setObjectName("Primary")
        self.next_button.clicked.connect(self._go_next)

        layout.addWidget(self.back_button)
        layout.addStretch(1)
        layout.addWidget(self.skip_button)
        layout.addWidget(self.next_button)
        return footer

    # -- camera -------------------------------------------------------------

    def _scan(self):
        try:
            found = list_cameras(max_index=4)
        except Exception:
            found = []
        if not found:
            found = [(self._config.camera_index, "Camera 0")]
        return found

    def start(self) -> None:
        self._open_camera()
        self._timer.start()

    def _open_camera(self) -> None:
        self._close_camera()

        index = self.camera_combo.value()
        if not isinstance(index, int):
            index = self._config.camera_index

        try:
            camera = Camera(camera_index=index, width=640, height=480)
            camera.open()
            self._capture = camera
            self.camera_state.setText(f"Camera {index} is open")
        except Exception as exc:
            self._capture = None
            self.camera_state.setText(f"Could not open camera {index}: {exc}")
            self.preview.set_message("no camera")
            self.gesture_preview.set_message("no camera")
            return

        try:
            from vyra.vision.hand_detector import HandDetector

            self._detector = HandDetector(num_hands=1)
            self._detector.open()
        except Exception as exc:
            self._detector = None
            self.camera_state.setText(f"Hand model failed to load: {exc}")

    def _close_camera(self) -> None:
        if self._detector is not None:
            try:
                self._detector.close()
            except Exception:
                pass
            self._detector = None
        if self._capture is not None:
            try:
                self._capture.release()
            except Exception:
                pass
            self._capture = None

    def _tick(self) -> None:
        if self._capture is None:
            return

        try:
            frame = self._capture.read()
        except Exception:
            return

        pose = None
        if self._detector is not None:
            try:
                result = self._detector.detect(frame)
                pose = best_pose(result, aspect=frame.shape[1] / frame.shape[0])
            except Exception:
                pose = None

        report = SimpleNamespace(frame=frame, pose=pose)
        index = self.stack.currentIndex()
        if index == 0:
            self.preview.set_report(report)
        elif index == 1:
            self.gesture_preview.set_report(report)
            self._track_gesture(pose)

    def _track_gesture(self, pose) -> None:
        gesture = self._classifier.classify(pose)

        if gesture is self._last_gesture:
            self._streak += 1
        else:
            self._last_gesture = gesture
            self._streak = 1

        if self._streak < 3:
            return

        for wanted, _title, _detail in STEPS:
            if gesture is wanted and wanted not in self._completed:
                self._completed.add(wanted)
                label = self.step_rows[wanted]
                label.setStyleSheet(f"color: {theme.GOOD};")
                label.setText(label.text() + "  ✓")

    # -- navigation ---------------------------------------------------------

    def _go_next(self) -> None:
        index = self.stack.currentIndex()

        if index == 0:
            self.stack.setCurrentIndex(1)
            self.step_label.setText("Step 2 of 3")
            self.back_button.setEnabled(True)
            return

        if index == 1:
            self.stack.setCurrentIndex(2)
            self.step_label.setText("Step 3 of 3")
            self.skip_button.setVisible(False)
            self.next_button.setText("Start VYRA")
            return

        self._finish()

    def _go_back(self) -> None:
        index = self.stack.currentIndex()
        if index == 0:
            return

        self.stack.setCurrentIndex(index - 1)
        self.step_label.setText(f"Step {index} of 3")
        self.skip_button.setVisible(True)
        self.next_button.setText("Continue")

    def _finish(self) -> None:
        index = self.camera_combo.value()
        if isinstance(index, int):
            self._config.camera_index = index
        self._config.first_run_done = True

        self._timer.stop()
        self._close_camera()
        self.finished_setup.emit(self._config)
        self.accept()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802 - Qt naming
        self._timer.stop()
        self._close_camera()
        super().closeEvent(event)
