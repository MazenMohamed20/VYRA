
import logging
import time
from pathlib import Path

import cv2
import mediapipe as mp
import numpy as np

logger = logging.getLogger(__name__)


class HandDetector:
    """Detects hands and extracts 21 landmarks per hand."""

    def __init__(
        self,
        model_path: str = "models/hand/hand_landmarker.task",
        num_hands: int = 2,
        detection_confidence: float = 0.5,
        presence_confidence: float = 0.5,
        tracking_confidence: float = 0.5,
    ):
        self.model_path = Path(model_path)
        self.num_hands = num_hands

        self.detection_confidence = detection_confidence
        self.presence_confidence = presence_confidence
        self.tracking_confidence = tracking_confidence

        self.landmarker = None
        self.mp = mp

        self._last_timestamp_ms = -1

    def open(self) -> None:
        """Initialize MediaPipe Hand Landmarker."""

        if self.landmarker is not None:
            raise RuntimeError("Hand detector is already open")

        if not self.model_path.is_file():
            raise FileNotFoundError(
                f"Hand model not found: {self.model_path}"
            )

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

        self.landmarker = (
            mp.tasks.vision.HandLandmarker.create_from_options(
                options
            )
        )

        logger.info("Hand detector initialized successfully")

    def detect(self, frame: np.ndarray):
        """Detect hands in a BGR video frame."""

        if self.landmarker is None:
            raise RuntimeError("Hand detector is not initialized")

        if (
            frame is None
            or not isinstance(frame, np.ndarray)
            or frame.size == 0
        ):
            raise ValueError("Invalid input frame")

        if frame.ndim != 3 or frame.shape[2] != 3:
            raise ValueError("Expected a 3-channel BGR frame")

        rgb_frame = cv2.cvtColor(
            frame,
            cv2.COLOR_BGR2RGB
        )

        mp_image = mp.Image(
            image_format=mp.ImageFormat.SRGB,
            data=rgb_frame
        )

        timestamp_ms = time.perf_counter_ns() // 1_000_000

        timestamp_ms = max(
            timestamp_ms,
            self._last_timestamp_ms + 1
        )

        self._last_timestamp_ms = timestamp_ms

        result = self.landmarker.detect_for_video(
            mp_image,
            timestamp_ms
        )

        return result

    def draw_landmarks(
        self,
        frame: np.ndarray,
        result
    ) -> np.ndarray:
        """Draw detected hand landmarks on the frame."""

        height, width = frame.shape[:2]

        connections = (
            mp.tasks.vision.HandLandmarksConnections.HAND_CONNECTIONS
        )

        for hand_landmarks in result.hand_landmarks:

            points = []

            for landmark in hand_landmarks:
                x = int(landmark.x * width)
                y = int(landmark.y * height)

                points.append((x, y))

            for connection in connections:
                start = points[connection.start]
                end = points[connection.end]

                cv2.line(
                    frame,
                    start,
                    end,
                    (255, 180, 40),
                    2
                )

            for point in points:
                cv2.circle(
                    frame,
                    point,
                    5,
                    (255, 255, 255),
                    -1
                )

        return frame

    def close(self) -> None:
        """Release MediaPipe resources."""

        if self.landmarker is not None:
            self.landmarker.close()
            self.landmarker = None

        logger.info("Hand detector released")
