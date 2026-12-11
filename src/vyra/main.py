
import cv2
import logging

from vyra.input.camera import Camera
from vyra.vision.hand_detector import HandDetector


def setup_logging():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def main():
    setup_logging()
    logger = logging.getLogger(__name__)

    camera = Camera()
    detector = HandDetector()

    try:
        logger.info("Starting VYRA AI...")

        camera.open()
        detector.open()

        logger.info("Vision Engine started")
        logger.info("Press Q to exit")

        while True:
            frame = camera.read()

            result = detector.detect(frame)

            frame = detector.draw_landmarks(
                frame,
                result
            )

            cv2.imshow("VYRA AI | Hand Tracking", frame)

            if cv2.waitKey(1) & 0xFF == ord("q"):
                break

    except KeyboardInterrupt:
        logger.info("Shutdown requested")

    except Exception:
        logger.exception("VYRA encountered an error")

    finally:
        detector.close()
        camera.release()
        cv2.destroyAllWindows()

        logger.info("VYRA stopped")


if __name__ == "__main__":
    main()
