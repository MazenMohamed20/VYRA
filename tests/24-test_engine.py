"""The loop, wired up, with the detector replaced by canned landmarks.

This is the test that would have caught a broken pipeline: a frame goes in, a
hand comes out of the detector, a gesture comes out of the classifier, and a
pointer move comes out of the action layer. Only the camera and MediaPipe are
faked.
"""

import numpy as np
import pytest

import handsynth
from vyra.config import Config
from vyra.control.mouse import RecordingMouseController
from vyra.input.sources import FrameSource
from vyra.runtime import engine as engine_module


class _Landmark:
    def __init__(self, x, y):
        self.x = float(x)
        self.y = float(y)
        self.z = 0.0


class _Category:
    def __init__(self, name="Right", score=0.99):
        self.category_name = name
        self.score = score


class _Result:
    def __init__(self, hands):
        self.hand_landmarks = [
            [_Landmark(x, y) for x, y in hand] for hand in hands
        ]
        self.handedness = [[_Category()] for _ in hands]


class FakeDetector:
    hands = []
    instances = 0

    def __init__(self, *args, **kwargs):
        FakeDetector.instances += 1
        self.closed = False

    def open(self):
        pass

    def detect(self, frame):
        return _Result(self.hands)

    def detect_still(self, frame):
        return _Result(self.hands)

    def draw_landmarks(self, frame, result, connections=True):
        return frame

    def reset(self):
        pass

    def close(self):
        self.closed = True


class RepeatSource(FrameSource):
    def __init__(self, frame, count):
        self.frame = frame
        self.count = count
        self.served = 0

    def open(self):
        pass

    def read(self):
        if self.served >= self.count:
            return None
        self.served += 1
        return self.frame

    @property
    def exhausted(self):
        return self.served >= self.count

    def release(self):
        pass


@pytest.fixture
def frame():
    return np.zeros((480, 640, 3), dtype=np.uint8)


def run_engine(monkeypatch, frame, frames=8, **kwargs):
    monkeypatch.setattr(engine_module, "HandDetector", FakeDetector)

    config = Config()
    config.show_preview = False
    mouse = RecordingMouseController()
    engine = engine_module.Engine(
        config=config,
        source=RepeatSource(frame, frames),
        mouse=mouse,
        headless=True,
        max_frames=frames,
        **kwargs,
    )
    engine.configure_mapper((1920, 1080))
    code = engine.run()
    return code, engine, mouse


def test_a_pointing_hand_moves_the_cursor(monkeypatch, frame):
    FakeDetector.hands = [handsynth.pointing()]

    code, engine, mouse = run_engine(monkeypatch, frame)

    assert code == 0
    assert engine.stats.frames == 8
    assert engine.stats.frames_with_hand == 8

    moves = [event for event in mouse.events if event.kind == "move"]
    assert moves, "the pointing hand should have moved the cursor"

    # The index tip sits at 0.44, 0.55 in a 1.333 frame; mirrored and mapped
    # through the default region that lands near the middle-right of the screen.
    assert 900 < moves[-1].x < 1400
    assert 400 < moves[-1].y < 800


def test_a_fist_moves_nothing(monkeypatch, frame):
    FakeDetector.hands = [handsynth.fist()]

    code, engine, mouse = run_engine(monkeypatch, frame)

    assert code == 0
    assert engine.stats.frames_with_hand == 8
    assert [event for event in mouse.events if event.kind == "move"] == []


def test_no_hand_at_all_is_survivable(monkeypatch, frame):
    FakeDetector.hands = []

    code, engine, mouse = run_engine(monkeypatch, frame, frames=4)

    assert code == 0
    assert engine.stats.frames == 4
    assert engine.stats.frames_with_hand == 0
    assert mouse.events == []


def test_starting_paused_means_no_control(monkeypatch, frame):
    FakeDetector.hands = [handsynth.pointing()]

    config = Config()
    config.start_paused = True

    monkeypatch.setattr(engine_module, "HandDetector", FakeDetector)
    mouse = RecordingMouseController()
    engine = engine_module.Engine(
        config=config,
        source=RepeatSource(frame, 6),
        mouse=mouse,
        headless=True,
        max_frames=6,
    )
    engine.configure_mapper((1920, 1080))
    engine.run()

    assert mouse.events == []


def test_the_engine_releases_the_pointer_when_it_stops(monkeypatch, frame):
    FakeDetector.hands = [handsynth.pinching()]

    code, engine, mouse = run_engine(monkeypatch, frame, frames=30)

    assert code == 0
    # A held pinch becomes a drag, and the drag must not survive the shutdown.
    assert mouse.held == set()
