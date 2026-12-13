"""Synthetic hands for tests.

MediaPipe is not needed to test the maths: a hand is 21 points, and the pose and
gesture layers only look at where those points are. This builds a plausible
hand, one finger at a time, so each gesture can be produced on demand.

The proportions follow a real hand closely enough that the same thresholds the
classifier uses in production apply here: a straight finger's tip sits about
1.3 palm lengths from the wrist, a curled one about 0.7.
"""

from __future__ import annotations

from typing import Dict, Sequence, Tuple

Point = Tuple[float, float]

WRIST = (0.50, 0.92)

MCP = {
    "index": (0.44, 0.73),
    "middle": (0.50, 0.72),
    "ring": (0.56, 0.73),
    "pinky": (0.62, 0.76),
}

THUMB_CHAIN = [(0.42, 0.86), (0.36, 0.82), (0.31, 0.78)]
THUMB_EXTENDED_TIP = (0.26, 0.74)
THUMB_TUCKED_TIP = (0.40, 0.84)

#: Where each finger's tip ends up when the finger is folded back on the palm.
FOLDED_TIP = {
    "index": (0.44, 0.75),
    "middle": (0.50, 0.74),
    "ring": (0.56, 0.75),
    "pinky": (0.62, 0.78),
}


def _finger(base: Point, extended: bool) -> Tuple[Point, Point, Point]:
    if extended:
        return (
            (base[0], base[1] - 0.09),
            (base[0], base[1] - 0.14),
            (base[0], base[1] - 0.18),
        )
    return (
        (base[0], base[1] - 0.05),
        (base[0], base[1] - 0.01),
        (base[0] + 0.0, base[1] + 0.02),
    )


def make_hand(
    extended: Sequence[str] = (),
    thumb_tip: Point | None = None,
    offset: Tuple[float, float] = (0.0, 0.0),
) -> list[Point]:
    """Build 21 landmarks in the MediaPipe order.

    ``extended`` names the fingers that are straight; the rest are curled.
    ``thumb_tip`` overrides the thumb tip, which is how a pinch is made.
    """

    points: Dict[int, Point] = {0: WRIST}

    points[1], points[2], points[3] = THUMB_CHAIN
    points[4] = THUMB_EXTENDED_TIP if "thumb" in extended else THUMB_TUCKED_TIP

    for name, base_index in (
        ("index", 5),
        ("middle", 9),
        ("ring", 13),
        ("pinky", 17),
    ):
        points[base_index] = MCP[name]
        pip, dip, tip = _finger(MCP[name], name in extended)
        points[base_index + 1] = pip
        points[base_index + 2] = dip
        points[base_index + 3] = tip

    if thumb_tip is not None:
        points[4] = thumb_tip

    ordered = [points[index] for index in range(21)]

    if offset != (0.0, 0.0):
        ordered = [(x + offset[0], y + offset[1]) for x, y in ordered]

    return ordered


def open_palm() -> list[Point]:
    return make_hand(("thumb", "index", "middle", "ring", "pinky"))


def pointing() -> list[Point]:
    return make_hand(("index",))


def pinching() -> list[Point]:
    """Index up, thumb tip touching it."""

    return make_hand(("index",), thumb_tip=(0.45, 0.56))


def right_pinching() -> list[Point]:
    """Middle up, thumb tip touching it, index curled."""

    return make_hand(("middle",), thumb_tip=(0.51, 0.55))


def scrolling() -> list[Point]:
    return make_hand(("index", "middle"))


def fist() -> list[Point]:
    return make_hand(())
