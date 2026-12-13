"""Command line entry point.

    vyra run          control the pointer (the default)
    vyra calibrate    fit the active region to how you actually move your hand
    vyra doctor       check camera, model, screen and permissions
    vyra config       show or change settings
    vyra version
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from vyra import __version__
from vyra.config import Config, default_config_path

logger = logging.getLogger("vyra")


def common_parser() -> argparse.ArgumentParser:
    """Flags that work before or after the command name."""

    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("--version", action="version", version=f"VYRA {__version__}")
    common.add_argument(
        "--config",
        type=Path,
        default=None,
        help=f"settings file (default: {default_config_path()})",
    )
    common.add_argument(
        "--set",
        action="append",
        default=[],
        metavar="KEY=VALUE",
        help="override one setting for this run (repeatable)",
    )
    common.add_argument(
        "--log-level",
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
    )
    return common


def build_parser() -> argparse.ArgumentParser:
    common = common_parser()
    parser = argparse.ArgumentParser(
        prog="vyra",
        description="Control the pointer with hand gestures seen by the camera.",
        parents=[common],
    )

    sub = parser.add_subparsers(dest="command")

    gui = sub.add_parser(
        "gui", help="open the VYRA window (the default)", parents=[common]
    )
    gui.add_argument(
        "--source", default=None, help="play a video or image instead of the camera"
    )
    gui.add_argument(
        "--dry-run", action="store_true", help="track without moving the pointer"
    )

    run = sub.add_parser(
        "run", help="track hands and control the pointer, without the window", parents=[common]
    )
    run.add_argument("--camera", type=int, default=None, help="camera index")
    run.add_argument("--width", type=int, default=None)
    run.add_argument("--height", type=int, default=None)
    run.add_argument("--mirror", action="store_true", default=None)
    run.add_argument("--no-mirror", dest="mirror", action="store_false")
    run.add_argument(
        "--dry-run",
        action="store_true",
        help="track and report actions without moving the real pointer",
    )
    run.add_argument(
        "--headless", action="store_true", help="no preview window"
    )
    run.add_argument(
        "--no-preview", dest="headless", action="store_true", help="alias of --headless"
    )
    run.add_argument(
        "--source",
        default=None,
        help="read a video file or a still image instead of the camera",
    )
    run.add_argument(
        "--screen",
        default=None,
        metavar="WxH",
        help="screen size, when it cannot be detected",
    )
    run.add_argument("--min-cutoff", type=float, default=None)
    run.add_argument("--beta", type=float, default=None)
    run.add_argument("--paused", action="store_true", help="start paused")
    run.add_argument("--show-region", action="store_true")
    run.add_argument("--max-frames", type=int, default=None, help="stop after N frames")

    cal = sub.add_parser(
        "calibrate", help="fit the active region to your hand", parents=[common]
    )
    cal.add_argument("--camera", type=int, default=None)
    cal.add_argument("--samples", type=int, default=15)

    sub.add_parser(
        "doctor", help="check that everything VYRA needs is present", parents=[common]
    )

    conf = sub.add_parser("config", help="show or change settings", parents=[common])
    conf.add_argument("--reset", action="store_true", help="restore defaults")
    conf.add_argument("--path", action="store_true", help="print the settings path only")

    sub.add_parser(
        "selftest", help="check that the interface can start", parents=[common]
    )

    sub.add_parser("version", help="print the version", parents=[common])

    return parser


def _parse_pairs(pairs: Sequence[str]) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for pair in pairs:
        if "=" not in pair:
            raise SystemExit(f"expected KEY=VALUE, got {pair!r}")
        key, value = pair.split("=", 1)
        out[key.strip()] = value.strip()
    return out


def _parse_screen(text: Optional[str]) -> Optional[Tuple[int, int]]:
    if not text:
        return None
    for separator in ("x", "X", ","):
        if separator in text:
            width, height = text.split(separator, 1)
            return int(width), int(height)
    raise SystemExit("screen size must look like 1920x1080")


def cmd_run(args: argparse.Namespace) -> int:
    from vyra.control.mouse import (
        create_mouse_controller,
        enable_windows_dpi_awareness,
        screen_size,
    )
    from vyra.input.camera import Camera
    from vyra.input.sources import CameraSource, source_from_path
    from vyra.runtime.engine import Engine

    config = Config.load(args.config)

    overrides: Dict[str, Any] = {}
    overrides.update(_parse_pairs(args.set or []))
    if args.camera is not None:
        overrides["camera_index"] = args.camera
    if args.width is not None:
        overrides["frame_width"] = args.width
    if args.height is not None:
        overrides["frame_height"] = args.height
    if args.mirror is not None:
        overrides["mirror"] = args.mirror
    if args.min_cutoff is not None:
        overrides["min_cutoff"] = args.min_cutoff
    if args.beta is not None:
        overrides["beta"] = args.beta
    if args.paused:
        overrides["start_paused"] = True

    try:
        config.apply_overrides(overrides)
    except (KeyError, ValueError) as exc:
        logger.error("bad setting: %s", exc)
        return 2

    enable_windows_dpi_awareness()

    if args.screen:
        width, height = _parse_screen(args.screen)
    else:
        width, height = screen_size()

    if args.source:
        source = source_from_path(args.source)
    else:
        camera = Camera(
            camera_index=config.camera_index,
            width=config.frame_width,
            height=config.frame_height,
        )
        source = CameraSource(camera)

    mouse = create_mouse_controller(dry_run=args.dry_run)

    engine = Engine(
        config=config,
        source=source,
        mouse=mouse,
        headless=args.headless,
        show_region=args.show_region,
        max_frames=args.max_frames,
    )
    engine.configure_mapper((width, height))

    logger.info(
        "VYRA %s | camera %s | screen %sx%s | %s",
        __version__,
        args.source or config.camera_index,
        width,
        height,
        "dry run" if args.dry_run else "live control",
    )

    return engine.run()


CALIBRATION_TARGETS: List[Tuple[float, float, str]] = [
    (0.20, 0.20, "top left"),
    (0.80, 0.20, "top right"),
    (0.80, 0.80, "bottom right"),
    (0.20, 0.80, "bottom left"),
]


def cmd_calibrate(args: argparse.Namespace) -> int:
    import cv2

    from vyra.core.mapping import region_from_points
    from vyra.gestures.hands import best_pose
    from vyra.input.camera import Camera, CameraStream
    from vyra.input.sources import frame_aspect
    from vyra.vision.hand_detector import HandDetector

    config = Config.load(args.config)
    if args.camera is not None:
        config.camera_index = args.camera

    camera = Camera(
        camera_index=config.camera_index,
        width=config.frame_width,
        height=config.frame_height,
    )
    detector = HandDetector(
        num_hands=1,
        detection_confidence=config.min_hand_detection_confidence,
        presence_confidence=config.min_hand_presence_confidence,
        tracking_confidence=config.min_tracking_confidence,
    )

    window = "VYRA calibration"
    samples: List[Tuple[float, float]] = []
    stream: Optional[CameraStream] = None

    try:
        stream = CameraStream(camera).start()
        detector.open()
        cv2.namedWindow(window, cv2.WINDOW_NORMAL)
    except Exception as exc:
        logger.error("cannot calibrate: %s", exc)
        if stream is not None:
            stream.stop()
        detector.close()
        return 1

    try:
        for target_x, target_y, name in CALIBRATION_TARGETS:
            collected: List[Tuple[float, float]] = []
            deadline = time.monotonic() + 15.0
            logger.info("point your index finger at the %s dot", name)

            while time.monotonic() < deadline and len(collected) < args.samples:
                frame, _ = stream.latest()
                if frame is None:
                    time.sleep(0.005)
                    continue

                view = frame.copy()
                height, width = view.shape[:2]
                target = (int(target_x * width), int(target_y * height))

                result = detector.detect(frame)
                pose = best_pose(result, aspect=frame_aspect(frame))

                if pose is not None:
                    detector.draw_landmarks(view, result, connections=False)
                    tip_x = int(pose.index_tip[0] / pose.aspect * width)
                    tip_y = int(pose.index_tip[1] * height)
                    distance = ((tip_x - target[0]) ** 2 + (tip_y - target[1]) ** 2) ** 0.5
                    if distance < 45:
                        collected.append(
                            (pose.index_tip[0] / pose.aspect, pose.index_tip[1])
                        )

                cv2.circle(view, target, 18, (60, 200, 60), 2, cv2.LINE_AA)
                cv2.circle(view, target, 4, (60, 200, 60), -1)
                cv2.putText(
                    view,
                    f"{name}: {len(collected)}/{args.samples}   q to abort",
                    (12, 28),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.6,
                    (240, 240, 240),
                    2,
                    cv2.LINE_AA,
                )
                cv2.imshow(window, view)

                if (cv2.waitKey(1) & 0xFF) in (ord("q"), 27):
                    logger.info("calibration cancelled")
                    return 1

            if len(collected) < 5:
                logger.error(
                    "not enough samples at the %s target; nothing saved", name
                )
                return 1

            mean_x = sum(p[0] for p in collected) / len(collected)
            mean_y = sum(p[1] for p in collected) / len(collected)
            samples.append((mean_x, mean_y))
            logger.info("%s recorded at %.3f, %.3f", name, mean_x, mean_y)

        region = region_from_points(samples)
        config.region = region
        path = config.save(args.config)
        logger.info("active region %s saved to %s", region.as_tuple(), path)
        return 0

    except KeyboardInterrupt:
        return 1
    finally:
        detector.close()
        if stream is not None:
            stream.stop()
        cv2.destroyAllWindows()


def cmd_doctor(args: argparse.Namespace) -> int:
    import platform

    from vyra.paths import model_path

    problems = 0

    def check(label: str, ok: bool, detail: str = "") -> None:
        nonlocal problems
        mark = "ok  " if ok else "FAIL"
        print(f"[{mark}] {label}{(' - ' + detail) if detail else ''}")
        if not ok:
            problems += 1

    print(f"VYRA {__version__}")
    print(f"python      {platform.python_version()} on {platform.platform()}")

    try:
        import cv2

        check("opencv", True, cv2.__version__)
    except Exception as exc:
        check("opencv", False, str(exc))

    try:
        import mediapipe

        check("mediapipe", True, mediapipe.__version__)
    except Exception as exc:
        check("mediapipe", False, str(exc))

    try:
        path = model_path()
        size_mb = path.stat().st_size / (1024 * 1024)
        check("hand model", True, f"{path} ({size_mb:.1f} MB)")
    except Exception as exc:
        check("hand model", False, str(exc))

    try:
        from pynput.mouse import Controller

        Controller()
        check("pointer control", True)
    except Exception as exc:
        check("pointer control", False, str(exc))

    from vyra.control.mouse import enable_windows_dpi_awareness, screen_size

    enable_windows_dpi_awareness()
    width, height = screen_size()
    check("screen", width > 0 and height > 0, f"{width}x{height}")

    config = Config.load(args.config)
    try:
        from vyra.input.camera import Camera

        camera = Camera(
            camera_index=config.camera_index,
            width=config.frame_width,
            height=config.frame_height,
        )
        camera.open()
        frame = camera.read()
        camera.release()
        check(
            "camera",
            frame is not None,
            f"index {config.camera_index}, {frame.shape[1]}x{frame.shape[0]}",
        )
    except Exception as exc:
        check("camera", False, str(exc))

    from vyra.safety import PanicKey

    panic = PanicKey(config.hotkey)
    started = panic.start()
    panic.stop()
    check("panic hotkey", started, config.hotkey if started else str(panic.error))

    print(f"settings    {args.config or default_config_path()}")
    print(f"region      {config.region.as_tuple()}")

    return 0 if problems == 0 else 1


def cmd_config(args: argparse.Namespace) -> int:
    path = args.config or default_config_path()

    if args.path:
        print(path)
        return 0

    if args.reset:
        config = Config()
        saved = config.save(path)
        print(f"defaults written to {saved}")
        return 0

    config = Config.load(path)

    if args.set:
        try:
            config.apply_overrides(_parse_pairs(args.set))
        except (KeyError, ValueError) as exc:
            print(f"bad setting: {exc}", file=sys.stderr)
            return 2
        saved = config.save(path)
        print(f"saved to {saved}")

    print(json.dumps(config.to_dict(), indent=2))
    print(f"\nfile: {path}")
    return 0


def cmd_gui(args: argparse.Namespace) -> int:
    from vyra.app import main as app_main

    return app_main(
        config_path=args.config,
        source_path=getattr(args, "source", None),
        dry_run=getattr(args, "dry_run", False),
    )


def cmd_selftest(args: argparse.Namespace) -> int:
    """Build the windows without showing them.

    This is what proves a packaged executable really carries the interface: the
    Qt libraries, the platform plugin and the stylesheet all have to load for it
    to return 0.
    """

    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

    try:
        from vyra.app import sanitise_qt_environment

        sanitise_qt_environment()

        from PySide6.QtWidgets import QApplication

        application = QApplication.instance() or QApplication([])

        from vyra.ui.main_window import MainWindow
        from vyra.ui.overlay import CursorOverlay
        from vyra.ui.settings_window import SettingsWindow

        window = MainWindow()
        window.resize(1180, 720)
        settings = SettingsWindow(Config.load(args.config), scan_cameras=False)
        overlay = CursorOverlay()

        print(f"qt platform : {application.platformName()}")
        print(f"window      : {window.windowTitle()} {window.size().width()}x{window.size().height()}")
        print(f"settings    : {settings.windowTitle()}")
        print(f"overlay     : {overlay.width()}x{overlay.height()}")
        print("UI OK")
        return 0
    except Exception as exc:
        print(f"UI FAILED: {exc}")
        logger.exception("interface selftest failed")
        return 1


def cmd_version(args: argparse.Namespace) -> int:
    print(f"VYRA {__version__}")
    return 0


COMMANDS = ("gui", "run", "calibrate", "doctor", "config", "selftest", "version")


def main(argv: Optional[Sequence[str]] = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)

    # ``vyra`` on its own, or with only flags, opens the window.
    if not any(argument in COMMANDS for argument in argv):
        argv = ["gui"] + argv

    parser = build_parser()
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=getattr(logging, args.log_level),
        format="%(asctime)s | %(levelname)-7s | %(message)s",
        datefmt="%H:%M:%S",
    )

    if args.command == "run":
        return cmd_run(args)

    handlers = {
        "gui": cmd_gui,
        "calibrate": cmd_calibrate,
        "doctor": cmd_doctor,
        "config": cmd_config,
        "selftest": cmd_selftest,
        "version": cmd_version,
    }

    return handlers[args.command](args)
