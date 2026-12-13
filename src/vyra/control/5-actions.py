"""The gesture-to-action state machine.

This is where a gesture becomes something the computer does. It owns the timers
and the transitions, and it is the only place that decides when a mouse button
goes down, so there is a single place to audit for "can this ever leave a
button stuck?".

Modes
-----
``move``    pointing: the cursor follows the fingertip
``pinch``   a pinch has started: the cursor is frozen so a click does not drift
``drag``    a pinch was held, or a gesture bound to drag: the button is down
``scroll``  two fingers up: the cursor is frozen, vertical travel becomes scroll
``idle``    no hand, a fist, or an unrecognised gesture: nothing happens
``paused``  the user held an open palm: every action is suspended

Dwell clicking is optional and lives in ``core.pointer``; when it is switched on
this class feeds it the cursor position and turns a completed hold into a click.

The state machine takes a clock reading per frame instead of reading the clock
itself, so tests can drive it with exact timestamps.
"""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Callable, Optional, Tuple

from vyra.control.mouse import MouseController
from vyra.core.pointer import DwellDetector
from vyra.gestures.classifier import Gesture


@dataclass(frozen=True)
class ActionConfig:
    #: How long a pinch must be held before it becomes a drag.
    drag_hold_s: float = 0.35
    #: How long the hand can vanish before control is dropped. Keeps a single
    #: dropped frame from ending a drag.
    hand_lost_grace_s: float = 0.35
    #: How long an open palm must be held to pause or resume.
    palm_hold_s: float = 1.0
    #: Screen pixels of vertical hand travel per scroll tick.
    scroll_pixels_per_tick: float = 40.0
    #: Travel smaller than this is ignored, so a resting hand never scrolls.
    scroll_deadzone_px: float = 4.0
    scroll_max_ticks_per_frame: int = 8
    right_click_cooldown_s: float = 0.5
    double_click_cooldown_s: float = 0.6


@dataclass(frozen=True)
class ControlState:
    mode: str
    paused: bool
    dragging: bool
    last_event: str
    palm_progress: float
    scroll_ticks: int
    dwell_progress: float = 0.0


