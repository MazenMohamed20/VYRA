import pytest

from vyra.control.actions import ActionConfig, GestureActions
from vyra.control.mouse import RecordingMouseController
from vyra.gestures.classifier import Gesture


class FakeClock:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def build(**overrides):
    clock = FakeClock()
    mouse = RecordingMouseController()
    actions = GestureActions(mouse, ActionConfig(**overrides), clock=clock)
    return actions, mouse, clock


def feed(actions, clock, gesture, target, t):
    clock.t = t
    return actions.update(gesture, target, t=t)


def test_pointing_moves_the_cursor():
    actions, mouse, clock = build()
    feed(actions, clock, Gesture.POINT, (400, 300), 0.0)

    assert mouse.position() == (400, 300)
    assert actions.state().mode == "move"


def test_a_quick_pinch_is_a_click():
    actions, mouse, clock = build()

    feed(actions, clock, Gesture.PINCH, (400, 300), 0.0)
    assert mouse.held == set()
    assert "click" not in mouse.kinds()

    feed(actions, clock, Gesture.POINT, (400, 300), 0.1)

    # The click comes first, then the pointing gesture takes over again.
    assert mouse.kinds()[0] == "click"
    assert "press" not in mouse.kinds()
    assert mouse.held == set()


def test_the_cursor_does_not_move_while_the_pinch_is_forming():
    actions, mouse, clock = build()

    feed(actions, clock, Gesture.PINCH, (400, 300), 0.0)
    feed(actions, clock, Gesture.PINCH, (450, 350), 0.1)

    assert mouse.events == []


def test_a_held_pinch_becomes_a_drag_and_release_drops_it():
    actions, mouse, clock = build()

    feed(actions, clock, Gesture.PINCH, (100, 100), 0.0)
    feed(actions, clock, Gesture.PINCH, (100, 100), 0.4)

    assert mouse.held == {"left"}
    assert actions.state().dragging

    feed(actions, clock, Gesture.PINCH, (200, 150), 0.5)
    assert mouse.position() == (200, 150)

    feed(actions, clock, Gesture.POINT, (200, 150), 0.6)

    assert mouse.held == set()

    kinds = mouse.kinds()
    assert kinds[0] == "press"
    assert "release" in kinds
    assert kinds.index("release") > kinds.index("press")
    assert "click" not in kinds


def test_a_drag_never_turns_into_a_click():
    actions, mouse, clock = build()

    feed(actions, clock, Gesture.PINCH, (100, 100), 0.0)
    feed(actions, clock, Gesture.PINCH, (100, 100), 0.4)
    feed(actions, clock, Gesture.POINT, (100, 100), 0.5)

    assert "click" not in mouse.kinds()


def test_scrolling_moves_in_the_direction_the_hand_moves():
    actions, mouse, clock = build(scroll_pixels_per_tick=40.0, scroll_deadzone_px=4.0)

    feed(actions, clock, Gesture.SCROLL, (300, 500), 0.0)
    feed(actions, clock, Gesture.SCROLL, (300, 420), 0.1)

    assert mouse.kinds() == ["scroll"]
    assert mouse.events[-1].amount == 2

    feed(actions, clock, Gesture.SCROLL, (300, 500), 0.2)
    assert mouse.events[-1].amount == -2


def test_a_resting_hand_does_not_scroll():
    actions, mouse, clock = build()

    feed(actions, clock, Gesture.SCROLL, (300, 500), 0.0)
    feed(actions, clock, Gesture.SCROLL, (300, 502), 0.1)

    assert mouse.events == []


def test_scroll_ticks_are_capped_per_frame():
    actions, mouse, clock = build(
        scroll_pixels_per_tick=1.0, scroll_deadzone_px=0.0, scroll_max_ticks_per_frame=8
    )

    feed(actions, clock, Gesture.SCROLL, (300, 1000), 0.0)
    feed(actions, clock, Gesture.SCROLL, (300, 0), 0.1)

    assert mouse.events[-1].amount == 8


def test_a_fist_freezes_control_and_drops_a_drag():
    actions, mouse, clock = build()

    feed(actions, clock, Gesture.PINCH, (100, 100), 0.0)
    feed(actions, clock, Gesture.PINCH, (100, 100), 0.4)
    feed(actions, clock, Gesture.FIST, (100, 100), 0.5)

    assert mouse.held == set()
    assert actions.state().mode == "idle"


def test_holding_an_open_palm_pauses_and_a_second_hold_resumes():
    actions, mouse, clock = build(palm_hold_s=1.0)

    feed(actions, clock, Gesture.PALM, None, 0.0)
    assert not actions.paused
    feed(actions, clock, Gesture.PALM, None, 1.1)
    assert actions.paused

    # Still holding the palm must not toggle again.
    feed(actions, clock, Gesture.PALM, None, 1.5)
    assert actions.paused

    feed(actions, clock, Gesture.POINT, (10, 10), 1.6)
    assert mouse.events == []

    feed(actions, clock, Gesture.PALM, None, 1.7)
    feed(actions, clock, Gesture.PALM, None, 2.8)
    assert not actions.paused


def test_pausing_releases_a_held_button():
    actions, mouse, clock = build()

    feed(actions, clock, Gesture.PINCH, (100, 100), 0.0)
    feed(actions, clock, Gesture.PINCH, (100, 100), 0.4)
    assert mouse.held == {"left"}

    actions.pause("test")
    assert mouse.held == set()


