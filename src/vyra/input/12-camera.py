"""Camera capture.

Two ways to read frames:

``Camera`` is the plain one: open, read, release. It is what the calibration
routine and the doctor use.

``CameraStream`` adds a reader thread that always keeps only the newest frame.
That matters for pointing: a plain ``read()`` returns whatever the driver
buffered first, which on most webcams is one to three frames old, and a cursor
that trails the hand by 100 ms feels broken no matter how good the filter is.
"""

from __future__ import annotations

import logging
import sys
import threading
import time
from typing import Optional

import cv2
import numpy as np

logger = logging.getLogger(__name__)


def preferred_backend() -> int:
    """DirectShow is the low-latency backend on Windows; elsewhere, default."""

    if sys.platform.startswith("win"):
        return cv2.CAP_DSHOW
    return cv2.CAP_ANY


class Camera:
    """Manages camera initialization and frame capture."""

    def __init__(
        self,
        camera_index: int = 0,
        width: int = 640,
        height: int = 480,
        backend: Optional[int] = None,
    ) -> None:
        self.camera_index = camera_index
        self.width = width
        self.height = height
        self.backend = preferred_backend() if backend is None else backend
        self.capture: Optional[cv2.VideoCapture] = None

    def open(self) -> None:
        """Open the capture device and fix the frame size."""

        if self.capture is not None:
            raise RuntimeError("Camera is already open")

        self.capture = cv2.VideoCapture(self.camera_index, self.backend)

        if not self.capture.isOpened():
            self.capture.release()
            self.capture = None
            raise RuntimeError(
                f"Cannot open camera {self.camera_index}. Is another app using it?"
            )

        self.capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        self.capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)

        # A small buffer keeps the driver from queueing stale frames.
        try:
            self.capture.set(cv2.CAP_PROP_BUFFERSIZE, 1)
        except Exception:  # pragma: no cover - backend specific
            pass

        logger.info(
            "Camera %s open at %sx%s",
            self.camera_index,
            int(self.capture.get(cv2.CAP_PROP_FRAME_WIDTH)),
            int(self.capture.get(cv2.CAP_PROP_FRAME_HEIGHT)),
        )

    def read(self) -> np.ndarray:
        """Capture and return one BGR frame."""

        if self.capture is None or not self.capture.isOpened():
            raise RuntimeError("Camera is not available")

        success, frame = self.capture.read()

        if not success or frame is None:
            raise RuntimeError("Failed to capture frame")

        if frame.ndim != 3 or frame.shape[2] != 3:
            raise RuntimeError("Invalid frame dimensions")

        return frame

    def release(self) -> None:
        """Release camera resources."""

        if self.capture is not None:
            self.capture.release()
            self.capture = None

        logger.info("Camera released")

    def __enter__(self) -> "Camera":
        self.open()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.release()


def list_cameras(max_index: int = 5, probe: bool = True) -> list[tuple[int, str]]:
    """Camera indices that can actually deliver a frame.

    Opening a device is the only reliable test; a driver that is present but
    busy or virtual will happily enumerate and then fail on the first read.
    """

    found: list[tuple[int, str]] = []

    for index in range(max_index):
        label = f"Camera {index}"
        if not probe:
            found.append((index, label))
            continue

        capture = cv2.VideoCapture(index, preferred_backend())
        try:
            if capture.isOpened():
                ok, frame = capture.read()
                if ok and frame is not None:
                    height, width = frame.shape[:2]
                    found.append((index, f"{label} ({width}x{height})"))
        except Exception:  # pragma: no cover - driver specific
            logger.debug("camera %s probe failed", index, exc_info=True)
        finally:
            capture.release()

    return found


class CameraStream:
    """A reader thread that keeps the newest frame only."""

    def __init__(self, camera: Camera, max_failures: int = 30) -> None:
        self.camera = camera
        self.max_failures = max_failures

        self._frame: Optional[np.ndarray] = None
        self._frame_id = 0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._error: Optional[BaseException] = None
        self.frames_read = 0

    def start(self) -> "CameraStream":
        self.camera.open()
        self._thread = threading.Thread(
            target=self._run, name="vyra-camera", daemon=True
        )
        self._thread.start()
        return self

    def _run(self) -> None:
        failures = 0
        while not self._stop.is_set():
            try:
                frame = self.camera.read()
            except Exception as exc:
                failures += 1
                if failures >= self.max_failures:
                    self._error = exc
                    logger.error("camera stopped delivering frames: %s", exc)
                    return
                time.sleep(0.01)
                continue

            failures = 0
            with self._lock:
                self._frame = frame
                self._frame_id += 1
            self.frames_read += 1

    def latest(self) -> tuple[Optional[np.ndarray], int]:
        """Newest frame and its id. The id only changes when a frame arrives."""

        with self._lock:
            return self._frame, self._frame_id

    @property
    def error(self) -> Optional[BaseException]:
        return self._error

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=1.0)
            self._thread = None
        self.camera.release()

    def __enter__(self) -> "CameraStream":
        return self.start()

    def __exit__(self, *exc_info: object) -> None:
        self.stop()
