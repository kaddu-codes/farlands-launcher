"""Child process that installs one version with minecraft-launcher-lib.

    python -m farlands.minecraft.install_worker <version-id> <minecraft-dir> [<loader> <game-version> <loader-version>]

Runs in its own process so the launcher can cancel it at any moment and so the
library's network calls get timeouts. Prints one JSON object per line on stdout:
``{"status": ...}``, ``{"progress": n, "max": m}``, ``{"done": true}`` or ``{"error": ...}``.
"""

from __future__ import annotations

import json
import sys
import threading
import time
from pathlib import Path

from farlands.minecraft.loaders import Loader
from farlands.utils.filesystem import atomic_write_bytes, atomic_write_text
from farlands.utils.system import rename

_lock = threading.Lock()
_last_progress = 0.0


def emit(**event) -> None:
    with _lock:
        sys.stdout.write(json.dumps(event) + "\n")
        sys.stdout.flush()


def _patch_requests(timeout=(10.0, 30.0), waits=(1.0, 3.0, 6.0)) -> None:
    """Give the library's downloads a timeout, and try again when a server does not answer."""
    import requests.sessions

    original = requests.sessions.Session.request

    def request(self, method, url, **kwargs):
        kwargs.setdefault("timeout", timeout)
        for wait in waits:
            try:
                return original(self, method, url, **kwargs)
            except (requests.ConnectionError, requests.Timeout):
                time.sleep(wait)
        return original(self, method, url, **kwargs)

    requests.sessions.Session.request = request


def _patch_downloads(*modules, attempts: int = 3) -> None:
    """Download each file once at a time, and again if it arrives damaged.

    Some versions (Beta 1.7.3, 1.16.5) list a library twice. minecraft-launcher-lib 8.0
    then downloads it twice at the same moment, into the same file.
    """
    import collections

    import requests
    import urllib3
    from minecraft_launcher_lib.exceptions import InvalidChecksum

    locks: collections.defaultdict[str, threading.Lock] = collections.defaultdict(threading.Lock)
    guard = threading.Lock()

    def one_at_a_time(original, path_index: int):
        def call(*args, **kwargs):
            with guard:
                lock = locks[str(args[path_index])]
            with lock:
                for attempt in range(1, attempts + 1):
                    try:
                        return original(*args, **kwargs)
                    except (InvalidChecksum, requests.RequestException, urllib3.exceptions.HTTPError):
                        if attempt == attempts:
                            raise
        return call

    for module in modules:
        module.download_file = one_at_a_time(module.download_file, 1)  # url, path, ...
        if hasattr(module, "extract_natives_file"):
            module.extract_natives_file = one_at_a_time(module.extract_natives_file, 0)  # jar, ...


def _reuse_existing_runtimes(minecraft_dir: Path) -> None:
    """Never reinstall (and so rewrite the metadata of) a runtime that already exists."""
    import minecraft_launcher_lib.install as mll_install

    from farlands.minecraft.java import mojang_runtime

    original = mll_install.install_jvm_runtime

    def install_jvm_runtime(component, path, callback=None):
        if mojang_runtime(Path(path), component):
            emit(status=f"Using the installed Java runtime ({component})")
            return
        emit(status=f"Downloading Mojang's Java runtime ({component})")
        return original(component, path, callback=callback)

    mll_install.install_jvm_runtime = install_jvm_runtime


