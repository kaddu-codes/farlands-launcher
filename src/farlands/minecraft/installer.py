"""Installing, verifying and repairing versions.

* Preflight refuses to overwrite an official version JSON or JAR that differs from
  Mojang's file (it may be someone's modified jar); Repair backs those up first.
* An ``installing`` marker in ``.farlands/installing/`` exists until the install has
  finished *and* verified, so an interrupted install never looks valid in Farlands.
* The download itself runs in ``install_worker`` (a child process) so it can be
  cancelled at any point; files are SHA-1 checked, so a resumed install repairs
  partial files.
"""

from __future__ import annotations

import contextlib
import dataclasses
import hashlib
import json
import logging
import os
import queue
import shutil
import subprocess
import threading
import time
import zipfile
import zlib
from collections.abc import Callable
from pathlib import Path
from typing import Any

from farlands.minecraft.discovery import inspect
from farlands.minecraft.loaders import NAMES, Loader
from farlands.minecraft.versions import Manifest
from farlands.utils import paths
from farlands.utils.filesystem import atomic_write_text
from farlands.utils.system import NATIVES_OS, NO_WINDOW, install_worker_command

log = logging.getLogger(__name__)

ProgressCallback = Callable[[str, int, int], None]  # text, value, maximum


class InstallError(Exception):
    """Installation failed or was refused. The message is user-readable."""


class InstallCancelled(InstallError):
    pass


def sha1_of(path: Path) -> str:
    digest = hashlib.sha1()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def _farlands(minecraft_dir: Path) -> Path:
    return paths.game_data_dir(minecraft_dir)


def marker_path(minecraft_dir: Path, version_id: str) -> Path:
    return _farlands(minecraft_dir) / "installing" / f"{version_id}.json"


def interrupted(minecraft_dir: Path) -> set[str]:
    folder = _farlands(minecraft_dir) / "installing"
    try:
        return {p.stem for p in folder.glob("*.json")}
    except OSError:
        return set()


def _read_json(path: Path) -> dict[str, Any] | None:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return data if isinstance(data, dict) else None


# --- preflight ---------------------------------------------------------------------


def unfamiliar_files(version_id: str, minecraft_dir: Path, manifest: Manifest | None) -> list[Path]:
    """Official files that exist but differ from Mojang's (never overwritten silently)."""
    folder = minecraft_dir / "versions" / version_id
    json_path = folder / f"{version_id}.json"
    entry = manifest.by_id.get(version_id) if manifest else None
    if not json_path.is_file():
        return []
    data = _read_json(json_path)
    if data is None:
        return [json_path]
    if "inheritsFrom" in data:
        return []  # a mod loader's own file: never re-downloaded, nothing to compare
    odd = []
    if entry and entry.sha1 and sha1_of(json_path) != entry.sha1:
        odd.append(json_path)
    client = data.get("downloads", {}).get("client") if isinstance(data.get("downloads"), dict) else None
    jar = folder / f"{version_id}.jar"
    if isinstance(client, dict) and jar.is_file() and client.get("sha1") and sha1_of(jar) != client["sha1"]:
        odd.append(jar)
    return odd


def backup_files(minecraft_dir: Path, files: list[Path], reason: str) -> Path:
    """Move *files* into ``.farlands/backups/<timestamp>-<reason>/`` (never deleted)."""
    target = _farlands(minecraft_dir) / "backups" / f"{time.strftime('%Y%m%d-%H%M%S')}-{reason}"
    target.mkdir(parents=True, exist_ok=False)
    for path in files:
        rel = path.relative_to(minecraft_dir)
        dest = target / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.move(str(path), dest)
    atomic_write_text(target / "README.txt",
                      "Files moved aside by Farlands Launcher before a repair. Nothing here is deleted.\n"
                      + "".join(f"{p.relative_to(minecraft_dir)}\n" for p in files))
    return target


# --- install -----------------------------------------------------------------------


