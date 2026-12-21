"""Official Java Edition release notes, from Mojang's launcher content feed.

The same feed the official launcher shows: an index of entries (1.13 and later, releases
and snapshots) and one JSON document per entry with the full notes as HTML. Both are
cached; nothing is ever made up or substituted with other news.
"""

from __future__ import annotations

import html
import json
import re
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Any

from farlands.services.network import new_session, request
from farlands.utils.filesystem import atomic_write_text
from farlands.utils.jsonfile import read_object

BASE_URL = "https://launchercontent.mojang.com/v2/"
INDEX_URL = BASE_URL + "javaPatchNotes.json"
NEWS_URL = "https://www.minecraft.net/en-us/articles"
_CONTENT_PATH = re.compile(r"^javaPatchNotes/[A-Za-z0-9._-]+\.json$")
_ENTRY_ID = re.compile(r"^[A-Za-z0-9._-]{1,80}$")


class ChangelogError(Exception):
    pass


@dataclass(frozen=True)
class Entry:
    id: str
    version: str
    title: str
    type: str
    date: str
    short_text: str
    content_path: str


@dataclass
class Notes:
    entry: Entry
    body_html: str  # already sanitised


def parse_index(data: Any) -> dict[str, Entry]:
    """Entries by version id. Invalid entries are skipped, never guessed."""
    if not isinstance(data, dict) or not isinstance(data.get("entries"), list):
        raise ChangelogError("The release notes index has an unknown format")
    out: dict[str, Entry] = {}
    for raw in data["entries"]:
        if not isinstance(raw, dict):
            continue
        version, entry_id, path = raw.get("version"), raw.get("id"), raw.get("contentPath")
        if not (isinstance(version, str) and isinstance(entry_id, str) and _ENTRY_ID.match(entry_id)
                and isinstance(path, str) and _CONTENT_PATH.match(path)):
            continue
        out.setdefault(version, Entry(
            entry_id, version, str(raw.get("title") or f"Minecraft: Java Edition {version}"),
            str(raw.get("type") or ""), str(raw.get("date") or ""), str(raw.get("shortText") or ""), path))
    if not out:
        raise ChangelogError("The release notes index is empty")
    return out


class _Sanitiser(HTMLParser):
    """Keeps a small set of formatting tags; links only to https; drops everything else."""

    ALLOWED = {"p", "h1", "h2", "h3", "h4", "ul", "ol", "li", "b", "strong", "i", "em", "code", "br", "a"}
    VOID = {"br"}
    DROP_CONTENT = {"script", "style", "iframe", "object", "noscript", "svg", "template"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag, attrs):
        if tag in self.DROP_CONTENT:
            self._skip += 1
        elif not self._skip and tag in self.ALLOWED:
            if tag == "a":
                href = dict(attrs).get("href") or ""
                if href.startswith("https://"):
                    self.out.append(f'<a href="{html.escape(href, quote=True)}">')
                else:
                    self.out.append("<a>")
            else:
                # Headings inside the notes are one level below the notice-board title.
                self.out.append(f"<{_shift(tag)}>")

    def handle_endtag(self, tag):
        if tag in self.DROP_CONTENT:
            self._skip = max(0, self._skip - 1)
        elif not self._skip and tag in self.ALLOWED and tag not in self.VOID:
            self.out.append(f"</{_shift(tag)}>")

    def handle_data(self, data):
        if not self._skip:
            self.out.append(html.escape(data, quote=False))


def _shift(tag: str) -> str:
    return {"h1": "h2", "h2": "h3", "h3": "h4"}.get(tag, tag)


def sanitise(body: str) -> str:
    parser = _Sanitiser()
    parser.feed(body)
    parser.close()
    return "".join(parser.out)


