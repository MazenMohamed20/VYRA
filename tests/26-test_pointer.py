import pytest

from vyra.core.pointer import (
    DwellDetector,
    PointerPredictor,
    PointerSettings,
    smoothing_to_beta,
    smoothing_to_min_cutoff,
    speed_to_sensitivity,
)


def test_more_smoothing_means_a_lower_cutoff():
    values = [smoothing_to_min_cutoff(s / 10) for s in range(11)]
    assert values[0] > values[-1]
    assert all(a > b for a, b in zip(values, values[1:]))
    assert smoothing_to_min_cutoff(0.0) == pytest.approx(2.5)
    assert smoothing_to_min_cutoff(1.0) == pytest.approx(0.35)


def test_more_smoothing_also_means_more_beta():
    assert smoothing_to_beta(0.0) < smoothing_to_beta(1.0)


def test_sensitivity_is_clamped():
    assert speed_to_sensitivity(0.1) == 0.5
    assert speed_to_sensitivity(9.0) == 3.0
    assert speed_to_sensitivity(1.5) == pytest.approx(1.5)


def test_a_still_hand_stops_moving_once_it_is_inside_the_deadzone():
    pointer = PointerPredictor(PointerSettings(deadzone_px=3.0, acceleration="off"))

    assert pointer((500.0, 400.0), 0.0) == (500, 400)
    assert pointer((501.0, 400.0), 1 / 30) is None
    assert pointer((502.0, 401.0), 2 / 30) is None
    assert pointer((520.0, 400.0), 3 / 30) == (520, 400)


def test_the_cursor_leads_a_moving_hand():
    pointer = PointerPredictor(PointerSettings(acceleration="medium"))

    for step in range(6):
        target = (300.0 + step * 40.0, 300.0)
        pointer(target, step / 30.0)

    target = (540.0, 300.0)
    predicted = pointer.predict(target, 6 / 30.0)
    assert predicted[0] > target[0]
    assert predicted[0] - target[0] <= 55.0


def test_a_still_hand_gets_no_lead():
    pointer = PointerPredictor(PointerSettings(acceleration="strong"))

    for step in range(30):
        pointer.predict((400.0, 300.0), step / 30.0)

    assert pointer.predict((400.0, 300.0), 1.0) == pytest.approx((400.0, 300.0))


def test_acceleration_can_be_switched_off():
    pointer = PointerPredictor(PointerSettings(acceleration="off"))

    for step in range(6):
        pointer.predict((300.0 + step * 40.0, 300.0), step / 30.0)

    assert pointer.predict((540.0, 300.0), 6 / 30.0) == pytest.approx((540.0, 300.0))


def test_the_lead_is_capped():
    pointer = PointerPredictor(PointerSettings(acceleration="strong"))

    for step in range(4):
        pointer.predict((step * 2000.0, 0.0), step / 30.0)

    predicted = pointer.predict((8000.0, 0.0), 4 / 30.0)
    assert predicted[0] - 8000.0 <= 55.0


def test_reset_forgets_everything():
    pointer = PointerPredictor()
    pointer((100.0, 100.0), 0.0)
    pointer.reset()
    assert pointer((900.0, 900.0), 1.0) == (900, 900)


def test_an_unknown_acceleration_is_rejected():
    with pytest.raises(ValueError):
        PointerSettings(acceleration="warp")


def test_a_negative_deadzone_is_rejected():
    with pytest.raises(ValueError):
        PointerSettings(deadzone_px=-1.0)


def test_dwell_fires_after_a_held_pause():
    dwell = DwellDetector(hold_s=1.0, tolerance_px=10.0)

    assert dwell.update((500, 400), 0.0).progress == 0.0
    assert dwell.update((502, 401), 0.5).progress == pytest.approx(0.5)
    state = dwell.update((501, 400), 1.05)
    assert state.fired is True


def test_dwell_restarts_when_the_cursor_moves():
    dwell = DwellDetector(hold_s=1.0, tolerance_px=10.0)

    dwell.update((500, 400), 0.0)
    assert dwell.update((500, 400), 0.6).progress == pytest.approx(0.6)

    moved = dwell.update((560, 400), 0.7)
    assert moved.progress == 0.0
    assert dwell.update((560, 400), 1.0).progress == pytest.approx(0.3)


def test_dwell_does_not_fire_twice_from_one_hold():
    dwell = DwellDetector(hold_s=0.5, tolerance_px=10.0)

    dwell.update((500, 400), 0.0)
    assert dwell.update((500, 400), 0.6).fired is True
    assert dwell.update((500, 400), 0.7).fired is False
    assert dwell.update((500, 400), 1.2).fired is True


def test_dwell_forgets_the_anchor_when_the_hand_is_lost():
    dwell = DwellDetector(hold_s=0.5, tolerance_px=10.0)

    dwell.update((500, 400), 0.0)
    dwell.update(None, 0.3)
    assert dwell.update((500, 400), 0.6).progress == 0.0


def test_dwell_rejects_nonsense():
    with pytest.raises(ValueError):
        DwellDetector(hold_s=0.0)
    with pytest.raises(ValueError):
        DwellDetector(tolerance_px=0.0)
