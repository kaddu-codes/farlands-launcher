import socket

import pytest
from conftest import wait_until

from farlands import config
from farlands.auth import flow, minecraft, token_store
from farlands.services.network import NetworkError
from farlands.ui.account import AccountState
from farlands.ui.main_window import MainWindow
from farlands.ui.settings_dialog import SettingsDialog


@pytest.fixture
def no_network(monkeypatch):
    attempts = []

    def refuse(self, *args, **kwargs):
        attempts.append(args)
        raise OSError("network disabled in tests")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    return attempts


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
    assert not window.play_button.isEnabled() and "Stage 4" in window.play_button.toolTip()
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
    assert (w2.width(), w2.height()) == (760, 500)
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
    logo = textures.logo(64, 2.0)
    assert not logo.isNull() and logo.height() == 128 and logo.devicePixelRatio() == 2.0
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
