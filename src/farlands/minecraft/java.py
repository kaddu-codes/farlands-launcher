"""Java detection and selection.

Order: the user's override → the version's Mojang runtime if present → a system
Java with the same major version → download Mojang's runtime (done by the installer).
Probing runs ``java``, so call these from a worker, never the GUI thread.
"""

from __future__ import annotations

import json
import logging
import os
import platform
import re
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path

from farlands.utils.system import JAVA_NAME, NO_WINDOW, WINDOWS

log = logging.getLogger(__name__)

DEFAULT_REQUIREMENT = ("jre-legacy", 8)  # versions without javaVersion are all Java 8 era


class JavaError(Exception):
    """Java is missing or unsuitable. The message is user-readable."""


@dataclass(frozen=True)
class Java:
    path: str
    major: int
    version: str
    vendor: str
    source: str  # "user" | "mojang" | "system"


@dataclass(frozen=True)
class Requirement:
    component: str
    major: int


@dataclass(frozen=True)
class Choice:
    java: Java | None  # None: the Mojang runtime must be downloaded first
    requirement: Requirement
    warning: str | None = None

    @property
    def needs_download(self) -> bool:
        return self.java is None


def parse_properties(text: str) -> dict[str, str]:
    props = {}
    for line in text.splitlines():
        m = re.match(r"\s+([\w.]+) = (.*)$", line)
        if m:
            props[m.group(1)] = m.group(2).strip()
    return props


def major_of(spec_version: str) -> int:
    parts = spec_version.split(".")
    return int(parts[1]) if parts[0] == "1" and len(parts) > 1 else int(parts[0])


def probe(path: str | Path, source: str = "system", timeout: float = 15.0) -> Java | None:
    """Run ``java -XshowSettings:properties -version``; None if it does not work."""
    try:
        out = subprocess.run(
            [str(path), "-XshowSettings:properties", "-version"],
            capture_output=True, text=True, errors="replace", timeout=timeout, creationflags=NO_WINDOW,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    props = parse_properties(out.stderr + out.stdout)
    spec = props.get("java.specification.version")
    if out.returncode != 0 or not spec:
        return None
    try:
        major = major_of(spec)
    except ValueError:
        return None
    return Java(str(path), major, props.get("java.version", spec), props.get("java.vendor", ""), source)


def requirement(version_id: str, minecraft_dir: Path) -> Requirement:
    """The Java a version asks for, following ``inheritsFrom``."""
    vid = version_id
    for _ in range(8):
        try:
            data = json.loads((minecraft_dir / "versions" / vid / f"{vid}.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            break
        java = data.get("javaVersion")
        if isinstance(java, dict) and isinstance(java.get("majorVersion"), int):
            return Requirement(str(java.get("component") or DEFAULT_REQUIREMENT[0]), java["majorVersion"])
        parent = data.get("inheritsFrom")
        if not isinstance(parent, str):
            break
        vid = parent
    return Requirement(*DEFAULT_REQUIREMENT)


def platform_string() -> str:
    machine = platform.machine().lower()
    if WINDOWS:  # as minecraft-launcher-lib names it, which does the download
        return "windows-x64" if platform.architecture()[0] == "64bit" else "windows-x86"
    if machine in ("aarch64", "arm64"):
        return "linux-arm64"
    if machine in ("i386", "i686", "x86"):
        return "linux-i386"
    return "linux"


def mojang_runtime(minecraft_dir: Path, component: str) -> Path | None:
    """Mojang's runtime in the official launcher's layout, if installed."""
    plat = platform_string()
    java = minecraft_dir / "runtime" / component / plat / component / "bin" / JAVA_NAME
    return java if java.is_file() and os.access(java, os.X_OK) else None


def java_folders() -> list[Path]:
    """Where Java installers put one folder per version."""
    if not WINDOWS:
        return [Path("/usr/lib/jvm")]
    programs = Path(os.environ.get("ProgramFiles", r"C:\Program Files"))
    return [programs / name for name in ("Java", "Eclipse Adoptium", "Microsoft", "Zulu", "Amazon Corretto", "BellSoft")]


def system_candidates() -> list[Path]:
    found: list[Path] = []
    for folder in java_folders():
        if folder.is_dir():
            found += sorted(p / "bin" / JAVA_NAME for p in folder.iterdir())
    if os.environ.get("JAVA_HOME"):
        found.append(Path(os.environ["JAVA_HOME"]) / "bin" / JAVA_NAME)
    if which := shutil.which("java"):
        found.append(Path(which))
    unique, seen = [], set()
    for path in found:
        try:
            real = path.resolve(strict=True)
        except OSError:
            continue
        if real not in seen and os.access(real, os.X_OK):
            seen.add(real)
            unique.append(path)
    return unique


def system_javas() -> list[Java]:
    return [j for p in system_candidates() if (j := probe(p, "system"))]


def select(
    req: Requirement, minecraft_dir: Path, override: str | None = None,
    system: list[Java] | None = None,
) -> Choice:
    if override:
        java = probe(override, "user")
        if java is None:
            raise JavaError(f"The Java set in Options does not run: {override}")
        if java.major < req.major:
            raise JavaError(
                f"Incompatible Java: Options selects Java {java.major}, but this version "
                f"needs Java {req.major}. Choose another Java or use automatic selection."
            )
        warning = None
        if java.major != req.major:
            warning = (f"Using Java {java.major} from Settings; this version expects Java "
                       f"{req.major} and may not start.")
        return Choice(java, req, warning)
    runtime = mojang_runtime(minecraft_dir, req.component)
    if runtime and (java := probe(runtime, "mojang")) and java.major == req.major:
        return Choice(java, req)
    for java in system if system is not None else system_javas():
        if java.major == req.major:
            return Choice(java, req)
    return Choice(None, req)
