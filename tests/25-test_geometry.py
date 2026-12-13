import pytest

from handsynth import fist, make_hand, open_palm, pointing
from vyra.core import geometry


def test_aspect_correct_stretches_x_only():
    points = geometry.aspect_correct([(0.5, 0.5), (0.25, 0.75)], 2.0)
    assert points[0] == (1.0, 0.5)
    assert points[1] == (0.5, 0.75)


def test_aspect_correct_rejects_bad_aspect():
    with pytest.raises(ValueError):
        geometry.aspect_correct([(0.5, 0.5)], 0.0)


def test_palm_size_is_wrist_to_middle_knuckle():
    points = geometry.aspect_correct(open_palm(), 1.0)
    size = geometry.palm_size(points)
    assert size == pytest.approx(0.20, abs=0.005)


def test_palm_center_sits_inside_the_palm():
    points = geometry.aspect_correct(open_palm(), 1.0)
    x, y = geometry.palm_center(points)
    assert 0.44 < x < 0.62
    assert 0.72 < y < 0.92


def test_straight_finger_extends_and_curled_finger_does_not():
    extended = geometry.aspect_correct(pointing(), 1.0)
    curled = geometry.aspect_correct(fist(), 1.0)

    assert geometry.is_finger_extended(
        extended, geometry.INDEX_PIP, geometry.INDEX_TIP
    )
    assert not geometry.is_finger_extended(
        curled, geometry.INDEX_PIP, geometry.INDEX_TIP
    )


def test_extension_ratio_is_scale_invariant():
    near = geometry.aspect_correct(make_hand(("index",)), 1.0)
    far = geometry.aspect_correct(make_hand(("index",), offset=(0.2, -0.3)), 1.0)

    ratio_near = geometry.extension_ratio(near, geometry.INDEX_PIP, geometry.INDEX_TIP)
    ratio_far = geometry.extension_ratio(far, geometry.INDEX_PIP, geometry.INDEX_TIP)
    assert ratio_near == pytest.approx(ratio_far, abs=1e-9)


def test_joint_angle_of_a_straight_line_is_180():
    angle = geometry.joint_angle((0.0, 0.0), (1.0, 0.0), (2.0, 0.0))
    assert angle == pytest.approx(180.0, abs=1e-6)


def test_joint_angle_of_a_right_angle_is_90():
    angle = geometry.joint_angle((0.0, 1.0), (0.0, 0.0), (1.0, 0.0))
    assert angle == pytest.approx(90.0, abs=1e-6)


def test_joint_angle_with_a_zero_length_segment_is_zero():
    assert geometry.joint_angle((0.0, 0.0), (0.0, 0.0), (1.0, 1.0)) == 0.0


def test_distance_and_centroid():
    assert geometry.distance((0.0, 0.0), (3.0, 4.0)) == pytest.approx(5.0)
    assert geometry.centroid([(0.0, 0.0), (2.0, 4.0)]) == (1.0, 2.0)


def test_normalized_gap_uses_palm_units():
    assert geometry.normalized_gap((0.0, 0.0), (0.2, 0.0), 0.2) == pytest.approx(1.0)
    with pytest.raises(ValueError):
        geometry.normalized_gap((0.0, 0.0), (0.2, 0.0), 0.0)


def test_palm_size_rejects_a_degenerate_hand():
    collapsed = [(0.5, 0.5)] * 21
    with pytest.raises(ValueError):
        geometry.palm_size(collapsed)
