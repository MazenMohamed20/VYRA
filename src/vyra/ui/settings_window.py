"""Settings, without touching a config file.

Every control here writes to the same ``Config`` the engine reads, so saving
applies straight away: the pointer curve and the bindings are swapped in the
running loop, and the camera is reopened if the device or its size changed.

Values are shown as the thing they change rather than as the number underneath:
"Pinch distance" with a note saying which way to drag when pinching is hard,
not a bare 0.42.
"""

from __future__ import annotations

import copy
from typing import Optional

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from vyra.config import Config, default_config_path
from vyra.gestures.bindings import GestureBindings
from vyra.ui import theme
from vyra.ui.widgets import BindingTable, Card, ComboRow, SliderRow, ToggleRow

RESOLUTIONS = [(640, 480), (800, 600), (1280, 720), (1920, 1080)]

ACCELERATION_OPTIONS = [
    ("Off", "off"),
    ("Medium", "medium"),
    ("Strong", "strong"),
]


class SettingsWindow(QDialog):
    saved = Signal(object)

    def __init__(
        self,
        config: Config,
        parent: Optional[QWidget] = None,
        scan_cameras: bool = True,
    ) -> None:
        super().__init__(parent)

        self._config = copy.deepcopy(config)
        self._scan_cameras_enabled = scan_cameras

        self.setWindowTitle("VYRA settings")
        self.setMinimumSize(760, 720)
        self.resize(800, 780)
        self.setStyleSheet(theme.STYLESHEET)
        self.setWindowFlag(Qt.WindowType.WindowContextHelpButtonHint, False)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        outer.addWidget(self._build_header())

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)

        page = QWidget()
        page.setObjectName("Root")
        self._page = QVBoxLayout(page)
        self._page.setContentsMargins(22, 6, 22, 18)
        self._page.setSpacing(14)

        self._build_cursor_section()
        self._build_click_section()
        self._build_camera_section()
        self._build_gesture_section()
        self._page.addStretch(1)

        scroll.setWidget(page)
        outer.addWidget(scroll, 1)
        outer.addWidget(self._build_footer())

    # -- sections -----------------------------------------------------------

    def _build_header(self) -> QWidget:
        header = QFrame()
        header.setObjectName("Header")
        header.setFixedHeight(72)

        layout = QHBoxLayout(header)
        layout.setContentsMargins(22, 0, 22, 0)
        layout.setSpacing(12)

        logo = QLabel()
        logo.setPixmap(theme.ring_pixmap(26))
        logo.setFixedSize(26, 26)

        title = QLabel("Settings")
        title.setFont(theme.ui_font(17, 600))

        path = QLabel(str(default_config_path()))
        path.setObjectName("Hint")

        layout.addWidget(logo)
        layout.addWidget(title)
        layout.addStretch(1)
        layout.addWidget(path)

        return header

    def _build_cursor_section(self) -> None:
        card = Card("Cursor")

        self.speed = SliderRow(
            "Speed",
            0.5,
            3.0,
            self._config.pointer_speed,
            formatter=lambda value: f"{value:.2f}x",
            hint="Higher means less hand travel for the same screen distance.",
        )
        self.smoothing = SliderRow(
            "Smoothing",
            0.0,
            1.0,
            self._config.smoothing,
            formatter=lambda value: f"{value:.2f}",
            hint="Higher is calmer. The cursor keeps up because of the prediction below.",
        )
        self.acceleration = ComboRow(
            "Prediction", ACCELERATION_OPTIONS, self._config.acceleration
        )
        self.deadzone = SliderRow(
            "Deadzone",
            0.0,
            10.0,
            self._config.deadzone_px,
            formatter=lambda value: f"{value:.1f} px",
            hint="Moves smaller than this are ignored, so a still hand stays still.",
        )

        for widget in (self.speed, self.smoothing, self.acceleration, self.deadzone):
            card.body.addWidget(widget)
        self._page.addWidget(card)

    def _build_click_section(self) -> None:
        card = Card("Clicking")

        self.dwell_enabled = ToggleRow(
            "Click by holding still",
            self._config.dwell_enabled,
            "Rest the pointer on something and it clicks after the time below. "
            "The easiest way in if pinching is awkward.",
        )
        self.dwell_time = SliderRow(
            "Hold time",
            0.5,
            2.5,
            self._config.dwell_time_s,
            formatter=lambda value: f"{value:.1f} s",
        )
        self.pinch = SliderRow(
            "Pinch distance",
            0.25,
            0.65,
            self._config.pinch_close,
            formatter=lambda value: f"{value:.2f}",
            hint="Raise it if pinching is hard to trigger, lower it if clicks fire by accident.",
        )
        self.drag_hold = SliderRow(
            "Hold to drag",
            0.15,
            0.8,
            self._config.drag_hold_s,
            formatter=lambda value: f"{value:.2f} s",
            hint="How long a pinch has to be held before it starts dragging.",
        )

        for widget in (
            self.dwell_enabled,
            self.dwell_time,
            self.pinch,
            self.drag_hold,
        ):
            card.body.addWidget(widget)
        self._page.addWidget(card)

    def _build_camera_section(self) -> None:
        card = Card("Camera")

        devices = [(label, index) for index, label in self._scan_cameras()]
        self.camera = ComboRow("Device", devices, self._config.camera_index)

        resolutions = [
            (f"{width} x {height}", (width, height)) for width, height in RESOLUTIONS
        ]
        current = (self._config.frame_width, self._config.frame_height)
        self.resolution = ComboRow("Resolution", resolutions, current)
        self.mirror = ToggleRow(
            "Mirror the image",
            self._config.mirror,
            "On for a selfie view, which is what pointing expects.",
        )

        for widget in (self.camera, self.resolution, self.mirror):
            card.body.addWidget(widget)
        self._page.addWidget(card)

    def _build_gesture_section(self) -> None:
        card = Card("What each gesture does")
        note = QLabel(
            "The gesture stays the same; the action is yours to choose. "
            "Move the cursor is the one that has to stay somewhere."
        )
        note.setObjectName("Hint")
        note.setWordWrap(True)

        self.binding_table = BindingTable(
            GestureBindings.from_dict(self._config.bindings)
        )

        card.body.addWidget(note)
        card.body.addWidget(self.binding_table)
        self._page.addWidget(card)

    def _build_footer(self) -> QWidget:
        footer = QWidget()
        footer.setFixedHeight(72)

        layout = QHBoxLayout(footer)
        layout.setContentsMargins(22, 10, 22, 18)
        layout.setSpacing(10)

        reset = QPushButton("Reset to defaults")
        reset.setObjectName("Ghost")
        reset.clicked.connect(self._on_reset)

        cancel = QPushButton("Cancel")
        cancel.clicked.connect(self.reject)

        save = QPushButton("Save")
        save.setObjectName("Primary")
        save.setDefault(True)
        save.clicked.connect(self._on_save)

        layout.addWidget(reset)
        layout.addStretch(1)
        layout.addWidget(cancel)
        layout.addWidget(save)

        return footer

    # -- behaviour ----------------------------------------------------------

    def _scan_cameras(self):
        if not self._scan_cameras_enabled:
            return [(self._config.camera_index, f"Camera {self._config.camera_index}")]

        QGuiApplication.setOverrideCursor(Qt.CursorShape.WaitCursor)
        try:
            from vyra.input.camera import list_cameras

            found = list_cameras(max_index=4)
        except Exception:
            found = []
        finally:
            QGuiApplication.restoreOverrideCursor()

        if not found:
            found = [(self._config.camera_index, f"Camera {self._config.camera_index}")]
        return found

    def _on_reset(self) -> None:
        defaults = Config()
        self.speed.set_value(defaults.pointer_speed)
        self.smoothing.set_value(defaults.smoothing)
        self.acceleration.set_value(defaults.acceleration)
        self.deadzone.set_value(defaults.deadzone_px)
        self.dwell_enabled.set_checked(defaults.dwell_enabled)
        self.dwell_time.set_value(defaults.dwell_time_s)
        self.pinch.set_value(defaults.pinch_close)
        self.drag_hold.set_value(defaults.drag_hold_s)
        self.mirror.set_checked(defaults.mirror)
        self.binding_table.set_bindings(GestureBindings())

    def _on_save(self) -> None:
        config = copy.deepcopy(self._config)

        config.pointer_speed = round(self.speed.value(), 2)
        config.smoothing = round(self.smoothing.value(), 2)
        config.acceleration = str(self.acceleration.value())
        config.deadzone_px = round(self.deadzone.value(), 1)

        config.dwell_enabled = self.dwell_enabled.is_checked()
        config.dwell_time_s = round(self.dwell_time.value(), 2)
        config.drag_hold_s = round(self.drag_hold.value(), 2)

        pinch_close = round(self.pinch.value(), 2)
        config.pinch_close = pinch_close
        config.pinch_open = min(0.9, round(pinch_close + 0.2, 2))

        camera = self.camera.value()
        if isinstance(camera, int):
            config.camera_index = camera
        resolution = self.resolution.value()
        if isinstance(resolution, tuple) and len(resolution) == 2:
            config.frame_width, config.frame_height = resolution
        config.mirror = self.mirror.is_checked()

        config.bindings = self.binding_table.bindings().to_dict()

        # The filter overrides must not fight the smoothing slider.
        config.min_cutoff = None
        config.beta = None

        self.saved.emit(config)
        self.accept()

    def camera_changed(self) -> bool:
        camera = self.camera.value()
        resolution = self.resolution.value()
        return (
            camera != self._config.camera_index
            or (
                isinstance(resolution, tuple)
                and (
                    resolution[0] != self._config.frame_width
                    or resolution[1] != self._config.frame_height
                )
            )
        )
