"""Where frames come from.

The engine does not care whether a frame came from a webcam, a video file or a
single image; it only asks for the next one. That is what lets the whole
pipeline run against a recorded clip, or against one still, with no camera
attached.
"""

from __future__ import annotations

import abc
import logging
import time
from typing import Optional, Tuple

import cv2
import numpy as np

from vyra.input.camera import Camera, CameraStream

logger = logging.getLogger(__name__)


class FrameSource(abc.ABC):
    """A source of BGR frames."""

    @abc.abstractmethod
    def open(self) -> None: ...

    @abc.abstractmethod
    def read(self) -> Optional[np.ndarray]:
        """Next frame, or None if there is nothing new right now."""

    @property
    def exhausted(self) -> bool:
        return False

    def release(self) -> None:
        pass

    def __enter__(self) -> "FrameSource":
        self.open()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.release()


class CameraSource(FrameSource):
    """Live webcam, read through the newest-frame thread."""

    def __init__(self, camera: Camera) -> None:
        self.camera = camera
        self._stream: Optional[CameraStream] = None
        self._last_id = -1

    def open(self) -> None:
        self._stream = CameraStream(self.camera).start()

    def read(self) -> Optional[np.ndarray]:
        if self._stream is None:
            raise RuntimeError("camera source is not open")

        if self._stream.error is not None:
            raise RuntimeError(f"camera failed: {self._stream.error}")

        frame, frame_id = self._stream.latest()
        if frame is None or frame_id == self._last_id:
            return None

        self._last_id = frame_id
        return frame

    def release(self) -> None:
        if self._stream is not None:
            self._stream.stop()
            self._stream = None


class ImageSource(FrameSource):
    """One still image, delivered once. For testing the pipeline headless."""

    def __init__(self, path: str) -> None:
        self.path = path
        self._frame: Optional[np.ndarray] = None
        self._served = False

    def open(self) -> None:
        frame = cv2.imread(self.path)
        if frame is None:
            raise FileNotFoundError(f"could not read image: {self.path}")
        self._frame = frame

    def read(self) -> Optional[np.ndarray]:
        if self._served or self._frame is None:
            return None
        self._served = True
        return self._frame

    @property
    def exhausted(self) -> bool:
        return self._served


class VideoSource(FrameSource):
    """A recorded clip, optionally paced to its own frame rate."""

    def __init__(self, path: str, realtime: bool = False, loop: bool = False) -> None:
        self.path = path
        self.realtime = realtime
        self.loop = loop
        self._capture: Optional[cv2.VideoCapture] = None
        self._frame_interval = 0.0
        self._next_due = 0.0
        self._exhausted = False

    def open(self) -> None:
        self._capture = cv2.VideoCapture(self.path)
        if not self._capture.isOpened():
            raise FileNotFoundError(f"could not open video: {self.path}")

        fps = self._capture.get(cv2.CAP_PROP_FPS) or 0.0
        if self.realtime and fps > 0:
            self._frame_interval = 1.0 / fps
            self._next_due = time.monotonic()

    def read(self) -> Optional[np.ndarray]:
        if self._capture is None:
            raise RuntimeError("video source is not open")

        if self._exhausted:
            return None

        if self.realtime and self._frame_interval:
            now = time.monotonic()
            if now < self._next_due:
                time.sleep(max(0.0, self._next_due - now))
            self._next_due += self._frame_interval

        ok, frame = self._capture.read()
        if not ok or frame is None:
            if self.loop:
                self._capture.set(cv2.CAP_PROP_POS_FRAMES, 0)
                ok, frame = self._capture.read()
                if ok and frame is not None:
                    return frame
            self._exhausted = True
            return None

        return frame

    @property
    def exhausted(self) -> bool:
        return self._exhausted

    def release(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None


def source_from_path(path: str, loop: bool = False) -> FrameSource:
    """Pick the right source for a file, by what it can be opened as."""

    image = cv2.imread(path)
    if image is not None:
        logger.info("using still image source: %s", path)
        return ImageSource(path)

    logger.info("using video source: %s", path)
    return VideoSource(path, loop=loop)


def frame_aspect(frame: np.ndarray) -> float:
    height, width = frame.shape[:2]
    if height == 0:
        raise ValueError("frame has no height")
    return width / height


def frame_size(frame: np.ndarray) -> Tuple[int, int]:
    height, width = frame.shape[:2]
    return width, height
