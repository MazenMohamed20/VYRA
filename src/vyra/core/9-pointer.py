"""How the pointer moves.

Three ideas, each solving a different complaint:

* **Deadzone.** A still hand still produces a millimetre of landmark noise, and
  a cursor that twitches while you hold still reads as broken. Moves smaller
  than a couple of pixels are dropped.
* **Prediction.** Smoothing removes jitter but adds lag, and lag is what makes a
  gesture mouse feel like it is dragging the cursor on a string. The filter's
  own velocity is used to push the cursor a few tens of milliseconds ahead of
  where the filtered hand is, so the cursor lands where the hand is going rather
  than where it was. Velocity falls to zero when the hand stops, so the lead
  disappears instead of overshooting.
* **Speed** is not a multiplier on movement (which oscillates); it shrinks or
  grows the active region, so a faster setting means less hand travel for the
  same screen distance.

Dwell clicking lives here too: it is the alternative to the pinch for anyone who
finds a fine pinch hard to hold.
"""

from __future__ import annotations

import math
import time
from dataclasses import dataclass
from typing import Optional, Tuple


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))


#: How far ahead of the filtered position the cursor is pushed, in seconds.
LEAD_SECONDS = {"off": 0.0, "medium": 0.035, "strong": 0.06}

#: Ceiling on the lead, so a fast sweep cannot throw the cursor across the desk.
MAX_LEAD_PX = 55.0

ACCELERATION_CHOICES = ("off", "medium", "strong")


def smoothing_to_min_cutoff(smoothing: float) -> float:
    """Map a 0..1 "smoothing" slider onto the filter's minimum cutoff.

    0 is almost raw (2.5 Hz, quick but twitchy), 1 is heavy (0.35 Hz, calm but
    slow to settle).
    """

    return 2.5 - 2.15 * _clamp(float(smoothing), 0.0, 1.0)


def smoothing_to_beta(smoothing: float) -> float:
    """More smoothing also means the filter opens up more when moving fast.

    Without this a heavy setting would feel slow as well as calm.
    """

    return 0.006 + 0.014 * _clamp(float(smoothing), 0.0, 1.0)


def speed_to_sensitivity(speed: float) -> float:
    """Slider 0.5..3.0 -> region scale. Above 1 is faster."""

    return _clamp(float(speed), 0.5, 3.0)


@dataclass(frozen=True)
class PointerSettings:
    speed: float = 1.0
    smoothing: float = 0.55
    acceleration: str = "medium"
    deadzone_px: float = 2.5

    def __post_init__(self) -> None:
        if self.acceleration not in LEAD_SECONDS:
            raise ValueError(
                f"acceleration must be one of {ACCELERATION_CHOICES}, "
                f"got {self.acceleration!r}"
            )
        if self.deadzone_px < 0.0:
            raise ValueError("deadzone_px must not be negative")


class PointerPredictor:
    """Filtered target in, integer screen position out."""

    def __init__(
        self,
        settings: PointerSettings | None = None,
        velocity_smoothing: float = 0.35,
    ) -> None:
        self.settings = settings or PointerSettings()
        self.velocity_smoothing = float(velocity_smoothing)
        self._last_target: Optional[Tuple[float, float]] = None
        self._last_time: Optional[float] = None
        self._velocity = (0.0, 0.0)
        self._emitted: Optional[Tuple[int, int]] = None

    def reset(self) -> None:
        self._last_target = None
        self._last_time = None
        self._velocity = (0.0, 0.0)
        self._emitted = None

    @property
    def velocity(self) -> Tuple[float, float]:
        return self._velocity

    def _update_velocity(
        self, target: Tuple[float, float], t: float
    ) -> None:
        if self._last_target is None or self._last_time is None:
            self._last_target = target
            self._last_time = t
            return

        dt = t - self._last_time
        if dt <= 1e-4:
            self._last_target = target
            return

        instant = (
            (target[0] - self._last_target[0]) / dt,
            (target[1] - self._last_target[1]) / dt,
        )
        alpha = _clamp(self.velocity_smoothing, 0.05, 1.0)
        self._velocity = (
            alpha * instant[0] + (1.0 - alpha) * self._velocity[0],
            alpha * instant[1] + (1.0 - alpha) * self._velocity[1],
        )
        self._last_target = target
        self._last_time = t

    def predict(self, target: Tuple[float, float], t: float) -> Tuple[float, float]:
        """Where the cursor should go for this filtered target."""

        self._update_velocity(target, t)

        lead_s = LEAD_SECONDS[self.settings.acceleration]
        if lead_s <= 0.0:
            return target

        lead_x = _clamp(self._velocity[0] * lead_s, -MAX_LEAD_PX, MAX_LEAD_PX)
        lead_y = _clamp(self._velocity[1] * lead_s, -MAX_LEAD_PX, MAX_LEAD_PX)
        return target[0] + lead_x, target[1] + lead_y

    def __call__(
        self, target: Tuple[float, float], t: float
    ) -> Optional[Tuple[int, int]]:
        """The next position to send, or None when it is not worth a move."""

        predicted = self.predict(target, t)
        x = int(round(predicted[0]))
        y = int(round(predicted[1]))

        if self._emitted is not None:
            moved = math.hypot(x - self._emitted[0], y - self._emitted[1])
            if moved <= self.settings.deadzone_px:
                return None

        self._emitted = (x, y)
        return x, y


@dataclass(frozen=True)
class DwellState:
    progress: float
    fired: bool
    anchor: Optional[Tuple[int, int]] = None


class DwellDetector:
    """Click by holding the cursor still.

    A deliberate hold, not a pause: the anchor moves with the cursor, so any
    real movement restarts the count. After a click the count restarts too, so
    holding forever cannot click twice.
    """

    def __init__(
        self,
        hold_s: float = 1.1,
        tolerance_px: float = 18.0,
        clock=time.monotonic,
    ) -> None:
        if hold_s <= 0.0:
            raise ValueError("hold_s must be positive")
        if tolerance_px <= 0.0:
            raise ValueError("tolerance_px must be positive")

        self.hold_s = float(hold_s)
        self.tolerance_px = float(tolerance_px)
        self._clock = clock
        self._anchor: Optional[Tuple[int, int]] = None
        self._since: Optional[float] = None

    def reset(self) -> None:
        self._anchor = None
        self._since = None

    def update(
        self, position: Optional[Tuple[int, int]], t: Optional[float] = None
    ) -> DwellState:
        now = self._clock() if t is None else float(t)

        if position is None:
            self.reset()
            return DwellState(0.0, False)

        x, y = int(position[0]), int(position[1])

        if self._anchor is None or self._since is None:
            self._anchor = (x, y)
            self._since = now
            return DwellState(0.0, False, self._anchor)

        moved = math.hypot(x - self._anchor[0], y - self._anchor[1])
        if moved > self.tolerance_px:
            self._anchor = (x, y)
            self._since = now
            return DwellState(0.0, False, self._anchor)

        elapsed = now - self._since
        progress = _clamp(elapsed / self.hold_s, 0.0, 1.0)

        if progress >= 1.0:
            # Restart so a second click needs another full hold.
            self._since = now
            return DwellState(0.0, True, self._anchor)

        return DwellState(progress, False, self._anchor)
