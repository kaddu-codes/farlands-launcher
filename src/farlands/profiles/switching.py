"""Transactional profile switching.

Model
-----
* The *live* items in the game directory (``mods/``, ``config/``, ``options.txt``,
  ``servers.dat``) belong to the **active** profile; they are its truth while active.
* ``.farlands/profiles/<id>/`` holds each profile's saved copy plus ``profile.json``.
* ``.farlands/switching/state.json`` records the active profile.
* ``.farlands/switching/journal.json`` exists only while an operation runs. Each phase
  is written *after* the data it describes has been copied and verified, so recovery
  can always decide safely: before a verified copy exists it undoes (only copies were
  made), after it rolls forward.

Nothing is deleted unless an identical copy is kept elsewhere; anything else goes to
``.farlands/backups/``. Files are copied byte for byte, never parsed or rewritten.
"""

from __future__ import annotations

import contextlib
import json
import logging
import os
import time
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from farlands.profiles import tree
from farlands.utils.filesystem import atomic_write_text
from farlands.utils.system import exclusive_lock, rename

log = logging.getLogger(__name__)

# (name, is_directory). Directories are activated empty when a profile has none.
ITEMS: tuple[tuple[str, bool], ...] = (
    ("mods", True), ("config", True), ("options.txt", False), ("servers.dat", False),
)


class ProfileError(Exception):
    """A profile operation cannot proceed. The message is user-readable."""


class SimulatedCrash(BaseException):
    """Raised by tests at a crash point (BaseException: nothing may catch it)."""


@dataclass(frozen=True)
class Inheritance:
    """Where a new profile's initial files come from."""

    source: str | None  # profile id to copy from; None means Minecraft defaults
    options: bool = True
    servers: bool = True
    mods_and_config: bool = False


@dataclass
class RecoveryReport:
    action: str  # "none" | "undone" | "completed" | "needs-attention"
    message: str


