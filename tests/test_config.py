from pathlib import Path

import json

from farlands import config
from farlands.utils import paths


def test_missing_file_gives_defaults(tmp_path):
    s = config.load(tmp_path / "none.json")
    assert s.game_dir is None and s.remember_window is True


def test_round_trip_and_default_location():
    s = config.Settings(game_dir="/games/mc", account_name="Steve", account_uuid="abc")
    config.save(s)
    assert config.settings_path() == paths.config_dir() / "settings.json"
    loaded = config.load()
    assert (loaded.game_dir, loaded.account_name, loaded.account_uuid) == ("/games/mc", "Steve", "abc")
    assert loaded.minecraft_dir() == Path("/games/mc")


def test_corrupt_file_is_kept_aside(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text("{not json")
    s = config.load(path)
    assert s == config.Settings()
    aside = [p for p in tmp_path.iterdir() if p.name.startswith("settings.json.corrupt-")]
    assert len(aside) == 1 and aside[0].read_text() == "{not json"
    assert not path.exists()


def test_wrong_types_ignored_unknown_keys_preserved(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text(json.dumps({"remember_window": "yes", "game_dir": "/x", "future_option": [1, 2]}))
    s = config.load(path)
    assert s.remember_window is True and s.game_dir == "/x"
    config.save(s, path)
    data = json.loads(path.read_text())
    assert data["future_option"] == [1, 2]
    assert data["format_version"] == config.FORMAT_VERSION


def test_no_secrets_fields():
    names = {f for f in config.Settings.__dataclass_fields__}
    assert not any("token" in n or "password" in n for n in names)
