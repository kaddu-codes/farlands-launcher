"""Installation list for the main window: discovery and the manifest, in workers."""

from __future__ import annotations

import logging
import time
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from farlands.minecraft import discovery, installations
from farlands.minecraft.installations import Installation, InstallationStore
from farlands.minecraft.versions import Manifest, ManifestCache, ManifestError
from farlands.services.network import NetworkError
from farlands.services.workers import Worker, submit
from farlands.utils import paths

log = logging.getLogger(__name__)


class LibraryController(QObject):
    changed = Signal(list)  # list[Installation]
    status = Signal(str, bool)
    routine_status = Signal(str, bool)  # start-up chatter; may be ignored for something important

    def __init__(self, minecraft_dir: Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.minecraft_dir = minecraft_dir
        self.store = InstallationStore(paths.game_data_dir(minecraft_dir))
        self.local: list[discovery.LocalVersion] = []
        self.manifest: Manifest | None = None
        self.items: list[Installation] = []
        self.loaded = False
        self._generation = 0  # ignores results from a scan of a previous game directory

    @property
    def cache(self) -> ManifestCache:
        return ManifestCache(paths.game_data_dir(self.minecraft_dir) / "cache")

    # --- background ------------------------------------------------------------------

    def start(self) -> None:
        self._generation += 1
        generation = self._generation
        mc_dir = self.minecraft_dir
        cache = self.cache

        def scan(progress):
            progress("Looking for installed versions")
            store = InstallationStore(paths.game_data_dir(mc_dir)).load()
            return store, discovery.discover(mc_dir), cache.load()

        worker = Worker(scan, "discovery")
        worker.signals.progress.connect(lambda t: self.routine_status.emit(t, True))
        worker.signals.finished.connect(lambda r: self._on_scanned(generation, r))
        worker.signals.failed.connect(lambda e: self._on_failed("Could not read the installations", e))
        submit(worker)

    def rescan(self, minecraft_dir: Path) -> None:
        self.minecraft_dir = minecraft_dir
        self.start()

    def _on_scanned(self, generation: int, result) -> None:
        if generation != self._generation:
            return
        self.store, self.local, self.manifest = result
        self.loaded = True
        self._rebuild()
        count = sum(1 for v in self.local if v.downloaded)
        self.routine_status.emit(f"Found {count} installed version{'s' * (count != 1)}.", False)
        self._refresh_manifest(generation)

    def _refresh_manifest(self, generation: int) -> None:
        cache = self.cache
        worker = Worker(lambda progress: cache.refresh(), "manifest")
        worker.signals.finished.connect(lambda r: self._on_manifest(generation, r))
        worker.signals.failed.connect(lambda e: self._on_manifest_failed(generation, e))
        submit(worker)

    def _on_manifest(self, generation: int, result) -> None:
        if generation != self._generation:
            return
        self.manifest = result.manifest
        self._rebuild()
        if result.changed:
            self.routine_status.emit("Official version list updated.", False)

    def _on_manifest_failed(self, generation: int, exc: BaseException) -> None:
        if generation != self._generation:
            return
        if not isinstance(exc, (NetworkError, ManifestError)):
            log.error("Manifest refresh failed", exc_info=exc)
        if self.manifest is not None and self.manifest.fetched_at:
            when = time.strftime("%d %b %Y", time.localtime(self.manifest.fetched_at))
            self.routine_status.emit(f"Offline: using the version list from {when}.", False)
        else:
            self.routine_status.emit(
                "Offline: the official version list is unavailable. Installed versions are shown.",
                False,
            )

    def _on_failed(self, what: str, exc: BaseException) -> None:
        log.error(what, exc_info=exc)
        self.status.emit(f"{what}: {type(exc).__name__}", False)

    # --- user changes (small local writes) -------------------------------------------

    def _save(self) -> bool:
        try:
            self.store.save()
        except OSError as exc:
            self.status.emit(f"Could not save the installation list: {exc}", False)
            return False
        return True

    def _rebuild(self) -> None:
        self.items = installations.build(self.store, self.local, self.manifest)
        self.changed.emit(self.items)

    def find(self, key: str | None) -> Installation | None:
        return next((i for i in self.items if i.key == key), None)

    def add(self, version_id: str, name: str | None, game_dir: str | None, favourite: bool) -> str:
        record = self.store.add_custom(version_id, name, game_dir)
        record.favourite = favourite
        self._save()
        self._rebuild()
        return f"i:{record.id}"

    def update(self, inst: Installation, name: str | None, game_dir: str | None, favourite: bool) -> None:
        if inst.managed or name or game_dir or favourite or inst.record:
            record = self.store.record_for(inst)
            record.name = name or None
            record.game_dir = game_dir or None
            record.favourite = favourite
        self._save()
        self._rebuild()

    def mark_played(self, inst: Installation) -> None:
        self.store.record_for(inst).last_played = time.time()
        self._save()

    def remove(self, inst: Installation) -> None:
        self.store.remove_from_list(inst)
        self._save()
        self._rebuild()

    def unhide(self, version_id: str) -> None:
        """Make sure a version that is about to be installed will be in the list."""
        self.store.show_discovered(version_id)
        self._save()

    def show_version(self, version_id: str) -> str | None:
        """Key of the discovered installation for *version_id*, un-hiding it if needed."""
        if any(v.id == version_id for v in self.local):
            if self.find(f"v:{version_id}") is None:  # hidden, or metadata only
                self.store.show_discovered(version_id)
                self._save()
                self._rebuild()
            return f"v:{version_id}"
        return None