def _provide_loader_jar(version_id: str, minecraft_dir: Path, mll_install, callback) -> None:
    """A mod-loader version launches with its own JAR, a copy of its parent's.

    minecraft-launcher-lib 8.0 tries to make that copy but swaps source and target
    (and then fails). Install the parent first and make the copy ourselves; this only
    ever creates the missing file, never overwrites one.
    """
    import shutil

    own = minecraft_dir / "versions" / version_id / f"{version_id}.jar"
    try:
        data = json.loads((minecraft_dir / "versions" / version_id / f"{version_id}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return
    parent = data.get("inheritsFrom")
    if not isinstance(parent, str) or "jar" in data or own.exists():
        return
    mll_install.install_minecraft_version(parent, minecraft_dir, callback=callback)
    source = minecraft_dir / "versions" / parent / f"{parent}.jar"
    if source.is_file():
        emit(status=f"Copying the {parent} game JAR for {version_id}")
        tmp = own.with_name(own.name + ".farlands-tmp")
        shutil.copyfile(source, tmp)
        rename(tmp, own)


def _install_loader(loader, minecraft_dir: Path, mll_install, callback) -> None:
    if loader.id in ("fabric", "quilt"):
        _write_loader_profile(loader, minecraft_dir)
        return  # from here on it is a version like any other
    from minecraft_launcher_lib.mod_loader import _forge, _neoforge

    from farlands.minecraft import java

    mll_install.install_minecraft_version(loader.game_version, minecraft_dir, callback=callback)
    choice = java.select(java.requirement(loader.game_version, minecraft_dir), minecraft_dir)
    if choice.java is None:
        raise RuntimeError("Java could not be installed")
    emit(status=f"Running the {loader.name} installer (this can take a few minutes)")
    emit(progress=0, max=0)
    quiet = {key: value for key, value in callback.items() if key == "setStatus"}
    if loader.id == "forge":
        original = _forge.install_minecraft_version

        def install_forge_files(version_id, path, callback=None):
            _provide_loader_jar(version_id, Path(path), mll_install, callback)
            original(version_id, path, callback=callback)

        _forge.install_minecraft_version = install_forge_files
        _forge.Forge().install(loader.game_version, str(minecraft_dir), callback, choice.java.path, loader.version)
        return
    # NeoForge's installer adds an entry to the official launcher's list; keep that as it was.
    profiles = minecraft_dir / "launcher_profiles.json"
    before = profiles.read_bytes() if profiles.is_file() else None
    try:
        _neoforge.Neoforge().install(loader.game_version, str(minecraft_dir), quiet, choice.java.path, loader.version)
    finally:
        if before is None:
            profiles.unlink(missing_ok=True)
        elif profiles.read_bytes() != before:
            atomic_write_bytes(profiles, before)


def _write_loader_profile(loader, minecraft_dir: Path) -> None:
    """Fabric and Quilt publish a finished version file, so their installer is not needed."""
    import requests

    from farlands.minecraft.loaders import META

    target = minecraft_dir / "versions" / loader.version_id / f"{loader.version_id}.json"
    if target.is_file():
        return
    emit(status=f"Downloading {loader.name} {loader.version}")
    response = requests.get(f"{META[loader.id]}/{loader.game_version}/{loader.version}/profile/json")
    response.raise_for_status()
    data = response.json()
    if data.get("id") != loader.version_id or data.get("inheritsFrom") != loader.game_version:
        raise RuntimeError(f"{loader.name} sent an unexpected version file")
    atomic_write_text(target, json.dumps(data, indent=2) + "\n")


def _explain(exc: Exception) -> str:
    import subprocess

    if isinstance(exc, subprocess.CalledProcessError):
        output = b"\n".join(part for part in (exc.stdout, exc.stderr) if part).decode("utf-8", "replace")
        print(output, file=sys.stderr, flush=True)  # goes to the installation log
        lines = [line.strip() for line in output.splitlines() if line.strip()]
        return "the mod loader's installer failed" + (f": {lines[-1][:200]}" if lines else "")
    return f"{type(exc).__name__}: {exc}"


def main(argv: list[str]) -> int:
    version_id, minecraft_dir = argv[0], Path(argv[1]).absolute()  # Forge's installer runs elsewhere
    loader = Loader(*argv[2:5]) if len(argv) == 5 else None
    _patch_requests()
    import minecraft_launcher_lib.runtime as mll_runtime

    _reuse_existing_runtimes(minecraft_dir)
    import minecraft_launcher_lib.install as mll_install

    modules = [mll_install, mll_runtime]
    if loader:
        from minecraft_launcher_lib.mod_loader import _forge, _neoforge

        modules += [_forge, _neoforge]
    _patch_downloads(*modules)
    state = {"max": 0}

    def set_max(value):
        state["max"] = int(value)
        emit(progress=0, max=state["max"])

    def set_progress(value):
        global _last_progress
        now = time.monotonic()
        if now - _last_progress >= 0.1 or int(value) >= state["max"]:
            _last_progress = now
            emit(progress=int(value), max=state["max"])

    callback = {"setStatus": lambda text: emit(status=str(text)),
                "setProgress": set_progress, "setMax": set_max}
    try:
        if loader:
            _install_loader(loader, minecraft_dir, mll_install, callback)
        _provide_loader_jar(version_id, minecraft_dir, mll_install, callback)
        mll_install.install_minecraft_version(version_id, minecraft_dir, callback=callback)
    except Exception as exc:  # reported to the parent, which shows it
        emit(error=_explain(exc))
        return 1
    emit(done=True)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