def test_losing_the_hand_releases_a_drag_after_the_grace_period():
    actions, mouse, clock = build(hand_lost_grace_s=0.35)

    feed(actions, clock, Gesture.PINCH, (100, 100), 0.0)
    feed(actions, clock, Gesture.PINCH, (100, 100), 0.4)
    assert mouse.held == {"left"}

    feed(actions, clock, Gesture.NONE, None, 0.6)
    assert mouse.held == {"left"}

    feed(actions, clock, Gesture.NONE, None, 0.8)
    assert mouse.held == set()


def test_a_right_pinch_clicks_once_and_respects_the_cooldown():
    actions, mouse, clock = build(right_click_cooldown_s=0.5)

    feed(actions, clock, Gesture.PINCH_MIDDLE, None, 0.0)
    feed(actions, clock, Gesture.OTHER, None, 0.1)
    feed(actions, clock, Gesture.PINCH_MIDDLE, None, 0.2)

    clicks = [event for event in mouse.events if event.kind == "click"]
    assert len(clicks) == 1
    assert clicks[0].button == "right"

    feed(actions, clock, Gesture.OTHER, None, 0.6)
    feed(actions, clock, Gesture.PINCH_MIDDLE, None, 0.7)
    clicks = [event for event in mouse.events if event.kind == "click"]
    assert len(clicks) == 2


def test_emergency_release_lets_go_of_everything():
    actions, mouse, clock = build()

    feed(actions, clock, Gesture.PINCH, (100, 100), 0.0)
    feed(actions, clock, Gesture.PINCH, (100, 100), 0.4)
    assert mouse.held == {"left"}

    actions.emergency_release()

    assert mouse.held == set()
    assert not actions.dragging


def test_counters_track_what_happened():
    actions, mouse, clock = build()

    feed(actions, clock, Gesture.PINCH, (10, 10), 0.0)
    feed(actions, clock, Gesture.POINT, (10, 10), 0.1)
    feed(actions, clock, Gesture.PINCH, (10, 10), 0.2)
    feed(actions, clock, Gesture.PINCH, (10, 10), 0.7)

    assert actions.clicks == 1
    assert actions.drags == 1


def test_a_bound_double_click_fires_once_per_cooldown():
    actions, mouse, clock = build(double_click_cooldown_s=0.5)

    feed(actions, clock, Gesture.DOUBLE, None, 0.0)
    feed(actions, clock, Gesture.OTHER, None, 0.1)
    feed(actions, clock, Gesture.DOUBLE, None, 0.2)

    doubles = [event for event in mouse.events if event.kind == "double_click"]
    assert len(doubles) == 1

    feed(actions, clock, Gesture.OTHER, None, 0.6)
    feed(actions, clock, Gesture.DOUBLE, None, 0.7)
    doubles = [event for event in mouse.events if event.kind == "double_click"]
    assert len(doubles) == 2


def test_a_bound_drag_holds_the_button_without_clicking():
    actions, mouse, clock = build()

    feed(actions, clock, Gesture.DRAG, (100, 100), 0.0)
    assert mouse.held == {"left"}
    assert actions.state().mode == "drag"

    feed(actions, clock, Gesture.DRAG, (200, 180), 0.1)
    assert mouse.position() == (200, 180)

    feed(actions, clock, Gesture.POINT, (200, 180), 0.2)

    assert mouse.held == set()
    assert "click" not in mouse.kinds()


def test_a_bound_drag_survives_a_dropped_frame():
    actions, mouse, clock = build(hand_lost_grace_s=0.35)

    feed(actions, clock, Gesture.DRAG, (100, 100), 0.0)
    feed(actions, clock, Gesture.NONE, None, 0.1)
    assert mouse.held == {"left"}

    feed(actions, clock, Gesture.NONE, None, 0.6)
    assert mouse.held == set()


def test_dwell_clicking_turns_a_held_pause_into_a_click():
    from vyra.core.pointer import DwellDetector

    clock = FakeClock()
    mouse = RecordingMouseController()
    actions = GestureActions(
        mouse,
        ActionConfig(),
        clock=clock,
        dwell=DwellDetector(hold_s=1.0, tolerance_px=10.0, clock=clock),
    )

    feed(actions, clock, Gesture.POINT, (400, 300), 0.0)
    feed(actions, clock, Gesture.POINT, (401, 300), 0.5)
    assert "click" not in mouse.kinds()

    state = feed(actions, clock, Gesture.POINT, (400, 300), 1.1)

    assert "click" in mouse.kinds()
    assert state.dwell_progress == 0.0


def test_dwell_progress_is_reported_for_the_interface():
    from vyra.core.pointer import DwellDetector

    clock = FakeClock()
    actions = GestureActions(
        RecordingMouseController(),
        ActionConfig(),
        clock=clock,
        dwell=DwellDetector(hold_s=1.0, tolerance_px=10.0, clock=clock),
    )

    feed(actions, clock, Gesture.POINT, (400, 300), 0.0)
    state = feed(actions, clock, Gesture.POINT, (400, 300), 0.4)
    assert state.dwell_progress == pytest.approx(0.4, abs=0.05)


def test_a_pinch_does_not_also_trigger_a_dwell_click():
    from vyra.core.pointer import DwellDetector

    clock = FakeClock()
    mouse = RecordingMouseController()
    actions = GestureActions(
        mouse,
        ActionConfig(),
        clock=clock,
        dwell=DwellDetector(hold_s=0.5, tolerance_px=10.0, clock=clock),
    )

    feed(actions, clock, Gesture.POINT, (400, 300), 0.0)
    feed(actions, clock, Gesture.PINCH, (400, 300), 0.3)
    feed(actions, clock, Gesture.PINCH, (400, 300), 0.9)

    assert [event.kind for event in mouse.events].count("click") == 0
    assert mouse.held == {"left"}
