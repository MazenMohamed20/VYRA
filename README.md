<p align="center"><img src="assets/vyra_banner.jpg" alt="VYRA — your hands. Your commands." width="100%"></p>

# VYRA

Control the mouse with your hand, using the webcam. No mouse, no keyboard, no extra hardware: the camera sees your hand, VYRA moves the pointer, clicks, drags and scrolls.

Built in Python with MediaPipe's hand landmarker and OpenCV. Ships as a single Windows executable with the hand model inside it.

<p>
  <a href="https://github.com/MazenMohamed20/VYRA/releases/download/v1.0.1/VYRA.exe"><img alt="Download VYRA.exe" src="https://img.shields.io/badge/download-VYRA.exe%20(98.9%20MB)-2ea44f?logo=windows&logoColor=white"></a>
  <a href="https://github.com/MazenMohamed20/VYRA/releases"><img alt="Latest release" src="https://img.shields.io/github/v/release/MazenMohamed20/VYRA?label=release"></a>
  <img alt="Platform: Windows" src="https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white">
  <img alt="Python 3.9 to 3.12" src="https://img.shields.io/badge/python-3.9%20%7C%203.10%20%7C%203.11%20%7C%203.12-3776AB?logo=python&logoColor=white">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-green">
  <a href="https://github.com/MazenMohamed20/VYRA/actions/workflows/build-windows.yml"><img alt="build" src="https://github.com/MazenMohamed20/VYRA/actions/workflows/build-windows.yml/badge.svg"></a>
</p>

