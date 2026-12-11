# VYRA

A hand tracking engine in Python. It opens the camera, finds up to two hands with MediaPipe's hand landmarker, draws the 21 landmarks and the connections between them on the live frame, and shows the result in a window. Press `Q` to stop.

This is the vision layer of the project. The gesture and control layers are still to come.

## What is in the repo

| Path | What it does |
| --- | --- |
| `src/vyra/main.py` | The loop: read a frame, detect hands, draw the landmarks, show the frame, stop on `Q` |
| `src/vyra/input/camera.py` | `Camera`: opens the capture device, fixes the frame size, checks every frame it returns, and releases cleanly |
| `src/vyra/vision/hand_detector.py` | `HandDetector`: MediaPipe Tasks hand landmarker in video mode, up to two hands, draws the connections and the landmark points |
| `models/hand/hand_landmarker.task` | The MediaPipe model file the detector loads |
| `src/vyra/control/`, `core/`, `gestures/` | Packages set up for the next layers, empty in this commit |

## How it works

- `Camera` opens `cv2.VideoCapture` with the `CAP_DSHOW` backend at 640x480 and refuses to hand back a frame that is missing or the wrong shape.
- `HandDetector` loads the landmarker once, converts each BGR frame to RGB, and calls `detect_for_video` with a timestamp that always moves forward, which is what the video mode of the landmarker expects.
- Detection runs with a confidence of 0.5 for detection, presence and tracking, and a maximum of two hands.
- `draw_landmarks` maps the normalized landmark points onto the frame, draws the hand connections in amber and the joints as white dots.
- Logging runs through `logging` at INFO level, and the camera, the detector and the windows are released in a `finally` block, so an error does not leave the device open.

## Run it

```bash
pip install -r requirements.txt
PYTHONPATH=src python src/vyra/main.py
```

`requirements.txt` lists `opencv-python`, `numpy` and `mediapipe`.

Two things about running it: the imports are `vyra.*`, so `src` has to be on the path, which is what `PYTHONPATH=src` does, or run `cd src && python -m vyra.main`. And the model path in `HandDetector` is relative (`models/hand/hand_landmarker.task`), so start it from the repository root or the detector will raise `FileNotFoundError`.

## Limits

- The camera backend is `CAP_DSHOW`, which is the Windows one. On another system the capture call needs a different backend.
- One frame at a time, no recording, no frame-rate counter, and no tests.
- Hands are detected and drawn, nothing else. There is no gesture recognition and no control output in this commit.
