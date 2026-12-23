import os
from pathlib import Path

import pytest

from farlands.utils import paths
from farlands.utils.system import WINDOWS

linux_only = pytest.mark.skipif(WINDOWS, reason="Linux only")


@linux_only
def test_xdg_overrides(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / "state"))
    assert paths.config_dir() == tmp_path / "cfg" / "farlands"
    assert paths.log_dir() == tmp_path / "state" / "farlands" / "logs"


@linux_only
def test_relative_xdg_ignored(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", "relative/path")
    monkeypatch.delenv("XDG_STATE_HOME", raising=False)
    assert paths.config_dir() == tmp_path / ".config" / "farlands"
    assert paths.state_dir() == tmp_path / ".local" / "state" / "farlands"


def test_game_data_dir():
    assert paths.game_data_dir(Path("/x/.minecraft")) == Path("/x/.minecraft/.farlands")


def test_nothing_created(monkeypatch, tmp_path):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "cfg"))
    paths.config_dir()
    assert not (tmp_path / "cfg").exists()


def test_display_uses_tilde(monkeypatch, tmp_path):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    assert paths.display(tmp_path / ".minecraft") == f"~{os.sep}.minecraft"
    assert paths.display("/opt/games") == str(Path("/opt/games"))


def test_windows_folders(monkeypatch, tmp_path):
    monkeypatch.setattr(paths, "WINDOWS", True)
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path / "Local"))
    assert paths.config_dir() == tmp_path / "Roaming" / "farlands"
    assert paths.log_dir() == tmp_path / "Local" / "farlands" / "logs"
    assert paths.default_minecraft_dir() == tmp_path / "Roaming" / ".minecraft"