class GestureActions:
    def __init__(
        self,
        mouse: MouseController,
        config: ActionConfig | None = None,
        clock: Callable[[], float] = time.monotonic,
        dwell: Optional[DwellDetector] = None,
    ) -> None:
        self.mouse = mouse
        self.config = config or ActionConfig()
        self.dwell = dwell
        self._clock = clock

        self._mode = "idle"
        self._paused = False
        self._dragging = False
        self._drag_source: Optional[str] = None
        self._last_event = ""
        self._scroll_ticks = 0
        self._dwell_progress = 0.0

        self._pinch_since: Optional[float] = None
        self._palm_since: Optional[float] = None
        self._palm_latched = False
        self._last_hand_at: Optional[float] = None
        self._scroll_reference: Optional[float] = None
        self._scroll_fraction = 0.0
        self._right_click_at: float = float("-inf")
        self._double_click_at: float = float("-inf")

        self.clicks = 0
        self.drags = 0
        self.scroll_ticks = 0
        self.moves = 0
        self.dwell_clicks = 0

    # -- public API ---------------------------------------------------------

    @property
    def paused(self) -> bool:
        return self._paused

    @property
    def dragging(self) -> bool:
        return self._dragging

    def set_dwell(self, dwell: Optional[DwellDetector]) -> None:
        self.dwell = dwell
        self._dwell_progress = 0.0

    def pause(self, reason: str = "manual") -> None:
        if self._paused:
            return
        self._paused = True
        self._abandon_pinch()
        self._stop_drag(reason)
        self._scroll_reference = None
        self._reset_dwell()
        self._mode = "paused"
        self._last_event = f"paused ({reason})"

    def resume(self) -> None:
        if not self._paused:
            return
        self._paused = False
        self._mode = "idle"
        self._last_event = "resumed"

    def toggle_pause(self) -> None:
        if self._paused:
            self.resume()
        else:
            self.pause("palm")

    def emergency_release(self) -> None:
        """Drop everything. Called on exit, on a stall and on the panic key."""

        self._pinch_since = None
        self._dragging = False
        self._drag_source = None
        self._scroll_reference = None
        self.mouse.release_all()

    def state(self) -> ControlState:
        now = self._clock()
        progress = 0.0
        if self._palm_since is not None and not self._palm_latched:
            progress = min(
                1.0, (now - self._palm_since) / self.config.palm_hold_s
            )

        return ControlState(
            mode=self._mode,
            paused=self._paused,
            dragging=self._dragging,
            last_event=self._last_event,
            palm_progress=progress,
            scroll_ticks=self._scroll_ticks,
            dwell_progress=self._dwell_progress,
        )

    def update(
        self,
        gesture: Gesture,
        target: Optional[Tuple[int, int]],
        t: Optional[float] = None,
    ) -> ControlState:
        now = self._clock() if t is None else float(t)
        self._scroll_ticks = 0
        self._dwell_progress = 0.0

        if gesture is Gesture.NONE:
            # A single dropped frame must not end a pinch or a drag, so nothing
            # happens until the hand has been gone for the whole grace period.
            if (
                self._last_hand_at is None
                or now - self._last_hand_at >= self.config.hand_lost_grace_s
            ):
                if self._pinch_since is not None:
                    self._finish_pinch(now)
                self._stop_drag("hand lost")
                self._scroll_reference = None
                self._palm_since = None
                self._reset_dwell()
                if not self._paused:
                    self._mode = "idle"
            return self.state()

        # Any other gesture ends a pinch, and that end is what clicks.
        if gesture is not Gesture.PINCH and self._pinch_since is not None:
            self._finish_pinch(now)

        # A gesture-bound drag ends when that gesture ends.
        if (
            self._dragging
            and self._drag_source == "gesture"
            and gesture is not Gesture.DRAG
        ):
            self._stop_drag("gesture ended")

        self._last_hand_at = now

        if gesture is Gesture.PALM:
            self._reset_dwell()
            self._handle_palm(now)
            return self.state()

        self._palm_since = None
        self._palm_latched = False

        if self._paused:
            self._stop_drag("paused")
            self._reset_dwell()
            self._mode = "paused"
            return self.state()

        if gesture is Gesture.FIST:
            self._stop_drag("fist")
            self._scroll_reference = None
            self._reset_dwell()
            self._mode = "idle"
            return self.state()

        if gesture is Gesture.SCROLL:
            self._reset_dwell()
            self._handle_scroll(target)
            return self.state()

        if gesture is Gesture.PINCH:
            self._reset_dwell()
            self._handle_pinch(target, now)
            return self.state()

        if gesture is Gesture.DRAG:
            self._reset_dwell()
            self._handle_drag(target)
            return self.state()

        if gesture is Gesture.PINCH_MIDDLE:
            self._reset_dwell()
            self._handle_right_click(now)
            return self.state()

        if gesture is Gesture.DOUBLE:
            self._reset_dwell()
            self._handle_double_click(now)
            return self.state()

        if gesture is Gesture.POINT:
            self._scroll_reference = None
            self._mode = "drag" if self._dragging else "move"
            self._move(target)
            self._dwell_progress = self._run_dwell(target, now)
            return self.state()

        self._stop_drag("other gesture")
        self._scroll_reference = None
        self._reset_dwell()
        self._mode = "idle"
        return self.state()

    # -- internals ----------------------------------------------------------

    def _move(self, target: Optional[Tuple[int, int]]) -> None:
        if target is not None:
            self.mouse.move_to(*target)
            self.moves += 1

    def _reset_dwell(self) -> None:
        self._dwell_progress = 0.0
        if self.dwell is not None:
            self.dwell.reset()

    def _run_dwell(
        self, target: Optional[Tuple[int, int]], now: float
    ) -> float:
        if self.dwell is None:
            return 0.0

        state = self.dwell.update(target, now)
        if state.fired:
            self.mouse.click("left")
            self.clicks += 1
            self.dwell_clicks += 1
            self._last_event = "click (hold still)"
            return 0.0
        return state.progress

    def _handle_palm(self, now: float) -> None:
        if self._palm_latched:
            return
        if self._palm_since is None:
            self._palm_since = now
            return
        if now - self._palm_since >= self.config.palm_hold_s:
            self._palm_latched = True
            self._abandon_pinch()
            if self._paused:
                self.resume()
            else:
                self.pause("palm")

    def _handle_pinch(self, target: Optional[Tuple[int, int]], now: float) -> None:
        self._scroll_reference = None

        if self._pinch_since is None:
            self._pinch_since = now
            self._mode = "pinch"
            return

        if not self._dragging and now - self._pinch_since >= self.config.drag_hold_s:
            self.mouse.press("left")
            self._dragging = True
            self._drag_source = "pinch"
            self.drags += 1
            self._last_event = "drag start"

        if self._dragging:
            self._mode = "drag"
            self._move(target)
        else:
            self._mode = "pinch"

    def _handle_drag(self, target: Optional[Tuple[int, int]]) -> None:
        self._scroll_reference = None

        if not self._dragging:
            self.mouse.press("left")
            self._dragging = True
            self._drag_source = "gesture"
            self.drags += 1
            self._last_event = "drag start"

        self._mode = "drag"
        self._move(target)

    def _finish_pinch(self, now: float) -> None:
        started = self._pinch_since
        self._pinch_since = None

        if self._dragging and self._drag_source == "pinch":
            self._dragging = False
            self._drag_source = None
            self.mouse.release("left")
            self._last_event = "drop"
            return

        if started is not None and now - started < self.config.drag_hold_s:
            self.mouse.click("left")
            self.clicks += 1
            self._last_event = "click"

    def _abandon_pinch(self) -> None:
        """Drop a pinch without acting on it."""

        self._pinch_since = None
        if self._dragging and self._drag_source == "pinch":
            self._dragging = False
            self._drag_source = None
            self.mouse.release("left")

    def _handle_scroll(self, target: Optional[Tuple[int, int]]) -> None:
        self._stop_drag("scroll")
        if target is None:
            return

        y = float(target[1])
        if self._scroll_reference is None:
            self._scroll_reference = y
            self._scroll_fraction = 0.0
            self._mode = "scroll"
            return

        delta = self._scroll_reference - y
        self._scroll_reference = y
        self._mode = "scroll"

        if abs(delta) <= self.config.scroll_deadzone_px:
            return

        self._scroll_fraction += delta / self.config.scroll_pixels_per_tick
        ticks = int(self._scroll_fraction)
        if ticks == 0:
            return

        limit = self.config.scroll_max_ticks_per_frame
        ticks = max(-limit, min(limit, ticks))

        self.mouse.scroll(ticks)
        self._scroll_fraction -= ticks
        self.scroll_ticks += abs(ticks)
        self._scroll_ticks = ticks
        self._last_event = f"scroll {ticks:+d}"

    def _handle_right_click(self, now: float) -> None:
        self._stop_drag("right click")
        self._scroll_reference = None
        if now - self._right_click_at < self.config.right_click_cooldown_s:
            self._mode = "idle"
            return
        self._right_click_at = now
        self.mouse.click("right")
        self.clicks += 1
        self._last_event = "right click"
        self._mode = "idle"

    def _handle_double_click(self, now: float) -> None:
        self._stop_drag("double click")
        self._scroll_reference = None
        if now - self._double_click_at < self.config.double_click_cooldown_s:
            self._mode = "idle"
            return
        self._double_click_at = now
        self.mouse.double_click("left")
        self.clicks += 2
        self._last_event = "double click"
        self._mode = "idle"

    def _stop_drag(self, reason: str) -> None:
        if self._dragging:
            self._dragging = False
            self._drag_source = None
            self.mouse.release("left")
            self._last_event = f"drop ({reason})"
