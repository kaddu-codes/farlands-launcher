"""Launcher settings in ``$XDG_CONFIG_HOME/farlands/settings.json``.

Only non-secret data lives here: tokens are in the keyring. Writes are
atomic; a corrupt file is moved aside, never silently overwritten; unknown keys
written by newer versions are preserved.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field, fields
from pathlib import Path
from typing import Any

from farlands.utils import paths
from farlands.utils.filesystem import atomic_write_text

log = logging.getLogger(__name__)

SETTINGS_FILE = "settings.json"
FORMAT_VERSION = 1


@dataclass
class Settings:
    game_dir: str | None = None  # None means the default ~/.minecraft
    remember_window: bool = True
    window_geometry: str | None = None  # base64 of QWidget.saveGeometry()
    last_installation: str | None = None  # installation key, e.g. "v:26.4.1"
    last_installation_label: str | None = None  # shown before discovery finishes
    account_name: str | None = None  # cached for display before sign-in refresh
    account_uuid: str | None = None
    java_path: str | None = None  # None: automatic selection
    jvm_args: str = "-Xmx2G"
    game_width: int = 854
    game_height: int = 480
    fullscreen: bool = False
    close_on_launch: bool = False  # hide the launcher while the game runs
    reopen_on_exit: bool = True
    close_to_tray: bool = False  # closing the window keeps the launcher running
    new_profile_mode: str = "ask"  # "ask" | "last" | "defaults"
    extra: dict[str, Any] = field(default_factory=dict, repr=False)

    def minecraft_dir(self) -> Path:
        return Path(self.game_dir) if self.game_dir else paths.default_minecraft_dir()


_TYPES: dict[str, tuple[type, ...]] = {
    "game_dir": (str, type(None)),
    "remember_window": (bool,),
    "window_geometry": (str, type(None)),
    "last_installation": (str, type(None)),
    "last_installation_label": (str, type(None)),
    "account_name": (str, type(None)),
    "account_uuid": (str, type(None)),
    "java_path": (str, type(None)),
    "jvm_args": (str,),
    "game_width": (int,),
    "game_height": (int,),
    "fullscreen": (bool,),
    "close_on_launch": (bool,),
    "reopen_on_exit": (bool,),
    "close_to_tray": (bool,),
    "new_profile_mode": (str,),
}


def settings_path() -> Path:
    return paths.config_dir() / SETTINGS_FILE


def load(path: Path | None = None) -> Settings:
    path = path or settings_path()
    try:
        raw = path.read_text(encoding="utf-8")
    except FileNotFoundError:
        return Settings()
    except OSError as exc:
        log.warning("Could not read %s (%s); using defaults", path, exc)
        return Settings()
    try:
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("top level is not an object")
    except ValueError as exc:
        aside = path.with_name(f"{path.name}.corrupt-{time.strftime('%Y%m%d-%H%M%S')}")
        try:
            path.rename(aside)
            log.warning("Settings file was unreadable (%s); kept it as %s", exc, aside.name)
        except OSError:
            log.warning("Settings file was unreadable (%s) and could not be moved aside", exc)
        return Settings()

    settings = Settings()
    for name, types in _TYPES.items():
        if name in data:
            value = data.pop(name)
            if isinstance(value, types) and not (isinstance(value, bool) and bool not in types):
                setattr(settings, name, value)
            else:
                log.warning("Ignoring settings value %r: wrong type", name)
    data.pop("format_version", None)
    settings.extra = data
    return settings


def save(settings: Settings, path: Path | None = None) -> None:
    data: dict[str, Any] = dict(settings.extra)
    data["format_version"] = FORMAT_VERSION
    for f in fields(settings):
        if f.name != "extra":
            data[f.name] = getattr(settings, f.name)
    atomic_write_text(path or settings_path(), json.dumps(data, indent=2, sort_keys=True) + "\n")
