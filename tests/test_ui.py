"""The interface, built offscreen.

These do not need a display: Qt's offscreen platform renders the widgets in
memory, so a broken layout, a missing import or a settings control that writes
the wrong field fails here rather than on someone's desktop.
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402

from vyra.config import Config  # noqa: E402
from vyra.gestures.bindings import GestureBindings, PointerAction  # noqa: E402
from vyra.gestures.classifier import Gesture  # noqa: E402


@pytest.fixture(scope="module")
def qt_app():
    from vyra.app import sanitise_qt_environment

    sanitise_qt_environment()
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def no_camera_scan(monkeypatch):
    import vyra.input.camera as camera_module

    monkeypatch.setattr(
        camera_module, "list_cameras", lambda max_index=4, probe=True: [(0, "Camera 0")]
    )


def test_the_main_window_builds(qt_app):
    from vyra.ui.main_window import MainWindow

    window = MainWindow()
    assert window.windowTitle() == "VYRA"
    assert window.preview is not None
    assert window.pause_button.text() == "Pause"
    assert window.status_pill.text() == "READY"


def test_the_window_updates_from_a_report(qt_app):
    from vyra.control.actions import ControlState
    from vyra.gestures.bindings import PointerAction
    from vyra.runtime.engine import FrameReport, RunStats
    from vyra.ui.main_window import MainWindow

    window = MainWindow()
    state = ControlState(
        mode="move",
        paused=False,
        dragging=False,
        last_event="click",
        palm_progress=0.0,
        scroll_ticks=0,
        dwell_progress=0.4,
    )
    report = FrameReport(
        frame=None,
        pose=None,
        gesture=Gesture.POINT,
        stable=Gesture.POINT,
        action=PointerAction.MOVE,
        state=state,
        fps=29.5,
        target=(100, 200),
        screen=(1920, 1080),
        stats=RunStats(frames=10, clicks=1, drags=0, scroll_ticks=0, seconds=1.0),
    )
    window.update_report(report)

    assert "Index finger" in window.gesture_label.text()
    assert "Move the cursor" in window.action_label.text()
    assert window.status_pill.text() == "CONTROL"
    assert "29.5" in window.fps_label.text()


def test_the_settings_window_writes_what_the_sliders_say(qt_app):
    from vyra.ui.settings_window import SettingsWindow

    config = Config()
    window = SettingsWindow(config)

    window.speed.set_value(1.75)
    window.smoothing.set_value(0.3)
    window.deadzone.set_value(4.0)
    window.dwell_enabled.set_checked(False)
    window.dwell_time.set_value(1.6)
    window.pinch.set_value(0.5)
    window.binding_table.set_bindings(
        GestureBindings({**GestureBindings().mapping, Gesture.THUMB_UP: PointerAction.RIGHT_CLICK})
    )

    captured = {}
    window.saved.connect(lambda new_config: captured.setdefault("config", new_config))
    window._on_save()

    saved = captured["config"]
    assert saved.pointer_speed == pytest.approx(1.75)
    assert saved.smoothing == pytest.approx(0.3)
    assert saved.deadzone_px == pytest.approx(4.0)
    assert saved.dwell_enabled is False
    assert saved.dwell_time_s == pytest.approx(1.6)
    assert saved.pinch_close == pytest.approx(0.5)
    assert saved.pinch_open == pytest.approx(0.7)
    assert saved.bindings[Gesture.THUMB_UP.value] == PointerAction.RIGHT_CLICK.value
    # The smoothing slider owns the filter, so the overrides must be cleared.
    assert saved.min_cutoff is None and saved.beta is None


def test_reset_puts_the_defaults_back_on_screen(qt_app):
    from vyra.ui.settings_window import SettingsWindow

    window = SettingsWindow(Config())
    window.speed.set_value(2.5)
    window.pinch.set_value(0.6)
    window._on_reset()

    assert window.speed.value() == pytest.approx(Config().pointer_speed)
    assert window.pinch.value() == pytest.approx(Config().pinch_close)


def test_the_binding_table_round_trips(qt_app):
    from vyra.ui.widgets import BindingTable

    table = BindingTable(GestureBindings())
    for gesture in GestureBindings().mapping:
        assert table.bindings().action_for(gesture) is GestureBindings().action_for(gesture)


def test_the_onboarding_window_builds(qt_app):
    from vyra.ui.onboarding import OnboardingWindow

    window = OnboardingWindow(Config())
    assert window.stack.count() == 3
    window._go_next()
    assert window.stack.currentIndex() == 1
    window._go_back()
    assert window.stack.currentIndex() == 0


def test_the_overlay_is_click_through(qt_app):
    from PySide6.QtCore import Qt

    from vyra.ui.overlay import CursorOverlay

    overlay = CursorOverlay()
    flags = overlay.windowFlags()
    assert flags & Qt.WindowType.WindowTransparentForInput
    assert overlay.testAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)


def test_toast_text_covers_the_events_the_engine_emits():
    from vyra.app import toast_for

    assert toast_for("click") == "Left click"
    assert toast_for("right click") == "Right click"
    assert toast_for("double click") == "Double click"
    assert toast_for("drag start") == "Drag"
    assert toast_for("drop (hand lost)") == "Drop"
    assert toast_for("scroll +2") == "Scroll"
    assert toast_for("paused (palm)") is None
    assert toast_for("") is None


def test_opencv_qt_paths_are_cleared_for_pyside(monkeypatch):
    from vyra.app import sanitise_qt_environment

    monkeypatch.setenv("QT_QPA_PLATFORM_PLUGIN_PATH", "/x/cv2/qt/plugins")
    monkeypatch.setenv("QT_QPA_FONTDIR", "/x/cv2/qt/fonts")
    sanitise_qt_environment()

    assert "QT_QPA_PLATFORM_PLUGIN_PATH" not in os.environ
    assert "QT_QPA_FONTDIR" not in os.environ


def test_a_deliberate_qt_plugin_path_is_left_alone(monkeypatch):
    from vyra.app import sanitise_qt_environment

    monkeypatch.setenv("QT_QPA_PLATFORM_PLUGIN_PATH", "/opt/qt/plugins")
    sanitise_qt_environment()
    assert os.environ["QT_QPA_PLATFORM_PLUGIN_PATH"] == "/opt/qt/plugins"
