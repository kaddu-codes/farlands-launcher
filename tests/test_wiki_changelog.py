import json

from conftest import FakeResponse, wait_until

from farlands.minecraft import changelog, wiki_changelog as wiki
from farlands.services.network import NetworkError

PAGE = """<div class="mw-content-ltr mw-parser-output">
<table class="infobox notaninfobox"><tr><td>Release date July 8, 2011 Download server</td></tr></table>
<p><b>Beta 1.7.3</b> is a version of <a href="/w/Java_Edition_Beta">Java Edition Beta</a> released on July 8, 2011,<sup class="reference"><a href="#cite_note-1">[1]</a></sup> which fixes bugs.</p>
<div class="mw-heading mw-heading2"><h2 id="Fixes">Fixes</h2></div>
<p><b>9 bugs fixed</b></p>
<ul><li>Corrected a block duplication bug when using <a href="/w/Piston">pistons</a>.</li>
<li>Ice <span class="sprite-file"><img src="/images/ice.png"></span><span class="sprite-text">Ice</span> fixed.</li>
<li><a href="javascript:alert(1)">bad link</a> <script>alert(2)</script></li></ul>
<div class="mw-heading mw-heading2"><h2 id="Trivia">Trivia</h2></div>
<ul><li>Trivia that should not appear.</li></ul>
<div class="mw-heading mw-heading2"><h2 id="Gallery">Gallery</h2></div>
<ul class="gallery"><li class="gallerybox">Screenshot text</li></ul>
<div class="navbox hlist">Navigation box text</div>
</div>"""


class WikiSession:
    """Answers the two Minecraft Wiki API calls (query, then parse)."""

    def __init__(self, existing=("Java Edition Beta 1.7.3",), page=PAGE, fail=False):
        self.existing, self.page, self.fail, self.calls = existing, page, fail, []

    def request(self, method, url, **kw):
        if self.fail:
            raise NetworkError("offline")
        params = kw["params"]
        self.calls.append(params["action"])
        if params["action"] == "query":
            titles = params["titles"].split("|")
            pages = [{"title": t, **({} if t in self.existing else {"missing": True})} for t in titles]
            return FakeResponse(200, {"query": {"pages": pages}})
        return FakeResponse(200, {"parse": {"title": params["page"], "revid": 3917818, "text": self.page}})


def test_candidate_titles_cover_every_era():
    first = {v: wiki.candidate_titles(v)[0] for v in (
        "b1.7.3", "a1.2.6", "inf-20100618", "in-20100223", "c0.30_01c", "rd-132211", "1.12.2",
        "17w50a", "1.12.2-pre1", "1.21.1-rc1", "b1.8-pre1", "1.0")}
    assert first == {
        "b1.7.3": "Java Edition Beta 1.7.3", "a1.2.6": "Java Edition Alpha v1.2.6",
        "inf-20100618": "Java Edition Infdev 20100618", "in-20100223": "Java Edition Indev 20100223",
        "c0.30_01c": "Java Edition Classic 0.30_01c", "rd-132211": "Java Edition pre-Classic rd-132211",
        "1.12.2": "Java Edition 1.12.2", "17w50a": "Java Edition 17w50a",
        "1.12.2-pre1": "Java Edition 1.12.2 Pre-release 1", "1.21.1-rc1": "Java Edition 1.21.1 Release Candidate 1",
        "b1.8-pre1": "Java Edition Beta 1.8 Pre-release 1", "1.0": "Java Edition 1.0.0"}
    assert wiki.candidate_titles("1.0")[-1] == "Java Edition 1.0"  # always falls back to the plain name


def test_sanitise_keeps_changelog_only():
    out = wiki.sanitise(PAGE)
    assert "<h2>Fixes</h2>" in out and "9 bugs fixed" in out
    assert '<a href="https://minecraft.wiki/w/Piston">pistons</a>' in out
    assert "<li>Ice Ice fixed.</li>" in out  # icon dropped, the item name kept
    assert "<a>bad link</a>" in out  # unsafe link target removed, text kept
    for gone in ("Download server", "[1]", "Trivia", "Screenshot text", "Navigation box", "img",
                 "javascript", "script", "alert"):
        assert gone not in out, gone


def test_fetch_caches_and_handles_missing_pages(tmp_path):
    cache = wiki.WikiCache(tmp_path)
    assert cache.cached("b1.7.3") is None and cache.needs_refresh("b1.7.3")
    notes = cache.fetch("b1.7.3", WikiSession())
    assert notes.title == "Java Edition Beta 1.7.3" and notes.url == "https://minecraft.wiki/w/Java_Edition_Beta_1.7.3"
    assert cache.cached("b1.7.3").body_html == notes.body_html and not cache.needs_refresh("b1.7.3")
    s = WikiSession(existing=())
    assert cache.fetch("x-unknown", s) is None and s.calls == ["query"]
    assert cache.known_missing("x-unknown") and cache.cached("x-unknown") is None


def test_render_is_labelled_and_credited():
    notes = wiki.WikiNotes("b1.7.3", "Java Edition Beta 1.7.3", "<p>Fixes</p>", 1, 0)
    out = wiki.render("b1.7.3", notes)
    assert "not official release notes from Mojang" in out and "Community changelog" in out
    assert wiki.LICENCE_NAME in out and wiki.LICENCE_URL in out and notes.url in out
    assert "Shortened" in out  # the licence asks to say what was changed
    offline = changelog.render_without_notes("b1.7.3", True, "offline")
    assert "No official release notes are available for b1.7.3" in offline and "Minecraft Wiki" in offline


def test_notice_board_uses_wiki_without_official_notes(qapp, tmp_path, monkeypatch):
    from test_changelog import INDEX

    from farlands.ui.notice import NoticeController

    mc = tmp_path / ".minecraft"
    cache = changelog.ChangelogCache(mc / ".farlands" / "cache")
    cache.dir.mkdir(parents=True)
    cache.index_path.write_text(json.dumps(INDEX))
    session = WikiSession()
    monkeypatch.setattr(changelog, "request", lambda *a, **k: FakeResponse(304, None))
    monkeypatch.setattr(wiki, "new_session", lambda: session)
    board = NoticeController(mc)
    shown = []
    board.html_changed.connect(shown.append)
    board.start()
    assert wait_until(lambda: board.entries is not None and not board._index_loading)
    board.show("b1.7.3", "2011-07-08")
    assert "Loading the community changelog" in shown[-1]
    assert wait_until(lambda: "9 bugs fixed" in shown[-1])
    assert "not official release notes from Mojang" in shown[-1]
    # Official notes still win where Mojang has them.
    board.show("26.4.1", "2026-12-17")
    assert "Community changelog" not in shown[-1]
    # Offline with nothing cached: says so honestly.
    session.fail = True
    board.show("a1.2.6", "2010-12-03")
    assert wait_until(lambda: "could not be downloaded right now" in shown[-1])
    # The cached page is shown again without the network.
    board.show("b1.7.3", "2011-07-08")
    assert "9 bugs fixed" in shown[-1]
