"""Render the windows to PNG without a display, so the look can be checked.

    QT_QPA_PLATFORM=offscreen python tools/render_ui.py out_dir

Real MediaPipe on real photographs, so the preview and the gesture readout are
showing what the app would really show, not a mock.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import cv2  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from vyra.config import Config  # noqa: E402
from vyra.control.actions import ActionConfig, GestureActions  # noqa: E402
from vyra.control.mouse import RecordingMouseController  # noqa: E402
from vyra.gestures.bindings import GestureBindings  # noqa: E402
from vyra.gestures.classifier import GestureClassifier  # noqa: E402
from vyra.gestures.hands import best_pose  # noqa: E402
from vyra.runtime.engine import FrameReport, RunStats  # noqa: E402
from vyra.ui import theme  # noqa: E402
from vyra.ui.calibrate import CalibrationDialog  # noqa: E402
from vyra.ui.main_window import MainWindow  # noqa: E402
from vyra.ui.onboarding import OnboardingWindow  # noqa: E402
from vyra.ui.settings_window import SettingsWindow  # noqa: E402
from vyra.vision.hand_detector import HandDetector  # noqa: E402

MEDIA = Path("/downloads/vyra-media")


def build_report(detector, image_path: Path, fps: float = 29.6) -> FrameReport:
    frame = cv2.imread(str(image_path))
    frame = cv2.resize(frame, (640, int(frame.shape[0] * 640 / frame.shape[1])))
    aspect = frame.shape[1] / frame.shape[0]

    result = detector.detect_still(frame)
    pose = best_pose(result, aspect=aspect)

    classifier = GestureClassifier()
    gesture = classifier.classify(pose)

    bindings = GestureBindings()
    action = bindings.action_for(gesture)
    canonical = bindings.canonical(gesture)

    actions = GestureActions(RecordingMouseController(), ActionConfig(), clock=lambda: 0.0)
    state = actions.update(canonical, (1280, 620), 0.0)

    stats = RunStats(frames=1284, frames_with_hand=1190, clicks=7, drags=2, scroll_ticks=41, seconds=43.0)

    return FrameReport(
        frame=frame,
        pose=pose,
        gesture=gesture,
        stable=gesture,
        action=action,
        state=state,
        fps=fps,
        target=(1280, 620),
        screen=(2560, 1440),
        stats=stats,
    )


def main() -> int:
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "/downloads")
    out.mkdir(parents=True, exist_ok=True)

    app = QApplication(sys.argv[:1])
    app.setStyleSheet(theme.STYLESHEET)

    detector = HandDetector(num_hands=1)
    detector.open()

    try:
        pointing = build_report(detector, MEDIA / "pointing.jpg")
        palm = build_report(detector, MEDIA / "palm.jpg")

        window = MainWindow()
        window.resize(1180, 720)
        window.show()
        app.processEvents()

        window.update_report(pointing)
        app.processEvents()
        window.grab().save(str(out / "ui-main-pointing.png"))
        print("main (pointing) ->", out / "ui-main-pointing.png")

        window.update_report(palm)
        app.processEvents()
        window.grab().save(str(out / "ui-main-palm.png"))
        print("main (palm) ->", out / "ui-main-palm.png")

        settings = SettingsWindow(Config())
        settings.resize(800, 780)
        settings.show()
        app.processEvents()
        settings.grab().save(str(out / "ui-settings.png"))
        print("settings ->", out / "ui-settings.png")

        onboarding = OnboardingWindow(Config())
        onboarding.resize(880, 680)
        onboarding.show()
        app.processEvents()
        onboarding.preview.set_report(pointing)
        onboarding.stack.setCurrentIndex(0)
        app.processEvents()
        onboarding.grab().save(str(out / "ui-onboarding-camera.png"))

        onboarding.stack.setCurrentIndex(1)
        onboarding.gesture_preview.set_report(palm)
        onboarding.step_label.setText("Step 2 of 3")
        app.processEvents()
        onboarding.grab().save(str(out / "ui-onboarding-test.png"))
        print("onboarding ->", out / "ui-onboarding-camera.png", out / "ui-onboarding-test.png")

        calibration = CalibrationDialog()
        calibration.resize(760, 560)
        calibration.show()
        calibration.feed(palm)
        app.processEvents()
        calibration.grab().save(str(out / "ui-calibrate.png"))
        print("calibrate ->", out / "ui-calibrate.png")
    finally:
        detector.close()

    return 0


if __name__ == "__main__":
    sys.exit(main())
