
from pathlib import Path

import pytest
from conftest import wait_until

from farlands import config
from farlands.auth import flow, minecraft, token_store
from farlands.services.network import NetworkError
from farlands.ui.account import AccountState
from farlands.ui.main_window import MainWindow
from farlands.ui.settings_dialog import SettingsDialog


@pytest.fixture
def window(qapp, no_network):
    w = MainWindow(config.Settings())
    yield w
    w.close()
    w.deleteLater()


def test_window_builds_without_network_and_is_honest(window, no_network):
    window.show()
    assert window.isVisible()
    assert no_network == []
    assert not window.play_button.isEnabled() and "Choose an installation" in window.play_button.toolTip()
    assert not window.skin_button.isEnabled()
    assert not window.version_combo.isEnabled() and window.version_combo.count() == 0
    assert "SAMPLE" not in window.notice_text.toPlainText()
    assert window.account_name.text() == "Not signed in"
    assert window.sign_in_button.text() == "Sign in"


def test_sample_data_is_labelled(qapp, monkeypatch, no_network):
    monkeypatch.setenv("FARLANDS_SAMPLE_DATA", "1")
    w = MainWindow(config.Settings())
    items = [w.version_combo.itemText(i) for i in range(w.version_combo.count())]
    assert items and all(t.startswith("SAMPLE") for t in items)
    assert "SAMPLE" in w.notice_text.toPlainText()
    assert not w.play_button.isEnabled()
    w.close()


def test_background_start_with_nothing_stored(window):
    window.show()
    window.start_background_jobs()
    assert wait_until(lambda: window.account.state is AccountState.SIGNED_OUT)
    assert window.sign_in_button.isEnabled()


def test_offline_with_saved_account(qapp, no_network, monkeypatch):
    token_store.save_refresh_token("stored-refresh-token")
    w = MainWindow(config.Settings(account_name="Steve", account_uuid="u"))
    assert w.account_name.text() == "Steve"  # cached, before any background work
    w.show()
    w.start_background_jobs()
    assert wait_until(lambda: w.account.state is AccountState.OFFLINE)
    assert w.account_name.text() == "Steve"
    assert "Offline" in w.account_detail.text()
    assert token_store.load_refresh_token() == "stored-refresh-token"  # not discarded
    w.close()


def test_sign_in_awaiting_approval(window, monkeypatch):
    monkeypatch.setattr(flow, "sign_in", lambda **kw: flow.SignInResult(xbox_ok=True, stored_in_keyring=True, blocked_reason="x"))
    window.show()
    window.sign_in_button.click()
    assert wait_until(lambda: window.account.state is AccountState.AWAITING_APPROVAL)
    assert window.sign_in_button.text() == "Sign out"
    assert "Mojang" in window.account_detail.text()
    assert window.settings.account_name is None  # nothing cached without a profile


def test_sign_in_success_caches_profile_then_sign_out(window, monkeypatch):
    profile = minecraft.Profile("069a79f444e94726a5befca90e38aaf5", "Notch")
    monkeypatch.setattr(flow, "sign_in", lambda **kw: flow.SignInResult(xbox_ok=True, profile=profile, stored_in_keyring=True))
    window.show()
    window.sign_in_button.click()
    assert wait_until(lambda: window.account.state is AccountState.SIGNED_IN)
    assert window.account_name.text() == "Notch"
    assert config.load().account_name == "Notch"
    window.sign_in_button.click()  # Sign out
    assert wait_until(lambda: window.account.state is AccountState.SIGNED_OUT)
    assert config.load().account_name is None


def test_sign_in_cancel(window):
    """Real sign_in up to the browser step (local loopback only), then Cancel."""
    opened = []
    window.account.open_url.connect(opened.append)
    window.show()
    window.sign_in_button.click()
    assert wait_until(lambda: opened)  # browser asked to open the Microsoft URL
    assert opened[0].startswith("https://login.microsoftonline.com/")
    assert window.sign_in_button.text() == "Cancel"
    window.sign_in_button.click()
    assert wait_until(lambda: window.account.state is AccountState.SIGNED_OUT)
    assert "cancelled" in window.status_label.text().lower()


def test_network_error_without_account(window, monkeypatch):
    def resume(on_step):
        raise NetworkError("Could not reach login.microsoftonline.com")

    monkeypatch.setattr(flow, "resume", resume)
    window.start_background_jobs()
    assert wait_until(lambda: window.account.state is AccountState.OFFLINE)
    assert window.account_name.text() == "Not signed in"


