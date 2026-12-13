"""Landmark maths.

MediaPipe hands give 21 normalised points per hand: x and y are fractions of
the frame width and height. Because the two axes are normalised separately, a
distance computed straight from them is stretched by the frame's aspect ratio,
so every function here works on aspect-corrected points (``x * width / height``).

The functions are pure and take plain sequences, which keeps them testable
without a camera.
"""

from __future__ import annotations

import math
from typing import Sequence, Tuple

Point = Tuple[float, float]

WRIST = 0

THUMB_CMC = 1
THUMB_MCP = 2
THUMB_IP = 3
THUMB_TIP = 4

INDEX_MCP = 5
INDEX_PIP = 6
INDEX_DIP = 7
INDEX_TIP = 8

MIDDLE_MCP = 9
MIDDLE_PIP = 10
MIDDLE_DIP = 11
MIDDLE_TIP = 12

RING_MCP = 13
RING_PIP = 14
RING_DIP = 15
RING_TIP = 16

PINKY_MCP = 17
PINKY_PIP = 18
PINKY_DIP = 19
PINKY_TIP = 20

FINGERS = {
    "thumb": (THUMB_MCP, THUMB_IP, THUMB_TIP),
    "index": (INDEX_MCP, INDEX_PIP, INDEX_TIP),
    "middle": (MIDDLE_MCP, MIDDLE_PIP, MIDDLE_TIP),
    "ring": (RING_MCP, RING_PIP, RING_TIP),
    "pinky": (PINKY_MCP, PINKY_PIP, PINKY_TIP),
}

LONG_FINGERS = ("index", "middle", "ring", "pinky")

#: Which landmark pairs are bones. Kept here so the interface can draw a hand
#: without importing MediaPipe.
HAND_CONNECTIONS = (
    (0, 1), (1, 2), (2, 3), (3, 4),
    (0, 5), (5, 6), (6, 7), (7, 8),
    (5, 9), (9, 10), (10, 11), (11, 12),
    (9, 13), (13, 14), (14, 15), (15, 16),
    (13, 17), (17, 18), (18, 19), (19, 20),
    (0, 17),
)

#: A finger counts as extended when its tip is this much farther from the wrist
#: than its middle joint is. The ratio makes the test independent of hand size
#: and of how far the hand is from the camera.
DEFAULT_EXTENSION_RATIO = 1.18


def aspect_correct(points: Sequence[Point], aspect: float) -> Tuple[Point, ...]:
    """Stretch x by the frame aspect ratio so distances are comparable."""

    if aspect <= 0.0:
        raise ValueError("aspect must be positive")
    return tuple((float(x) * aspect, float(y)) for x, y in points)


def distance(a: Point, b: Point) -> float:
    return math.hypot(float(a[0]) - float(b[0]), float(a[1]) - float(b[1]))


def centroid(points: Sequence[Point]) -> Point:
    if not points:
        raise ValueError("centroid needs at least one point")
    xs = sum(float(p[0]) for p in points)
    ys = sum(float(p[1]) for p in points)
    return xs / len(points), ys / len(points)


def palm_center(points: Sequence[Point]) -> Point:
    """Middle of the palm, from the wrist and the four knuckles."""

    return centroid(
        [
            points[WRIST],
            points[INDEX_MCP],
            points[MIDDLE_MCP],
            points[RING_MCP],
            points[PINKY_MCP],
        ]
    )


def palm_size(points: Sequence[Point]) -> float:
    """Wrist to middle knuckle: the hand's own unit of length."""

    size = distance(points[WRIST], points[MIDDLE_MCP])
    if size <= 1e-6:
        raise ValueError("degenerate hand: wrist and middle knuckle coincide")
    return size


def extension_ratio(points: Sequence[Point], pip: int, tip: int) -> float:
    """How much farther the fingertip is from the wrist than the middle joint.

    Roughly 1.6-2.0 for a straight finger, well under 1.0 for a curled one.
    """

    base = distance(points[WRIST], points[pip])
    if base <= 1e-6:
        return 1.0
    return distance(points[WRIST], points[tip]) / base


def is_finger_extended(
    points: Sequence[Point],
    pip: int,
    tip: int,
    ratio: float = DEFAULT_EXTENSION_RATIO,
) -> bool:
    return extension_ratio(points, pip, tip) >= ratio


def joint_angle(a: Point, b: Point, c: Point) -> float:
    """Angle at ``b`` in degrees, between the segments b->a and b->c."""

    ax, ay = float(a[0]) - float(b[0]), float(a[1]) - float(b[1])
    cx, cy = float(c[0]) - float(b[0]), float(c[1]) - float(b[1])
    na = math.hypot(ax, ay)
    nc = math.hypot(cx, cy)
    if na <= 1e-9 or nc <= 1e-9:
        return 0.0
    cosine = (ax * cx + ay * cy) / (na * nc)
    return math.degrees(math.acos(max(-1.0, min(1.0, cosine))))


def normalized_gap(a: Point, b: Point, scale: float) -> float:
    """Distance between two points in units of the hand's palm size."""

    if scale <= 1e-6:
        raise ValueError("scale must be positive")
    return distance(a, b) / scale


def hand_facing(points: Sequence[Point], handedness: str) -> str:
    """Which way the palm points, from the thumb side of the palm.

    MediaPipe reports handedness for a mirrored (selfie) image, so the labels
    are swapped relative to the person's own left and right. This function only
    reports the geometry, not the label.
    """

    index_side = distance(points[THUMB_TIP], points[INDEX_MCP])
    pinky_side = distance(points[THUMB_TIP], points[PINKY_MCP])
    if abs(index_side - pinky_side) < 1e-6:
        return "unknown"
    return "palm" if index_side < pinky_side else "back"


def spread(points: Sequence[Point]) -> float:
    """Distance between the index and pinky knuckles, in palm units."""

    return normalized_gap(points[INDEX_MCP], points[PINKY_MCP], palm_size(points))
