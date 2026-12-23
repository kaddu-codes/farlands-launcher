"""Play → profile switch → (fake) game → save, through the real GameController."""

import pytest
from conftest import wait_until
from fake_game import fake_java, make_version
from PySide6.QtWidgets import QDialog

from farlands import config
from farlands.auth import minecraft
from farlands.minecraft import discovery, installations
from farlands.profiles.mapping import ProfilePlan, needs_numeric_keys, profile_id, uses_shared_dir
from farlands.profiles.switching import Inheritance, ProfileManager
from farlands.ui.account import AccountState
from farlands.ui.game import GameController, GameState
from farlands.ui.profile_dialog import DEFAULTS, NO_OWNER, ProfileSetupDialog

GAME = '''
cd "$PWD"
printf 'played:%s\\n' "$(basename "$(ls -d mods/* 2>/dev/null | head -1)")" >> options.txt
printf 'server-added' >> servers.dat
exit 0
'''


def inst_for(mc, vid):
    local = {v.id: v for v in discovery.discover(mc)}[vid]
    return installations.Installation(f"v:{vid}", vid, None, local, None)


def play(qapp, mc, inst, plan, java_path):
    game = GameController(config.Settings(game_dir=str(mc), java_path=str(java_path), jvm_args=""))
    messages, exits = [], []
    game.message.connect(messages.append)
    game.game_exited.connect(exits.append)
    game.launch(inst, mc, minecraft.Profile("0" * 32, "Tester"), minecraft.MinecraftToken("t" * 30, 3600), plan=plan)
    assert wait_until(lambda: game.state is GameState.IDLE and (exits or messages[-1:]), timeout=20), messages
    return exits, messages


@pytest.fixture
def shared(tmp_path):
    mc = tmp_path / ".minecraft"
    make_version(mc, "1.21.1")
    make_version(mc, "b1.7.3")
    (mc / "mods").mkdir()
    (mc / "mods" / "old-mod.jar").write_bytes(b"from before Farlands")
    (mc / "options.txt").write_bytes(b"fov:70\n")
    java = fake_java(tmp_path / "jdk" / "bin" / "java", 21, extra=GAME)
    return mc, java


def test_play_switches_runs_and_saves_back(qapp, shared):
    mc, java = shared
    modern, beta = inst_for(mc, "1.21.1"), inst_for(mc, "b1.7.3")
    pa, pb = profile_id(modern), profile_id(beta)
    assert (pa, pb) == ("vanilla-1.21.1", "vanilla-b1.7.3")
    # First play: the existing files belong to 1.21.1.
    exits, msgs = play(qapp, mc, modern, ProfilePlan(pa, {"name": "1.21.1"}, adopt=True, adopt_owner=pa), java)
    assert exits == [0], msgs
    pm = ProfileManager(mc)
    assert pm.active == pa
    assert (pm.profile_dir(pa) / "options.txt").read_bytes() == b"fov:70\nplayed:old-mod.jar\n"
    assert (pm.profile_dir(pa) / "servers.dat").read_bytes() == b"server-added"
    # Beta starts from Minecraft defaults: no mods, no options, no servers leak in.
    exits, msgs = play(qapp, mc, beta, ProfilePlan(pb, {"name": "Beta 1.7.3"}, inheritance=Inheritance(None)), java)
    assert exits == [0], msgs
    assert (pm.profile_dir(pb) / "options.txt").read_bytes() == b"played:\n"
    assert not (pm.profile_dir(pb) / "mods").exists() or not any((pm.profile_dir(pb) / "mods").iterdir())
    assert (pm.profile_dir(pa) / "options.txt").read_bytes() == b"fov:70\nplayed:old-mod.jar\n"
    # Back to 1.21.1: its own files return, exactly.
    exits, _ = play(qapp, mc, modern, ProfilePlan(pa, {}), java)
    assert (mc / "mods" / "old-mod.jar").read_bytes() == b"from before Farlands"
    assert (mc / "options.txt").read_bytes() == b"fov:70\nplayed:old-mod.jar\nplayed:old-mod.jar\n"
    assert any(pm.backups.glob("*-pre-farlands/mods/old-mod.jar"))


def test_crashing_game_still_saves(qapp, shared, tmp_path):
    mc, _ = shared
    crash = fake_java(tmp_path / "crash" / "java", 21, extra='echo "fov:110" > options.txt; exit 1')
    inst = inst_for(mc, "1.21.1")
    exits, _ = play(qapp, mc, inst, ProfilePlan("vanilla-1.21.1", {}, adopt=True, adopt_owner="vanilla-1.21.1"), crash)
    assert exits == [1]
    assert (ProfileManager(mc).profile_dir("vanilla-1.21.1") / "options.txt").read_bytes() == b"fov:110\n"