**[Download VYRA.exe](https://github.com/MazenMohamed20/VYRA/releases/download/v1.0.1/VYRA.exe)** for Windows 10 or 11, 98.9 MB, nothing to install.
[All releases](https://github.com/MazenMohamed20/VYRA/releases) · [How to use it](#gestures) · [Run from source](#from-source) · [Build it yourself](#build-the-executable)

Point with your index finger to move the pointer. Pinch to click, hold a pinch to drag, raise two fingers to scroll, hold an open palm for a second to pause. `Ctrl+Alt+Q` stops it from anywhere.

## Features

- **The pointer follows your index finger.** A One Euro filter on each axis opens its cutoff as your hand speeds up, so a still hand is steady and a moving hand is not left behind.
- **Click, double click, drag, right click and scroll** from pinch gestures. Thresholds are measured in palm units, so they do not care how far you sit from the camera or how big your hand is.
- **A single bad frame cannot click.** Gestures are voted over the last five frames, and the pinch uses hysteresis: it closes at 0.42 palm units and opens at 0.62, so a hand resting on the boundary does not flicker.
- **A drag cannot get stuck.** Losing your hand drops the drag after 0.35 s, a watchdog releases the button if the tracking loop stops beating for two seconds, and every exit path releases the pointer before it does anything else.
- **`Ctrl+Alt+Q` is a real panic stop.** It runs on its own thread, so it works even when the camera loop is stuck, and it does not need the preview window focused.
- **Pause without quitting.** A held open palm pauses everything, `p` does the same, and `--dry-run` logs the actions without touching your real pointer.
- **Fits your hand.** `vyra calibrate` asks you to point at four dots and fits the active region to how you actually move.
- **Every setting is a flag.** One JSON config file, and `--set min_cutoff=0.7` overrides any of it for a single run.
- **One file to run.** The Windows build is a single executable with the hand model inside it, built, tested and smoke-tested by the workflow in this repository.
- **95 tests, no camera needed.** The maths, the filter, the mapping, the classifier, the stabiliser and the action state machine are tested directly.

## What it looks like

<p>
  <img src="assets/vyra-hud-palm.png" alt="The preview window tracking an open palm: 21 landmarks, READY, 30 fps" width="440">
  <img src="assets/vyra-hud-paused.png" alt="The paused state: PAUSED in red, hold an open palm for 1 s to resume" width="440">
</p>

Two frames from the preview window: an open palm tracked at 21 landmarks with the active region outlined, and the paused state. Both are native 640 px camera frames, shown slightly reduced.

## Gestures

| Gesture | What it does |
| --- | --- |
| Index finger up | Move the pointer. The fingertip drives the cursor inside an active region of the frame. |
| Pinch (thumb and index tips together) | Left click on release. Two quick pinches in a row is a double click. |
| Pinch and hold | The button goes down and the pointer follows your hand: drag and drop. Release the pinch to drop. |
| Pinch thumb and middle finger | Right click. |
| Index and middle finger up | Scroll. Moving the hand up scrolls up, down scrolls down. The pointer stays still. |
| Closed fist | Freeze. No actions while the fist is held, and any drag is dropped. |
| Open palm, held one second | Pause or resume. While paused nothing reaches the mouse. |

## Safety

A gesture mouse is only useful if you can always take the machine back.

- **`Ctrl+Alt+Q`** stops VYRA from anywhere, even when its window is not focused. It runs on its own thread, so it works when the camera loop is stuck.
- **`q`** or `Esc` in the preview window, **`p`** to pause, **`r`** to reset tracking, **`h`** for the help overlay.
- **Any held button is released** on exit, on an error, and when the process is terminated. The exit path releases the pointer before it does anything else.
- **A stall watchdog** releases the pointer if the tracking loop stops beating for two seconds, so a wedged camera cannot leave the mouse button down.
- **Losing your hand** drops a drag after 0.35 s, which is long enough to survive a single dropped frame and short enough to never feel stuck.
- **Run `vyra run --dry-run` first** if you want to watch the tracking and see the actions in the log without anything touching your real pointer.

## Get it running

### Windows executable

Download `VYRA.exe` from [Releases](../../releases), put it anywhere, and run it. There is nothing to install; the hand model is inside the file. Windows will warn that the app is unsigned the first time: choose "More info" then "Run anyway".

```
VYRA.exe
```

### From source

```bash
python -m pip install -r requirements.txt
python -m pip install -e .
python -m vyra --dry-run
```

Python 3.9 to 3.12. `pip install -e .` is what puts the package on the path: the code lives in `src/`, so `python -m vyra` from the repository root fails without it. After that, `vyra` and `python -m vyra` both work. The `--dry-run` above tracks your hand and logs the actions without touching the pointer, which is how to check the camera and the gestures before letting it move the mouse.

Useful flags:

```
vyra run --camera 1          # a different webcam
vyra run --dry-run           # track and log, do not touch the pointer
vyra run --no-preview        # no window
vyra run --screen 2560x1440  # when the screen size cannot be detected
vyra calibrate               # fit the active region to how you move your hand
vyra doctor                  # check camera, model, screen, pointer and hotkey
vyra config                  # print the settings and where they live
```

## How it works

```
camera frame -> hand landmarks -> pose -> gesture -> action -> pointer
```

- **Capture** (`input/camera.py`) runs a reader thread that keeps only the newest frame. A plain `read()` hands back whatever the driver buffered first, which on most webcams is one to three frames old, and a cursor trailing the hand by 100 ms feels broken however good the filter is.
- **Detection** (`vision/hand_detector.py`) runs MediaPipe's hand landmarker in video mode, so it tracks the hand it found on the previous frame instead of running a full detection every frame. Roughly 14 ms per 640x480 frame on a laptop CPU, about 70 fps of headroom for a 30 fps camera.
- **Pose** (`gestures/hands.py`) turns 21 normalised points into facts: which fingers are straight, how far the thumb tip is from the index and middle tips in units of the palm's own size, where the palm is. Working in palm units means the thresholds do not care how far you sit from the camera or how big your hand is.
- **Gesture** (`gestures/classifier.py`) is a rule set, not a trained model: the thresholds are readable and a misfire can be traced to the rule that produced it. Pinch uses hysteresis, closing at 0.42 palm units and opening at 0.62, so a hand near the boundary does not flicker between click and no click.
- **Stability** (`gestures/stabilizer.py`) votes over the last five frames. A single-frame flicker cannot click, and losing the hand is counted separately so a stale pinch cannot keep the button down.
- **Action** (`control/actions.py`) owns the timers. A pinch freezes the pointer for the first 0.35 s so a click does not drift, then becomes a drag if you keep holding. Scroll converts vertical hand travel into wheel ticks with a dead zone, so a resting hand never scrolls.
- **Smoothing** (`core/one_euro.py`) is a One Euro filter per axis. A fixed low-pass filter forces a choice between a shaky cursor and a laggy one; the One Euro filter opens its cutoff as the hand speeds up, so a still hand is smoothed hard and a moving hand is followed closely.
- **Mapping** (`core/mapping.py`) spreads an active region of the frame, 70% of it by default, over the whole screen and clamps outside it, which is what lets the cursor rest on a screen edge while your hand keeps moving.

## Calibration and tuning

`vyra calibrate` asks you to point at four dots and records where your fingertip actually lands, then fits the active region to that. Without calibration the default region covers the middle of the frame, which works for most people.

Settings live in `%APPDATA%\VYRA\config.json` on Windows, `~/.config/vyra/config.json` elsewhere. Anything can be changed for one run:

```
vyra run --set min_cutoff=0.7 --set beta=0.02
```

| Setting | Meaning |
| --- | --- |
| `min_cutoff`, `beta` | Pointer smoothing. Lower `min_cutoff` is steadier and laggier; higher `beta` follows fast movement more closely. |
| `region` | The part of the frame that maps to the screen. |
| `pinch_close`, `pinch_open` | Pinch thresholds in palm units. |
| `drag_hold_s` | How long a pinch must be held before it drags. |
| `scroll_pixels_per_tick` | Hand travel per scroll tick. Lower scrolls faster. |
| `palm_hold_s` | How long an open palm must be held to pause. |
| `hotkey` | The panic hotkey. |

## Build the executable

```bash
python -m pip install -r requirements-dev.txt
python -m PyInstaller --noconfirm vyra.spec
```

The result is `dist\VYRA.exe`. On Windows you can also just run `build_windows.bat`. The workflow in `.github/workflows/build-windows.yml` does the same on a Windows runner, runs the test suite, smoke-tests the executable, and attaches it to a release when a `v*` tag is pushed.

## Tests

```bash
python -m pytest tests
```

95 tests, no camera needed. The maths, the filter, the mapping, the classifier, the stabiliser and the action state machine are tested directly; the engine is tested end to end with canned landmarks in place of MediaPipe. `tools/verify_image.py` runs the real detector over a photograph and prints the pose, the gesture and the resulting screen coordinate.

## What has and has not been tested

Verified: the detector, pose builder and classifier against real photographs of an open palm, a peace sign, a pointing finger and a closed fist; the full pipeline on a video file, 60 frames at 131 fps with the hand found in every frame; the action layer against a recording backend with exact timings. The Windows executable is built by CI (`.github/workflows/build-windows.yml`), which also runs the test suite and starts the frozen executable against a blank frame to prove the bundled model loads.

Not verified: a physical webcam in the loop. The capture thread, the preview window and the real pointer backend compile and are wired, but they have not been exercised with a camera attached, and the pointer has never been moved on a real desktop by this code. Gesture feel, cursor speed and the default thresholds were set from geometry and from still images, not from a person using it. Expect to spend a few minutes with `--dry-run` and `vyra calibrate` before it feels right, and use `--set min_cutoff=` / `--set beta=` to taste.

## License

MIT. See [LICENSE](LICENSE).