class ProfileManager:
    def __init__(self, minecraft_dir: Path, crash_hook: Callable[[str], None] | None = None,
                 running: Callable[[Path], list] | None = None) -> None:
        self.mc = Path(minecraft_dir)
        self.root = self.mc / ".farlands"
        self.profiles = self.root / "profiles"
        self.switching = self.root / "switching"
        self.backups = self.root / "backups"
        self.journal_path = self.switching / "journal.json"
        self.state_path = self.switching / "state.json"
        self._crash = crash_hook or (lambda point: None)
        if running is None:
            from farlands.profiles.processes import minecraft_processes as running
        self._running = running

    def check_not_running(self) -> None:
        if procs := self._running(self.mc):
            raise ProfileError(
                f"Minecraft is running in this game directory (process {procs[0].pid}), so its mods, "
                "settings and server list cannot be switched now. Close Minecraft and try again.")

    # --- state -------------------------------------------------------------------------

    def _read(self, path: Path) -> dict[str, Any] | None:
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return None
        except (OSError, ValueError) as exc:
            raise ProfileError(f"{path.name} is unreadable ({exc}); profile switching is paused.") from None
        return data if isinstance(data, dict) else None

    @property
    def adopted(self) -> bool:
        return self.state_path.exists()

    @property
    def active(self) -> str | None:
        state = self._read(self.state_path) or {}
        return state.get("active") if isinstance(state.get("active"), str) else None

    def _set_active(self, profile_id: str | None) -> None:
        state = self._read(self.state_path) or {}
        state.update(active=profile_id, changed=time.time())
        atomic_write_text(self.state_path, json.dumps(state, indent=2) + "\n")

    def pending(self) -> bool:
        return self.journal_path.exists()

    def exists(self, profile_id: str) -> bool:
        return (self.profiles / profile_id / "profile.json").is_file()

    def profile_dir(self, profile_id: str) -> Path:
        if not profile_id or "/" in profile_id or profile_id.startswith("."):
            raise ProfileError(f"Invalid profile id: {profile_id!r}")
        return self.profiles / profile_id

    def info(self, profile_id: str) -> dict[str, Any]:
        return self._read(self.profile_dir(profile_id) / "profile.json") or {}

    def all_profiles(self) -> list[dict[str, Any]]:
        """Existing profiles with their profile.json data, sorted by name."""
        out = []
        if self.profiles.is_dir():
            for folder in self.profiles.iterdir():
                if (folder / "profile.json").is_file():
                    with contextlib.suppress(ProfileError):
                        out.append({**self.info(folder.name), "id": folder.name})
        return sorted(out, key=lambda p: str(p.get("name") or p["id"]).lower())

    def live_has_content(self) -> bool:
        return any(os.path.lexists(self.mc / name) for name, _ in ITEMS)

    @contextlib.contextmanager
    def _lock(self) -> Iterator[None]:
        """One switching operation at a time, also across Farlands processes."""
        self.switching.mkdir(parents=True, exist_ok=True)
        with open(self.switching / "lock", "w") as handle:
            held = exclusive_lock(handle)
            try:
                held.__enter__()
            except BlockingIOError:
                raise ProfileError("Another Farlands window is switching profiles right now.") from None
            try:
                yield
            finally:
                held.__exit__(None, None, None)

    def _journal(self, **entry: Any) -> None:
        current = self._read(self.journal_path) or {}
        current.update(entry, updated=time.time())
        atomic_write_text(self.journal_path, json.dumps(current, indent=2) + "\n")

    def _check_filesystem(self) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        if os.stat(self.mc).st_dev != os.stat(self.root).st_dev:
            raise ProfileError(".minecraft/.farlands is on a different filesystem; switching needs one filesystem.")

    def _content_source(self, profile_id: str) -> Path:
        """Where a profile's current files are: live if active, else its saved copy."""
        return self.mc if profile_id == self.active else self.profile_dir(profile_id)

    def has_modern_keys(self, profile_id: str) -> bool:
        """Whether its options.txt names keys the 1.13+ way (``key.keyboard.w``).

        Before the first adoption every profile's files are the live ones.
        """
        source = self._content_source(profile_id) if self.adopted else self.mc
        try:
            text = (source / "options.txt").read_text(encoding="utf-8", errors="replace")
        except OSError:
            return False
        return ":key.keyboard." in text or ":key.mouse." in text

    # --- adoption and creation ------------------------------------------------------------

    def adopt(self, owner: str | None, owner_meta: dict[str, Any] | None = None) -> Path | None:
        """First use: back up the unmanaged live files; *owner* becomes the active profile.

        With *owner* None the live files belong to no profile; they stay in the baseline
        backup and are moved to backups (never deleted) on the first switch.
        """
        if self.adopted:
            return None
        with self._lock():
            self._check_filesystem()
            baseline = None
            if self.live_has_content():
                baseline = self.backups / f"{time.strftime('%Y%m%d-%H%M%S')}-pre-farlands"
                for name, _ in ITEMS:
                    if os.path.lexists(self.mc / name):
                        tree.copy(self.mc / name, baseline / name)
                        if tree.manifest(baseline / name) != tree.manifest(self.mc / name):
                            raise ProfileError(f"The backup of {name} could not be verified; nothing was changed.")
                atomic_write_text(baseline / "README.txt",
                                  "Your files as they were before Farlands Launcher first managed profiles.\n"
                                  "Farlands never deletes this folder.\n")
            if owner is not None and not self.exists(owner):
                self._write_profile_json(self.profile_dir(owner), owner, owner_meta or {}, None)
            self._set_active(owner)
            return baseline

    def _write_profile_json(self, folder: Path, profile_id: str, meta: dict[str, Any],
                            inheritance: Inheritance | None) -> None:
        data = {"id": profile_id, "created": time.time(), **meta}
        if inheritance is not None:
            data["inherited_from"] = inheritance.source or "minecraft-defaults"
        folder.mkdir(parents=True, exist_ok=True)
        atomic_write_text(folder / "profile.json", json.dumps(data, indent=2) + "\n")

    def create(self, profile_id: str, meta: dict[str, Any], inheritance: Inheritance) -> None:
        """Create a new profile; its files are *copies*, independent afterwards."""
        target = self.profile_dir(profile_id)
        if target.exists():
            raise ProfileError(f"The profile {profile_id} already exists; it is never overwritten.")
        with self._lock():
            self._check_filesystem()
            staging = self.switching / f"new-{profile_id}-{os.getpid()}"
            if staging.exists():
                tree.remove(staging)
            staging.mkdir(parents=True)
            wanted = []
            if inheritance.source is not None and not self.exists(inheritance.source):
                tree.remove(staging)
                raise ProfileError(f"The profile {inheritance.source} to copy from does not exist.")
            if inheritance.source is not None:
                if inheritance.options:
                    wanted.append("options.txt")
                if inheritance.servers:
                    wanted.append("servers.dat")
                if inheritance.mods_and_config:
                    wanted += ["mods", "config"]
                source = self._content_source(inheritance.source)
                for name in wanted:
                    if os.path.lexists(source / name):
                        tree.copy(source / name, staging / name)
                        if tree.manifest(staging / name) != tree.manifest(source / name):
                            tree.remove(staging)
                            raise ProfileError(f"Copying {name} could not be verified; the profile was not created.")
            self._write_profile_json(staging, profile_id, meta, inheritance)
            target.parent.mkdir(parents=True, exist_ok=True)
            rename(staging, target)

    def backup(self, profile_id: str) -> Path:
        """A verified copy of a profile's current files in backups/ (never auto-deleted)."""
        if not self.exists(profile_id):
            raise ProfileError(f"The profile {profile_id} does not exist yet; play it once first.")
        if self.pending():
            raise ProfileError("An earlier profile operation did not finish; recover it first.")
        with self._lock():
            source = self._content_source(profile_id)
            if source == self.mc:
                self.check_not_running()  # live files may be changing while the game runs
            target = self.backups / f"{time.strftime('%Y%m%d-%H%M%S')}-profile-{profile_id}"
            n = 1
            while target.exists():
                n += 1
                target = target.with_name(f"{target.name.split('~')[0]}~{n}")
            partial = target.with_name(target.name + ".partial")
            for name, _ in ITEMS:
                if os.path.lexists(source / name):
                    tree.copy(source / name, partial / name)
                    if tree.manifest(partial / name) != tree.manifest(source / name):
                        raise ProfileError(f"The backup of {name} could not be verified. The incomplete "
                                           f"copy is kept in {partial.relative_to(self.mc)}.")
            partial.mkdir(parents=True, exist_ok=True)
            atomic_write_text(partial / "README.txt",
                              f"Backup of the Farlands profile {profile_id} "
                              f"({self.info(profile_id).get('name', profile_id)}), {time.ctime()}.\n"
                              "To use it again: play that installation once in Farlands, close "
                              "Minecraft, then copy these files into .minecraft (before playing "
                              "another installation).\n"
                              "Farlands never deletes this folder.\n")
            rename(partial, target)
            return target

    # --- switching --------------------------------------------------------------------------

    def activate(self, target: str) -> None:
        """Make *target* the active profile: save the current one, then swap the files."""
        if not self.exists(target):
            raise ProfileError(f"The profile {target} does not exist.")
        if not self.adopted:
            raise ProfileError("Profiles have not been set up yet.")
        if self.pending():
            raise ProfileError("An earlier profile operation did not finish; recover it first.")
        current = self.active
        if current == target:
            return
        self.check_not_running()
        with self._lock():
            self._check_filesystem()
            txn = self.switching / f"txn-{int(time.time() * 1000)}"
            txn.mkdir(parents=True)
            self._journal(op="switch", source=current, target=target, txn=txn.name, phase="begin")
            self._crash("begin")
            if current is not None:
                self._save(current, txn)
            self._stage_activation(target, txn)
            self._apply_activation(target, txn)
            self._finish_switch(current, target, txn)

    def save_active(self) -> None:
        """Save the live files back to the active profile (after Minecraft exits)."""
        current = self.active
        if current is None or self.pending():
            return
        with self._lock():
            self._check_filesystem()
            txn = self.switching / f"txn-{int(time.time() * 1000)}"
            txn.mkdir(parents=True)
            self._journal(op="save", source=current, target=current, txn=txn.name, phase="begin")
            self._save(current, txn)
            tree.remove(txn)
            self.journal_path.unlink()

    def _save(self, profile_id: str, txn: Path) -> None:
        new, old = txn / "save-new", txn / "save-old"
        dest = self.profile_dir(profile_id)
        new.mkdir()
        for name, _ in ITEMS:
            if os.path.lexists(self.mc / name):
                tree.copy(self.mc / name, new / name)
                self._crash(f"save-copy:{name}")
                if tree.manifest(new / name) != tree.manifest(self.mc / name):
                    raise ProfileError(f"Saving {name} could not be verified; nothing was changed.")
        if (dest / "profile.json").exists():
            tree.copy(dest / "profile.json", new / "profile.json")
        else:
            self._write_profile_json(new, profile_id, {}, None)
        self._journal(phase="save-staged")
        self._crash("save-staged")
        self._swap_saved(dest, new, old)
        self._journal(phase="saved")
        self._crash("saved")

    def _swap_saved(self, dest: Path, new: Path, old: Path) -> None:
        """profiles/<id> → save-old, save-new → profiles/<id>; each step a rename."""
        if new.exists():
            if dest.exists() and not old.exists():
                rename(dest, old)
                self._crash("save-swap-middle")
            if not dest.exists():
                rename(new, dest)

    def _stage_activation(self, target: str, txn: Path) -> None:
        stage = txn / "activate"
        stage.mkdir()
        source = self.profile_dir(target)
        for name, is_dir in ITEMS:
            if os.path.lexists(source / name):
                tree.copy(source / name, stage / name)
                if tree.manifest(stage / name) != tree.manifest(source / name):
                    raise ProfileError(f"Staging {name} could not be verified; nothing was changed.")
            elif is_dir:
                (stage / name).mkdir()  # e.g. a vanilla profile gets an empty mods/
        self._crash("activate-copied")
        self._journal(phase="activate-staged")
        self._crash("activate-staged")

    def _apply_activation(self, target: str, txn: Path) -> None:
        """Idempotent: safe to run again after a crash at any point inside it."""
        stage, displaced = txn / "activate", txn / "displaced"
        displaced.mkdir(exist_ok=True)
        expected = self._expected_live(target)
        for name, _ in ITEMS:
            live, staged = self.mc / name, stage / name
            # If the staged copy is still there, this item has not been moved in yet.
            # If not, it either was moved in already, or the target has no such file.
            pending = os.path.lexists(staged)
            unwanted = not pending and expected[name] is None
            if os.path.lexists(live) and (pending or unwanted):
                aside = displaced / name
                if os.path.lexists(aside):  # never overwrite; keep both
                    aside = displaced / f"{name}.extra-{time.time_ns()}"
                rename(live, aside)
                self._crash(f"activate-aside:{name}")
            if pending:
                rename(staged, live)
                self._crash(f"activate-in:{name}")
        for name, _ in ITEMS:
            if tree.manifest(self.mc / name) != expected[name]:
                raise ProfileError(f"After switching, {name} does not match the profile. "
                                   f"Your files are kept in {txn.relative_to(self.mc)}.")
        self._journal(phase="activated")
        self._crash("activated")

    def _expected_live(self, profile_id: str) -> dict[str, tree.Manifest | None]:
        source = self.profile_dir(profile_id)
        out = {}
        for name, is_dir in ITEMS:
            m = tree.manifest(source / name)
            out[name] = m if m is not None or not is_dir else {"": ("d",)}
        return out

    def _finish_switch(self, previous: str | None, target: str, txn: Path) -> None:
        self._set_active(target)
        self._crash("state-written")
        displaced = txn / "displaced"
        saved = self.profile_dir(previous) if previous else None
        keep = []
        if displaced.exists():
            for item in sorted(displaced.iterdir()):
                same = saved is not None and tree.manifest(item) == tree.manifest(saved / item.name)
                if not same and tree.manifest(item) not in (None, {"": ("d",)}):
                    keep.append(item)
        if keep:
            backup = self.backups / f"{time.strftime('%Y%m%d-%H%M%S')}-displaced"
            backup.mkdir(parents=True, exist_ok=True)
            for item in keep:
                rename(item, backup / item.name)
        tree.remove(txn)  # only copies or superseded snapshots remain here
        self.journal_path.unlink()

    # --- recovery -----------------------------------------------------------------------------

    def recover(self) -> RecoveryReport:
        """Finish or undo an operation interrupted by a crash (called at start-up)."""
        journal = self._read(self.journal_path)
        if journal is None:
            return RecoveryReport("none", "")
        with self._lock():
            txn = self.switching / str(journal.get("txn", ""))
            phase, op = journal.get("phase"), journal.get("op")
            source, target = journal.get("source"), journal.get("target")
            try:
                if phase == "begin":
                    # Only copies were made; the live files and profiles are untouched.
                    if txn.exists():
                        tree.remove(txn)
                    self.journal_path.unlink()
                    return RecoveryReport("undone", "An interrupted profile switch was undone. Nothing was changed.")
                if phase in ("save-staged", "saved"):
                    self._swap_saved(self.profile_dir(source), txn / "save-new", txn / "save-old")
                    tree.remove(txn)
                    self.journal_path.unlink()
                    if op == "save":
                        return RecoveryReport("completed", "Saving the profile was completed after an interruption.")
                    return RecoveryReport("undone", f"An interrupted switch was stopped safely. “{source}” was "
                                                    "saved and is still active. Press Play to switch again.")
                if phase in ("activate-staged", "activated"):
                    if phase == "activate-staged":
                        self._apply_activation(target, txn)
                    self._finish_switch(source, target, txn)
                    return RecoveryReport("completed", f"An interrupted switch to “{target}” was completed.")
            except ProfileError as exc:
                return RecoveryReport("needs-attention", str(exc))
            return RecoveryReport("needs-attention",
                                  f"Unknown switching state {phase!r}. Nothing was changed; files are in "
                                  f"{txn.relative_to(self.mc)}.")
