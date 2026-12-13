"""Render the preview window to a PNG, so the overlay can be checked without a camera.

    python tools/render_hud.py picture.jpg out.png [--paused]
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vyra.control.actions import ActionConfig, GestureActions  # noqa: E402
from vyra.control.mouse import RecordingMouseController  # noqa: E402
from vyra.gestures.classifier import GestureClassifier  # noqa: E402
from vyra.gestures.hands import best_pose  # noqa: E402
from vyra.runtime.hud import draw_help, draw_hud  # noqa: E402
from vyra.vision.hand_detector import HandDetector  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("image")
    parser.add_argument("output")
    parser.add_argument("--paused", action="store_true")
    parser.add_argument("--help-overlay", action="store_true")
    args = parser.parse_args()

    frame = cv2.imread(args.image)
    if frame is None:
        print(f"cannot read {args.image}")
        return 1

    frame = cv2.resize(frame, (640, int(frame.shape[0] * 640 / frame.shape[1])))
    aspect = frame.shape[1] / frame.shape[0]

    detector = HandDetector(num_hands=1)
    detector.open()
    result = detector.detect_still(frame)
    pose = best_pose(result, aspect=aspect)
    detector.close()

    classifier = GestureClassifier()
    gesture = classifier.classify(pose)

    clock_value = [0.0]
    actions = GestureActions(
        RecordingMouseController(),
        ActionConfig(),
        clock=lambda: clock_value[0],
    )
    if args.paused:
        actions.pause("demo")

    view = frame.copy()
    detector.draw_landmarks(view, result)

    state = actions.update(gesture, (960, 540), 0.0)
    draw_hud(
        view,
        gesture=gesture,
        state=state,
        fps=30.0,
        pose=pose,
        show_region=True,
        region=(0.15, 0.15, 0.85, 0.85),
    )
    if args.help_overlay:
        draw_help(view)

    cv2.imwrite(args.output, view)
    print(f"{args.output}: gesture={gesture.value} mode={state.mode} paused={state.paused}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
