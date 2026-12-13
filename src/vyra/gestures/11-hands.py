"""Turning one MediaPipe hand result into a pose we can reason about.

MediaPipe hands back normalised landmarks plus a handedness label and a score.
This module converts that into aspect-corrected points and the handful of facts
the gesture layer needs: which fingers are up, how close the thumb is to the
index and middle fingertips, where the palm is and how big the hand is.

A pose can be built from plain landmark triples, so tests do not need
MediaPipe installed.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Mapping, Sequence, Tuple

from vyra.core import geometry

Point = Tuple[float, float]


@dataclass(frozen=True)
class HandPose:
    points: Tuple[Point, ...]
    raw: Tuple[Point, ...]
    aspect: float
    handedness: str
    score: float
    scale: float
    palm: Point
    fingers: Mapping[str, bool]
    pinch_index: float
    pinch_middle: float
    extension_ratio: float

    @property
    def index_tip(self) -> Point:
        return self.points[geometry.INDEX_TIP]

    @property
    def middle_tip(self) -> Point:
        return self.points[geometry.MIDDLE_TIP]

    @property
    def thumb_tip(self) -> Point:
        return self.points[geometry.THUMB_TIP]

    @property
    def pointer(self) -> Point:
        """The point the cursor follows: the index fingertip."""

        return self.index_tip

    def extended_count(self) -> int:
        return sum(1 for name in geometry.FINGERS if self.fingers.get(name))

    def long_fingers_up(self) -> Tuple[str, ...]:
        return tuple(
            name for name in geometry.LONG_FINGERS if self.fingers.get(name)
        )

    def with_handedness(self, handedness: str) -> "HandPose":
        return HandPose(
            points=self.points,
            raw=self.raw,
            aspect=self.aspect,
            handedness=handedness,
            score=self.score,
            scale=self.scale,
            palm=self.palm,
            fingers=self.fingers,
            pinch_index=self.pinch_index,
            pinch_middle=self.pinch_middle,
            extension_ratio=self.extension_ratio,
        )


def pose_from_points(
    raw: Sequence[Point],
    aspect: float = 1.0,
    handedness: str = "",
    score: float = 1.0,
    extension_ratio: float = geometry.DEFAULT_EXTENSION_RATIO,
) -> HandPose:
    """Build a pose from 21 normalised (x, y) pairs."""

    if len(raw) != 21:
        raise ValueError(f"expected 21 landmarks, got {len(raw)}")

    points = geometry.aspect_correct(raw, aspect)
    scale = geometry.palm_size(points)

    fingers = {
        "thumb": geometry.is_finger_extended(
            points, geometry.THUMB_MCP, geometry.THUMB_TIP, extension_ratio
        )
    }
    for name in geometry.LONG_FINGERS:
        _, pip, tip = geometry.FINGERS[name]
        fingers[name] = geometry.is_finger_extended(
            points, pip, tip, extension_ratio
        )

    return HandPose(
        points=points,
        raw=tuple((float(x), float(y)) for x, y in raw),
        aspect=float(aspect),
        handedness=handedness,
        score=float(score),
        scale=scale,
        palm=geometry.palm_center(points),
        fingers=fingers,
        pinch_index=geometry.normalized_gap(
            points[geometry.THUMB_TIP], points[geometry.INDEX_TIP], scale
        ),
        pinch_middle=geometry.normalized_gap(
            points[geometry.THUMB_TIP], points[geometry.MIDDLE_TIP], scale
        ),
        extension_ratio=extension_ratio,
    )


def pose_from_result(
    result: Any,
    aspect: float = 1.0,
    extension_ratio: float = geometry.DEFAULT_EXTENSION_RATIO,
    hand_index: int = 0,
) -> HandPose | None:
    """Build a pose from a MediaPipe ``HandLandmarkerResult``."""

    hands = getattr(result, "hand_landmarks", None) or []
    if hand_index >= len(hands):
        return None

    landmarks = hands[hand_index]
    raw = [(float(lm.x), float(lm.y)) for lm in landmarks]

    handedness = ""
    score = 1.0
    categories = getattr(result, "handedness", None) or []
    if hand_index < len(categories) and categories[hand_index]:
        category = categories[hand_index][0]
        handedness = str(getattr(category, "category_name", "") or "")
        score = float(getattr(category, "score", 1.0) or 0.0)

    return pose_from_points(
        raw,
        aspect=aspect,
        handedness=handedness,
        score=score,
        extension_ratio=extension_ratio,
    )


def best_pose(
    result: Any,
    aspect: float = 1.0,
    extension_ratio: float = geometry.DEFAULT_EXTENSION_RATIO,
) -> HandPose | None:
    """The highest-scoring hand in the result, or None."""

    hands = getattr(result, "hand_landmarks", None) or []
    if not hands:
        return None

    best: HandPose | None = None
    for index in range(len(hands)):
        pose = pose_from_result(
            result,
            aspect=aspect,
            extension_ratio=extension_ratio,
            hand_index=index,
        )
        if pose is None:
            continue
        if best is None or pose.score > best.score:
            best = pose

    return best
