"""The shipped files the app needs at runtime."""

import struct
from pathlib import Path

from vyra.paths import icon_path
from vyra.runtime import winicon

ROOT = Path(__file__).resolve().parents[1]


def read_ico(data: bytes):
    reserved, kind, count = struct.unpack_from("<HHH", data, 0)
    assert reserved == 0 and kind == 1
    frames = []
    for index in range(count):
        offset = 6 + index * 16
        width, height, _, _, _, _, size, start = struct.unpack_from(
            "<BBBBHHII", data, offset
        )
        frames.append(((width or 256), (height or 256), size, start))
    return frames


def test_the_icon_ships_with_the_app():
    path = icon_path()
    assert path is not None and path.is_file()


def test_the_icon_has_the_sizes_windows_asks_for():
    frames = read_ico(icon_path().read_bytes())
    sizes = {width for width, _, _, _ in frames}
    assert {16, 32, 48, 256} <= sizes
    assert len(frames) >= 5


def test_the_icon_frames_are_inside_the_file():
    data = icon_path().read_bytes()
    for _, _, size, start in read_ico(data):
        assert 0 < size and start + size <= len(data)


def test_the_banner_ships_in_the_repository():
    assert (ROOT / "assets" / "vyra_banner.jpg").is_file()
    assert (ROOT / "assets" / "vyra_icon.png").is_file()


def test_the_window_icon_is_skipped_off_windows(monkeypatch):
    monkeypatch.setattr(winicon, "supported", lambda: False)
    assert winicon.set_window_icon(icon_path(), "VYRA") is False


def test_a_missing_icon_file_is_ignored(monkeypatch, tmp_path):
    monkeypatch.setattr(winicon, "supported", lambda: True)
    assert winicon.set_window_icon(tmp_path / "nope.ico", "VYRA") is False


def test_no_icon_path_is_ignored(monkeypatch):
    monkeypatch.setattr(winicon, "supported", lambda: True)
    assert winicon.set_window_icon(None, "VYRA") is False
