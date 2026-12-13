import json

import pytest

from vyra.config import Config, default_config_path
from vyra.core.mapping import Region


def test_defaults_are_sane():
    config = Config()
    assert config.camera_index == 0
    assert config.mirror is True
    assert config.region.as_tuple() == (0.15, 0.15, 0.85, 0.85)


def test_save_and_load_round_trip(tmp_path):
    path = tmp_path / "config.json"
    config = Config()
    config.camera_index = 2
    config.beta = 0.02
    config.region = Region(0.2, 0.25, 0.75, 0.8)

    saved = config.save(path)
    loaded = Config.load(saved)

    assert loaded.camera_index == 2
    assert loaded.beta == pytest.approx(0.02)
    assert loaded.region.as_tuple() == (0.2, 0.25, 0.75, 0.8)


def test_a_missing_file_gives_defaults(tmp_path):
    loaded = Config.load(tmp_path / "nothing.json")
    assert loaded.camera_index == Config().camera_index


def test_a_corrupt_file_gives_defaults(tmp_path):
    path = tmp_path / "config.json"
    path.write_text("{not json", encoding="utf-8")
    assert Config.load(path).camera_index == 0


def test_unknown_keys_are_ignored(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"camera_index": 1, "nonsense": True}), encoding="utf-8")
    config = Config.load(path)
    assert config.camera_index == 1
    assert not hasattr(config, "nonsense")


def test_a_region_list_becomes_a_region(tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"region": [0.1, 0.1, 0.9, 0.9]}), encoding="utf-8")
    assert Config.load(path).region.as_tuple() == (0.1, 0.1, 0.9, 0.9)


def test_a_bad_region_falls_back_to_the_default():
    config = Config.from_dict({"region": [0.9, 0.1, 0.1, 0.9]})
    assert config.region.as_tuple() == Config().region.as_tuple()


def test_overrides_coerce_strings():
    config = Config()
    config.apply_overrides(
        {"camera_index": "3", "beta": "0.05", "mirror": "false", "hotkey": "<ctrl>+<alt>+x"}
    )

    assert config.camera_index == 3
    assert config.beta == pytest.approx(0.05)
    assert config.mirror is False
    assert config.hotkey == "<ctrl>+<alt>+x"


def test_overrides_reject_unknown_settings():
    with pytest.raises(KeyError):
        Config().apply_overrides({"not_a_setting": "1"})


def test_overrides_reject_a_non_boolean():
    with pytest.raises(ValueError):
        Config().apply_overrides({"mirror": "maybe"})


def test_default_path_ends_with_config_json():
    assert default_config_path().name == "config.json"
