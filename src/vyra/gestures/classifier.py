"""One frame, one gesture.

The classifier reads a :class:`~vyra.gestures.hands.HandPose` and names what the
hand is doing. It is deliberately rule-based rather than a trained model: the
rules are inspectable, they cost nothing to run at 30 fps, and when a gesture
misfires the cause is a threshold you can read.

Pinch uses hysteresis. Closing needs a tighter gap than opening, so a hand held
near the boundary does not flicker between click and no click.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from vyra.gestures.hands import HandPose


class Gesture(str, Enum):
    NONE = "none"
    POINT = "point"
    PINCH = "pinch"
    PINCH_MIDDLE = "pinch_middle"
    SCROLL = "scroll"
    PALM = "palm"
    FIST = "fist"
    THUMB_UP = "thumb_up"
    THREE_FINGERS = "three_fingers"
    # Internal only: what a binding can turn a gesture into. The classifier
    # never returns these.
    DOUBLE = "double"
    DRAG = "drag"
    OTHER = "other"

    @property
    def label(self) -> str:
        return {
            Gesture.NONE: "no hand",
            Gesture.POINT: "point",
            Gesture.PINCH: "pinch",
            Gesture.PINCH_MIDDLE: "pinch middle",
            Gesture.SCROLL: "scroll",
            Gesture.PALM: "open palm",
            Gesture.FIST: "fist",
            Gesture.THUMB_UP: "thumb up",
            Gesture.THREE_FINGERS: "three fingers",
            Gesture.DOUBLE: "double click",
            Gesture.DRAG: "drag",
            Gesture.OTHER: "other",
        }[self]


@dataclass(frozen=True)
class ClassifierConfig:
    #: Thumb-to-index gap (in palm units) that closes a pinch.
    pinch_close: float = 0.42
    #: Gap that opens it again. Must be larger than ``pinch_close``.
    pinch_open: float = 0.62
    #: Thumb-to-middle gap for the right-click pinch.
    middle_pinch_close: float = 0.40
    middle_pinch_open: float = 0.60
    #: A gap this tight counts as a pinch even when the index finger is curled,
    #: which is how a real pinch often looks. A closed fist measures about 0.48
    #: palm units on a real hand, so it can never reach this.
    tight_pinch: float = 0.28

    def __post_init__(self) -> None:
        if self.pinch_close >= self.pinch_open:
            raise ValueError("pinch_close must be smaller than pinch_open")
        if self.middle_pinch_close >= self.middle_pinch_open:
            raise ValueError(
                "middle_pinch_close must be smaller than middle_pinch_open"
            )


class GestureClassifier:
    def __init__(self, config: ClassifierConfig | None = None) -> None:
        self.config = config or ClassifierConfig()
        self._index_closed = False
        self._middle_closed = False

    def reset(self) -> None:
        self._index_closed = False
        self._middle_closed = False

    def _update_pinch(self, gap: float, closed: bool, close_at: float, open_at: float) -> bool:
        if closed:
            return gap <= open_at
        return gap <= close_at

    def classify(self, pose: HandPose | None) -> Gesture:
        if pose is None:
            self.reset()
            return Gesture.NONE

        config = self.config

        self._index_closed = self._update_pinch(
            pose.pinch_index, self._index_closed,
            config.pinch_close, config.pinch_open,
        )
        self._middle_closed = self._update_pinch(
            pose.pinch_middle, self._middle_closed,
            config.middle_pinch_close, config.middle_pinch_open,
        )

        up = pose.long_fingers_up()
        count = len(up)
        thumb = bool(pose.fingers.get("thumb"))

        if count == 0:
            # A closed fist puts the thumb tip next to the curled fingers, which
            # can look like a pinch, so only a genuinely touching thumb and
            # index count as a pinch here; anything looser is a fist.
            if self._index_closed and pose.pinch_index <= config.tight_pinch:
                return Gesture.PINCH
            if thumb:
                return Gesture.THUMB_UP
            return Gesture.FIST

        if count == 4 and thumb:
            return Gesture.PALM

        if self._index_closed and "middle" not in up:
            return Gesture.PINCH

        if count == 2 and up == ("index", "middle"):
            return Gesture.SCROLL

        if count == 3 and up == ("index", "middle", "ring"):
            return Gesture.THREE_FINGERS

        if count == 1 and up == ("index",):
            return Gesture.POINT

        if self._middle_closed and "index" not in up:
            return Gesture.PINCH_MIDDLE

        return Gesture.OTHER