def test_refused_when_minecraft_already_runs(qapp, shared, monkeypatch):
    from farlands.profiles import processes

    mc, java = shared
    monkeypatch.setattr(processes, "minecraft_processes", lambda d: [processes.GameProcess(99, "java")])
    exits, msgs = play(qapp, mc, inst_for(mc, "1.21.1"), ProfilePlan("vanilla-1.21.1", {}, adopt=True,
                                                                       adopt_owner="vanilla-1.21.1"), java)
    assert exits == [] and "Minecraft is running" in msgs[-1]
    assert (mc / "options.txt").read_bytes() == b"fov:70\n"
    assert not ProfileManager(mc).adopted  # nothing was touched


def test_own_game_directory_needs_no_profile(tmp_path):
    rec = installations.InstallationRecord(id="x", version_id="1.21.1", source="custom", game_dir=str(tmp_path / "own"))
    inst = installations.Installation("i:x", "1.21.1", rec, None, None)
    assert not uses_shared_dir(inst, tmp_path / ".minecraft")
    assert profile_id(inst) == "custom-x"


def test_setup_dialog_choices(qapp):
    others = [("fabric-loader-0.17-1.21", {"name": "Fabric 1.21"})]
    existing = [{"id": "vanilla-1.20", "name": "Release 1.20"}]
    # First use: the files belong to this installation, so nothing is inherited.
    d = ProfileSetupDialog("vanilla-1.21.1", {"name": "Release 1.21.1"}, first_use=True, live_files=True,
                           existing=[], others=others, active=None)
    p = d.plan()
    assert (p.adopt, p.adopt_owner, p.inheritance) == (True, "vanilla-1.21.1", None)
    # They belong to Fabric: 1.21.1 offers to copy options from it, not its mods.
    d.owner.setCurrentIndex(d.owner.findData("fabric-loader-0.17-1.21"))
    p = d.plan()
    assert p.adopt_owner == "fabric-loader-0.17-1.21" and p.adopt_owner_meta == {"name": "Fabric 1.21"}
    assert p.inheritance == Inheritance("fabric-loader-0.17-1.21", True, True, False)
    d.owner.setCurrentIndex(d.owner.findData(NO_OWNER))
    assert d.plan().adopt_owner is None
    # Later: a new profile defaults to the last used one; defaults are one click away.
    d = ProfileSetupDialog("vanilla-b1.7.3", {"name": "Beta 1.7.3"}, first_use=False, live_files=True,
                           existing=existing, others=others, active="vanilla-1.20")
    assert not d.owner_box.isVisibleTo(d)
    assert d.plan().inheritance.source == "vanilla-1.20" and d.plan().adopt is False
    d.source.setCurrentIndex(0)
    assert d.plan().inheritance.source is None and not d.copy_options.isEnabled()


def test_main_window_asks_once_then_remembers(qapp, no_network, tmp_path, monkeypatch):
    import fake_minecraft

    from farlands.ui import profile_dialog
    from farlands.ui.main_window import MainWindow

    mc = fake_minecraft.make(tmp_path / ".minecraft")
    (mc / "options.txt").write_text("fov:70\n")
    w = MainWindow(config.Settings(game_dir=str(mc)))
    w.start_background_jobs()
    assert wait_until(lambda: w.library.loaded)
    inst = w.library.find("v:26.4.1")
    asked = []
    monkeypatch.setattr(profile_dialog.ProfileSetupDialog, "exec",
                        lambda self: asked.append(self) or QDialog.DialogCode.Accepted)
    plan = w.profile_plan(inst)
    assert len(asked) == 1 and plan.adopt and plan.adopt_owner == "vanilla-26.4.1"
    pm = ProfileManager(mc)
    pm.adopt(plan.adopt_owner, plan.meta)
    assert w.profile_plan(inst) == ProfilePlan("vanilla-26.4.1", plan.meta) and len(asked) == 1
    monkeypatch.setattr(profile_dialog.ProfileSetupDialog, "exec", lambda self: QDialog.DialogCode.Rejected)
    assert w.profile_plan(w.library.find("v:b1.7.3")) is False  # cancelled: no launch
    w.close()


