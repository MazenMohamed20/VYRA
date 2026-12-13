"""Mouse control backends.

Two implementations of the same small interface: one that really moves the
pointer, and one that only records what it would have done. The recording one
is what makes the whole control layer testable without a desktop session, and
it is also what ``--dry-run`` uses so a user can watch the tracking work before
letting it touch their mouse.

The Windows backend moves the cursor with ``SetCursorPos`` directly. pynput
wraps the same call, but going straight to user32 keeps a 30 fps pointer loop
free of Python-level indirection, and it lets us read the position back without
another dependency.
"""

from __future__ import annotations

import abc
import logging
import os
import sys
import time
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

logger = logging.getLogger(__name__)


class MouseController(abc.ABC):
    """The operations the gesture layer is allowed to perform."""

    @abc.abstractmethod
    def move_to(self, x: int, y: int) -> None: ...

    @abc.abstractmethod
    def click(self, button: str = "left") -> None: ...

    def double_click(self, button: str = "left") -> None:
        """Two clicks inside the system's double-click time."""

        self.click(button)
        time.sleep(0.02)
        self.click(button)

    @abc.abstractmethod
    def press(self, button: str = "left") -> None: ...

    @abc.abstractmethod
    def release(self, button: str = "left") -> None: ...

    @abc.abstractmethod
    def scroll(self, amount: int) -> None: ...

    @abc.abstractmethod
    def position(self) -> Tuple[int, int]: ...

    def release_all(self) -> None:
        """Let go of every button. Safe to call at any time, twice included."""

        for button in ("left", "right", "middle"):
            try:
                self.release(button)
            except Exception:  # pragma: no cover - backend specific
                logger.debug("could not release %s button", button, exc_info=True)

    def close(self) -> None:
        """Release anything held and free the backend."""


class PynputMouseController(MouseController):
    """Real pointer control through pynput, with a fast Windows move path."""

    def __init__(self) -> None:
        try:
            from pynput.mouse import Button, Controller
        except Exception as exc:  # pragma: no cover - platform specific
            raise RuntimeError(
                "pynput could not start a mouse backend. On Linux this needs a "
                "display; on Windows it should always work."
            ) from exc

        self._controller = Controller()
        self._buttons = {
            "left": Button.left,
            "right": Button.right,
            "middle": Button.middle,
        }
        self._held: set[str] = set()

        self._set_cursor_pos = None
        self._get_cursor_pos = None
        if sys.platform.startswith("win"):
            try:
                import ctypes

                user32 = ctypes.windll.user32
                self._set_cursor_pos = user32.SetCursorPos
                self._get_cursor_pos = user32.GetCursorPos
            except Exception:  # pragma: no cover - Windows only
                logger.warning("direct cursor API unavailable, using pynput")

    def move_to(self, x: int, y: int) -> None:
        if self._set_cursor_pos is not None:
            self._set_cursor_pos(int(x), int(y))
        else:
            self._controller.position = (int(x), int(y))

    def click(self, button: str = "left") -> None:
        self._controller.click(self._buttons[button])

    def double_click(self, button: str = "left") -> None:
        # pynput has no double click, and two clicks in quick succession is
        # exactly what the OS interprets as one.
        self._controller.click(self._buttons[button], 2)

    def press(self, button: str = "left") -> None:
        if button in self._held:
            return
        self._controller.press(self._buttons[button])
        self._held.add(button)

    def release(self, button: str = "left") -> None:
        if button not in self._held:
            return
        self._controller.release(self._buttons[button])
        self._held.discard(button)

    def scroll(self, amount: int) -> None:
        if amount:
            self._controller.scroll(0, int(amount))

    def position(self) -> Tuple[int, int]:
        if self._get_cursor_pos is not None:  # pragma: no cover - Windows only
            import ctypes

            class _Point(ctypes.Structure):
                _fields_ = [("x", ctypes.c_long), ("y", ctypes.c_long)]

            point = _Point()
            self._get_cursor_pos(ctypes.byref(point))
            return int(point.x), int(point.y)

        x, y = self._controller.position
        return int(x), int(y)

    def release_all(self) -> None:
        for button in list(self._held):
            self.release(button)

    def close(self) -> None:
        self.release_all()


@dataclass
class MouseEvent:
    kind: str
    x: Optional[int] = None
    y: Optional[int] = None
    button: str = ""
    amount: int = 0

    def __str__(self) -> str:
        if self.kind == "move":
            return f"move {self.x},{self.y}"
        if self.kind == "scroll":
            return f"scroll {self.amount}"
        if self.kind in ("press", "release", "click"):
            return f"{self.kind} {self.button}"
        return self.kind


@dataclass
class RecordingMouseController(MouseController):
    """Keeps every action in a list instead of touching the desktop."""

    events: List[MouseEvent] = field(default_factory=list)
    _position: Tuple[int, int] = (0, 0)
    _held: set = field(default_factory=set)
    moves_recorded: bool = True

    def move_to(self, x: int, y: int) -> None:
        self._position = (int(x), int(y))
        if self.moves_recorded:
            self.events.append(MouseEvent("move", x=int(x), y=int(y)))

    def click(self, button: str = "left") -> None:
        self.events.append(MouseEvent("click", button=button))

    def double_click(self, button: str = "left") -> None:
        self.events.append(MouseEvent("double_click", button=button))

    def press(self, button: str = "left") -> None:
        if button in self._held:
            return
        self._held.add(button)
        self.events.append(MouseEvent("press", button=button))

    def release(self, button: str = "left") -> None:
        if button not in self._held:
            return
        self._held.discard(button)
        self.events.append(MouseEvent("release", button=button))

    def scroll(self, amount: int) -> None:
        if amount:
            self.events.append(MouseEvent("scroll", amount=int(amount)))

    def position(self) -> Tuple[int, int]:
        return self._position

    @property
    def held(self) -> set:
        return set(self._held)

    def kinds(self) -> List[str]:
        return [event.kind for event in self.events]

    def clear(self) -> None:
        self.events.clear()


def create_mouse_controller(dry_run: bool = False) -> MouseController:
    if dry_run:
        logger.info("dry run: the pointer will be reported, not moved")
        return RecordingMouseController()
    return PynputMouseController()


def enable_windows_dpi_awareness() -> None:
    """Make GetSystemMetrics report real pixels, not scaled ones.

    Without this a 1920x1080 screen at 125% scaling reports 1536x864 and the
    cursor never reaches the right or bottom edge.
    """

    if not sys.platform.startswith("win"):
        return

    try:  # pragma: no cover - Windows only
        import ctypes

        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:  # pragma: no cover - Windows only
        logger.warning("could not enable DPI awareness", exc_info=True)


def screen_size() -> Tuple[int, int]:
    """Primary screen size in pixels."""

    if sys.platform.startswith("win"):  # pragma: no cover - Windows only
        try:
            import ctypes

            user32 = ctypes.windll.user32
            return int(user32.GetSystemMetrics(0)), int(user32.GetSystemMetrics(1))
        except Exception:
            logger.warning("could not read the screen size", exc_info=True)

    try:
        from pynput.mouse import Controller

        controller = Controller()
        # pynput has no screen size call; fall back to the environment.
        del controller
    except Exception:
        pass

    width = os.environ.get("VYRA_SCREEN_WIDTH")
    height = os.environ.get("VYRA_SCREEN_HEIGHT")
    if width and height:
        return int(width), int(height)

    logger.warning("screen size unknown, assuming 1920x1080")
    return 1920, 1080
