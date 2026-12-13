"""Adaptive low-pass filtering for pointing signals.

A fixed low-pass filter forces one trade-off: smooth enough that the cursor
does not shake, or fast enough that it feels attached to the hand. The One
Euro filter (Casiez, Roussel and Vogel, CHI 2012) moves its cutoff with the
speed of the signal, so a still hand is smoothed hard and a moving hand is
followed closely.

Everything here is pure arithmetic on floats, so it can be tested without a
camera or a screen.
"""

from __future__ import annotations

import math
import time
from typing import Optional, Tuple


def smoothing_alpha(cutoff: float, dt: float) -> float:
    """Alpha for an exponential low-pass with the given cutoff and timestep."""

    if cutoff <= 0.0:
        raise ValueError("cutoff must be positive")
    if dt <= 0.0:
        raise ValueError("dt must be positive")

    tau = 1.0 / (2.0 * math.pi * cutoff)
    return 1.0 / (1.0 + tau / dt)


class LowPass:
    """Exponential low-pass with no memory of its own timestep."""

    def __init__(self) -> None:
        self._value: Optional[float] = None

    @property
    def value(self) -> Optional[float]:
        return self._value

    def filter(self, x: float, alpha: float) -> float:
        if not 0.0 < alpha <= 1.0:
            raise ValueError("alpha must be in (0, 1]")

        if self._value is None:
            self._value = float(x)
        else:
            self._value = alpha * float(x) + (1.0 - alpha) * self._value

        return self._value

    def reset(self) -> None:
        self._value = None


class OneEuroFilter:
    """Scalar One Euro filter.

    ``min_cutoff`` sets how much a still signal is smoothed (lower is smoother
    but laggier), ``beta`` sets how quickly the cutoff opens up as the signal
    starts moving, and ``d_cutoff`` smooths the speed estimate itself.
    """

    def __init__(
        self,
        min_cutoff: float = 1.0,
        beta: float = 0.007,
        d_cutoff: float = 1.0,
        freq: float = 30.0,
    ) -> None:
        if min_cutoff <= 0.0:
            raise ValueError("min_cutoff must be positive")
        if beta < 0.0:
            raise ValueError("beta must not be negative")
        if d_cutoff <= 0.0:
            raise ValueError("d_cutoff must be positive")
        if freq <= 0.0:
            raise ValueError("freq must be positive")

        self.min_cutoff = float(min_cutoff)
        self.beta = float(beta)
        self.d_cutoff = float(d_cutoff)
        self._default_dt = 1.0 / float(freq)

        self._x = LowPass()
        self._dx = LowPass()
        self._previous_value: Optional[float] = None
        self._previous_time: Optional[float] = None

    def reset(self) -> None:
        self._x.reset()
        self._dx.reset()
        self._previous_value = None
        self._previous_time = None

    def __call__(self, value: float, t: Optional[float] = None) -> float:
        now = time.monotonic() if t is None else float(t)

        if self._previous_time is None:
            dt = self._default_dt
        else:
            dt = now - self._previous_time
            if dt <= 0.0:
                # Two samples on the same clock tick: fall back to the nominal
                # period instead of dividing by zero.
                dt = self._default_dt

        # A long gap (a stalled frame) must not be read as enormous speed.
        dt = min(dt, 0.25)

        previous = value if self._previous_value is None else self._previous_value
        raw_speed = (float(value) - previous) / dt

        speed = self._dx.filter(
            raw_speed, smoothing_alpha(self.d_cutoff, dt)
        )

        cutoff = self.min_cutoff + self.beta * abs(speed)
        filtered = self._x.filter(
            float(value), smoothing_alpha(cutoff, dt)
        )

        self._previous_value = float(value)
        self._previous_time = now

        return filtered


class PointFilter:
    """One Euro filters for x and y sharing a single clock reading."""

    def __init__(
        self,
        min_cutoff: float = 1.0,
        beta: float = 0.007,
        d_cutoff: float = 1.0,
        freq: float = 30.0,
    ) -> None:
        self._x = OneEuroFilter(min_cutoff, beta, d_cutoff, freq)
        self._y = OneEuroFilter(min_cutoff, beta, d_cutoff, freq)

    def reset(self) -> None:
        self._x.reset()
        self._y.reset()

    def __call__(
        self, x: float, y: float, t: Optional[float] = None
    ) -> Tuple[float, float]:
        now = time.monotonic() if t is None else float(t)
        return self._x(x, now), self._y(y, now)
