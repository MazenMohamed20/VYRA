"""Hand detection with MediaPipe's Tasks hand landmarker.

One landmarker instance, created once, fed one frame at a time. In video mode
it uses the previous frame's result to track, which is both faster and steadier
than running a fresh detection every frame; the timestamps therefore have to
keep moving forward, and that is enforced here rather than left to the caller.
"""

from __future__ import annotations

import logging
import time
from pathlib import Path
from typing import Optional

import cv2
import mediapipe as mp
import numpy as np

from vyra.paths import model_path as default_model_path

logger = logging.getLogger(__name__)

_CONNECTIONS = mp.tasks.vision.HandLandmarksConnections.HAND_CONNECTIONS


class HandDetector:
    """Detects hands and extracts 21 landmarks per hand."""

    def __init__(
        self,
        model_path: Optional[str] = None,
        num_hands: int = 2,
        detection_confidence: float = 0.5,
        presence_confidence: float = 0.5,
        tracking_confidence: float = 0.5,
    ) -> None:
        self.model_path = Path(model_path) if model_path else default_model_path()
        self.num_hands = num_hands
        self.detection_confidence = detection_confidence
        self.presence_confidence = presence_confidence
        self.tracking_confidence = tracking_confidence

        self.landmarker = None
        self._last_timestamp_ms = -1

    def open(self) -> None:
        """Create the landmarker."""

        if self.landmarker is not None:
            raise RuntimeError("Hand detector is already open")

        if not self.model_path.is_file():
            raise FileNotFoundError(f"Hand model not found: {self.model_path}")

        options = mp.tasks.vision.HandLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(
                model_asset_path=str(self.model_path.resolve())
            ),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_hands=self.num_hands,
            min_hand_detection_confidence=self.detection_confidence,
            min_hand_presence_confidence=self.presence_confidence,
            min_tracking_confidence=self.tracking_confidence,
        )

        self.landmarker = mp.tasks.vision.HandLandmarker.create_from_options(
            options
        )
        logger.info("Hand detector ready (%s hands)", self.num_hands)

    def _to_mp_image(self, frame: np.ndarray):
        if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
            raise ValueError("Invalid input frame")
        if frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError("Expected a 3-channel BGR frame")

        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False
        return mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)

    def detect(self, frame: np.ndarray):
        """Detect hands in a BGR video frame, tracking across frames."""

        if self.landmarker is None:
            raise RuntimeError("Hand detector is not initialized")

        image = self._to_mp_image(frame)

        timestamp_ms = time.perf_counter_ns() // 1_000_000
        timestamp_ms = max(timestamp_ms, self._last_timestamp_ms + 1)
        self._last_timestamp_ms = timestamp_ms

        return self.landmarker.detect_for_video(image, timestamp_ms)

    def detect_still(self, frame: np.ndarray):
        """Detect hands in one image and forget the tracking state afterwards.

        The landmarker is created in video mode, which is the mode that tracks
        between frames; a single image is therefore one frame of video followed
        by a reset, rather than a second landmarker in image mode.
        """

        result = self.detect(frame)
        self.reset()
        return result

    def reset(self) -> None:
        """Forget tracking state, so a new subject is not matched to the old."""

        self._last_timestamp_ms = -1

    def draw_landmarks(
        self,
        frame: np.ndarray,
        result,
        connections: bool = True,
    ) -> np.ndarray:
        """Draw the detected landmarks on the frame."""

        height, width = frame.shape[:2]

        for hand_landmarks in getattr(result, "hand_landmarks", []) or []:
            points = [
                (int(landmark.x * width), int(landmark.y * height))
                for landmark in hand_landmarks
            ]

            if connections:
                for connection in _CONNECTIONS:
                    cv2.line(
                        frame,
                        points[connection.start],
                        points[connection.end],
                        (40, 180, 255),
                        2,
                        cv2.LINE_AA,
                    )

            for point in points:
                cv2.circle(frame, point, 4, (255, 255, 255), -1, cv2.LINE_AA)

        return frame

    def close(self) -> None:
        """Release MediaPipe resources."""

        if self.landmarker is not None:
            self.landmarker.close()
            self.landmarker = None
            logger.info("Hand detector released")

    def __enter__(self) -> "HandDetector":
        self.open()
        return self

    def __exit__(self, *exc_info: object) -> None:
        self.close()
