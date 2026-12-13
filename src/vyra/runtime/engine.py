"""The tracking loop.

One pass is: a frame, a hand, a gesture, an action. Everything expensive lives
outside the loop and everything stateful is passed in, so the loop itself is
short enough to read in one screen.

The loop never decides anything about safety on its own: the watchdog releases
the pointer if the loop stops beating, the panic hotkey stops it from another
thread, and the exit hooks release whatever is held.
"""

from __future__ import annotations

import logging
import queue
import time
from dataclasses import dataclass
from typing import Callable, Optional, Tuple

import cv2

from vyra.config import Config
from vyra.control.actions import ActionConfig, ControlState, GestureActions
from vyra.control.mouse import MouseController
from vyra.core.mapping import RegionMapper
from vyra.core.one_euro import PointFilter
from vyra.core.pointer import (
    DwellDetector,
    PointerPredictor,
    PointerSettings,
    smoothing_to_beta,
    smoothing_to_min_cutoff,
    speed_to_sensitivity,
)
from vyra.gestures.bindings import GestureBindings, PointerAction
from vyra.gestures.classifier import ClassifierConfig, Gesture, GestureClassifier
from vyra.gestures.hands import HandPose, best_pose
from vyra.gestures.stabilizer import GestureStabilizer
from vyra.input.sources import FrameSource, frame_aspect
from vyra.paths import icon_path
from vyra.runtime import winicon
from vyra.runtime.hud import draw_help, draw_hud
from vyra.safety import PanicKey, StallWatchdog, install_exit_hooks
from vyra.vision.hand_detector import HandDetector

logger = logging.getLogger(__name__)

EXIT_OK = 0
EXIT_ERROR = 1


@dataclass
class FrameReport:
    """One frame's worth of everything the interface needs to draw itself."""

    frame: object = None
    pose: Optional[HandPose] = None
    gesture: Gesture = Gesture.NONE
    stable: Gesture = Gesture.NONE
    action: PointerAction = PointerAction.NOTHING
    state: Optional[ControlState] = None
    fps: float = 0.0
    target: Optional[Tuple[int, int]] = None
    screen: Tuple[int, int] = (0, 0)
    stats: object = None


@dataclass
class RunStats:
    frames: int = 0
    frames_with_hand: int = 0
    clicks: int = 0
    drags: int = 0
    moves: int = 0
    scroll_ticks: int = 0
    stalls: int = 0
    seconds: float = 0.0

    @property
    def fps(self) -> float:
        return self.frames / self.seconds if self.seconds > 0 else 0.0

    def as_text(self) -> str:
        return (
            f"{self.frames} frames in {self.seconds:.1f}s ({self.fps:.1f} fps), "
            f"hand in {self.frames_with_hand}, {self.moves} moves, "
            f"{self.clicks} clicks, {self.drags} drags, "
            f"{self.scroll_ticks} scroll ticks"
        )