def test_startup_recovers_an_interrupted_switch(qapp, no_network, tmp_path):
    import fake_minecraft

    from farlands.ui.main_window import MainWindow

    mc = fake_minecraft.make(tmp_path / ".minecraft")
    pm = ProfileManager(mc, running=lambda d: [])
    pm.adopt(None)
    pm.journal_path.write_text('{"op": "switch", "phase": "begin", "txn": "txn-1", "source": null, "target": "x"}')
    w = MainWindow(config.Settings(game_dir=str(mc)))
    w.start_background_jobs()
    assert wait_until(lambda: not pm.pending())
    assert wait_until(lambda: "undone" in w.status_label.text())
    assert wait_until(lambda: w.library.loaded and w.account.state is not AccountState.CHECKING)
    w.library.routine_status.emit("Found 3 installed versions.", False)  # must not hide it
    w.account.routine_status.emit("Signed in.", False)
    assert "undone" in w.status_label.text()
    w.library.status.emit("Could not save the installations.", False)  # a real problem may
    assert "Could not save" in w.status_label.text()
    w.close()


def test_setup_dialog_suggests_defaults_when_controls_are_unreadable(qapp):
    existing = [{"id": "vanilla-26.4.1", "name": "Release 26.4.1"}, {"id": "vanilla-1.12.2", "name": "Release 1.12.2"}]
    d = ProfileSetupDialog("vanilla-b1.7.3", {"name": "Beta 1.7.3"}, first_use=False, live_files=True,
                           existing=existing, others=[], active="vanilla-26.4.1",
                           unreadable_keys=frozenset({"vanilla-26.4.1"}))
    assert d.source.currentData() == DEFAULTS and not d.keys_note.isVisibleTo(d)
    d.show()
    qapp.processEvents()
    # Picking the modern profile anyway: options are off and it says why, but can be turned on.
    d.source.setCurrentIndex(d.source.findData("vanilla-26.4.1"))
    assert d.keys_note.isVisibleTo(d)
    qapp.processEvents()
    assert d.keys_note.height() >= d.keys_note.heightForWidth(d.keys_note.width())  # not cut off
    assert d.plan().inheritance == Inheritance("vanilla-26.4.1", options=False)
    d.copy_options.setChecked(True)
    assert d.plan().inheritance.options
    d.copy_options.setChecked(False)
    d.source.setCurrentIndex(d.source.findData("vanilla-1.12.2"))
    assert not d.keys_note.isVisibleTo(d)
    assert d.plan().inheritance == Inheritance("vanilla-1.12.2", options=True)


def test_setup_dialog_first_use_with_modern_files(qapp):
    d = ProfileSetupDialog("vanilla-b1.7.3", {"name": "Beta 1.7.3"}, first_use=True, live_files=True, existing=[],
                           others=[("vanilla-26.4.1", {"name": "Release 26.4.1"})], active=None,
                           unreadable_keys=frozenset({"vanilla-26.4.1"}))
    d.owner.setCurrentIndex(d.owner.findData("vanilla-26.4.1"))
    p = d.plan()
    assert p.adopt_owner == "vanilla-26.4.1" and p.inheritance.source is None


def test_which_versions_need_numeric_keys(tmp_path):
    from farlands.minecraft.versions import Manifest, ManifestVersion

    def inst(vid, **kw):
        local = discovery.LocalVersion(vid, tmp_path, "vanilla", **kw)
        return installations.Installation(f"v:{vid}", vid, None, local, None)

    def official(vid, when):
        return ManifestVersion(vid, "release", "", "", when)

    manifest = Manifest(None, None, [official("1.12.2", "2017-09-18T08:39:46+00:00"),
                                     official("17w43a", "2017-10-25T14:43:50+00:00")])
    # Forge for 1.12.2 built years after 1.13 still runs 1.12.2.
    forge = inst("1.12.2-forge", game_version="1.12.2", inherits_from="1.12.2", release_time="2021-01-01T00:00:00")
    assert needs_numeric_keys(forge, manifest)
    assert not needs_numeric_keys(forge, None)  # unknown: behave as before
    assert not needs_numeric_keys(inst("17w43a", game_version="17w43a"), manifest)
    assert needs_numeric_keys(inst("b1.7.3", release_time="2011-07-07T22:00:00+00:00"), None)


def test_modern_keys_are_found_in_live_and_saved_files(tmp_path):
    mc = tmp_path / ".minecraft"
    mc.mkdir()
    pm = ProfileManager(mc, running=lambda d: [])
    assert not pm.has_modern_keys("any")  # no options.txt
    (mc / "options.txt").write_text("version:5141\nkey_key.forward:key.keyboard.w\n")
    assert pm.has_modern_keys("any")  # not adopted yet: the live files
    pm.adopt("new", {})
    pm.create("old", {}, Inheritance(None))
    (pm.profile_dir("old") / "options.txt").write_text("key_key.forward:17\n")
    assert pm.has_modern_keys("new") and not pm.has_modern_keys("old")
