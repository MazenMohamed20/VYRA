"""The desktop application.

Owns the long-lived things: the Qt application, the engine thread, the tray
icon, the windows and the panic key. The engine stays a plain Python object in
its own thread and reports each frame through one signal, which is the only
coupling between tracking and interface.
"""

from __future__ import annotations

import logging
import os
import sys
import time
from pathlib import Path
from typing import Optional

from PySide6.QtCore import QObject, QThread, Signal
from PySide6.QtWidgets import QApplication, QMenu, QSystemTrayIcon

from vyra import __version__
from vyra.config import Config
from vyra.control.mouse import (
    create_mouse_controller,
    enable_windows_dpi_awareness,
    screen_size,
)
from vyra.core.pointer import DwellDetector
from vyra.gestures.bindings import GestureBindings
from vyra.input.camera import Camera
from vyra.input.sources import CameraSource, FrameSource, source_from_path
from vyra.runtime.engine import Engine, FrameReport
from vyra.safety import PanicKey
from vyra.ui import theme
from vyra.ui.calibrate import CalibrationDialog
from vyra.ui.main_window import MainWindow
from vyra.ui.onboarding import OnboardingWindow
from vyra.ui.overlay import CursorOverlay
from vyra.ui.settings_window import SettingsWindow

logger = logging.getLogger(__name__)


def sanitise_qt_environment() -> None:
    """Stop OpenCV's bundled Qt from hijacking PySide6's platform plugin.

    ``import cv2`` from the full opencv-python wheel points Qt at its own plugin
    directory. Qt then fails to find the platform plugin it actually needs, and
    the window never appears. Only a path that belongs to OpenCV is removed, so
    a deliberate setting from the environment survives.
    """

    for name in ("QT_QPA_PLATFORM_PLUGIN_PATH", "QT_QPA_FONTDIR"):
        value = os.environ.get(name, "")
        lowered = value.lower()
        if "cv2" in lowered or "opencv" in lowered:
            os.environ.pop(name, None)
            logger.debug("cleared %s (pointed at OpenCV)", name)

TOAST_TEXT = {
    "click": "Left click",
    "click (hold still)": "Click",
    "right click": "Right click",
    "double click": "Double click",
    "drag start": "Drag",
}


def toast_for(event: str) -> Optional[str]:
    if not event:
        return None
    if event in TOAST_TEXT:
        return TOAST_TEXT[event]
    if event.startswith("drop"):
        return "Drop"
    if event.startswith("scroll"):
        return "Scroll"
    return None


class EngineThread(QThread):
    frame_ready = Signal(object)
    finished_run = Signal(int)

    def __init__(self, engine: Engine, parent: Optional[QObject] = None) -> None:
        super().__init__(parent)
        self.engine = engine

    def run(self) -> None:  # noqa: D401 - QThread entry point
        self.engine.observer = self.frame_ready.emit
        code = self.engine.run()
        self.finished_run.emit(code)

    def stop(self) -> None:
        self.engine.stop()
        if not self.wait(4000):
            logger.warning("the tracking thread did not stop in time")


