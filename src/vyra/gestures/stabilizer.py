"""Temporal voting over per-frame gestures.

Single frames lie: a landmark slips, the hand turns, and a pinch flashes for one
frame. The stabiliser keeps a short history and only accepts a gesture once
enough of the recent frames agree, which turns a flickery signal into something
a click can be built on.

It votes on the *continuous* gesture only. Discrete events (a click on pinch
release, a right click on the edge) belong to the action layer, which has its
own timers.
"""

from __future__ import annotations

from collections import Counter, deque
from typing import Deque, Optional

from vyra.gestures.classifier import Gesture


class GestureStabilizer:
    def __init__(
        self,
        window: int = 5,
        votes: int = 3,
        release_votes: int = 2,
    ) -> None:
        if window < 1:
            raise ValueError("window must be at least 1")
        if not 1 <= votes <= window:
            raise ValueError("votes must be between 1 and window")
        if not 1 <= release_votes <= window:
            raise ValueError("release_votes must be between 1 and window")

        self.window = window
        self.votes = votes
        self.release_votes = release_votes

        self._history: Deque[Gesture] = deque(maxlen=window)
        self._current: Gesture = Gesture.NONE

    @property
    def current(self) -> Gesture:
        return self._current

    def reset(self) -> None:
        self._history.clear()
        self._current = Gesture.NONE

    def update(self, gesture: Gesture, t: Optional[float] = None) -> Gesture:
        self._history.append(gesture)

        counts = Counter(self._history)

        # Losing the hand is counted on its own rather than by majority: a
        # stale "pinch" would keep the mouse button down, so a couple of empty
        # frames must be enough to drop it.
        if counts[Gesture.NONE] >= min(self.release_votes, len(self._history)):
            self._current = Gesture.NONE
            return self._current

        candidate, seen = counts.most_common(1)[0]
        if candidate is Gesture.NONE:
            return self._current

        if seen >= min(self.votes, len(self._history)):
            self._current = candidate

        return self._current
