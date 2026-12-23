"""Backups, log viewer, settings (profiles), skin button, and a full offline start."""

import json

from conftest import wait_until
from fake_minecraft import make
from test_changelog import BODY, INDEX

from farlands import config
from farlands.auth import token_store
from farlands.profiles.mapping import ProfilePlan
from farlands.profiles.switching import Inheritance, ProfileError, ProfileManager
from farlands.ui.account import AccountState
from farlands.utils import paths


def test_profile_backup_is_complete_and_never_overwrites(tmp_path):
    mc = tmp_path / ".minecraft"
    (mc / "mods").mkdir(parents=True)
    (mc / "mods" / "a.jar").write_bytes(b"mod")
    (mc / "options.txt").write_bytes(b"fov:70")
    pm = ProfileManager(mc, running=lambda d: [])
    pm.adopt("p", {"name": "Release 1.21.1"})
    first, second = pm.backup("p"), pm.backup("p")
    assert first != second and first.is_dir() and second.is_dir()
    assert (first / "mods" / "a.jar").read_bytes() == b"mod" and (first / "options.txt").read_bytes() == b"fov:70"
    assert "never deletes" in (first / "README.txt").read_text()
    assert not list(pm.backups.glob("*.partial"))
    busy = ProfileManager(mc, running=lambda d: [type("P", (), {"pid": 1})()])
    try:
        busy.backup("p")
        raise AssertionError("backup of live files while Minecraft runs")
    except ProfileError as exc:
        assert "Minecraft is running" in str(exc)


def test_log_viewer_lists_and_shows_logs(qapp, tmp_path):
    from farlands.ui.log_viewer import LogViewer, find_logs, read_tail

    mc = tmp_path / ".minecraft"
    logs = paths.game_data_dir(mc) / "logs"
    logs.mkdir(parents=True)
    (logs / "game-20261221-1.21.1.log").write_text("[REDACTED] game started\n")
    (logs / "install-b1.7.3.log").write_text("installed\n")
    (mc / "logs").mkdir()
    (mc / "logs" / "latest.log").write_text("minecraft log\n")
    paths.log_dir().mkdir(parents=True, exist_ok=True)
    (paths.log_dir() / "farlands.log").write_text("launcher log\n")
    groups = [g for g, _ in find_logs(mc)]
    assert groups == ["Game", "Minecraft", "Install", "Launcher"]
    big = tmp_path / "big.log"
    big.write_text("x" * 100 + "\nlast line\n")
    assert read_tail(big, limit=20).endswith("last line\n") and "showing the last" in read_tail(big, limit=20)
    viewer = LogViewer(mc)
    assert viewer.list.count() == 4 and "game started" in viewer.text.toPlainText()
    viewer.list.setCurrentRow(3)
    assert "launcher log" in viewer.text.toPlainText()


def test_settings_profiles_tab(qapp):
    from farlands.ui.settings_dialog import SettingsDialog

    s = config.Settings()
    d = SettingsDialog(s)
    assert d.new_profile_mode.currentData() == "ask"
    d.new_profile_mode.setCurrentIndex(d.new_profile_mode.findData("defaults"))
    d.apply()
    assert s.new_profile_mode == "defaults"



def test_bad_profile_mode_in_settings_file_is_ignored(tmp_path):
    path = tmp_path / "settings.json"
    path.write_text('{"new_profile_mode": 5}')
    assert config.load(path).new_profile_mode == "ask"


def test_profile_mode_skips_the_question(qapp, no_network, tmp_path):
    from farlands.ui.main_window import MainWindow

    mc = make(tmp_path / ".minecraft")
    pm = ProfileManager(mc, running=lambda d: [])
    pm.adopt("vanilla-26.4.1", {})
    w = MainWindow(config.Settings(game_dir=str(mc), new_profile_mode="last"))
    w.start_background_jobs()
    assert wait_until(lambda: w.library.loaded)
    beta = w.library.find("v:b1.7.3")
    plan = w.profile_plan(beta)  # would raise/hang if a dialog were shown offscreen? exec is modal
    assert plan == ProfilePlan("vanilla-b1.7.3", plan.meta, inheritance=Inheritance(source="vanilla-26.4.1"))
    # Beta can't read controls saved by 1.13+: the server list is copied, options are not.
    (mc / "options.txt").write_text("key_key.forward:key.keyboard.w\n")
    assert w.profile_plan(beta).inheritance == Inheritance(source="vanilla-26.4.1", options=False)
    w.settings.new_profile_mode = "defaults"
    assert w.profile_plan(beta).inheritance == Inheritance(source=None)
    w.close()


def test_skin_button_follows_sign_in(qapp, no_network):
    from farlands.auth import minecraft
    from farlands.ui.main_window import MainWindow

    w = MainWindow(config.Settings())
    assert not w.skin_button.isEnabled() and "Sign in" in w.skin_button.toolTip()
    w.account._set(AccountState.AWAITING_APPROVAL, "Microsoft account", "")
    assert not w.skin_button.isEnabled() and "Mojang's approval" in w.skin_button.toolTip()
    w.account.profile = minecraft.Profile("id", "Tester")
    w.account.minecraft_token = minecraft.MinecraftToken("t" * 20, 3600)
    w.account._set(AccountState.SIGNED_IN, "Tester", "")
    assert w.skin_button.isEnabled()
    w.close()


def test_full_offline_start(qapp, no_network, tmp_path):
    """Offline: window, cached versions and notes, local installations, honest Play state."""
    from farlands.ui.main_window import MainWindow

    mc = make(tmp_path / ".minecraft")
    cache = paths.game_data_dir(mc) / "cache"
    (cache / "patchnotes").mkdir(parents=True)
    (cache / "patchnotes" / "index.json").write_text(json.dumps(INDEX))
    (cache / "patchnotes" / "26-4-1.json").write_text(json.dumps(BODY))
    (cache / "version_manifest_v2.json").write_text(json.dumps({"latest": {"release": "26.4.1", "snapshot": "26.4.1"},
        "versions": [{"id": "26.4.1", "type": "release", "url": "https://x", "sha1": "0", "releaseTime": "2026-12-17T14:36:40+00:00"}]}))
    token_store.save_refresh_token("stored-refresh-token")
    w = MainWindow(config.Settings(game_dir=str(mc), account_name="Steve", account_uuid="u",
                                   last_installation="v:26.4.1"))
    w.show()
    w.start_background_jobs()
    assert wait_until(lambda: w.library.loaded and w.account.state is AccountState.OFFLINE)
    assert w.library.manifest is not None  # cached version list
    assert w.current_installation().key == "v:26.4.1"
    assert wait_until(lambda: "Fixed" in w.notice_text.toPlainText())  # cached official notes
    assert w.play_button.isEnabled() and "offline" in w.play_button.toolTip().lower()
    w._on_play()  # tries to reconnect instead of starting anything
    assert "Trying to reach" in w.status_label.text() or w.account.state is AccountState.CHECKING
    assert wait_until(lambda: w.account.state is AccountState.OFFLINE)
    assert token_store.load_refresh_token() == "stored-refresh-token"
    w.select_installation("v:b1.7.3")
    assert wait_until(lambda: "No official release notes are available for b1.7.3" in w.notice_text.toPlainText())
    w.close()
