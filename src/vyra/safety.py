"""Guards that keep the machine usable.

Two failure modes would leave someone without a working mouse:

* the tracking loop stalls (a driver hangs, MediaPipe wedges) while a drag is
  in progress, so the button stays down;
* the process exits without releasing a button it was holding.

The watchdog covers the first, the exit hooks cover the second, and the panic
hotkey covers everything else. None of them depends on the camera, so all of
them work when tracking is broken.
"""

from __future__ import annotations

import atexit
import logging
import signal
import threading
import time
from typing import Callable, Optional

logger = logging.getLogger(__name__)


class StallWatchdog(threading.Thread):
    """Calls ``on_stall`` when the main loop stops beating in time."""

    def __init__(
        self,
        on_stall: Callable[[float], None],
        stale_after: float = 2.0,
        check_every: float = 0.25,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        super().__init__(name="vyra-watchdog", daemon=True)
        self.on_stall = on_stall
        self.stale_after = float(stale_after)
        self.check_every = float(check_every)
        self._clock = clock
        self._stop_event = threading.Event()
        self._last_beat = clock()
        self._reported = False
        self.stalls = 0

    def beat(self) -> None:
        self._last_beat = self._clock()
        self._reported = False

    def stop(self) -> None:
        self._stop_event.set()
        if self.is_alive():
            self.join(timeout=1.0)

    def run(self) -> None:
        while not self._stop_event.wait(self.check_every):
            silent_for = self._clock() - self._last_beat
            if silent_for >= self.stale_after and not self._reported:
                self._reported = True
                self.stalls += 1
                logger.warning(
                    "tracking loop stalled for %.1fs, releasing the pointer",
                    silent_for,
                )
                try:
                    self.on_stall(silent_for)
                except Exception:
                    logger.exception("stall handler failed")


def install_exit_hooks(release: Callable[[], None]) -> None:
    """Release held buttons however the process ends."""

    def _run(*_args: object) -> None:
        try:
            release()
        except Exception:
            logger.debug("release on exit failed", exc_info=True)

    atexit.register(_run)

    if threading.current_thread() is threading.main_thread():
        for name in ("SIGTERM", "SIGBREAK"):
            sig = getattr(signal, name, None)
            if sig is None:
                continue
            try:
                signal.signal(sig, lambda *_: _run())
            except (ValueError, OSError):  # pragma: no cover - platform specific
                pass


class PanicKey:
    """A global hotkey that stops control from outside the tracking loop.

    The loop can be stuck in a camera read, so the panic path must not depend on
    it. pynput's global hotkey listener runs in its own thread and works even
    when the window is unfocused.
    """

    def __init__(
        self,
        combination: str = "<ctrl>+<alt>+q",
        callback: Optional[Callable[[], None]] = None,
    ) -> None:
        self.combination = combination
        self.callback = callback
        self.error: Optional[BaseException] = None
        self._listener = None

    @property
    def available(self) -> bool:
        return self._listener is not None

    def start(self) -> bool:
        if self._listener is not None:
            return True

        try:
            from pynput import keyboard

            def _fire() -> None:
                logger.info("panic hotkey pressed (%s)", self.combination)
                if self.callback is not None:
                    self.callback()

            self._listener = keyboard.GlobalHotKeys({self.combination: _fire})
            self._listener.daemon = True
            self._listener.start()
            return True
        except Exception as exc:  # pragma: no cover - platform specific
            self.error = exc
            self._listener = None
            logger.warning(
                "panic hotkey unavailable (%s); use the preview window to stop",
                exc,
            )
            return False

    def stop(self) -> None:
        if self._listener is not None:
            try:
                self._listener.stop()
            finally:
                self._listener = None
