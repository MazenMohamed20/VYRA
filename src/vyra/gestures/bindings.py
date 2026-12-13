"""What each gesture does, and how to change it.

The classifier names a hand shape. This module decides what that shape is worth,
so the settings window can re-bind any gesture to any action without touching
the state machine, and a saved config can carry the user's own layout.

The state machine in ``vyra.control.actions`` only understands a small set of
canonical gestures (move, pinch, right pinch, double click, drag, scroll, palm,
fist). A binding is translated into one of those before it gets there, which
keeps the timing logic in one place and keeps the tests for it meaningful.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Iterable, Mapping

from vyra.gestures.classifier import Gesture


class PointerAction(str, Enum):
    MOVE = "move"
    LEFT_CLICK = "left_click"
    RIGHT_CLICK = "right_click"
    DOUBLE_CLICK = "double_click"
    DRAG = "drag"
    SCROLL = "scroll"
    PAUSE = "pause"
    FREEZE = "freeze"
    NOTHING = "nothing"


ACTION_LABELS: Dict[PointerAction, str] = {
    PointerAction.MOVE: "Move the cursor",
    PointerAction.LEFT_CLICK: "Left click",
    PointerAction.RIGHT_CLICK: "Right click",
    PointerAction.DOUBLE_CLICK: "Double click",
    PointerAction.DRAG: "Drag and drop",
    PointerAction.SCROLL: "Scroll",
    PointerAction.PAUSE: "Pause / resume",
    PointerAction.FREEZE: "Freeze (no action)",
    PointerAction.NOTHING: "Nothing",
}

#: The gestures a person can bind. The rest are internal.
BINDABLE_GESTURES = (
    Gesture.POINT,
    Gesture.PINCH,
    Gesture.PINCH_MIDDLE,
    Gesture.THUMB_UP,
    Gesture.THREE_FINGERS,
    Gesture.SCROLL,
    Gesture.PALM,
    Gesture.FIST,
)

GESTURE_LABELS: Dict[Gesture, str] = {
    Gesture.POINT: "Index finger",
    Gesture.PINCH: "Pinch (thumb + index)",
    Gesture.PINCH_MIDDLE: "Pinch (thumb + middle)",
    Gesture.THUMB_UP: "Thumb up",
    Gesture.THREE_FINGERS: "Three fingers",
    Gesture.SCROLL: "Two fingers",
    Gesture.PALM: "Open palm",
    Gesture.FIST: "Fist",
}

DEFAULT_BINDINGS: Dict[Gesture, PointerAction] = {
    Gesture.POINT: PointerAction.MOVE,
    Gesture.PINCH: PointerAction.LEFT_CLICK,
    Gesture.PINCH_MIDDLE: PointerAction.RIGHT_CLICK,
    Gesture.THUMB_UP: PointerAction.LEFT_CLICK,
    Gesture.THREE_FINGERS: PointerAction.DOUBLE_CLICK,
    Gesture.SCROLL: PointerAction.SCROLL,
    Gesture.PALM: PointerAction.PAUSE,
    Gesture.FIST: PointerAction.FREEZE,
}

#: What the state machine should be told when an action is bound.
ACTION_TO_CANONICAL: Dict[PointerAction, Gesture] = {
    PointerAction.MOVE: Gesture.POINT,
    PointerAction.LEFT_CLICK: Gesture.PINCH,
    PointerAction.RIGHT_CLICK: Gesture.PINCH_MIDDLE,
    PointerAction.DOUBLE_CLICK: Gesture.DOUBLE,
    PointerAction.DRAG: Gesture.DRAG,
    PointerAction.SCROLL: Gesture.SCROLL,
    PointerAction.PAUSE: Gesture.PALM,
    PointerAction.FREEZE: Gesture.FIST,
    PointerAction.NOTHING: Gesture.OTHER,
}


@dataclass
class GestureBindings:
    """Gesture -> action, with the original defaults one call away."""

    mapping: Dict[Gesture, PointerAction] = field(
        default_factory=lambda: dict(DEFAULT_BINDINGS)
    )

    def __post_init__(self) -> None:
        for gesture in BINDABLE_GESTURES:
            self.mapping.setdefault(gesture, DEFAULT_BINDINGS[gesture])

    def action_for(self, gesture: Gesture) -> PointerAction:
        return self.mapping.get(gesture, PointerAction.NOTHING)

    def canonical(self, gesture: Gesture) -> Gesture:
        """The gesture the state machine should act on."""

        if gesture in (Gesture.NONE, Gesture.OTHER):
            return gesture

        action = self.action_for(gesture)
        return ACTION_TO_CANONICAL[action]

    def bind(self, gesture: Gesture, action: PointerAction) -> None:
        if gesture not in BINDABLE_GESTURES:
            raise ValueError(f"{gesture} is not a bindable gesture")
        self.mapping[gesture] = PointerAction(action)

    def reset(self) -> None:
        self.mapping = dict(DEFAULT_BINDINGS)

    def to_dict(self) -> Dict[str, str]:
        return {
            gesture.value: action.value
            for gesture, action in self.mapping.items()
        }

    @classmethod
    def from_dict(cls, data: Mapping[str, str] | None) -> "GestureBindings":
        bindings = cls()
        if not data:
            return bindings

        by_value = {gesture.value: gesture for gesture in BINDABLE_GESTURES}
        for key, value in data.items():
            gesture = by_value.get(str(key))
            if gesture is None:
                continue
            try:
                bindings.mapping[gesture] = PointerAction(str(value))
            except ValueError:
                continue
        return bindings

    def describe(self) -> Iterable[str]:
        for gesture in BINDABLE_GESTURES:
            yield f"{GESTURE_LABELS[gesture]}: {ACTION_LABELS[self.action_for(gesture)]}"
