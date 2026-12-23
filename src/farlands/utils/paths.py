"""Standard locations. Nothing here creates directories; callers do that when writing."""

from __future__ import annotations

import os
from pathlib import Path

APP_DIR_NAME = "farlands"
GAME_DATA_DIR_NAME = ".farlands"


def _xdg(var: str, fallback: str) -> Path:
    value = os.environ.get(var, "")
    # The XDG spec says relative paths must be ignored.
    if value and os.path.isabs(value):
        return Path(value)
    return Path.home() / fallback


def config_dir() -> Path:
    """Launcher-global settings: ``$XDG_CONFIG_HOME/farlands``."""
    return _xdg("XDG_CONFIG_HOME", ".config") / APP_DIR_NAME


def state_dir() -> Path:
    """Launcher logs and other state: ``$XDG_STATE_HOME/farlands``."""
    return _xdg("XDG_STATE_HOME", ".local/state") / APP_DIR_NAME


def user_icons_dir() -> Path:
    """The user's own icon theme folder, which wins over the installed icons."""
    return _xdg("XDG_DATA_HOME", ".local/share") / "icons" / "hicolor"


def log_dir() -> Path:
    return state_dir() / "logs"


def default_minecraft_dir() -> Path:
    return Path.home() / ".minecraft"


def display(path: Path | str) -> str:
    """A path for showing to the user, with the home directory as ``~``."""
    path = Path(path)
    try:
        return "~/" + str(path.relative_to(Path.home()))
    except ValueError:
        return str(path)


def game_data_dir(minecraft_dir: Path) -> Path:
    """Farlands data inside a game directory: ``<.minecraft>/.farlands``."""
    return minecraft_dir / GAME_DATA_DIR_NAME