def install(
    version_id: str, minecraft_dir: Path, manifest: Manifest | None,
    on_progress: ProgressCallback, cancel: threading.Event,
    repair: bool = False, worker_cmd: list[str] | None = None, loader: Loader | None = None,
) -> list[str]:
    """Install (or repair) *version_id*. Returns verification notes (empty when clean).

    With *loader*, *version_id* is that mod loader's version; Minecraft itself comes first.
    """
    loader = loader or _unfinished_loader(version_id, minecraft_dir, repair)
    if loader and verify(loader.game_version, minecraft_dir, manifest):
        install(loader.game_version, minecraft_dir, manifest, on_progress, cancel, repair, worker_cmd)
    odd = unfamiliar_files(version_id, minecraft_dir, manifest)
    if odd and not repair:
        names = ", ".join(str(p.relative_to(minecraft_dir)) for p in odd)
        raise InstallError(
            f"{names} differs from Mojang's official file, so Farlands will not overwrite it. "
            "Use Repair to move it to .farlands/backups and restore the official file."
        )
    if odd:
        where = backup_files(minecraft_dir, odd, f"repair-{version_id}")
        on_progress(f"Moved modified files to {paths.display(where)}", 0, 0)

    marker = marker_path(minecraft_dir, version_id)
    atomic_write_text(marker, json.dumps({"version": version_id, "started": time.time(), "pid": os.getpid(),
                                          "loader": dataclasses.asdict(loader) if loader else None}))
    log_path = _farlands(minecraft_dir) / "logs" / f"install-{version_id}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    cmd = worker_cmd or [*install_worker_command(), version_id, str(minecraft_dir)]
    if loader:
        cmd = [*cmd, loader.id, loader.game_version, loader.version]
    error = _run_worker(cmd, log_path, on_progress, cancel)
    if error:
        raise InstallError(f"Installing {version_id} failed: {error}")
    on_progress("Checking the installed files", 0, 0)
    problems = verify(version_id, minecraft_dir, manifest)
    if problems:
        raise InstallError(f"Installed, but verification found problems: {problems[0]}")
    with contextlib.suppress(FileNotFoundError):
        marker.unlink()
    return []


def _unfinished_loader(version_id: str, minecraft_dir: Path, repair: bool) -> Loader | None:
    """The mod loader to install again: after an interruption, or to repair Forge.

    Forge and NeoForge create files on this computer that no server has, so only their
    installer can restore them. Fabric and Quilt are ordinary downloads.
    """
    marker = _read_json(marker_path(minecraft_dir, version_id)) or {}
    if isinstance(marker.get("loader"), dict):
        with contextlib.suppress(TypeError):
            loader = Loader(**marker["loader"])
            if loader.id in NAMES and loader.version_id == version_id:
                return loader
    if repair:
        local = inspect(minecraft_dir / "versions" / version_id)
        if local.kind in ("forge", "neoforge") and local.game_version and local.loader_version:
            loader = Loader(local.kind, local.game_version, local.loader_version)
            if loader.version_id == version_id:
                return loader
    return None


def _run_worker(cmd: list[str], log_path: Path, on_progress: ProgressCallback, cancel: threading.Event) -> str | None:
    with open(log_path, "a", encoding="utf-8") as errlog:
        errlog.write(f"--- {time.strftime('%Y-%m-%d %H:%M:%S')} {' '.join(cmd[-2:])}\n")
        errlog.flush()
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=errlog, text=True, bufsize=1,
                                creationflags=NO_WINDOW)
        # A thread reads the output, so that cancelling never waits for the next line.
        lines: queue.SimpleQueue[str | None] = queue.SimpleQueue()

        def read() -> None:
            for line in proc.stdout:
                lines.put(line)
            lines.put(None)

        threading.Thread(target=read, daemon=True).start()
        status, error, done = "Installing", None, False
        while True:
            if cancel.is_set():
                _stop(proc)
                raise InstallCancelled("Installation cancelled. Press Install to resume.")
            try:
                line = lines.get(timeout=0.2)
            except queue.Empty:
                continue
            if line is None:
                break
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if "status" in event:
                status = event["status"]
                on_progress(status, -1, -1)
            elif "progress" in event:
                on_progress(status, int(event["progress"]), int(event.get("max", 0)))
            elif "error" in event:
                error = event["error"]
            elif event.get("done"):
                done = True
        code = proc.wait()
    if error:
        return error
    if code != 0 or not done:
        return f"the installer stopped unexpectedly (exit code {code}); see {paths.display(log_path)}"
    return None


def _stop(proc: subprocess.Popen) -> None:
    import psutil

    children = []
    with contextlib.suppress(psutil.Error):  # Forge's installer runs as a Java program of its own
        children = psutil.Process(proc.pid).children(recursive=True)
    proc.terminate()
    for child in children:
        with contextlib.suppress(psutil.Error):
            child.kill()
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait()


# --- verify ------------------------------------------------------------------------


def merged_version(version_id: str, minecraft_dir: Path) -> dict[str, Any]:
    """The version JSON with ``inheritsFrom`` applied (as the launch uses it)."""
    from minecraft_launcher_lib._helper import inherit_json

    data = _read_json(minecraft_dir / "versions" / version_id / f"{version_id}.json")
    if data is None:
        raise InstallError(f"The version file for {version_id} is missing or unreadable.")
    if "inheritsFrom" in data:
        parent = data["inheritsFrom"]
        if not (minecraft_dir / "versions" / parent / f"{parent}.json").is_file():
            raise InstallError(f"{version_id} needs Minecraft {parent}, which is not installed.")
        data = inherit_json(data, str(minecraft_dir))
    return data


