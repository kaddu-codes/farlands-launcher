"""Is Minecraft running in a game directory?"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class GameProcess:
    pid: int
    name: str


def _real(path: str | Path) -> str:
    return os.path.normcase(os.path.realpath(path))  # Windows ignores upper and lower case


def _uses(cmdline: list[str], cwd: str | None, game_dir: str) -> bool:
    if cwd and _real(cwd) == game_dir:
        return True
    for i, arg in enumerate(cmdline):
        if arg == "--gameDir" and i + 1 < len(cmdline) and _real(cmdline[i + 1]) == game_dir:
            return True
        if arg.startswith("--gameDir=") and _real(arg.split("=", 1)[1]) == game_dir:
            return True
    return False


def minecraft_processes(game_dir: Path) -> list[GameProcess]:
    """Java processes whose game directory is *game_dir* (from any launcher)."""
    import psutil

    target = _real(game_dir)
    found = []
    for proc in psutil.process_iter(["pid", "name", "cmdline"]):
        try:
            cmdline = proc.info["cmdline"] or []
            if not cmdline or "java" not in os.path.basename(cmdline[0]).lower():
                continue
            try:
                cwd = proc.cwd()
            except (psutil.AccessDenied, psutil.ZombieProcess):
                cwd = None
            if _uses(cmdline, cwd, target):
                found.append(GameProcess(proc.info["pid"], proc.info["name"] or "java"))
        except (psutil.NoSuchProcess, psutil.AccessDenied, psutil.ZombieProcess):
            continue
    return found