def test_geometry_remembered(qapp, no_network):
    s = config.Settings()
    w = MainWindow(s)
    w.resize(760, 500)  # must fit the 800×600 offscreen screen
    w.show()
    w.close()
    assert config.load().window_geometry
    w2 = MainWindow(config.load())
    assert (w2.width(), w2.height()) == (max(760, w2.minimumWidth()), 500)  # fonts differ
    w2.close()


def test_settings_dialog_apply(qapp):
    s = config.Settings(game_dir="/old")
    d = SettingsDialog(s)
    d._use_default()
    d.remember_window.setChecked(False)
    d.apply()
    assert s.game_dir is None and s.remember_window is False
    assert "(default)" in d.game_dir_edit.text()


def test_artwork_loads_and_is_licensed(qapp):
    from farlands.ui import textures

    for name in ("dirt", "stone"):
        tile = textures.tile(name)
        assert not tile.isNull() and tile.width() == 48  # 16 px × 3, sharp pixels
    logo = textures.logo(2.0)
    assert not logo.isNull() and logo.height() == 112 and logo.devicePixelRatio() == 2.0
    licence = (textures.RESOURCES / "LICENSE-assets").read_text()
    assert "CC BY 4.0" in licence and "fl_launcher.png" in licence


def test_sidebar_shows_game_dir_and_links(window):
    text = window.sidebar.text()
    assert ".minecraft" in text and "github.com/kaddu-codes/farlands-launcher" in text
    assert "SAMPLE" not in text


def test_disclaimer_everywhere(window, capsys):
    from pathlib import Path

    from farlands import DISCLAIMER
    from farlands.__main__ import main

    assert DISCLAIMER == "NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG OR MICROSOFT."
    window.show()
    assert window.disclaimer.text() == DISCLAIMER and window.disclaimer.isVisible()
    main(["--version"])
    assert DISCLAIMER in capsys.readouterr().out
    root = Path(__file__).resolve().parent.parent
    for f in ("README.md", "pyproject.toml"):
        assert DISCLAIMER in (root / f).read_text(), f


# --- Installations in the main window ----------------------------------------------

import fake_minecraft  # noqa: E402

from farlands.ui.version_browser import VersionBrowser  # noqa: E402


@pytest.fixture
def mc_window(qapp, no_network, tmp_path):
    mc = fake_minecraft.make(tmp_path / ".minecraft")
    w = MainWindow(config.Settings(game_dir=str(mc)))
    w.show()
    w.start_background_jobs()
    assert wait_until(lambda: w.library.loaded and w.version_combo.isEnabled())
    yield w, mc
    w.close()


def test_installations_listed_and_selection_remembered(mc_window):
    w, mc = mc_window
    texts = [w.version_combo.itemText(i) for i in range(w.version_combo.count())]
    assert "Release 26.4.1" in texts and texts[-1] == "Add version…"
    assert any("(unrecognised)" in t for t in texts)
    assert not any("1.19.4" in t for t in texts)  # metadata-only versions stay in the browser
    assert w.library.show_version("1.19.4") == "v:1.19.4"
    w.select_installation("v:1.19.4")
    assert "(not downloaded)" in w.version_combo.currentText()
    w.select_installation("v:neoforge-21.1.227")
    assert "NeoForge" in w.sidebar.text() and "Found in versions/" in w.sidebar.text()
    saved = config.load()
    assert saved.last_installation == "v:neoforge-21.1.227"
    assert saved.last_installation_label == "NeoForge 21.1.227 · 1.21.1"
    assert w.edit_button.isEnabled()
    # Offline: the manifest refresh failed and the window says so.
    assert wait_until(lambda: "Offline" in w.status_label.text())


def test_cached_selection_shown_before_discovery(qapp, no_network, tmp_path):
    s = config.Settings(game_dir=str(tmp_path), last_installation="v:x", last_installation_label="My last world")
    w = MainWindow(s)
    assert w.version_combo.currentText() == "My last world" and not w.version_combo.isEnabled()
    w.close()


def test_add_edit_remove_through_controller(mc_window):
    w, mc = mc_window
    before = fake_minecraft.snapshot(mc / "versions")
    key = w.library.add("rd-132211", "Very old", None, True)
    w.select_installation(key)
    assert w.version_combo.currentText().startswith("★ Very old") and "(not installed)" in w.version_combo.currentText()
    # Offline and no cached version list: installing is impossible, and the button says why.
    assert w.play_button.text() == "Install" and not w.play_button.isEnabled()
    assert "Connect to the internet" in w.play_button.toolTip()
    inst = w.current_installation()
    w.library.update(inst, "Renamed", "/games/x", False)
    w.select_installation(key)
    assert w.current_installation().display_name == "Renamed" and str(Path("/games/x")) in w.sidebar.text()
    w.library.remove(w.library.find("v:26.4.1"))
    assert w.library.find("v:26.4.1") is None
    assert w.library.show_version("26.4.1") == "v:26.4.1" and w.library.find("v:26.4.1") is not None
    assert fake_minecraft.snapshot(mc / "versions") == before


