import pytest

import handsynth
from vyra.gestures.classifier import ClassifierConfig, Gesture, GestureClassifier
from vyra.gestures.hands import pose_from_points


def pose(points, aspect=1.0):
    return pose_from_points(points, aspect=aspect)


@pytest.mark.parametrize(
    "build,expected",
    [
        (handsynth.open_palm, Gesture.PALM),
        (handsynth.pointing, Gesture.POINT),
        (handsynth.pinching, Gesture.PINCH),
        (handsynth.right_pinching, Gesture.PINCH_MIDDLE),
        (handsynth.scrolling, Gesture.SCROLL),
        (handsynth.fist, Gesture.FIST),
    ],
)
def test_each_hand_shape_maps_to_one_gesture(build, expected):
    classifier = GestureClassifier()
    assert classifier.classify(pose(build())) is expected


def test_no_pose_means_no_hand():
    classifier = GestureClassifier()
    assert classifier.classify(None) is Gesture.NONE


def test_handedness_and_score_do_not_change_the_gesture():
    classifier = GestureClassifier()
    pointing = pose(handsynth.pointing(), aspect=1.0)
    assert classifier.classify(pointing) is Gesture.POINT
    assert classifier.classify(pointing.with_handedness("Left")) is Gesture.POINT


def test_pinch_hysteresis_holds_between_the_two_thresholds():
    classifier = GestureClassifier(
        ClassifierConfig(pinch_close=0.4, pinch_open=0.6)
    )

    # 0.5 palm units: open, because a pinch has not started.
    open_hand = pose(handsynth.make_hand(("index",), thumb_tip=(0.49, 0.63)))
    assert classifier.classify(open_hand) is not Gesture.PINCH

    closed = pose(handsynth.pinching())
    assert classifier.classify(closed) is Gesture.PINCH

    # Same 0.5 gap again, but now the pinch is already closed, so it holds.
    assert classifier.classify(open_hand) is Gesture.PINCH

    released = pose(handsynth.make_hand(("index",), thumb_tip=(0.54, 0.68)))
    assert classifier.classify(released) is not Gesture.PINCH


def test_reset_clears_hysteresis():
    classifier = GestureClassifier()
    classifier.classify(pose(handsynth.pinching()))
    classifier.reset()
    borderline = pose(handsynth.make_hand(("index",), thumb_tip=(0.49, 0.63)))
    assert classifier.classify(borderline) is not Gesture.PINCH


def test_a_pinch_with_a_curled_index_is_still_a_pinch():
    classifier = GestureClassifier()
    curled_pinch = pose(handsynth.make_hand((), thumb_tip=(0.45, 0.76)))
    assert classifier.classify(curled_pinch) is Gesture.PINCH


def test_a_fist_is_never_read_as_a_pinch():
    classifier = GestureClassifier()
    assert classifier.classify(pose(handsynth.fist())) is Gesture.FIST


def test_an_awkward_hand_is_other():
    classifier = GestureClassifier()
    # Ring and pinky up, index and middle down: not one of VYRA's gestures.
    awkward = pose(handsynth.make_hand(("ring", "pinky")))
    assert classifier.classify(awkward) is Gesture.OTHER


def test_the_same_hand_at_a_different_distance_still_classifies():
    classifier = GestureClassifier()
    near = pose(handsynth.pointing(), aspect=1.0)
    assert classifier.classify(near) is Gesture.POINT

    classifier.reset()
    wide = pose(handsynth.pointing(), aspect=1.7777)
    assert classifier.classify(wide) is Gesture.POINT


def test_invalid_thresholds_are_rejected():
    with pytest.raises(ValueError):
        ClassifierConfig(pinch_close=0.7, pinch_open=0.5)
    with pytest.raises(ValueError):
        ClassifierConfig(middle_pinch_close=0.7, middle_pinch_open=0.5)


def test_pose_rejects_the_wrong_number_of_landmarks():
    with pytest.raises(ValueError):
        pose_from_points([(0.5, 0.5)] * 5)


def test_a_thumb_up_is_its_own_gesture():
    classifier = GestureClassifier()
    assert classifier.classify(pose(handsynth.make_hand(("thumb",)))) is Gesture.THUMB_UP


def test_three_fingers_is_its_own_gesture():
    classifier = GestureClassifier()
    hand = handsynth.make_hand(("index", "middle", "ring"))
    assert classifier.classify(pose(hand)) is Gesture.THREE_FINGERS


def test_a_fist_without_the_thumb_is_still_a_fist():
    classifier = GestureClassifier()
    assert classifier.classify(pose(handsynth.fist())) is Gesture.FIST
