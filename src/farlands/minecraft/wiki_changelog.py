"""Community changelogs from the Minecraft Wiki, for versions without official notes.

Mojang's release notes feed starts with 1.13. For older versions (and the few newer ones
without notes) Farlands shows the version's page from the Minecraft Wiki, always labelled
as community-written and credited under the wiki's licence (CC BY-NC-SA 3.0). Only the
changelog sections are kept; the result is cached on the user's computer.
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
from urllib.parse import quote

from farlands.services.network import new_session, request
from farlands.utils.filesystem import atomic_write_text
from farlands.utils.jsonfile import read_object

WIKI = "https://minecraft.wiki"
API = WIKI + "/api.php"
LICENCE_NAME = "CC BY-NC-SA 3.0"
LICENCE_URL = "https://creativecommons.org/licenses/by-nc-sa/3.0/"
SANITISER_VERSION = 1  # bump to re-fetch cached pages after changing what is kept
REFRESH_AFTER = 14 * 24 * 3600
MISSING_RETRY_AFTER = 3 * 24 * 3600


class WikiError(Exception):
    pass


@dataclass(frozen=True)
class WikiNotes:
    version: str
    title: str
    body_html: str  # sanitised
    revision: int | None
    fetched_at: float

    @property
    def url(self) -> str:
        return f"{WIKI}/w/{quote(self.title.replace(' ', '_'))}"


def candidate_titles(version: str) -> list[str]:
    """Likely page names, most specific first; the wiki's redirects cover the rest."""
    out: list[str] = []
    v = version
    if v.startswith("rd-"):
        out.append(f"Java Edition pre-Classic {v}")
    elif v.startswith("inf-"):
        out.append(f"Java Edition Infdev {v[4:]}")
    elif v.startswith("in-"):
        out.append(f"Java Edition Indev {v[3:]}")
    elif re.match(r"^c\d", v):
        out.append(f"Java Edition Classic {v[1:]}")
    elif re.match(r"^a\d", v):
        out.append(f"Java Edition Alpha v{v[1:]}")
    elif re.match(r"^b\d", v):
        pre = re.match(r"^b(.+?)-pre(\d*)$", v)
        if pre:
            base, n = pre.groups()
            if n:
                out.append(f"Java Edition Beta {base} Pre-release {n}")
            out.append(f"Java Edition Beta {base} Pre-release")
        out.append(f"Java Edition Beta {v[1:]}")
    else:
        pre = re.match(r"^(.+?)-pre(\d+)$", v)
        rc = re.match(r"^(.+?)-rc(\d+)$", v)
        if pre:
            out.append(f"Java Edition {pre.group(1)} Pre-release {pre.group(2)}")
        if rc:
            out.append(f"Java Edition {rc.group(1)} Release Candidate {rc.group(2)}")
        if re.match(r"^\d+\.\d+$", v):
            out.append(f"Java Edition {v}.0")
    out.append(f"Java Edition {v}")
    return list(dict.fromkeys(out))


