"""Play → profile switch → (fake) game → save, through the real GameController."""

import pytest
from conftest import wait_until
from fake_game import fake_java, make_version
from PySide6.QtWidgets import QDialog

from farlands import config
from farlands.auth import minecraft
from farlands.minecraft import discovery, installations
from farlands.profiles.mapping import ProfilePlan, profile_id, uses_shared_dir
from farlands.profiles.switching import Inheritance, ProfileManager
from farlands.ui.game import GameController, GameState
from farlands.ui.profile_dialog import NO_OWNER, ProfileSetupDialog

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
    w.close()