def _check(path: Path, size: int | None, sha1: str | None, deep: bool) -> str | None:
    if not path.is_file():
        return "missing"
    if size is not None and path.stat().st_size != size:
        return "wrong size"
    if deep and sha1 and sha1_of(path) != sha1:
        return "damaged"
    return None


def _check_generated(path: Path, deep: bool) -> str | None:
    """A JAR that Forge's installer made on this computer.

    Its checksum depends on the system's compression library: on Fedora (zlib-ng) the same
    contents give a different file than Forge expects. So look inside instead.
    """
    if not path.is_file():
        return "missing"
    try:
        with zipfile.ZipFile(path) as jar:
            return "damaged" if deep and jar.testzip() else None
    except (OSError, zipfile.BadZipFile, zlib.error):
        return "damaged"


def verify(version_id: str, minecraft_dir: Path, manifest: Manifest | None = None,
           deep: bool = False) -> list[str]:
    """Problems that would stop *version_id* from launching. Empty means it looks complete."""
    from minecraft_launcher_lib._helper import get_library_path, parse_rule_list

    try:
        data = merged_version(version_id, minecraft_dir)
    except InstallError as exc:
        return [str(exc)]
    problems: list[str] = []
    odd = unfamiliar_files(version_id, minecraft_dir, manifest)
    problems += [f"{p.relative_to(minecraft_dir)} differs from Mojang's official file." for p in odd]

    jar_id = data.get("jar") or data.get("id", version_id)
    client = data.get("downloads", {}).get("client") if isinstance(data.get("downloads"), dict) else None
    jar = minecraft_dir / "versions" / jar_id / f"{jar_id}.jar"
    if isinstance(client, dict):
        if (why := _check(jar, client.get("size"), client.get("sha1"), deep)) and jar not in odd:
            problems.append(f"The game JAR is {why}.")
    elif not jar.is_file() and not (minecraft_dir / "versions" / version_id / f"{version_id}.jar").is_file():
        problems.append("The game JAR is missing.")

    bad_libs = []
    for lib in data.get("libraries", []):
        if not isinstance(lib, dict) or ("rules" in lib and not parse_rule_list(lib["rules"], {})):
            continue
        downloads = lib.get("downloads", {})
        artifact = downloads.get("artifact")
        if isinstance(artifact, dict) and artifact.get("path") and not artifact.get("url"):
            why = _check_generated(minecraft_dir / "libraries" / artifact["path"], deep)
        elif isinstance(artifact, dict) and artifact.get("path"):
            why = _check(minecraft_dir / "libraries" / artifact["path"], artifact.get("size"), artifact.get("sha1"), deep)
        elif "downloads" not in lib and isinstance(lib.get("name"), str):
            why = None if Path(get_library_path(lib["name"], str(minecraft_dir))).is_file() else "missing"
        else:
            why = None
        natives = lib.get("natives", {})
        if not why and isinstance(natives, dict) and NATIVES_OS in natives:
            key = natives[NATIVES_OS].replace("${arch}", "64")
            native = downloads.get("classifiers", {}).get(key)
            if isinstance(native, dict) and native.get("path"):
                why = _check(minecraft_dir / "libraries" / native["path"], native.get("size"), native.get("sha1"), deep)
        if why:
            bad_libs.append(f"{lib.get('name', '?')} ({why})")
    if bad_libs:
        problems.append(f"{len(bad_libs)} librar{'y is' if len(bad_libs) == 1 else 'ies are'} not installed correctly, "
                        f"e.g. {bad_libs[0]}.")

    index_info = data.get("assetIndex")
    if isinstance(index_info, dict):
        index_path = minecraft_dir / "assets" / "indexes" / f"{data.get('assets', index_info.get('id'))}.json"
        if why := _check(index_path, None, index_info.get("sha1"), deep):
            problems.append(f"The asset index is {why}.")
        else:
            index = _read_json(index_path) or {}
            missing = sum(
                1 for obj in index.get("objects", {}).values()
                if isinstance(obj, dict) and _check(
                    minecraft_dir / "assets" / "objects" / obj["hash"][:2] / obj["hash"],
                    obj.get("size"), obj["hash"], deep)
            )
            if missing:
                problems.append(f"{missing} game asset{'s are' if missing != 1 else ' is'} missing or damaged.")
    return problems
