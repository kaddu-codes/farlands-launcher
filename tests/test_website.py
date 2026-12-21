"""The GitHub Pages site (docs/) must stay in step with the launcher."""

from pathlib import Path

from farlands import CONTACT_EMAIL, DISCLAIMER

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"


def test_artwork_copies_match_the_launcher():
    for name in ("dirt.png", "stone.png", "fl_launcher.png"):
        source = ROOT / "src" / "farlands" / "resources" / "textures" / name
        assert (DOCS / "assets" / name).read_bytes() == source.read_bytes(), (
            f"docs/assets/{name} is out of date: copy it from {source.relative_to(ROOT)}")


def test_page_has_required_statements():
    page = (DOCS / "index.html").read_text()
    assert page.count(DISCLAIMER) >= 2  # top banner and footer
    assert CONTACT_EMAIL in page and "responsible" in page
    for anchor in ('id="privacy"', 'id="sign-in"', 'id="contact"'):
        assert anchor in page
    assert (DOCS / ".nojekyll").exists()
