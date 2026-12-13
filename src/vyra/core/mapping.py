"""Mapping a fingertip in the camera frame onto the screen.

The hand cannot reach the frame's edges comfortably, so control happens inside
an *active region* of the frame (by default the middle 70%). Points inside that
region spread over the whole screen; points outside are clamped, which is what
lets the cursor sit still at a screen edge while the hand keeps moving.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable, Tuple


@dataclass(frozen=True)
class Region:
    """Active region in normalised frame coordinates, x0/y0 top-left."""

    x0: float = 0.15
    y0: float = 0.15
    x1: float = 0.85
    y1: float = 0.85

    def __post_init__(self) -> None:
        if not (0.0 <= self.x0 < self.x1 <= 1.0):
            raise ValueError("region x bounds must satisfy 0 <= x0 < x1 <= 1")
        if not (0.0 <= self.y0 < self.y1 <= 1.0):
            raise ValueError("region y bounds must satisfy 0 <= y0 < y1 <= 1")

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.y1 - self.y0

    def as_tuple(self) -> Tuple[float, float, float, float]:
        return self.x0, self.y0, self.x1, self.y1


def region_from_points(
    points: Iterable[Tuple[float, float]],
    margin: float = 0.04,
    minimum_span: float = 0.2,
) -> Region:
    """Fit an active region around fingertip samples taken during calibration.

    A calibration routine walks the user through four targets; this turns the
    recorded fingertip positions into the box that maps to the screen. The
    margin keeps a little travel available past each target, and the span floor
    protects against a user who never moved their hand.
    """

    points = [(float(x), float(y)) for x, y in points]
    if len(points) < 2:
        raise ValueError("calibration needs at least two points")

    xs = [p[0] for p in points]
    ys = [p[1] for p in points]

    x0, x1 = min(xs) - margin, max(xs) + margin
    y0, y1 = min(ys) - margin, max(ys) + margin

    if x1 - x0 < minimum_span:
        middle = (x0 + x1) / 2.0
        x0, x1 = middle - minimum_span / 2.0, middle + minimum_span / 2.0
    if y1 - y0 < minimum_span:
        middle = (y0 + y1) / 2.0
        y0, y1 = middle - minimum_span / 2.0, middle + minimum_span / 2.0

    x0 = min(max(x0, 0.0), 1.0 - minimum_span)
    x1 = max(min(x1, 1.0), x0 + minimum_span)
    y0 = min(max(y0, 0.0), 1.0 - minimum_span)
    y1 = max(min(y1, 1.0), y0 + minimum_span)

    return Region(x0=x0, y0=y0, x1=x1, y1=y1)


class RegionMapper:
    """Normalised fingertip position -> integer screen pixels."""

    def __init__(
        self,
        screen_width: int,
        screen_height: int,
        region: Region = Region(),
        mirror: bool = True,
        sensitivity: float = 1.0,
    ) -> None:
        if screen_width <= 0 or screen_height <= 0:
            raise ValueError("screen size must be positive")
        if sensitivity <= 0.0:
            raise ValueError("sensitivity must be positive")

        self.screen_width = int(screen_width)
        self.screen_height = int(screen_height)
        self.region = region
        self.mirror = bool(mirror)
        self.sensitivity = float(sensitivity)

    def active_region(self) -> Region:
        """The region actually used, after the speed setting is applied.

        A higher sensitivity means a smaller region: less hand travel covers the
        same screen distance.
        """

        if abs(self.sensitivity - 1.0) < 1e-9:
            return self.region

        centre_x = (self.region.x0 + self.region.x1) / 2.0
        centre_y = (self.region.y0 + self.region.y1) / 2.0
        half_w = self.region.width / (2.0 * self.sensitivity)
        half_h = self.region.height / (2.0 * self.sensitivity)

        return Region(
            x0=max(0.0, centre_x - half_w),
            y0=max(0.0, centre_y - half_h),
            x1=min(1.0, centre_x + half_w),
            y1=min(1.0, centre_y + half_h),
        )

    def map(self, x: float, y: float) -> Tuple[int, int]:
        """Clamp to the active region, then spread it over the screen."""

        if self.mirror:
            x = 1.0 - float(x)

        region = self.active_region()
        u = (float(x) - region.x0) / region.width
        v = (float(y) - region.y0) / region.height

        u = min(max(u, 0.0), 1.0)
        v = min(max(v, 0.0), 1.0)

        px = int(round(u * (self.screen_width - 1)))
        py = int(round(v * (self.screen_height - 1)))

        return px, py

    def contains(self, x: float, y: float) -> bool:
        probe = 1.0 - float(x) if self.mirror else float(x)
        region = self.active_region()
        return (
            region.x0 <= probe <= region.x1
            and region.y0 <= float(y) <= region.y1
        )