class VYRAApp(QObject):
    def __init__(
        self,
        config_path: Optional[Path] = None,
        source_path: Optional[str] = None,
        dry_run: bool = False,
    ) -> None:
        super().__init__()

        self.config_path = Path(config_path) if config_path else None
        self.source_path = source_path
        self.dry_run = dry_run

        self.app: Optional[QApplication] = None
        self.config = Config()
        self.screen = (1920, 1080)

        self.engine: Optional[Engine] = None
        self.thread: Optional[EngineThread] = None
        self.main_window: Optional[MainWindow] = None
        self.overlay: Optional[CursorOverlay] = None
        self.tray: Optional[QSystemTrayIcon] = None
        self.panic: Optional[PanicKey] = None
        self.calibration: Optional[CalibrationDialog] = None
        self.settings_window: Optional[SettingsWindow] = None

        self._last_event = ""
        self._last_toast_at = 0.0
        self._last_paint_at = 0.0
        self._tray_hint_shown = False

    # -- lifecycle ----------------------------------------------------------

    def run(self) -> int:
        sanitise_qt_environment()
        self.app = QApplication.instance() or QApplication(sys.argv[:1])
        self.app.setApplicationName("VYRA")
        self.app.setApplicationDisplayName("VYRA")
        self.app.setWindowIcon(theme.app_icon())
        self.app.setStyleSheet(theme.STYLESHEET)
        self.app.setQuitOnLastWindowClosed(False)

        self._hide_console()
        enable_windows_dpi_awareness()
        self.screen = screen_size()

        self.config = Config.load(self.config_path)

        if not self.config.first_run_done and self.source_path is None:
            if not self._run_onboarding():
                return 0

        self._build_windows()
        try:
            self._start_engine()
        except Exception as exc:
            logger.exception("could not start the tracker")
            self._report_start_failure(exc)
            return 1

        if self.main_window is not None:
            self.main_window.show()

        logger.info("VYRA %s ready", __version__)
        return self.app.exec()

    def _run_onboarding(self) -> bool:
        dialog = OnboardingWindow(self.config)
        finished = {"ok": False}

        def on_finished(config: Config) -> None:
            self.config = config
            config.save(self.config_path)
            finished["ok"] = True

        dialog.finished_setup.connect(on_finished)
        dialog.start()
        dialog.exec()
        return finished["ok"]

    def _build_windows(self) -> None:
        self.main_window = MainWindow()
        self.main_window.set_tray_available(self._tray_available())
        self.main_window.settings_requested.connect(self.open_settings)
        self.main_window.calibrate_requested.connect(self.open_calibration)
        self.main_window.pause_requested.connect(self.toggle_pause)
        self.main_window.quit_requested.connect(self.quit)
        self.main_window.hidden_to_tray.connect(self._on_hidden_to_tray)

        if self.config.show_overlay:
            self.overlay = CursorOverlay()

        self._build_tray()

        self.panic = PanicKey(self.config.hotkey, self.quit)
        self.panic.start()

    def _tray_available(self) -> bool:
        if not self.config.tray_enabled:
            return False
        try:
            return QSystemTrayIcon.isSystemTrayAvailable()
        except Exception:
            return False

    def _build_tray(self) -> None:
        if not self._tray_available():
            logger.info("no system tray available, closing the window will quit")
            return

        tray = QSystemTrayIcon(theme.app_icon(), self)
        tray.setToolTip("VYRA")

        menu = QMenu()
        open_action = menu.addAction("Open VYRA")
        open_action.triggered.connect(self.show_window)

        self._pause_action = menu.addAction("Pause control")
        self._pause_action.setCheckable(True)
        self._pause_action.triggered.connect(self._on_tray_pause)

        settings_action = menu.addAction("Settings...")
        settings_action.triggered.connect(self.open_settings)

        menu.addSeparator()
        quit_action = menu.addAction("Quit VYRA")
        quit_action.triggered.connect(self.quit)

        tray.setContextMenu(menu)
        tray.activated.connect(self._on_tray_activated)
        tray.show()

        self.tray = tray

    # -- engine -------------------------------------------------------------

    def _start_engine(self) -> None:
        mouse = create_mouse_controller(dry_run=self.dry_run)

        source: FrameSource
        if self.source_path:
            source = source_from_path(self.source_path, loop=True)
        else:
            source = CameraSource(
                Camera(
                    camera_index=self.config.camera_index,
                    width=self.config.frame_width,
                    height=self.config.frame_height,
                )
            )

        dwell = None
        if self.config.dwell_enabled:
            dwell = DwellDetector(
                hold_s=self.config.dwell_time_s,
                tolerance_px=self.config.dwell_tolerance_px,
            )

        engine = Engine(
            config=self.config,
            source=source,
            mouse=mouse,
            headless=False,
            render_preview=False,
            show_region=True,
            log_actions=True,
            bindings=GestureBindings.from_dict(self.config.bindings),
            dwell=dwell,
        )
        engine.configure_mapper(self.screen)

        thread = EngineThread(engine, self)
        thread.frame_ready.connect(self._on_report)
        thread.finished_run.connect(self._on_engine_finished)

        self.engine = engine
        self.thread = thread
        thread.start()

    def _stop_engine(self) -> None:
        if self.thread is not None:
            self.thread.stop()
            self.thread = None
        self.engine = None

    def _restart_engine(self) -> None:
        self._stop_engine()
        self._start_engine()

    # -- frame routing ------------------------------------------------------

    def _on_report(self, report: FrameReport) -> None:
        now = time.monotonic()
        if self.main_window is not None and now - self._last_paint_at >= 0.025:
            self._last_paint_at = now
            self.main_window.update_report(report)

        if self.calibration is not None and self.calibration.isVisible():
            self.calibration.feed(report)

        if self.overlay is None or self.engine is None or self.engine.config is not self.config:
            pass

        state = report.state
        dwell = getattr(state, "dwell_progress", 0.0) if state is not None else 0.0

        toast = None
        if state is not None and state.last_event and state.last_event != self._last_event:
            self._last_event = state.last_event
            candidate = toast_for(state.last_event)
            if candidate is not None:
                if candidate != "Scroll" or now - self._last_toast_at > 0.45:
                    toast = candidate
                    self._last_toast_at = now

        if self.overlay is not None and self.config.show_overlay:
            self.overlay.update_state(dwell, toast)

        if self.tray is not None and hasattr(self, "_pause_action"):
            paused = bool(state.paused) if state is not None else False
            if self._pause_action.isChecked() != paused:
                self._pause_action.setChecked(paused)

    def _on_engine_finished(self, code: int) -> None:
        if code != 0:
            logger.warning("the tracking thread stopped with code %s", code)

    # -- actions ------------------------------------------------------------

    def toggle_pause(self) -> None:
        if self.engine is not None:
            self.engine.submit("toggle_pause")

    def _on_tray_pause(self, checked: bool) -> None:
        if self.engine is None:
            return
        self.engine.submit("pause" if checked else "resume")

    def show_window(self) -> None:
        if self.main_window is None:
            return
        self.main_window.show()
        self.main_window.raise_()
        self.main_window.activateWindow()

    def _on_tray_activated(self, reason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_window()

    def _on_hidden_to_tray(self) -> None:
        if self.tray is None or self._tray_hint_shown:
            return
        self._tray_hint_shown = True
        self.tray.showMessage(
            "VYRA is still running",
            "Control is live. Right-click the tray icon to pause or quit.",
            QSystemTrayIcon.MessageIcon.Information,
            4000,
        )

    def open_settings(self) -> None:
        if self.main_window is None:
            return

        dialog = SettingsWindow(self.config, self.main_window)
        dialog.saved.connect(self._apply_settings)
        self.settings_window = dialog
        dialog.exec()
        self.settings_window = None

    def _apply_settings(self, config: Config) -> None:
        previous = (
            self.config.camera_index,
            self.config.frame_width,
            self.config.frame_height,
        )
        self.config = config
        config.save(self.config_path)

        current = (config.camera_index, config.frame_width, config.frame_height)
        if current != previous:
            logger.info("camera changed, restarting the tracker")
            self._restart_engine()
            return

        if self.engine is not None:
            self.engine.submit("config", config)

        if config.show_overlay and self.overlay is None:
            self.overlay = CursorOverlay()
        elif not config.show_overlay and self.overlay is not None:
            self.overlay.hide()

    def open_calibration(self) -> None:
        if self.main_window is None or self.engine is None:
            return

        self.engine.submit("pause")
        dialog = CalibrationDialog(self.main_window)
        dialog.region_ready.connect(self._apply_region)
        self.calibration = dialog
        try:
            dialog.exec()
        finally:
            self.calibration = None
            if self.engine is not None:
                self.engine.submit("resume")

    def _apply_region(self, region) -> None:
        self.config.region = region
        self.config.save(self.config_path)
        if self.engine is not None:
            self.engine.submit("config", self.config)

    def quit(self) -> None:
        self._stop_engine()
        if self.panic is not None:
            self.panic.stop()
            self.panic = None
        if self.overlay is not None:
            self.overlay.hide()
        if self.tray is not None:
            self.tray.hide()
        if self.app is not None:
            self.app.quit()

    def _report_start_failure(self, exc: BaseException) -> None:
        message = (
            "VYRA could not start the tracker.\n\n"
            f"{exc}\n\n"
            "The usual cause is another program holding the camera."
        )
        try:
            from PySide6.QtWidgets import QMessageBox

            QMessageBox.critical(self.main_window, "VYRA", message)
        except Exception:
            print(message)

    # -- windows ------------------------------------------------------------

    @staticmethod
    def _hide_console() -> None:
        """The console stays for the CLI, but it has no business in the way."""

        if not sys.platform.startswith("win"):
            return
        try:  # pragma: no cover - Windows only
            import ctypes

            handle = ctypes.windll.kernel32.GetConsoleWindow()
            if handle:
                ctypes.windll.user32.ShowWindow(handle, 0)
        except Exception:
            pass


def main(
    config_path: Optional[Path] = None,
    source_path: Optional[str] = None,
    dry_run: bool = False,
) -> int:
    return VYRAApp(
        config_path=config_path, source_path=source_path, dry_run=dry_run
    ).run()