def test_version_browser_filters(mc_window):
    w, _ = mc_window
    from farlands.minecraft.installations import version_rows
    from farlands.minecraft.versions import parse
    from test_versions import DATA

    rows = version_rows(w.library.local, parse(DATA), w.library.store)
    b = VersionBrowser(rows, True)
    ids = lambda: [r["id"] for r in b.visible_rows()]
    assert "26.4.1" in ids() and "26w14a" not in ids()  # snapshots off by default
    b.type_boxes["snapshot"].setChecked(True)
    assert "26w14a" in ids()
    b.installed_only.setChecked(True)
    assert "26w14a" not in ids() and "26.4.1" in ids()
    b.search.setText("fabric")
    assert ids() == ["fabric-loader-0.17.3-1.21.10"]
    b.search.setText("")
    b.installed_only.setChecked(False)
    b.recent_only.setChecked(True)
    assert ids() == [] and "Nothing has been played" in b.count.text()
    b.recent_only.setChecked(False)
    b.list.setCurrentRow(0)
    b.accept()
    assert b.selected_version


def test_contact_and_responsibility_shown(window):
    from farlands import CONTACT_EMAIL, DISCLAIMER

    assert f"mailto:{CONTACT_EMAIL}" in window.sidebar.text()
    dialog = SettingsDialog(config.Settings())  # keep a reference while reading it
    about = dialog.about_text.text()
    assert CONTACT_EMAIL in about and "responsible" in about and DISCLAIMER in about


# --- Play / Install button ----------------------------------------------------------


def test_play_button_states(mc_window, monkeypatch):
    from farlands.minecraft import versions
    from farlands.ui.game import GameState

    w, mc = mc_window
    w.select_installation("v:26.4.1")
    # Installed, but nobody is signed in.
    assert (w.play_button.text(), w.play_button.isEnabled()) == ("Play", False)
    assert "Sign in" in w.play_button.toolTip()
    # Microsoft/Xbox signed in, Mojang has not approved the app yet.
    w.account._set(AccountState.AWAITING_APPROVAL, "Microsoft account", "x")
    assert not w.play_button.isEnabled() and "Mojang's approval" in w.play_button.toolTip()
    # Signed in with a Minecraft token: Play is possible.
    w.account._set(AccountState.SIGNED_IN, "Notch", "")
    w.account.minecraft_token = minecraft.MinecraftToken("t" * 20, 86400)
    w._update_play()
    assert w.play_button.isEnabled() and w.play_button.text() == "Play"
    # A metadata-only version with a version list offers Install.
    w.library.manifest = versions.parse({"versions": [{"id": "1.19.4", "type": "release", "url": "u"}]})
    w.library.show_version("1.19.4")
    w.select_installation("v:1.19.4")
    assert (w.play_button.text(), w.play_button.isEnabled()) == ("Install", True)
    # Installing turns the button into Cancel and locks the selector.
    w.game._set(GameState.INSTALLING)
    assert w.play_button.text() == "Cancel" and not w.version_combo.isEnabled()
    w.game._set(GameState.RUNNING)
    assert (w.play_button.text(), w.play_button.isEnabled()) == ("Running", False)
    w.game._set(GameState.IDLE)
    # Unrecognised installations can never be played.
    w.select_installation("v:Beta 1.7.3 - Nostalgia Patch")
    assert not w.play_button.isEnabled() and "Prism" in w.play_button.toolTip()


def test_settings_dialog_game_options(qapp):
    s = config.Settings()
    d = SettingsDialog(s)
    d.java_auto.setChecked(False)
    d.java_edit.setText("/usr/lib/jvm/java-21/bin/java")
    d.width.setValue(1280)
    d.fullscreen.setChecked(True)
    d.close_on_launch.setChecked(True)
    d.jvm_args.setText("-Xmx4G")
    d.apply()
    assert (s.java_path, s.game_width, s.fullscreen, s.close_on_launch, s.jvm_args) == (
        "/usr/lib/jvm/java-21/bin/java", 1280, True, True, "-Xmx4G")
    d.java_auto.setChecked(True)
    d.apply()
    assert s.java_path is None