class Engine:
    def __init__(
        self,
        config: Config,
        source: FrameSource,
        mouse: MouseController,
        headless: bool = False,
        render_preview: bool = True,
        show_region: bool = False,
        show_help: bool = False,
        log_actions: bool = True,
        max_frames: Optional[int] = None,
        clock: Callable[[], float] = time.monotonic,
        observer: Optional[Callable[[FrameReport], None]] = None,
        bindings: Optional[GestureBindings] = None,
        dwell: Optional[DwellDetector] = None,
    ) -> None:
        self.config = config
        self.source = source
        self.mouse = mouse
        self.headless = headless
        #: Whether the engine draws its own OpenCV window. The desktop app turns
        #: this off: two GUI toolkits in one process is trouble, and OpenCV's
        #: Qt plugin path fights PySide6's.
        self.render_preview = render_preview and not headless
        self.show_region = show_region
        self.show_help = show_help
        self.log_actions = log_actions
        self.max_frames = max_frames
        self._clock = clock
        self.observer = observer
        self.bindings = bindings or GestureBindings.from_dict(config.bindings)
        self._commands: "queue.SimpleQueue[tuple]" = queue.SimpleQueue()
        self._last_target: Optional[Tuple[int, int]] = None

        self.detector = HandDetector(
            num_hands=config.num_hands,
            detection_confidence=config.min_hand_detection_confidence,
            presence_confidence=config.min_hand_presence_confidence,
            tracking_confidence=config.min_tracking_confidence,
        )

        self.classifier = GestureClassifier(
            ClassifierConfig(
                pinch_close=config.pinch_close,
                pinch_open=config.pinch_open,
                middle_pinch_close=config.middle_pinch_close,
                middle_pinch_open=config.middle_pinch_open,
            )
        )
        self.stabilizer = GestureStabilizer()

        self.actions = GestureActions(
            mouse,
            ActionConfig(
                drag_hold_s=config.drag_hold_s,
                hand_lost_grace_s=config.hand_lost_grace_s,
                palm_hold_s=config.palm_hold_s,
                scroll_pixels_per_tick=config.scroll_pixels_per_tick,
                scroll_deadzone_px=config.scroll_deadzone_px,
                right_click_cooldown_s=config.right_click_cooldown_s,
            ),
            clock=clock,
            dwell=dwell,
        )

        self.pointer = PointerPredictor(
            PointerSettings(
                speed=config.pointer_speed,
                smoothing=config.smoothing,
                acceleration=config.acceleration,
                deadzone_px=config.deadzone_px,
            )
        )

        self.mapper: Optional[RegionMapper] = None
        self.point_filter = PointFilter(
            min_cutoff=(
                config.min_cutoff
                if config.min_cutoff is not None
                else smoothing_to_min_cutoff(config.smoothing)
            ),
            beta=(
                config.beta
                if config.beta is not None
                else smoothing_to_beta(config.smoothing)
            ),
            d_cutoff=config.d_cutoff,
        )

        self.stats = RunStats()
        self._stop = False
        self._panic: Optional[PanicKey] = None
        self._watchdog: Optional[StallWatchdog] = None
        self._last_pose_at: Optional[float] = None
        self._last_event = ""
        self._show_help = show_help
        self._icon_requested = False

        if config.start_paused:
            self.actions.pause("start")

    # -- lifecycle ----------------------------------------------------------

    def stop(self) -> None:
        self._stop = True

    def submit(self, *command: object) -> None:
        """Ask the loop to do something. Safe to call from another thread."""

        self._commands.put(tuple(command))

    def _drain_commands(self) -> None:
        while True:
            try:
                command = self._commands.get_nowait()
            except queue.Empty:
                return
            try:
                self._apply_command(command)
            except Exception:
                logger.exception("bad engine command %r", command)

    def _apply_command(self, command: tuple) -> None:
        if not command:
            return

        name = command[0]
        if name == "pause":
            self.actions.pause("interface")
        elif name == "resume":
            self.actions.resume()
        elif name == "toggle_pause":
            self.actions.toggle_pause()
        elif name == "reset":
            self.point_filter.reset()
            self.pointer.reset()
            self.detector.reset()
            self.classifier.reset()
            self.stabilizer.reset()
        elif name == "bindings" and len(command) > 1:
            self.bindings = command[1]  # type: ignore[assignment]
        elif name == "config" and len(command) > 1:
            self._apply_config(command[1])  # type: ignore[arg-type]
        else:
            logger.debug("unknown engine command %r", name)

    def _apply_config(self, config: Config) -> None:
        """Live settings changes, without restarting the camera."""

        self.config = config
        self.pointer = PointerPredictor(
            PointerSettings(
                speed=config.pointer_speed,
                smoothing=config.smoothing,
                acceleration=config.acceleration,
                deadzone_px=config.deadzone_px,
            )
        )
        self.point_filter = PointFilter(
            min_cutoff=(
                config.min_cutoff
                if config.min_cutoff is not None
                else smoothing_to_min_cutoff(config.smoothing)
            ),
            beta=(
                config.beta
                if config.beta is not None
                else smoothing_to_beta(config.smoothing)
            ),
            d_cutoff=config.d_cutoff,
        )
        self.bindings = GestureBindings.from_dict(config.bindings)
        self.actions.config = ActionConfig(
            drag_hold_s=config.drag_hold_s,
            hand_lost_grace_s=config.hand_lost_grace_s,
            palm_hold_s=config.palm_hold_s,
            scroll_pixels_per_tick=config.scroll_pixels_per_tick,
            scroll_deadzone_px=config.scroll_deadzone_px,
            right_click_cooldown_s=config.right_click_cooldown_s,
        )
        if config.dwell_enabled:
            self.actions.set_dwell(
                DwellDetector(
                    hold_s=config.dwell_time_s,
                    tolerance_px=config.dwell_tolerance_px,
                )
            )
        else:
            self.actions.set_dwell(None)
        if self.mapper is not None:
            self.mapper.sensitivity = speed_to_sensitivity(config.pointer_speed)
            self.mapper.region = config.region
            self.mapper.mirror = config.mirror

    def _on_panic(self) -> None:
        self.actions.emergency_release()
        self._stop = True

    def _on_stall(self, silent_for: float) -> None:
        self.actions.emergency_release()
        self.stats.stalls += 1

    def run(self) -> int:
        install_exit_hooks(self.actions.emergency_release)
        started_at = self._clock()
        exit_code = EXIT_OK

        try:
            self.source.open()
            self.detector.open()

            self._panic = PanicKey(self.config.hotkey, self._on_panic)
            self._panic.start()

            self._watchdog = StallWatchdog(self._on_stall)
            self._watchdog.start()

            self._loop()

        except KeyboardInterrupt:
            logger.info("interrupted")
        except Exception:
            logger.exception("VYRA stopped on an error")
            exit_code = EXIT_ERROR
        finally:
            self.stats.seconds = self._clock() - started_at

            if self._watchdog is not None:
                self._watchdog.stop()
            if self._panic is not None:
                self._panic.stop()

            self.actions.emergency_release()
            try:
                self.mouse.close()
            except Exception:
                logger.debug("mouse close failed", exc_info=True)

            self.detector.close()
            self.source.release()

            if self.render_preview:
                try:
                    cv2.destroyAllWindows()
                except Exception:
                    pass

            logger.info("VYRA stopped: %s", self.stats.as_text())

        return exit_code

    # -- the loop -----------------------------------------------------------

    def _loop(self) -> None:
        window = self.config.window_name
        fps = 0.0
        last_frame_at = self._clock()
        empty_reads = 0

        while not self._stop:
            self._drain_commands()
            frame = self.source.read()

            if frame is None:
                if self.source.exhausted:
                    break

                empty_reads += 1
                if self.headless and empty_reads > 2000:
                    logger.warning("no frames arrived, stopping")
                    break
                time.sleep(0.002)
                continue

            empty_reads = 0
            now = self._clock()

            aspect = frame_aspect(frame)
            result = self.detector.detect(frame)
            pose = best_pose(result, aspect=aspect)

            gesture = self.classifier.classify(pose)
            stable = self.stabilizer.update(gesture, now)
            action = self.bindings.action_for(stable)
            canonical = self.bindings.canonical(stable)

            target = self._target_for(pose, now)
            state = self.actions.update(canonical, target, now)

            self.stats.frames += 1
            if pose is not None:
                self.stats.frames_with_hand += 1

            if self._watchdog is not None:
                self._watchdog.beat()

            self._log_event(state)

            elapsed = max(now - last_frame_at, 1e-6)
            last_frame_at = now
            instant = 1.0 / elapsed
            fps = instant if fps == 0.0 else (fps * 0.9 + instant * 0.1)

            if self.observer is not None:
                try:
                    self.observer(
                        FrameReport(
                            frame=None if self.headless else frame,
                            pose=pose,
                            gesture=gesture,
                            stable=stable,
                            action=action,
                            state=state,
                            fps=fps,
                            target=target,
                            screen=(
                                self.mapper.screen_width if self.mapper else 0,
                                self.mapper.screen_height if self.mapper else 0,
                            ),
                            stats=self.stats,
                        )
                    )
                except Exception:
                    logger.exception("the frame observer failed")

            if self.render_preview:
                view = frame if self.show_region else frame.copy()
                self.detector.draw_landmarks(view, result)
                draw_hud(
                    view,
                    gesture=stable,
                    state=state,
                    fps=fps,
                    pose=pose,
                    show_region=self.show_region,
                    region=self.config.region.as_tuple(),
                    show_help=self._show_help,
                    window_name=window,
                )
                if self._show_help:
                    draw_help(view)

                cv2.imshow(window, view)

                if not self._icon_requested:
                    # The window only exists once something has been drawn.
                    self._icon_requested = True
                    try:
                        winicon.set_window_icon(icon_path(), window)
                    except Exception:
                        logger.debug("window icon skipped", exc_info=True)

                if not self._handle_key(cv2.waitKey(1) & 0xFF, window):
                    break

            if self.max_frames is not None and self.stats.frames >= self.max_frames:
                break

        self.stats.clicks = self.actions.clicks
        self.stats.drags = self.actions.drags
        self.stats.moves = self.actions.moves
        self.stats.scroll_ticks = self.actions.scroll_ticks

    def _target_for(
        self, pose: Optional[HandPose], now: float
    ) -> Optional[tuple[int, int]]:
        if pose is None:
            if (
                self._last_pose_at is not None
                and now - self._last_pose_at > self.config.hand_lost_grace_s
            ):
                # Do not slide in from wherever the hand used to be.
                self.point_filter.reset()
                self.pointer.reset()
                self._last_target = None
            return None

        if self.mapper is None:
            raise RuntimeError("mapper not configured")

        raw_x, raw_y = pose.pointer
        px, py = self.mapper.map(raw_x / pose.aspect, raw_y)
        fx, fy = self.point_filter(px, py, now)

        moved = self.pointer((fx, fy), now)
        if moved is not None:
            self._last_target = moved

        self._last_pose_at = now
        return self._last_target

    def _log_event(self, state: ControlState) -> None:
        if not self.log_actions:
            return
        if state.last_event and state.last_event != self._last_event:
            self._last_event = state.last_event
            logger.info("action: %s", state.last_event)

    def _handle_key(self, key: int, window: str) -> bool:
        if key in (ord("q"), ord("Q"), 27):
            return False
        if key in (ord("p"), ord("P")):
            self.actions.toggle_pause()
            logger.info("paused" if self.actions.paused else "resumed")
        if key in (ord("r"), ord("R")):
            self.point_filter.reset()
            self.detector.reset()
            self.classifier.reset()
            self.stabilizer.reset()
            logger.info("tracking reset")
        if key in (ord("h"), ord("H")):
            self._show_help = not self._show_help

        try:
            if cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE) < 1:
                return False
        except Exception:
            return False

        return True

    # -- helpers ------------------------------------------------------------

    def configure_mapper(self, screen_size: tuple[int, int]) -> None:
        self.mapper = RegionMapper(
            screen_width=screen_size[0],
            screen_height=screen_size[1],
            region=self.config.region,
            mirror=self.config.mirror,
            sensitivity=speed_to_sensitivity(self.config.pointer_speed),
        )
