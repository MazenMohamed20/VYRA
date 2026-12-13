<p align="center"><img src="assets/vyra_banner.jpg" alt="VYRA — your hands. Your commands." width="100%"></p>

# VYRA

Control the mouse with your hand, using the webcam. No mouse, no keyboard, no extra hardware: the camera sees your hand, VYRA moves the pointer, clicks, drags and scrolls.

Built in Python with MediaPipe's hand landmarker, OpenCV and Qt. Ships as a single Windows executable with the hand model inside it.

<p>
  <a href="https://github.com/MazenMohamed20/VYRA/releases/latest"><img alt="Download VYRA.exe" src="https://img.shields.io/badge/download-VYRA.exe-2ea44f?logo=windows&logoColor=white"></a>
  <a href="https://github.com/MazenMohamed20/VYRA/releases"><img alt="Latest release" src="https://img.shields.io/github/v/release/MazenMohamed20/VYRA?label=release"></a>
  <img alt="Platform: Windows" src="https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white">
  <img alt="Python 3.9 to 3.12" src="https://img.shields.io/badge/python-3.9%20%7C%203.10%20%7C%203.11%20%7C%203.12-3776AB?logo=python&logoColor=white">
  <img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-green">
  <a href="https://github.com/MazenMohamed20/VYRA/actions/workflows/build-windows.yml"><img alt="build" src="https://github.com/MazenMohamed20/VYRA/actions/workflows/build-windows.yml/badge.svg"></a>
</p>

