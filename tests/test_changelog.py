import json

import pytest
from conftest import FakeResponse, FakeSession, wait_until

from farlands.minecraft import changelog
from farlands.services.network import NetworkError

INDEX = {"version": 1, "entries": [
    {"title": "Minecraft: Java Edition 26.4.1", "version": "26.4.1", "type": "release", "id": "26-4-1",
     "contentPath": "javaPatchNotes/26-4-1.json", "date": "2026-12-17T14:36:40.000Z", "shortText": "Drier caves."},
    {"title": "Snapshot 26w51a", "version": "26w51a", "type": "snapshot", "id": "26w51a",
     "contentPath": "javaPatchNotes/26w51a.json", "date": "2026-12-16T00:00:00Z", "shortText": "x"},
    {"title": "Evil", "version": "9.9", "id": "evil", "contentPath": "../../etc/passwd"},
    {"title": "Evil 2", "version": "9.8", "id": "../x", "contentPath": "javaPatchNotes/x.json"},
]}
BODY = {"title": "Minecraft: Java Edition 26.4.1", "body": (
    "<p>Hello<h1>Changes</h1><ul><li>Fixed <b>crashes</b><li><a href=https://bugs.mojang.com/browse/MC-1 "
    "rel=x target=_blank>MC-1</a></ul><script>alert(1)</script><img src=x onerror=alert(2)>"
    "<a href='javascript:alert(3)'>bad</a><p style='x'>&lt;tag&gt;</p>")}

URL = changelog.INDEX_URL
NOTES_URL = changelog.BASE_URL + "javaPatchNotes/26-4-1.json"


def test_index_parsing_rejects_unsafe_paths():
    entries = changelog.parse_index(INDEX)
    assert set(entries) == {"26.4.1", "26w51a"}
    with pytest.raises(changelog.ChangelogError):
        changelog.parse_index({"entries": []})


def test_sanitiser_keeps_formatting_and_drops_everything_active():
    out = changelog.sanitise(BODY["body"])
    assert "<h2>Changes</h2>" in out and "<b>crashes</b>" in out
    assert '<a href="https://bugs.mojang.com/browse/MC-1">MC-1</a>' in out
    for bad in ("script", "alert", "img", "onerror", "javascript", "target", "style"):
        assert bad not in out, bad
    assert "&lt;tag&gt;" in out


def test_refresh_caches_and_revalidates(tmp_path):
    cache = changelog.ChangelogCache(tmp_path)
    s = FakeSession({URL: FakeResponse(200, INDEX, headers={"ETag": '"v1"'})})
    entries, changed = cache.refresh_index(s)
    assert changed and "26.4.1" in entries and cache.load_index().keys() == entries.keys()
    s2 = FakeSession({URL: FakeResponse(304, None)})
    _, changed = cache.refresh_index(s2)
    assert not changed and s2.calls[0][2]["headers"]["If-None-Match"] == '"v1"'
    entry = entries["26.4.1"]
    assert cache.cached_notes(entry) is None
    notes = cache.fetch_notes(entry, FakeSession({NOTES_URL: FakeResponse(200, BODY)}))
    assert "Fixed" in notes.body_html and cache.cached_notes(entry).body_html == notes.body_html


def test_render_never_invents_notes():
    entries = changelog.parse_index(INDEX)
    old = changelog.render("b1.7.3", entries=entries, notes=None, before_feed=True)
    assert "No official release notes are available for b1.7.3" in old and "1.13" in old
    missing = changelog.render("26.4-rc1", entries=entries, notes=None)
    assert "has not published release notes" in missing
    nothing = changelog.render("26.4.1", entries=None, notes=None)
    assert "not been downloaded yet" in nothing
    short = changelog.render("26.4.1", entries=entries, notes=None, offline=True)
    assert "Drier caves." in short and "could not be downloaded" in short
    full = changelog.render("26.4.1", entries=entries, notes=changelog.Notes(entries["26.4.1"], "<p>Body</p>"))
    assert "Release · 2026-12-17 · official release notes from Mojang" in full and changelog.NEWS_URL in full


def test_game_version_for_loaders():
    class L:
        loader, game_version = "fabric", "1.21.1"

    class I:
        version_id, local = "fabric-loader-0.17.3-1.21.1", L()

    assert changelog.game_version_of(I()) == "1.21.1"


def test_notice_board_shows_cache_offline(qapp, tmp_path, monkeypatch):
    from farlands.ui.notice import NoticeController

    mc = tmp_path / ".minecraft"
    cache = changelog.ChangelogCache(mc / ".farlands" / "cache")
    cache.dir.mkdir(parents=True)
    (cache.index_path).write_text(json.dumps(INDEX))
    (cache.dir / "26-4-1.json").write_text(json.dumps(BODY))

    def offline(*a, **k):
        raise NetworkError("offline")

    monkeypatch.setattr(changelog, "request", offline)
    board = NoticeController(mc)
    shown = []
    board.html_changed.connect(shown.append)
    board.show("26.4.1", "2026-12-17")
    board.start()
    assert wait_until(lambda: board.offline and shown and "Fixed" in shown[-1])
    board.show("26w51a", "2026-12-16")
    assert "could not be downloaded" in shown[-1]
    board.show("b1.7.3", "2011-07-08")
    assert "No official release notes" in shown[-1]
