"""Locating the files VYRA ships with.

Running from source, the model sits at ``models/hand/hand_landmarker.task`` in
the repository. Running from the packaged executable, PyInstaller unpacks the
bundle into a temporary directory and points ``sys._MEIPASS`` at it. Both cases
have to find the same file, and the error when neither does should say what to
do about it.
"""

from __future__ import annotations

import sys
from pathlib import Path

MODEL_RELATIVE = ("models", "hand", "hand_landmarker.task")
ICON_RELATIVE = ("assets", "vyra.ico")


def bundle_root() -> Path:
    """Where the shipped files live: the unpacked bundle, or the repo root."""

    frozen_root = getattr(sys, "_MEIPASS", None)
    if frozen_root:
        return Path(frozen_root)
    return Path(__file__).resolve().parents[2]


def candidate_roots() -> list[Path]:
    roots = [bundle_root()]

    executable = Path(sys.executable).resolve().parent
    if executable not in roots:
        roots.append(executable)

    if getattr(sys, "frozen", False):
        # Also allow a model dropped next to the exe to override the bundled one.
        roots.append(Path.cwd())

    return roots


def resource_path(*parts: str) -> Path:
    for root in candidate_roots():
        candidate = root.joinpath(*parts)
        if candidate.exists():
            return candidate
    return bundle_root().joinpath(*parts)


def model_path() -> Path:
    path = resource_path(*MODEL_RELATIVE)
    if not path.is_file():
        raise FileNotFoundError(
            "The hand model is missing: expected "
            f"{path}. Download hand_landmarker.task from "
            "https://storage.googleapis.com/mediapipe-models/hand_landmarker/"
            "hand_landmarker/float16/1/hand_landmarker.task and put it in "
            "models/hand/."
        )
    return path


def icon_path() -> Path | None:
    """The window icon, or None when it was not shipped."""

    path = resource_path(*ICON_RELATIVE)
    return path if path.is_file() else None