class _WikiSanitiser(HTMLParser):
    """Keeps the intro and changelog sections as simple formatting; drops the rest."""

    ALLOWED = {"p", "h2", "h3", "h4", "ul", "ol", "li", "b", "strong", "i", "em", "code", "br", "a", "dl", "dd", "dt"}
    VOID = {"br", "img", "hr", "wbr", "input", "meta", "link", "source", "area", "col"}
    DROP_TAGS = {"table", "sup", "figure", "style", "script", "noscript", "svg", "audio", "video", "math"}
    DROP_CLASSES = ("navbox", "infobox", "msgbox", "gallery", "thumb", "mw-references", "reflist",
                    "references", "mw-editsection", "toc", "hatnote", "sprite-file", "iconbar", "nowrap mc-")
    STOP_SECTIONS = {"videos", "video", "trivia", "gallery", "galleries", "references", "navigation",
                     "see also", "external links", "notes", "screenshots"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.out: list[str] = []
        self._drop: list[str] = []  # stack of open tags inside a dropped subtree
        self._stopped = False
        self._heading: list[str] | None = None
        self._heading_start = 0

    def _dropping(self) -> bool:
        return bool(self._drop) or self._stopped

    def handle_starttag(self, tag, attrs):
        if tag in self.VOID:
            if tag == "br" and not self._dropping():
                self.out.append("<br>")
            return
        if self._drop:
            self._drop.append(tag)
            return
        if self._stopped:
            return
        classes = dict(attrs).get("class") or ""
        if tag in self.DROP_TAGS or any(c in classes for c in self.DROP_CLASSES):
            self._drop.append(tag)
            return
        if tag == "h2":
            self._heading, self._heading_start = [], len(self.out)
        if tag not in self.ALLOWED:
            return
        if tag == "a":
            href = dict(attrs).get("href") or ""
            if href.startswith("/w/"):
                href = WIKI + href
            self.out.append(f'<a href="{html.escape(href, quote=True)}">' if href.startswith("https://") else "<a>")
        else:
            self.out.append(f"<{tag}>")

    def handle_startendtag(self, tag, attrs):
        if tag == "br" and not self._dropping():
            self.out.append("<br>")

    def handle_endtag(self, tag):
        if tag in self.VOID:
            return
        if self._drop:
            self._drop.pop()
            return
        if self._stopped:
            return
        if tag == "h2" and self._heading is not None:
            name = " ".join("".join(self._heading).split()).lower()
            self._heading = None
            if name in self.STOP_SECTIONS:
                del self.out[self._heading_start:]
                self._stopped = True
                return
        if tag in self.ALLOWED:
            self.out.append(f"</{tag}>")

    def handle_data(self, data):
        if self._dropping():
            return
        if self._heading is not None:
            self._heading.append(data)
        self.out.append(html.escape(data, quote=False))


def sanitise(page_html: str) -> str:
    parser = _WikiSanitiser()
    parser.feed(page_html)
    parser.close()
    text = "".join(parser.out)
    text = re.sub(r"<(p|li|b|i|ul|h[234])>\s*</\1>", "", text)  # empty leftovers
    return re.sub(r"\n\s*\n+", "\n", text).strip()


class WikiCache:
    def __init__(self, cache_dir: Path) -> None:
        self.dir = cache_dir / "wikinotes"

    def _path(self, version: str) -> Path:
        safe = re.sub(r"[^A-Za-z0-9._-]", "_", version)[:100] or "_"
        return self.dir / f"{safe}.json"

    def _record(self, version: str) -> dict[str, Any] | None:
        data = read_object(self._path(version), keep_corrupt=False)
        if not data or data.get("version") != version or data.get("sanitiser") != SANITISER_VERSION:
            return None
        return data

    def cached(self, version: str) -> WikiNotes | None:
        data = self._record(version)
        if not data or data.get("missing") or not isinstance(data.get("html"), str):
            return None
        return WikiNotes(version, str(data.get("title", "")), data["html"], data.get("revision"),
                         float(data.get("fetched_at", 0)))

    def known_missing(self, version: str) -> bool:
        data = self._record(version)
        return bool(data and data.get("missing")
                    and time.time() - float(data.get("fetched_at", 0)) < MISSING_RETRY_AFTER)

    def needs_refresh(self, version: str) -> bool:
        data = self._record(version)
        if data is None:
            return True
        age = time.time() - float(data.get("fetched_at", 0))
        return age > (MISSING_RETRY_AFTER if data.get("missing") else REFRESH_AFTER)

    def fetch(self, version: str, session: Any = None) -> WikiNotes | None:
        """Download and cache the page; None if the wiki has no page for *version*."""
        session = session or new_session()
        titles = candidate_titles(version)
        resp = request(session, "GET", API, params={
            "action": "query", "titles": "|".join(titles), "redirects": 1,
            "format": "json", "formatversion": 2})
        query = _json(resp).get("query", {})
        normalized = {n.get("from"): n.get("to") for n in query.get("normalized", [])}
        redirects = {r.get("from"): r.get("to") for r in query.get("redirects", [])}
        existing = {p.get("title") for p in query.get("pages", []) if not p.get("missing") and not p.get("invalid")}
        page = None
        for title in titles:
            resolved = normalized.get(title, title)
            resolved = redirects.get(resolved, resolved)
            if resolved in existing:
                page = resolved
                break
        if page is None:
            self._write(version, {"missing": True})
            return None
        resp = request(session, "GET", API, params={
            "action": "parse", "page": page, "prop": "text|revid", "disableeditsection": 1,
            "disablelimitreport": 1, "disabletoc": 1, "format": "json", "formatversion": 2})
        parsed = _json(resp).get("parse")
        if not isinstance(parsed, dict) or not isinstance(parsed.get("text"), str):
            raise WikiError("The Minecraft Wiki sent an unexpected answer")
        body = sanitise(parsed["text"])
        notes = WikiNotes(version, str(parsed.get("title") or page), body,
                          parsed.get("revid") if isinstance(parsed.get("revid"), int) else None, time.time())
        self._write(version, {"title": notes.title, "html": body, "revision": notes.revision})
        return notes

    def _write(self, version: str, data: dict[str, Any]) -> None:
        record = {"version": version, "sanitiser": SANITISER_VERSION, "fetched_at": time.time(), **data}
        atomic_write_text(self._path(version), json.dumps(record, separators=(",", ":")))


def _json(resp: Any) -> dict[str, Any]:
    if resp.status_code != 200:
        raise WikiError(f"The Minecraft Wiki answered HTTP {resp.status_code}")
    try:
        data = resp.json()
    except ValueError:
        raise WikiError("The Minecraft Wiki sent an unreadable answer") from None
    if not isinstance(data, dict):
        raise WikiError("The Minecraft Wiki sent an unexpected answer")
    return data


def render(version: str, notes: WikiNotes) -> str:
    """Notice-board HTML, always labelled as community-written and credited."""
    title = html.escape(notes.title)
    return (f"<h1>{title}</h1>"
            "<p style='color:#e0c060'>Community changelog from the Minecraft Wiki, "
            "not official release notes from Mojang.</p>"
            f"{notes.body_html}"
            f"<p style='color:#9a9a9a'>From the Minecraft Wiki page "
            f"<a href=\"{html.escape(notes.url, quote=True)}\">{title}</a>, written by its "
            f"contributors and licensed under <a href=\"{LICENCE_URL}\">{LICENCE_NAME}</a>. "
            "Shortened to the changelog sections; formatting simplified.</p>")
