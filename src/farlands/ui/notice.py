"""The notice board: official release notes for the selected installation.

Cached notes are shown at once; the index and missing notes load in workers, so the
notice board never delays start-up or blocks the window.
"""

from __future__ import annotations

import logging
from pathlib import Path

from PySide6.QtCore import QObject, Signal

from farlands.minecraft import changelog, wiki_changelog
from farlands.services.workers import Worker, submit
from farlands.utils import paths

log = logging.getLogger(__name__)

# Java Edition 1.13 came out on 2018-07-18; the official feed starts there.
FEED_START = "2018-07-18"


class NoticeController(QObject):
    html_changed = Signal(str)

    def __init__(self, minecraft_dir: Path, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.set_directory(minecraft_dir)
        self.entries: dict[str, changelog.Entry] | None = None
        self.offline = False
        self._index_loading = False
        self._fetching: set[str] = set()
        self._failed: set[str] = set()  # entry ids whose notes could not be downloaded
        self._pending_cached: dict | None = None
        self._version: str | None = None
        self._before_feed = False

    def set_directory(self, minecraft_dir: Path) -> None:
        cache_dir = paths.game_data_dir(minecraft_dir) / "cache"
        self.cache = changelog.ChangelogCache(cache_dir)
        self.wiki = wiki_changelog.WikiCache(cache_dir)
        self._wiki_fetching: set[str] = set()
        self._wiki_failed: set[str] = set()

    def start(self) -> None:
        """Load the cached index, then revalidate it online (both in a worker)."""
        if self._index_loading:
            return
        self._index_loading = True
        self._failed.clear()  # retry notes that failed earlier
        self._wiki_failed.clear()
        cache = self.cache

        def job(progress):
            cached = cache.load_index()
            if cached is not None:
                progress("cached")
                self._pending_cached = cached
            try:
                entries, _changed = cache.refresh_index()
                return entries, False
            except Exception as exc:  # offline or Mojang unavailable: keep the cache
                log.info("Release notes not refreshed: %s", exc)
                return cached, True

        worker = Worker(job, "changelog-index")
        worker.signals.progress.connect(lambda _t: self._index_ready(self._pending_cached, None))
        worker.signals.finished.connect(lambda r: self._index_ready(*r))
        worker.signals.failed.connect(lambda exc: self._index_ready(None, True))
        submit(worker)

    def _index_ready(self, entries, offline: bool | None) -> None:
        if entries is not None:
            self.entries = entries
        if offline is not None:
            self._index_loading = False
            self.offline = offline
        self._render()

    def show(self, version: str | None, release_time: str | None = None) -> None:
        self._version = version
        self._before_feed = bool(release_time) and release_time[:10] < FEED_START
        self._render()

    def _render(self) -> None:
        version = self._version
        if version is None:
            self.html_changed.emit("<h1>Notice board</h1><p>Choose an installation to see its "
                                   "official release notes here.</p>")
            return
        entry = self.entries.get(version) if self.entries else None
        if entry is None and (self.entries is not None or self._before_feed):
            self._render_wiki(version)  # no official notes: the community changelog
            return
        notes = self.cache.cached_notes(entry) if entry is not None else None
        loading = False
        unavailable = self.offline or (entry is not None and entry.id in self._failed)
        if entry is not None and notes is None and not unavailable:
            loading = True
            self._fetch(entry)
        elif self.entries is None:
            loading = self._index_loading
        self.html_changed.emit(changelog.render(
            version, entries=self.entries, notes=notes, loading=loading,
            offline=unavailable, before_feed=self._before_feed))

    def _render_wiki(self, version: str) -> None:
        cached = self.wiki.cached(version)
        unavailable = self.offline or version in self._wiki_failed
        if cached is not None:
            self.html_changed.emit(wiki_changelog.render(version, cached))
            if not unavailable and self.wiki.needs_refresh(version):
                self._fetch_wiki(version)  # quietly, the cached page stays on screen
            return
        if self.wiki.known_missing(version):
            state = "missing"
        elif unavailable:
            state = "offline"
        else:
            state = "loading"
            self._fetch_wiki(version)
        self.html_changed.emit(changelog.render_without_notes(version, self._before_feed, state))

    def _fetch_wiki(self, version: str) -> None:
        if version in self._wiki_fetching:
            return
        self._wiki_fetching.add(version)
        wiki = self.wiki
        worker = Worker(lambda progress: wiki.fetch(version), "wiki-changelog")

        def done(failed: bool) -> None:
            self._wiki_fetching.discard(version)
            if failed:
                self._wiki_failed.add(version)
            if self._version == version:
                self._render()

        worker.signals.finished.connect(lambda _r: done(False))
        worker.signals.failed.connect(lambda exc: done(True))
        submit(worker)

    def _fetch(self, entry: changelog.Entry) -> None:
        if entry.id in self._fetching:
            return
        self._fetching.add(entry.id)
        cache = self.cache
        worker = Worker(lambda progress: cache.fetch_notes(entry), "changelog-notes")

        def done(_result=None, failed=False):
            self._fetching.discard(entry.id)
            if failed:
                self._failed.add(entry.id)
            if self._version == entry.version:
                self._render()

        worker.signals.finished.connect(lambda r: done(r))
        worker.signals.failed.connect(lambda exc: done(failed=True))
        submit(worker)