**[Download VYRA.exe](https://github.com/MazenMohamed20/VYRA/releases/latest)** for Windows 10 or 11. One file, nothing to install.
[All releases](https://github.com/MazenMohamed20/VYRA/releases) · [The window](#the-window) · [Gestures](#gestures) · [Run from source](#from-source) · [Build it yourself](#build-the-executable)

Point with your index finger to move the pointer. Pinch to click, hold a pinch to drag, raise two fingers to scroll, hold an open palm for a second to pause. `Ctrl+Alt+Q` stops it from anywhere.

## The window

![The VYRA window](assets/screenshots/main-window.png)

VYRA has an interface now. The main window answers "why did that happen": the camera with the hand drawn on it, the gesture being read, the action that gesture fires, and a small map of the screen showing where the pointer is and how far a hold-to-click has got. No console output to interpret.

- **Settings, without a config file.** Speed, smoothing, prediction, deadzone, hold-to-click, pinch distance, camera and resolution, and a table that binds every gesture to any action. Saved to `%APPDATA%\VYRA\config.json`, with one button to reset it all.
- **A tray icon.** Closing the window keeps VYRA running; the tray pauses it, opens it, opens settings or quits.
- **A first run that explains itself.** Choose the camera while watching it, try three gestures until they tick green, then start.

![Settings](assets/screenshots/settings.png)

## Features

- **The pointer follows your index finger.** A One Euro filter on each axis opens its cutoff as your hand speeds up, so a still hand is steady and a moving hand is not left behind.
- **A deadzone, so a still hand is still.** Moves under a couple of pixels are dropped, which is what stops the cursor twitching while you hold it steady.
- **Prediction instead of lag.** The filter's own velocity pushes the cursor a few tens of milliseconds ahead, so it lands where your hand is going rather than where it was. Velocity falls to zero when the hand stops, so the lead disappears instead of overshooting.
- **Speed that behaves like a mouse.** The speed setting shrinks or grows the active region rather than multiplying movement, because multiplying movement oscillates when the hand stops.
- **Click, double click, drag, right click and scroll** from pinch and finger poses. Thresholds are measured in palm units, so they do not care how far you sit from the camera or how big your hand is.
- **A big, easy left click.** Thumb up does the same job as the pinch, for anyone who finds a fine pinch hard to hold.
- **Hold-to-click.** Rest the pointer on something and it clicks, with a ring filling around the cursor so you can see it coming. On by default, and retimeable or switchable off.
- **Every gesture is yours to bind.** Eight gestures, nine actions, one table in settings.
- **A single bad frame cannot click.** Gestures are voted over the last five frames, and the pinch uses hysteresis: it closes at 0.42 palm units and opens at 0.62, so a hand resting on the boundary does not flicker.
- **A drag cannot get stuck.** Losing your hand drops the drag after 0.35 s, a watchdog releases the button if the tracking loop stops beating for two seconds, and every exit path releases the pointer before it does anything else.
- **`Ctrl+Alt+Q` is a real panic stop.** It runs on its own thread, so it works even when the camera loop is stuck, and it does not need the window focused.
- **Fits your hand.** Calibration asks you to point at four dots and fits the active region to how you actually move.
- **One file to run.** The Windows build is a single executable with the hand model and the interface inside it, built, tested and smoke-tested by the workflow in this repository.
- **141 tests, no camera and no display needed.** The maths, the filter, the pointer feel, the mapping, the classifier, the bindings, the stabiliser and the action state machine are tested directly, and the windows are built on Qt's offscreen platform.

## What it looks like

<p>
  <img src="assets/screenshots/settings.png" alt="Settings: speed, smoothing, prediction, deadzone, hold-to-click, pinch distance, camera and the gesture binding table" width="370">
  <img src="assets/screenshots/first-run.png" alt="First run: three gestures to try, ticking green as they are detected" width="370">
</p>

Settings on the left, the first-run gesture check on the right. Both are the real windows, rendered by the app itself.

## Gestures

| Gesture | Default action |
| --- | --- |
| Index finger up | Move the pointer. The fingertip drives the cursor inside an active region of the frame. |
| Pinch (thumb and index tips together) | Left click on release. Hold it to drag and release to drop. Two quick pinches is a double click. |
| Thumb up | Left click. The same action by a bigger, easier pose. |
| Pinch thumb and middle finger | Right click. |
| Three fingers | Double click. |
| Index and middle finger up | Scroll. Moving the hand up scrolls up, down scrolls down. The pointer stays still. |
| Closed fist | Freeze. No actions while the fist is held, and any drag is dropped. |
| Open palm, held one second | Pause or resume. While paused nothing reaches the mouse. |

Every row is a setting: rebind thumb up to right click, or make the fist start a drag, in Settings > What each gesture does.

## Safety

A gesture mouse is only useful if you can always take the machine back.

- **`Ctrl+Alt+Q`** stops VYRA from anywhere, even when its window is not focused. It runs on its own thread, so it works when the camera loop is stuck.
- **`q`** or `Esc` in the console preview, **`p`** to pause, **`r`** to reset tracking, **`h`** for the help overlay.
- **Any held button is released** on exit, on an error, and when the process is terminated. The exit path releases the pointer before it does anything else.
- **A stall watchdog** releases the pointer if the tracking loop stops beating for two seconds, so a wedged camera cannot leave the mouse button down.
- **Losing your hand** drops a drag after 0.35 s, which is long enough to survive a single dropped frame and short enough to never feel stuck.
- **The gesture overlay cannot get in the way.** It is transparent, ignores the mouse entirely and never takes focus, so it cannot swallow a click or a keystroke.
- **Run it without control first** if you want to watch the tracking and see the actions without anything touching your real pointer: `VYRA.exe gui --dry-run`, or `vyra run --dry-run` from source.

## Get it running

### Windows executable

Download `VYRA.exe` from [Releases](../../releases), put it anywhere, and run it. There is nothing to install; the hand model and the interface are inside the file. Windows will warn that the app is unsigned the first time: choose "More info" then "Run anyway".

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

Useful commands:

```
vyra                        # the window
vyra gui --dry-run          # the window, without touching the pointer
vyra run                    # the console preview, no interface
vyra run --headless         # no window at all
vyra selftest               # build the windows without showing them
vyra calibrate              # fit the active region to how you move your hand
vyra doctor                 # check camera, model, screen, pointer and hotkey
vyra config                 # print the settings and where they live
```

## How it works

```
camera frame -> hand landmarks -> pose -> gesture -> binding -> action -> pointer
```

- **Capture** (`input/camera.py`) runs a reader thread that keeps only the newest frame. A plain `read()` hands back whatever the driver buffered first, which on most webcams is one to three frames old, and a cursor trailing the hand by 100 ms feels broken however good the filter is.
- **Detection** (`vision/hand_detector.py`) runs MediaPipe's hand landmarker in video mode, so it tracks the hand it found on the previous frame instead of running a full detection every frame. Roughly 14 ms per 640x480 frame on a laptop CPU, about 70 fps of headroom for a 30 fps camera.
- **Pose** (`gestures/hands.py`) turns 21 normalised points into facts: which fingers are straight, how far the thumb tip is from the index and middle tips in units of the palm's own size, where the palm is. Working in palm units means the thresholds do not care how far you sit from the camera or how big your hand is.
- **Gesture** (`gestures/classifier.py`) is a rule set, not a trained model: the thresholds are readable and a misfire can be traced to the rule that produced it. Pinch uses hysteresis, closing at 0.42 palm units and opening at 0.62, so a hand near the boundary does not flicker between click and no click.
- **Stability** (`gestures/stabilizer.py`) votes over the last five frames. A single-frame flicker cannot click, and losing the hand is counted separately so a stale pinch cannot keep the button down.
- **Bindings** (`gestures/bindings.py`) decide what a gesture is worth. That is why the table in settings can rearrange the whole app without touching the state machine.
- **Action** (`control/actions.py`) owns the timers. A pinch freezes the pointer for the first 0.35 s so a click does not drift, then becomes a drag if you keep holding. Scroll converts vertical hand travel into wheel ticks with a dead zone, so a resting hand never scrolls.
- **Feel** (`core/pointer.py`) holds the deadzone, the prediction and the dwell timer.
- **Smoothing** (`core/one_euro.py`) is a One Euro filter per axis. A fixed low-pass filter forces a choice between a shaky cursor and a laggy one; the One Euro filter opens its cutoff as the hand speeds up, so a still hand is smoothed hard and a moving hand is followed closely.
- **Mapping** (`core/mapping.py`) spreads an active region of the frame, 70% of it by default, over the whole screen and clamps outside it, which is what lets the cursor rest on a screen edge while your hand keeps moving.
- **Interface** (`app.py`, `ui/`) keeps the engine in its own thread and receives one report per frame, so tracking never waits on a repaint.

## Tuning

Everything is in the settings window. The same values can be set from the command line:

```
vyra run --set pointer_speed=1.4 --set smoothing=0.3
```

| Setting | Meaning |
| --- | --- |
| `pointer_speed` | Cursor speed. Above 1 means less hand travel for the same screen distance. |
| `smoothing` | 0 is raw and twitchy, 1 is calm and a little slow. The filter's cutoff and response are derived from it. |
| `acceleration` | `off`, `medium` or `strong`: how much predictive lead the cursor gets. |
| `deadzone_px` | Moves smaller than this are ignored. |
| `dwell_enabled`, `dwell_time_s` | Hold-to-click, and how long the hold is. |
| `pinch_close`, `pinch_open` | Pinch thresholds in palm units. |
| `drag_hold_s` | How long a pinch must be held before it drags. |
| `bindings` | Which action each gesture fires. |
| `region` | The part of the frame that maps to the screen. |
| `hotkey` | The panic hotkey. |

## Build the executable

```bash
python -m pip install -r requirements-dev.txt
python -m PyInstaller --noconfirm vyra.spec
```

The result is `dist\VYRA.exe`. On Windows you can also just run `build_windows.bat`. The workflow in `.github/workflows/build-windows.yml` does the same on a Windows runner: it runs the test suite, builds the executable, starts it against a blank frame to prove the bundled model loads, builds the windows inside the frozen file to prove the interface is in there, reads the icon back out of the executable, and attaches it to a release when a `v*` tag is pushed.

The file is large, around 200 MB, because Qt and the hand model are both inside it. That is the price of one file with nothing to install.

## Tests

```bash
python -m pytest tests
```

141 tests, no camera and no display needed. The maths, the filter, the pointer feel, the mapping, the classifier, the bindings, the stabiliser and the action state machine are tested directly; the engine is tested end to end with canned landmarks in place of MediaPipe; the windows are built on Qt's offscreen platform and their controls are checked to write what they say.

`tools/verify_image.py` runs the real detector over a photograph, `tools/render_ui.py` draws the windows to PNG, `tools/smoke_ui.py` starts the whole application against a video and checks that frames arrive, and `tools/check_icon.py` reads the icon out of a built executable.

## What has and has not been tested

Verified: the detector, pose builder and classifier against real photographs of an open palm, a peace sign, a pointing finger and a closed fist; the full pipeline on a video file, with the hand found in every frame; the action layer against a recording backend with exact timings; the whole application, engine thread and windows together, against a looping video, with frames arriving and the interface updating; every window rendered and inspected. The Windows executable is built by CI, which also runs the test suite, starts the frozen executable against a blank frame, builds the windows inside the frozen file, and reads the icon back out of it.

Not verified: a physical webcam in the loop, and the pointer moving on a real desktop. The machine this was built on has no camera and no display, so the capture thread, the real pointer backend, the tray icon and the overlay on a live desktop have never been exercised against hardware. Gesture feel, cursor speed, the smoothing default and the prediction strength were set from geometry, from photographs and from simulation, not from a person using it. The honest expectation is that the first session needs a minute in Settings, plus calibration, before it feels right.

## License

MIT. See [LICENSE](LICENSE).

Built by Mazen Mohamed, founder of VELQORA - https://velqora-b1r.pages.dev/
