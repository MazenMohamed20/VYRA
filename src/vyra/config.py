"""VYRA settings.

One JSON file, in the place each platform expects app data to live, holding
every number the tracking and control layers read. Defaults are chosen to work
on a normal webcam without calibration; ``vyra calibrate`` rewrites the active
region, and ``vyra config --set key=value`` changes anything else.

Nothing here touches the camera, the pointer or the screen, so it is all
testable.
"""

from __future__ import annotations

import json
import os
import sys
from dataclasses import asdict, dataclass, field, fields
from pathlib import Path
from typing import Any, Dict, Optional

from vyra.core.mapping import Region

APP_NAME = "VYRA"


def default_config_path() -> Path:
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA")
        if base:
            return Path(base) / APP_NAME / "config.json"
        return Path.home() / "AppData" / "Roaming" / APP_NAME / "config.json"

    base = os.environ.get("XDG_CONFIG_HOME")
    if base:
        return Path(base) / "vyra" / "config.json"
    return Path.home() / ".config" / "vyra" / "config.json"


@dataclass
class Config:
    # -- camera -----------------------------------------------------------
    camera_index: int = 0
    frame_width: int = 640
    frame_height: int = 480
    mirror: bool = True

    # -- tracking ---------------------------------------------------------
    min_hand_detection_confidence: float = 0.5
    min_hand_presence_confidence: float = 0.5
    min_tracking_confidence: float = 0.5
    num_hands: int = 1

    # -- cursor -----------------------------------------------------------
    region: Region = field(default_factory=Region)
    #: One Euro filter settings. ``min_cutoff`` trades jitter for lag when the
    #: hand is still; ``beta`` lets a moving hand be followed more closely.
    #: Left unset they are derived from ``smoothing``; set them directly to
    #: override that.
    min_cutoff: Optional[float] = None
    beta: Optional[float] = None
    d_cutoff: float = 1.0

    # -- feel -------------------------------------------------------------
    #: Cursor speed. Above 1 means less hand travel for the same screen move.
    pointer_speed: float = 1.0
    #: 0 is raw and twitchy, 1 is calm and a little slow.
    smoothing: float = 0.55
    #: off, medium or strong. Adds a short predictive lead so the cursor keeps
    #: up without the filter's lag.
    acceleration: str = "medium"
    #: Moves smaller than this many pixels are ignored.
    deadzone_px: float = 2.5

    # -- dwell click ------------------------------------------------------
    dwell_enabled: bool = True
    dwell_time_s: float = 1.1
    dwell_tolerance_px: float = 18.0

    # -- interface --------------------------------------------------------
    first_run_done: bool = False
    show_overlay: bool = True
    tray_enabled: bool = True
    #: Gesture name -> action name. Empty means the defaults.
    bindings: Dict[str, str] = field(default_factory=dict)

    # -- gestures ---------------------------------------------------------
    pinch_close: float = 0.42
    pinch_open: float = 0.62
    middle_pinch_close: float = 0.40
    middle_pinch_open: float = 0.60
    drag_hold_s: float = 0.35
    hand_lost_grace_s: float = 0.35
    palm_hold_s: float = 1.0
    scroll_pixels_per_tick: float = 40.0
    scroll_deadzone_px: float = 4.0
    right_click_cooldown_s: float = 0.5

    # -- runtime ----------------------------------------------------------
    show_preview: bool = True
    start_paused: bool = False
    hotkey: str = "<ctrl>+<alt>+q"
    window_name: str = "VYRA"

    def to_dict(self) -> Dict[str, Any]:
        data = asdict(self)
        data["region"] = list(self.region.as_tuple())
        return data

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Config":
        known = {f.name for f in fields(cls)}
        clean = {k: v for k, v in data.items() if k in known}

        region = clean.pop("region", None)
        if isinstance(region, (list, tuple)) and len(region) == 4:
            try:
                clean["region"] = Region(*[float(v) for v in region])
            except (TypeError, ValueError):
                pass
        elif isinstance(region, dict):
            try:
                clean["region"] = Region(**region)
            except (TypeError, ValueError):
                pass

        return cls(**clean)

    @classmethod
    def load(cls, path: Optional[Path] = None) -> "Config":
        path = Path(path) if path else default_config_path()
        if not path.is_file():
            return cls()
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return cls()
        if not isinstance(data, dict):
            return cls()
        return cls.from_dict(data)

    def save(self, path: Optional[Path] = None) -> Path:
        path = Path(path) if path else default_config_path()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(self.to_dict(), indent=2) + "\n", encoding="utf-8"
        )
        return path

    def apply_overrides(self, overrides: Dict[str, Any]) -> None:
        for key, value in overrides.items():
            if value is None:
                continue
            if not hasattr(self, key):
                raise KeyError(f"unknown setting: {key}")
            current = getattr(self, key)
            setattr(self, key, _coerce(value, current))


def _coerce(value: Any, current: Any) -> Any:
    """Turn a command-line string into the type of the field it sets."""

    if current is None:
        # A field that is unset by default (the filter overrides): take a number
        # when the text is one, otherwise keep the text.
        if isinstance(value, (int, float)):
            return value
        try:
            return float(value)
        except (TypeError, ValueError):
            return str(value)

    if isinstance(current, bool):
        if isinstance(value, bool):
            return value
        text = str(value).strip().lower()
        if text in ("1", "true", "yes", "on"):
            return True
        if text in ("0", "false", "no", "off"):
            return False
        raise ValueError(f"expected a boolean, got {value!r}")

    if isinstance(current, int):
        return int(value)

    if isinstance(current, float):
        return float(value)

    return str(value)
