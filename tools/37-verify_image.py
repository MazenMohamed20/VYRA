"""Run the real detector over a still image and print what VYRA makes of it.

This is the check the unit tests cannot do: real pixels through MediaPipe,
through the pose builder, through the classifier, out as a screen coordinate.

    python tools/verify_image.py picture.jpg [--repeat 20]
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from vyra.core.mapping import RegionMapper  # noqa: E402
from vyra.gestures.classifier import GestureClassifier  # noqa: E402
from vyra.gestures.hands import best_pose  # noqa: E402
from vyra.vision.hand_detector import HandDetector  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("image", nargs="+")
    parser.add_argument("--repeat", type=int, default=10)
    parser.add_argument("--width", type=int, default=640, help="resize width")
    args = parser.parse_args()

    detector = HandDetector(num_hands=2)
    detector.open()
    classifier = GestureClassifier()
    mapper = RegionMapper(1920, 1080)

    exit_code = 0
    try:
        for path in args.image:
            frame = cv2.imread(path)
            if frame is None:
                print(f"{path}: cannot read")
                exit_code = 1
                continue

            scale = args.width / frame.shape[1]
            frame = cv2.resize(
                frame, (args.width, int(round(frame.shape[0] * scale)))
            )
            aspect = frame.shape[1] / frame.shape[0]

            result = detector.detect_still(frame)
            hands = getattr(result, "hand_landmarks", []) or []

            print(f"\n=== {Path(path).name}  {frame.shape[1]}x{frame.shape[0]} ===")
            print(f"hands found: {len(hands)}")

            if not hands:
                exit_code = 1

            for index in range(len(hands)):
                pose = best_pose(result, aspect=aspect)
                if pose is None:
                    continue
                gesture = classifier.classify(pose)
                classifier.reset()

                fingers = ", ".join(
                    name for name, up in pose.fingers.items() if up
                ) or "none"
                print(f"  hand {index}: score {pose.score:.2f} {pose.handedness}")
                print(f"    fingers up : {fingers}")
                print(f"    palm size  : {pose.scale:.4f}")
                print(f"    pinch index: {pose.pinch_index:.3f} palm units")
                print(f"    pinch mid  : {pose.pinch_middle:.3f} palm units")
                print(f"    gesture    : {gesture.value}")
                print(f"    index tip  : {pose.index_tip[0] / aspect:.3f}, {pose.index_tip[1]:.3f}")
                print(f"    screen     : {mapper.map(pose.index_tip[0] / aspect, pose.index_tip[1])}")

            if args.repeat > 1:
                started = time.perf_counter()
                for _ in range(args.repeat):
                    detector.detect_still(frame)
                elapsed = time.perf_counter() - started
                print(
                    f"  timing     : {elapsed / args.repeat * 1000:.1f} ms/frame "
                    f"({args.repeat / elapsed:.1f} fps)"
                )
    finally:
        detector.close()

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
