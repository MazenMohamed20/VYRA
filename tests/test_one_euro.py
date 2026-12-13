import math

import pytest

from vyra.core.one_euro import LowPass, OneEuroFilter, PointFilter, smoothing_alpha


def test_alpha_is_one_for_an_instant_cutoff_and_small_for_a_slow_one():
    assert smoothing_alpha(1000.0, 0.033) > 0.99
    assert smoothing_alpha(0.1, 0.033) < 0.1


def test_alpha_rejects_bad_input():
    with pytest.raises(ValueError):
        smoothing_alpha(0.0, 0.033)
    with pytest.raises(ValueError):
        smoothing_alpha(1.0, 0.0)


def test_low_pass_seeds_on_the_first_sample():
    low = LowPass()
    assert low.filter(10.0, 0.5) == 10.0
    assert low.filter(20.0, 0.5) == 15.0
    low.reset()
    assert low.value is None


def test_first_sample_passes_through_untouched():
    one_euro = OneEuroFilter()
    assert one_euro(5.0, 0.0) == pytest.approx(5.0)


def test_a_still_signal_stays_put():
    one_euro = OneEuroFilter()
    for step in range(60):
        value = one_euro(100.0, step / 30.0)
    assert value == pytest.approx(100.0, abs=1e-6)


def test_a_step_is_followed_quickly_but_not_instantly():
    one_euro = OneEuroFilter(min_cutoff=1.0, beta=0.02, freq=30.0)
    for step in range(30):
        one_euro(0.0, step / 30.0)

    after_one_frame = one_euro(500.0, 30 / 30.0)
    assert 0.0 < after_one_frame < 500.0

    for step in range(31, 61):
        value = one_euro(500.0, step / 30.0)
    assert value == pytest.approx(500.0, abs=1.0)


def test_jitter_is_reduced():
    one_euro = OneEuroFilter(min_cutoff=1.0, beta=0.01, freq=30.0)
    raw = [100.0 + (2.0 if step % 2 else -2.0) for step in range(120)]
    filtered = [one_euro(value, step / 30.0) for step, value in enumerate(raw)]

    raw_spread = max(raw[60:]) - min(raw[60:])
    filtered_spread = max(filtered[60:]) - min(filtered[60:])
    assert filtered_spread < raw_spread / 2.0


def test_duplicate_timestamps_do_not_explode():
    one_euro = OneEuroFilter()
    one_euro(0.0, 1.0)
    value = one_euro(1000.0, 1.0)
    assert math.isfinite(value)


def test_a_long_gap_is_treated_as_a_stall_not_as_speed():
    one_euro = OneEuroFilter()
    one_euro(0.0, 0.0)
    value = one_euro(10.0, 5.0)
    assert math.isfinite(value)
    assert 0.0 <= value <= 10.0


def test_reset_forgets_history():
    one_euro = OneEuroFilter()
    one_euro(100.0, 0.0)
    one_euro.reset()
    assert one_euro(7.0, 1.0) == pytest.approx(7.0)


def test_invalid_parameters_are_rejected():
    with pytest.raises(ValueError):
        OneEuroFilter(min_cutoff=0.0)
    with pytest.raises(ValueError):
        OneEuroFilter(beta=-1.0)
    with pytest.raises(ValueError):
        OneEuroFilter(freq=0.0)


def test_point_filter_uses_one_clock_reading_for_both_axes():
    point = PointFilter()
    x, y = point(10.0, 20.0, 0.0)
    assert (x, y) == (pytest.approx(10.0), pytest.approx(20.0))
