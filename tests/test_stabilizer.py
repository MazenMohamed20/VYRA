from vyra.gestures.classifier import Gesture
from vyra.gestures.stabilizer import GestureStabilizer


def test_a_sustained_gesture_is_accepted():
    stabilizer = GestureStabilizer(window=5, votes=3)
    results = [stabilizer.update(Gesture.POINT) for _ in range(5)]
    assert results[-1] is Gesture.POINT


def test_a_single_frame_flicker_is_ignored():
    stabilizer = GestureStabilizer(window=5, votes=3)
    for _ in range(5):
        stabilizer.update(Gesture.POINT)

    assert stabilizer.update(Gesture.PINCH) is Gesture.POINT
    assert stabilizer.update(Gesture.POINT) is Gesture.POINT


def test_losing_the_hand_is_faster_than_gaining_a_gesture():
    stabilizer = GestureStabilizer(window=5, votes=4, release_votes=2)
    for _ in range(6):
        stabilizer.update(Gesture.POINT)

    assert stabilizer.update(Gesture.NONE) is Gesture.POINT
    assert stabilizer.update(Gesture.NONE) is Gesture.NONE


def test_a_new_gesture_needs_enough_votes():
    stabilizer = GestureStabilizer(window=5, votes=4)
    for _ in range(5):
        stabilizer.update(Gesture.POINT)

    assert stabilizer.update(Gesture.SCROLL) is Gesture.POINT
    assert stabilizer.update(Gesture.SCROLL) is Gesture.POINT
    assert stabilizer.update(Gesture.SCROLL) is Gesture.POINT
    assert stabilizer.update(Gesture.SCROLL) is Gesture.SCROLL


def test_reset_returns_to_no_hand():
    stabilizer = GestureStabilizer()
    for _ in range(5):
        stabilizer.update(Gesture.POINT)
    stabilizer.reset()
    assert stabilizer.current is Gesture.NONE


def test_invalid_configuration_is_rejected():
    import pytest

    with pytest.raises(ValueError):
        GestureStabilizer(window=0)
    with pytest.raises(ValueError):
        GestureStabilizer(window=3, votes=4)
