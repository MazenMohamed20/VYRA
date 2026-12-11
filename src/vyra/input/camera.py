
import cv2
import logging
import numpy as np

logger = logging.getLogger(__name__)


class Camera:
    """Manages camera initialization and frame capture."""

    def __init__(
        self,
        camera_index: int = 0,
        width: int = 640,
        height: int = 480,
    ):
        self.camera_index = camera_index
        self.width = width
        self.height = height
        self.capture = None

    def open(self) -> None:
        """Initialize the external camera."""

        if self.capture is not None:
            raise RuntimeError("Camera is already open")

        self.capture = cv2.VideoCapture(
            self.camera_index,
            cv2.CAP_DSHOW
        )

        if not self.capture.isOpened():
            self.capture.release()
            self.capture = None

            raise RuntimeError(
                f"Cannot open camera {self.camera_index}"
            )

        self.capture.set(
            cv2.CAP_PROP_FRAME_WIDTH,
            self.width
        )

        self.capture.set(
            cv2.CAP_PROP_FRAME_HEIGHT,
            self.height
        )

        logger.info("Camera initialized successfully")

    def read(self) -> np.ndarray:
        """Capture and return one video frame."""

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
