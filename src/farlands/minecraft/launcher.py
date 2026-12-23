"""Building the launch command and running the game.

The access token appears in the command line (as with the official launcher), so it
is registered as a secret before anything is logged, and the game's output is
redacted line by line before it reaches the log file.
"""

from __future__ import annotations

import collections
import logging
import os
import subprocess
import time
import zipfile
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from farlands import APP_NAME, __version__
from farlands.minecraft import old_assets
from farlands.minecraft.installer import merged_version
from farlands.utils import paths
from farlands.utils.logging import redact, register_secret
from farlands.utils.system import NATIVE_LIBRARY, NATIVES_OS, NO_WINDOW

log = logging.getLogger(__name__)


class LaunchError(Exception):
    """The game cannot be started. The message is user-readable."""


@dataclass
class LaunchSpec:
    version_id: str
    minecraft_dir: Path
    game_dir: Path
    java_path: str
    username: str
    uuid: str
    access_token: str
    jvm_args: list[str] = field(default_factory=list)
    width: int = 854
    height: int = 480
    fullscreen: bool = False

    def __repr__(self) -> str:
        return f"LaunchSpec({self.version_id!r}, user={self.username!r})"


def build_command(spec: LaunchSpec) -> list[str]:
    import minecraft_launcher_lib.command as mll_command

    register_secret(spec.access_token)
    options = {
        "username": spec.username,
        "uuid": spec.uuid,
        "token": spec.access_token,
        "executablePath": spec.java_path,
        "jvmArguments": list(spec.jvm_args),
        "launcherName": APP_NAME.replace(" ", ""),
        "launcherVersion": __version__,
        "gameDirectory": str(spec.game_dir),
        "customResolution": not spec.fullscreen,
        "resolutionWidth": str(spec.width),
        "resolutionHeight": str(spec.height),
    }
    command = mll_command.get_minecraft_command(spec.version_id, str(spec.minecraft_dir), options)
    data = merged_version(spec.version_id, spec.minecraft_dir)
    if wanted := old_assets.folder(data, spec.minecraft_dir, spec.game_dir):
        # The library always passes assets/virtual/legacy; before 1.6 it is resources/.
        default = str(old_assets.virtual_dir(spec.minecraft_dir))
        command = [str(wanted) if part == default else part for part in command]
    if spec.fullscreen and "arguments" in data:  # modern versions understand --fullscreen
        command.append("--fullscreen")
    return command


def classpath(command: list[str]) -> list[str]:
    try:
        return command[command.index("-cp") + 1].split(os.pathsep)
    except (ValueError, IndexError):
        return []


def check_ready(spec: LaunchSpec, command: list[str]) -> list[str]:
    """Static checks that the command can work: files exist, main class is present.

    This does not prove the game starts; it catches missing files before launching.
    """
    problems = []
    if not Path(spec.java_path).is_file():
        problems.append(f"Java not found: {spec.java_path}")
    entries = classpath(command)
    data = merged_version(spec.version_id, spec.minecraft_dir)
    # Natives-only libraries (old LWJGL/JInput) have no main JAR, but mll still lists
    # one on the classpath; Java ignores missing entries, so they are expected.
    natives_only, needs_natives = set(), False
    from minecraft_launcher_lib._helper import get_library_path, parse_rule_list

    for lib in data.get("libraries", []):
        if not isinstance(lib, dict) or not isinstance(lib.get("name"), str):
            continue
        if "rules" in lib and not parse_rule_list(lib["rules"], {}):
            continue
        if isinstance(lib.get("natives"), dict) and NATIVES_OS in lib["natives"]:
            needs_natives = True
            if not lib.get("downloads", {}).get("artifact"):
                natives_only.add(str(Path(get_library_path(lib["name"], str(spec.minecraft_dir)))))
    missing = [e for e in entries if not Path(e).is_file() and str(Path(e)) not in natives_only]
    if missing:
        problems.append(f"{len(missing)} classpath file(s) missing, e.g. {paths.display(missing[0])}")
    natives_dir = spec.minecraft_dir / "versions" / data.get("id", spec.version_id) / "natives"
    if needs_natives and not any(natives_dir.glob(NATIVE_LIBRARY)):
        problems.append("The native libraries (LWJGL) are missing. Use Repair to reinstall them.")
    main_class = data.get("mainClass", "")
    wanted = main_class.replace(".", "/") + ".class"
    found = False
    for entry in entries:
        if entry.endswith(".jar") and Path(entry).is_file():
            try:
                with zipfile.ZipFile(entry) as jar:
                    if wanted in jar.namelist():
                        found = True
                        break
            except (OSError, zipfile.BadZipFile):
                problems.append(f"Unreadable library: {paths.display(entry)}")
    if main_class and not found and not missing:
        problems.append(f"The main class {main_class} is not in the classpath.")
    return problems


@dataclass
class GameResult:
    exit_code: int
    runtime_s: float
    log_path: Path
    tail: list[str]


def run(
    spec: LaunchSpec, command: list[str], log_dir: Path,
    on_started: Callable[[int], None] = lambda pid: None,
) -> GameResult:
    """Run the game until it exits, writing its redacted output to a log file."""
    spec.game_dir.mkdir(parents=True, exist_ok=True)
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"game-{time.strftime('%Y%m%d-%H%M%S')}-{spec.version_id}.log"
    tail: collections.deque[str] = collections.deque(maxlen=40)
    log.info("Starting %s: %s", spec.version_id, redact(" ".join(command)))
    started = time.monotonic()
    with open(log_path, "w", encoding="utf-8") as out:
        out.write(f"# {APP_NAME} {__version__}: {spec.version_id}\n# {redact(' '.join(command))}\n")
        try:
            proc = subprocess.Popen(command, cwd=spec.game_dir, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, errors="replace",
                                    creationflags=NO_WINDOW)
        except OSError as exc:
            raise LaunchError(f"Could not start Java: {exc.strerror}") from None
        on_started(proc.pid)
        for line in proc.stdout:
            clean = redact(line.rstrip("\n"))
            out.write(clean + "\n")
            out.flush()
            tail.append(clean)
        code = proc.wait()
    return GameResult(code, time.monotonic() - started, log_path, list(tail))