def test_bottom_bar_never_overlaps_at_minimum_size(qapp, no_network):
    """Small windows used to push the installation field under the buttons."""
    from PySide6.QtCore import QRect

    w = MainWindow(config.Settings())
    w.account._set(AccountState.AWAITING_APPROVAL, "Microsoft account",
                   "Signed in. Minecraft sign-in awaits Mojang's approval of this launcher.")
    w.show()
    for width in (w.minimumWidth(), 860, 960):
        w.resize(width, w.minimumHeight())
        qapp.processEvents()
        assert w.width() >= w.centralWidget().minimumSizeHint().width()
        widgets = [w.version_combo, w.edit_button, w.settings_button, w.play_button,
                   w.sign_in_button, w.skin_button, w.account_detail]
        if hasattr(w, "logo"):
            widgets.append(w.logo)
        rects = [QRect(x.mapTo(w, x.rect().topLeft()), x.size()) for x in widgets]
        for i, a in enumerate(rects):
            assert w.rect().contains(a), (width, widgets[i])
            for j in range(i + 1, len(rects)):
                assert not a.intersects(rects[j]), (width, widgets[i], widgets[j])
    w.close()


def test_first_start_selects_an_installation_and_offers_versions(qapp, no_network, tmp_path, monkeypatch):
    import fake_minecraft

    from farlands.ui import main_window

    w = MainWindow(config.Settings(game_dir=str(fake_minecraft.make(tmp_path / ".minecraft"))))
    assert not w.add_button.isEnabled()  # nothing to list before the scan
    w.library.start()
    assert wait_until(lambda: w.library.loaded)
    assert w.current_installation() is not None  # not the separator before "Add version…"
    assert w.edit_button.isEnabled() and w.add_button.isEnabled()
    opened = []
    monkeypatch.setattr(main_window.VersionBrowser, "exec", lambda self: opened.append(self) or 0)
    w.add_button.click()
    assert len(opened) == 1
    w.close()


def test_bottom_bar_follows_the_old_launcher(qapp):
    """Logo left, form right, two equal buttons beside its rows, links underneath."""
    w = MainWindow(config.Settings())
    w.show()
    qapp.processEvents()

    def rect(widget):
        return widget.rect().translated(widget.mapTo(w, widget.rect().topLeft()))

    combo, name = rect(w.version_combo), rect(w.account_name.parentWidget())
    options, play = rect(w.settings_button), rect(w.play_button)
    assert options.size() == play.size() and options.left() == play.left()
    assert (combo.top(), name.top()) == (options.top(), play.top()) and combo.left() == name.left()
    assert rect(w.logo).right() < combo.left() < combo.right() < options.left()
    for link in (w.add_button, w.edit_button, w.skin_button, w.sign_in_button):
        assert rect(link).top() > play.bottom()
    w.close()


def test_edge_scroll_bar_moves_the_notice(qapp):
    w = MainWindow(config.Settings())
    w.show()
    w.notice_text.setHtml("<p>line</p>" * 200)
    qapp.processEvents()
    inner = w.notice_text.verticalScrollBar()
    assert w.notice_scroll.maximum() == inner.maximum() > 0
    w.notice_scroll.setValue(100)
    assert inner.value() == 100
    inner.setValue(50)
    assert w.notice_scroll.value() == 50
    w.notice_text.setHtml("<p>short</p>")
    qapp.processEvents()
    assert not w.notice_scroll.isVisible()
    w.close()


def test_every_dialog_shares_the_launcher_style():
    import ast
    from pathlib import Path

    import farlands.ui

    for path in Path(farlands.ui.__file__).parent.glob("*.py"):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.ClassDef) and node.name != "ClassicDialog":
                assert "QDialog" not in [getattr(b, "id", None) for b in node.bases], f"{path.name}: {node.name}"


def test_style_sheet_icons_exist():
    import re
    from pathlib import Path

    from farlands.ui.style import STYLESHEET

    icons = re.findall(r'url\("([^"]+)"\)', STYLESHEET)
    assert icons and all(Path(icon).is_file() for icon in icons)


def test_bottom_bar_is_shaded_like_the_old_launcher(qapp):
    w = MainWindow(config.Settings())
    w.show()
    qapp.processEvents()
    bar = w.logo.parentWidget()
    image = bar.grab().toImage()

    def brightness(top, bottom):
        points = [image.pixelColor(x, y).lightness() for y in range(top, bottom) for x in range(0, 24)]
        return sum(points) / len(points)  # the left margin: no logo or text

    h = image.height()
    assert brightness(0, 2) == 0  # the seam below the stone
    assert brightness(2, 4) > brightness(4, 20) + 15  # the lit edge
    assert brightness(h - 20, h) < brightness(4, 20) * 0.8  # darker towards the bottom
    w.close()


def test_window_brings_its_own_icon(qapp):
    w = MainWindow(config.Settings())
    assert not w.windowIcon().pixmap(64, 64).isNull()
    w.close()