class ChangelogCache:
    def __init__(self, cache_dir: Path) -> None:
        self.dir = cache_dir / "patchnotes"
        self.index_path = self.dir / "index.json"
        self.meta_path = self.dir / "index.meta.json"

    # Never touches the network:
    def load_index(self) -> dict[str, Entry] | None:
        data = read_object(self.index_path, keep_corrupt=False)
        try:
            return parse_index(data) if data is not None else None
        except ChangelogError:
            return None

    def cached_notes(self, entry: Entry) -> Notes | None:
        data = read_object(self.dir / f"{entry.id}.json", keep_corrupt=False)
        if not data or not isinstance(data.get("body"), str):
            return None
        return Notes(entry, sanitise(data["body"]))

    # Network (call from a worker):
    def refresh_index(self, session: Any = None) -> tuple[dict[str, Entry], bool]:
        """(entries, changed). Raises NetworkError or ChangelogError."""
        meta = read_object(self.meta_path, keep_corrupt=False) or {}
        cached = self.load_index()
        headers = {}
        if cached is not None:
            if isinstance(meta.get("etag"), str):
                headers["If-None-Match"] = meta["etag"]
            if isinstance(meta.get("last_modified"), str):
                headers["If-Modified-Since"] = meta["last_modified"]
        resp = request(session or new_session(), "GET", INDEX_URL, headers=headers)
        if resp.status_code == 304 and cached is not None:
            return cached, False
        if resp.status_code != 200:
            raise ChangelogError(f"Mojang answered HTTP {resp.status_code}")
        try:
            data = resp.json()
        except ValueError:
            raise ChangelogError("Mojang sent unreadable release notes") from None
        entries = parse_index(data)
        atomic_write_text(self.index_path, json.dumps(data, separators=(",", ":")))
        atomic_write_text(self.meta_path, json.dumps({
            "etag": resp.headers.get("ETag"), "last_modified": resp.headers.get("Last-Modified"),
            "fetched_at": time.time()}, indent=2) + "\n")
        return entries, cached is None or set(cached) != set(entries)

    def fetch_notes(self, entry: Entry, session: Any = None) -> Notes:
        resp = request(session or new_session(), "GET", BASE_URL + entry.content_path)
        if resp.status_code != 200:
            raise ChangelogError(f"Mojang answered HTTP {resp.status_code}")
        try:
            data = resp.json()
        except ValueError:
            raise ChangelogError("Mojang sent unreadable release notes") from None
        if not isinstance(data, dict) or not isinstance(data.get("body"), str):
            raise ChangelogError("The release notes have an unknown format")
        atomic_write_text(self.dir / f"{entry.id}.json", json.dumps(data, separators=(",", ":")))
        return Notes(entry, sanitise(data["body"]))


def game_version_of(inst: Any) -> str:
    """The Minecraft version whose notes apply (a Fabric 1.21.1 install → 1.21.1)."""
    local = getattr(inst, "local", None)
    if local is not None and local.loader and local.game_version:
        return local.game_version
    return inst.version_id


FIRST_IN_FEED = "1.13"


def render(version: str, *, entries: dict[str, Entry] | None, notes: Notes | None,
           loading: bool = False, offline: bool = False, before_feed: bool = False) -> str:
    """Notice-board HTML. Everything shown comes from Mojang, or says it is missing."""
    v = html.escape(version)
    more = f'<p><a href="{NEWS_URL}">Official Minecraft news and articles on Minecraft.net</a></p>'
    if notes is not None:
        e = notes.entry
        date = html.escape(e.date[:10])
        kind = "Snapshot" if e.type == "snapshot" else "Release"
        return (f"<h1>{html.escape(e.title)}</h1>"
                f"<p style='color:#9a9a9a'>{kind} · {date} · official release notes from Mojang</p>"
                f"{notes.body_html}{more}")
    entry = entries.get(version) if entries else None
    if entry is not None:
        status = ("Loading the full notes…" if loading else
                  "The full notes could not be downloaded right now. They appear once Farlands is online."
                  if offline else "")
        return (f"<h1>{html.escape(entry.title)}</h1><p>{html.escape(entry.short_text)}</p>"
                f"<p style='color:#9a9a9a'>{status}</p>{more}")
    if entries is None:
        if loading:
            return f"<h1>Minecraft {v}</h1><p style='color:#9a9a9a'>Loading the official release notes…</p>"
        return (f"<h1>Minecraft {v}</h1><p>The official release notes have not been downloaded yet. "
                "They appear here once Farlands has been online.</p>")
    return render_without_notes(version, before_feed, "missing")


def render_without_notes(version: str, before_feed: bool, wiki_state: str) -> str:
    """No official notes. *wiki_state*: "loading", "offline" or "missing" (no wiki page)."""
    v = html.escape(version)
    more = f'<p><a href="{NEWS_URL}">Official Minecraft news and articles on Minecraft.net</a></p>'
    if before_feed:
        why = (f"No official release notes are available for {v}. Mojang's release notes start "
               f"with Java Edition {FIRST_IN_FEED}.")
    else:
        why = (f"Mojang has not published release notes for {v} (not every snapshot, "
               "pre-release or test version has them).")
    follow = {
        "loading": "Loading the community changelog from the Minecraft Wiki…",
        "offline": "Its community changelog from the Minecraft Wiki could not be downloaded right "
                   "now. It appears here once Farlands is online.",
        "missing": "The Minecraft Wiki has no changelog page for it either.",
    }[wiki_state]
    return f"<h1>Minecraft {v}</h1><p>{why}</p><p style='color:#9a9a9a'>{follow}</p>{more}"
