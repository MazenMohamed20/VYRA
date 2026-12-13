"""The VYRA mark on the preview window and in the taskbar.

OpenCV can draw a window but cannot give it an icon, so this goes around it:
find the window OpenCV created, load the .ico with user32 and send it the two
WM_SETICON messages Windows uses for the title bar and the Alt-Tab entry. The
taskbar entry is a separate problem, and the answer there is an AppUserModelID
for the process, which is set here too.

Everything in this module is best effort. An icon is not worth a startup
failure, so every step is guarded and every failure is logged at debug level
and then ignored. On anything that is not Windows this returns immediately.
"""

from __future__ import annotations

import logging
import sys
import threading
import time
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

WM_SETICON = 0x0080
ICON_SMALL = 0
ICON_BIG = 1
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x00000010
LR_DEFAULTSIZE = 0x00000040

APP_USER_MODEL_ID = "VYRA.HandControl.1"


def supported() -> bool:
    return sys.platform.startswith("win")


def set_window_icon(
    icon_path: Optional[Path | str],
    window_title: str,
    app_id: str = APP_USER_MODEL_ID,
    wait_s: float = 10.0,
    poll_s: float = 0.25,
) -> bool:
    """Apply the icon in a background thread. Never raises.

    The window does not exist until OpenCV has drawn the first frame, so the
    caller starts this and forgets it; the thread waits for the window to
    appear.
    """

    if not supported():
        logger.debug("window icons are a Windows feature, skipping")
        return False

    if not icon_path:
        return False

    path = Path(icon_path)
    if not path.is_file():
        logger.debug("icon file not found: %s", path)
        return False

    thread = threading.Thread(
        target=_apply,
        args=(path, window_title, app_id, wait_s, poll_s),
        name="vyra-window-icon",
        daemon=True,
    )
    thread.start()
    return True


def _apply(
    path: Path,
    window_title: str,
    app_id: str,
    wait_s: float,
    poll_s: float,
) -> None:
    try:  # pragma: no cover - Windows only
        import ctypes
        from ctypes import wintypes

        user32 = ctypes.windll.user32
        shell32 = ctypes.windll.shell32

        try:
            shell32.SetCurrentProcessExplicitAppUserModelID(ctypes.c_wchar_p(app_id))
        except Exception:
            logger.debug("could not set the AppUserModelID", exc_info=True)

        user32.FindWindowW.restype = wintypes.HWND
        user32.FindWindowW.argtypes = [wintypes.LPCWSTR, wintypes.LPCWSTR]
        user32.LoadImageW.restype = wintypes.HANDLE
        user32.LoadImageW.argtypes = [
            wintypes.HINSTANCE,
            wintypes.LPCWSTR,
            wintypes.UINT,
            ctypes.c_int,
            ctypes.c_int,
            wintypes.UINT,
        ]
        user32.SendMessageW.restype = ctypes.c_ssize_t
        user32.SendMessageW.argtypes = [
            wintypes.HWND,
            wintypes.UINT,
            wintypes.WPARAM,
            wintypes.LPARAM,
        ]

        deadline = time.monotonic() + wait_s
        hwnd = None
        while time.monotonic() < deadline:
            hwnd = user32.FindWindowW(None, window_title)
            if hwnd:
                break
            time.sleep(poll_s)

        if not hwnd:
            logger.debug("preview window %r never appeared", window_title)
            return

        big = user32.LoadImageW(
            None, str(path), IMAGE_ICON, 0, 0, LR_LOADFROMFILE | LR_DEFAULTSIZE
        )
        small = user32.LoadImageW(
            None, str(path), IMAGE_ICON, 16, 16, LR_LOADFROMFILE
        )

        if big:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_BIG, big)
        if small:
            user32.SendMessageW(hwnd, WM_SETICON, ICON_SMALL, small)

        logger.debug("window icon applied (big=%s small=%s)", bool(big), bool(small))
    except Exception:
        logger.debug("could not set the window icon", exc_info=True)
