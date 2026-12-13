"""The on-screen overlay.

The preview window is not decoration: it is how the user knows the tracker has
their hand, which gesture it currently believes, and whether control is live.
Every element here answers one of those questions, and nothing is drawn that
does not.
"""

from __future__ import annotations

from typing import Optional, Tuple

import cv2
import numpy as np

from vyra.control.actions import ControlState
from vyra.gestures.classifier import Gesture
from vyra.gestures.hands import HandPose

WHITE = (245, 245, 245)
DIM = (170, 170, 170)
AMBER = (40, 180, 255)
GREEN = (120, 220, 120)
RED = (90, 90, 240)
VIOLET = (235, 120, 200)


def _panel(frame: np.ndarray, top_left: Tuple[int, int], bottom_right: Tuple[int, int], alpha: float = 0.45) -> None:
    overlay = frame.copy()
    cv2.rectangle(overlay, top_left, bottom_right, (20, 20, 20), -1)
    cv2.addWeighted(overlay, alpha, frame, 1.0 - alpha, 0, frame)


def _text(frame, text, org, scale=0.5, color=WHITE, thickness=1) -> None:
    cv2.putText(
        frame, text, org, cv2.FONT_HERSHEY_SIMPLEX, scale, color, thickness, cv2.LINE_AA
    )


def draw_hud(
    frame: np.ndarray,
    gesture: Gesture,
    state: ControlState,
    fps: float,
    pose: Optional[HandPose],
    show_region: bool = False,
    region: Optional[Tuple[float, float, float, float]] = None,
    show_help: bool = True,
    screen_target: Optional[Tuple[int, int]] = None,
    window_name: str = "VYRA",
) -> np.ndarray:
    height, width = frame.shape[:2]

    _panel(frame, (0, 0), (width, 62))
    _text(frame, "VYRA", (12, 26), 0.7, WHITE, 2)
    _text(frame, f"{fps:4.1f} fps", (width - 92, 26), 0.5, DIM)

    if state.paused:
        status, status_color = "PAUSED", RED
    elif state.dragging:
        status, status_color = "DRAGGING", VIOLET
    elif state.mode == "move":
        status, status_color = "CONTROL", GREEN
    else:
        status, status_color = "READY", AMBER

    _text(frame, status, (12, 52), 0.55, status_color, 2)

    (gesture_width, _), _ = cv2.getTextSize(
        gesture.label, cv2.FONT_HERSHEY_SIMPLEX, 0.55, 2
    )
    _text(frame, gesture.label, (width - gesture_width - 12, 52), 0.55, WHITE)

    if pose is not None:
        # The pose works in aspect-corrected space; the frame is not.
        raw_x, raw_y = pose.index_tip
        px = int(raw_x / pose.aspect * width)
        py = int(raw_y * height)
        colour = GREEN if state.mode in ("move", "drag") else AMBER
        cv2.circle(frame, (px, py), 9, colour, 2, cv2.LINE_AA)

    if show_region and region is not None:
        x0, y0, x1, y1 = region
        cv2.rectangle(
            frame,
            (int(x0 * width), int(y0 * height)),
            (int(x1 * width), int(y1 * height)),
            (90, 90, 90),
            1,
        )

    if state.palm_progress > 0.0:
        bar_width = int((width - 24) * min(state.palm_progress, 1.0))
        cv2.rectangle(frame, (12, height - 34), (width - 12, height - 22), (60, 60, 60), -1)
        cv2.rectangle(frame, (12, height - 34), (12 + bar_width, height - 22), AMBER, -1)
        _text(
            frame,
            "resume" if state.paused else "pause",
            (12, height - 42),
            0.45,
            DIM,
        )

    if state.paused:
        _panel(frame, (0, height // 2 - 26), (width, height // 2 + 26), 0.55)
        _text(
            frame,
            "hold an open palm for 1s to resume",
            (max(10, width // 2 - 170), height // 2 + 6),
            0.5,
            WHITE,
        )

    if state.last_event and state.mode != "idle":
        _text(frame, state.last_event, (12, height - 46), 0.42, DIM)

    if show_help:
        _text(
            frame,
            "q quit   p pause   r reset   h help",
            (12, height - 8),
            0.42,
            DIM,
        )

    return frame


def draw_help(frame: np.ndarray) -> np.ndarray:
    height, width = frame.shape[:2]
    lines = [
        ("VYRA gestures", WHITE, 0.6),
        ("index finger      move the cursor", DIM, 0.45),
        ("pinch             click (hold to drag, release to drop)", DIM, 0.45),
        ("pinch thumb+mid   right click", DIM, 0.45),
        ("index+middle      scroll up and down", DIM, 0.45),
        ("fist              freeze, no actions", DIM, 0.45),
        ("open palm 1s      pause or resume", DIM, 0.45),
        ("Ctrl+Alt+Q        quit from anywhere", DIM, 0.45),
    ]

    _panel(frame, (8, 70), (width - 8, 70 + 22 * len(lines) + 10), 0.7)
    y = 92
    for text, color, scale in lines:
        _text(frame, text, (18, y), scale, color)
        y += 22

    return frame
