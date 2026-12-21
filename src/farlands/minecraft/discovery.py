"""Read-only discovery of ``<.minecraft>/versions/``.

Nothing here writes, renames or deletes anything. Unknown formats are reported as
"unrecognised" and left alone.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

MAX_JSON_BYTES = 8 * 1024 * 1024  # a version JSON is ~50 KB; refuse absurd files


@dataclass(frozen=True)
class LocalVersion:
    id: str  # folder name (== JSON id for well-formed entries)
    folder: Path
    kind: str  # vanilla | fabric | quilt | forge | neoforge | optifine | modded | unrecognised
    loader: str | None = None  # display name, e.g. "Fabric"
    loader_version: str | None = None
    game_version: str | None = None  # Minecraft version it runs (inheritsFrom or own id)
    type: str | None = None  # release | snapshot | old_beta | old_alpha (from JSON)
    inherits_from: str | None = None
    release_time: str | None = None
    java_major: int | None = None
    has_jar: bool = False
    problem: str | None = None  # why it is unrecognised/incomplete, user-readable
    size_bytes: int = 0

    @property
    def recognised(self) -> bool:
        return self.kind != "unrecognised"

    @property
    def downloaded(self) -> bool:
        """False for vanilla metadata without the game JAR.

        The official launcher keeps a version's JSON and downloads the JAR when it is
        needed, so this is normal, not damage.
        """
        return self.recognised and (self.has_jar or self.kind != "vanilla")


INTERRUPTED = "The installation was interrupted. Press Install to resume it."


def discover(minecraft_dir: Path) -> list[LocalVersion]:
    from dataclasses import replace

    found = _discover(minecraft_dir)
    marked = _interrupted(minecraft_dir)
    return [replace(v, problem=INTERRUPTED) if v.id in marked else v for v in found]


def _interrupted(minecraft_dir: Path) -> set[str]:
    # Farlands' own markers (installer.py); reading them changes nothing.
    try:
        return {p.stem for p in (minecraft_dir / ".farlands" / "installing").glob("*.json")}
    except OSError:
        return set()


def _discover(minecraft_dir: Path) -> list[LocalVersion]:
    versions_dir = minecraft_dir / "versions"
    try:
        entries = sorted(os.scandir(versions_dir), key=lambda e: e.name.lower())
    except FileNotFoundError:
        return []
    except OSError as exc:
        log.warning("Cannot read %s: %s", versions_dir, exc)
        return []
    found = []
    for entry in entries:
        try:
            if entry.is_dir(follow_symlinks=True):
                found.append(inspect(Path(entry.path)))
        except OSError as exc:
            found.append(LocalVersion(entry.name, Path(entry.path), "unrecognised", problem=f"Unreadable: {exc.strerror}"))
    return found


def _folder_size(folder: Path) -> int:
    total = 0
    try:
        for entry in os.scandir(folder):
            if entry.is_file(follow_symlinks=False):
                total += entry.stat(follow_symlinks=False).st_size
    except OSError:
        pass
    return total


def inspect(folder: Path) -> LocalVersion:
    name = folder.name
    size = _folder_size(folder)
    json_path = folder / f"{name}.json"
    if not json_path.is_file():
        if (folder / "mmc-pack.json").is_file() or (folder / "instance.cfg").is_file():
            problem = "A MultiMC/Prism instance, not a launcher version. Left untouched."
        else:
            problem = f"No {name}.json in this folder."
        return LocalVersion(name, folder, "unrecognised", problem=problem, size_bytes=size)
    try:
        if json_path.stat().st_size > MAX_JSON_BYTES:
            raise ValueError("file is too large")
        data = json.loads(json_path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            raise ValueError("not a JSON object")
    except (OSError, ValueError) as exc:
        return LocalVersion(name, folder, "unrecognised", problem=f"Unreadable version JSON ({exc}).", size_bytes=size)
    if "mainClass" not in data and "inheritsFrom" not in data:
        return LocalVersion(name, folder, "unrecognised", problem="The JSON is not a launcher version file.", size_bytes=size)

    kind, loader, loader_version = classify(data)
    inherits = data.get("inheritsFrom") if isinstance(data.get("inheritsFrom"), str) else None
    java = data.get("javaVersion")
    java_major = java.get("majorVersion") if isinstance(java, dict) else None
    jar = folder / f"{name}.jar"
    has_jar = jar.is_file() and jar.stat().st_size > 0
    problem = None
    json_id = data.get("id")
    if isinstance(json_id, str) and json_id != name:
        problem = f"The folder name differs from the version id ({json_id})."
    vtype = data.get("type") if isinstance(data.get("type"), str) else None
    return LocalVersion(
        id=name, folder=folder, kind=kind, loader=loader, loader_version=loader_version,
        game_version=inherits or (name if kind == "vanilla" else None),
        type=vtype, inherits_from=inherits,
        release_time=data.get("releaseTime") if isinstance(data.get("releaseTime"), str) else None,
        java_major=java_major if isinstance(java_major, int) else None,
        has_jar=has_jar, problem=problem, size_bytes=size,
    )


def _library_names(data: dict[str, Any]) -> list[str]:
    libs = data.get("libraries")
    if not isinstance(libs, list):
        return []
    return [lib["name"] for lib in libs if isinstance(lib, dict) and isinstance(lib.get("name"), str)]


def _game_args(data: dict[str, Any]) -> list[str]:
    args = data.get("arguments", {})
    game = args.get("game", []) if isinstance(args, dict) else []
    out = [a for a in game if isinstance(a, str)]
    legacy = data.get("minecraftArguments")
    if isinstance(legacy, str):
        out += legacy.split()
    return out


def _arg_value(args: list[str], flag: str) -> str | None:
    try:
        return args[args.index(flag) + 1]
    except (ValueError, IndexError):
        return None


def classify(data: dict[str, Any]) -> tuple[str, str | None, str | None]:
    """Return (kind, loader display name, loader version) for a version JSON."""
    libs = _library_names(data)
    args = _game_args(data)

    def lib_version(group: str, artifact: str) -> str | None:
        prefix = f"{group}:{artifact}:"
        for name in libs:
            if name.startswith(prefix):
                return name[len(prefix):].split(":")[0]
        return None

    if (v := lib_version("net.fabricmc", "fabric-loader")) is not None:
        return "fabric", "Fabric", v
    if (v := lib_version("org.quiltmc", "quilt-loader")) is not None:
        return "quilt", "Quilt", v
    if (v := _arg_value(args, "--fml.neoForgeVersion")) or (v := lib_version("net.neoforged", "neoforge")):
        return "neoforge", "NeoForge", v
    if (v := _arg_value(args, "--fml.forgeVersion")) is not None:
        return "forge", "Forge", v
    if (v := lib_version("net.minecraftforge", "forge")) is not None:
        mc = data.get("inheritsFrom")
        if isinstance(mc, str) and v.startswith(f"{mc}-"):
            v = v[len(mc) + 1:]
        return "forge", "Forge", v
    if (v := lib_version("optifine", "OptiFine")) is not None:
        return "optifine", "OptiFine", v
    if "inheritsFrom" in data:
        return "modded", "Custom", None
    return "vanilla", None, None
