import pytest

from vyra.gestures.bindings import (
    ACTION_LABELS,
    BINDABLE_GESTURES,
    DEFAULT_BINDINGS,
    GestureBindings,
    PointerAction,
)
from vyra.gestures.classifier import Gesture


def test_every_bindable_gesture_has_a_default():
    bindings = GestureBindings()
    for gesture in BINDABLE_GESTURES:
        assert bindings.action_for(gesture) in PointerAction
        assert bindings.action_for(gesture) is DEFAULT_BINDINGS[gesture]


def test_defaults_are_what_the_readme_documents():
    bindings = GestureBindings()
    assert bindings.action_for(Gesture.POINT) is PointerAction.MOVE
    assert bindings.action_for(Gesture.PINCH) is PointerAction.LEFT_CLICK
    assert bindings.action_for(Gesture.THUMB_UP) is PointerAction.LEFT_CLICK
    assert bindings.action_for(Gesture.PINCH_MIDDLE) is PointerAction.RIGHT_CLICK
    assert bindings.action_for(Gesture.THREE_FINGERS) is PointerAction.DOUBLE_CLICK
    assert bindings.action_for(Gesture.SCROLL) is PointerAction.SCROLL
    assert bindings.action_for(Gesture.PALM) is PointerAction.PAUSE
    assert bindings.action_for(Gesture.FIST) is PointerAction.FREEZE


def test_bindings_translate_to_what_the_state_machine_understands():
    bindings = GestureBindings()
    assert bindings.canonical(Gesture.POINT) is Gesture.POINT
    assert bindings.canonical(Gesture.PINCH) is Gesture.PINCH
    assert bindings.canonical(Gesture.THUMB_UP) is Gesture.PINCH
    assert bindings.canonical(Gesture.THREE_FINGERS) is Gesture.DOUBLE
    assert bindings.canonical(Gesture.PALM) is Gesture.PALM
    assert bindings.canonical(Gesture.FIST) is Gesture.FIST
    assert bindings.canonical(Gesture.NONE) is Gesture.NONE
    assert bindings.canonical(Gesture.OTHER) is Gesture.OTHER


def test_rebinding_changes_the_action_and_the_translation():
    bindings = GestureBindings()
    bindings.bind(Gesture.THUMB_UP, PointerAction.RIGHT_CLICK)

    assert bindings.action_for(Gesture.THUMB_UP) is PointerAction.RIGHT_CLICK
    assert bindings.canonical(Gesture.THUMB_UP) is Gesture.PINCH_MIDDLE


def test_a_gesture_can_be_switched_off():
    bindings = GestureBindings()
    bindings.bind(Gesture.FIST, PointerAction.NOTHING)
    assert bindings.canonical(Gesture.FIST) is Gesture.OTHER


def test_binding_an_unknown_gesture_is_rejected():
    bindings = GestureBindings()
    with pytest.raises(ValueError):
        bindings.bind(Gesture.NONE, PointerAction.LEFT_CLICK)


def test_a_saved_mapping_round_trips():
    bindings = GestureBindings()
    bindings.bind(Gesture.THUMB_UP, PointerAction.DRAG)
    saved = bindings.to_dict()

    restored = GestureBindings.from_dict(saved)
    assert restored.action_for(Gesture.THUMB_UP) is PointerAction.DRAG


def test_junk_in_a_saved_mapping_is_ignored():
    restored = GestureBindings.from_dict(
        {"not_a_gesture": "left_click", "thumb_up": "not_an_action", "fist": "drag"}
    )
    assert restored.action_for(Gesture.THUMB_UP) is PointerAction.LEFT_CLICK
    assert restored.action_for(Gesture.FIST) is PointerAction.DRAG


def test_an_empty_mapping_gives_the_defaults():
    assert GestureBindings.from_dict(None).to_dict() == GestureBindings().to_dict()
    assert GestureBindings.from_dict({}).to_dict() == GestureBindings().to_dict()


def test_reset_restores_the_defaults():
    bindings = GestureBindings()
    bindings.bind(Gesture.PALM, PointerAction.NOTHING)
    bindings.reset()
    assert bindings.action_for(Gesture.PALM) is PointerAction.PAUSE


def test_every_action_has_a_label():
    for action in PointerAction:
        assert ACTION_LABELS[action]
