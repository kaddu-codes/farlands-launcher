"""Profile switching: independence, crash safety, recovery."""

import os

import pytest

from farlands.profiles import tree
from farlands.profiles.processes import GameProcess, _real, _uses
from farlands.profiles.switching import Inheritance, ProfileError, ProfileManager, SimulatedCrash

ITEMS = ("mods", "config", "options.txt", "servers.dat")


def write(mc, files):
    for rel, data in files.items():
        p = mc / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(data)


def live(mc):
    return {name: tree.manifest(mc / name) for name in ITEMS}


def saved(pm, pid):
    return {name: tree.manifest(pm.profile_dir(pid) / name) for name in ITEMS}


def norm(state):
    """Absent directories and empty directories mean the same thing for comparison."""
    return {k: (None if v == {"": ("d",)} else v) for k, v in state.items()}


def manager(mc, **kw):
    kw.setdefault("running", lambda d: [])
    return ProfileManager(mc, **kw)


@pytest.fixture
def world(tmp_path):
    """A shared .minecraft with a vanilla, a Fabric and a Forge profile."""
    mc = tmp_path / ".minecraft"
    write(mc, {"saves/World/level.dat": b"my world", "options.txt": b"fov:70\nunknownModKey:1\n",
               "servers.dat": b"\x0a\x00\x00home", "mods/sodium.jar": b"fabric mod",
               "config/sodium.json": b"{}", "resourcepacks/pack.zip": b"pack"})
    pm = manager(mc)
    baseline = pm.adopt("fabric-1.21.1", {"name": "Fabric 1.21.1"})
    pm.create("vanilla-1.21.1", {}, Inheritance(source="fabric-1.21.1"))
    pm.create("forge-1.20.1", {}, Inheritance(source=None))
    return mc, pm, baseline


def test_adoption_backs_up_the_existing_files(world):
    mc, pm, baseline = world
    assert pm.active == "fabric-1.21.1"
    assert (baseline / "mods/sodium.jar").read_bytes() == b"fabric mod"
    assert (baseline / "options.txt").read_bytes() == b"fov:70\nunknownModKey:1\n"
    assert pm.adopt("other") is None  # only once


def test_inheritance_copies_options_and_servers_but_not_mods(world):
    mc, pm, _ = world
    assert (pm.profile_dir("vanilla-1.21.1") / "options.txt").read_bytes() == b"fov:70\nunknownModKey:1\n"
    assert (pm.profile_dir("vanilla-1.21.1") / "servers.dat").exists()
    assert not (pm.profile_dir("vanilla-1.21.1") / "mods").exists()
    assert pm.info("vanilla-1.21.1")["inherited_from"] == "fabric-1.21.1"
    assert pm.info("forge-1.20.1")["inherited_from"] == "minecraft-defaults"
    assert saved(pm, "forge-1.20.1") == dict.fromkeys(ITEMS)
    with pytest.raises(ProfileError, match="never overwritten"):
        pm.create("vanilla-1.21.1", {}, Inheritance(source=None))
    with pytest.raises(ProfileError, match="does not exist"):
        pm.create("x", {}, Inheritance(source="nope"))


def test_profiles_stay_independent_and_nothing_leaks(world):
    mc, pm, _ = world
    pm.activate("vanilla-1.21.1")
    # Vanilla gets an empty mods folder and no Fabric config.
    assert list((mc / "mods").iterdir()) == [] and list((mc / "config").iterdir()) == []
    assert (mc / "options.txt").read_bytes() == b"fov:70\nunknownModKey:1\n"
    # "Play" vanilla: Minecraft changes its options and server list.
    write(mc, {"options.txt": b"fov:90\n", "servers.dat": b"vanilla servers"})
    pm.save_active()
    pm.activate("forge-1.20.1")
    assert not (mc / "options.txt").exists() and not (mc / "servers.dat").exists()  # Minecraft defaults
    write(mc, {"mods/forge-mod.jar": b"forge mod", "config/forge.toml": b"x=1", "options.txt": b"forge opts"})
    pm.activate("fabric-1.21.1")
    assert sorted(p.name for p in (mc / "mods").iterdir()) == ["sodium.jar"]
    assert (mc / "options.txt").read_bytes() == b"fov:70\nunknownModKey:1\n"
    pm.activate("vanilla-1.21.1")
    assert (mc / "options.txt").read_bytes() == b"fov:90\n"
    assert (mc / "servers.dat").read_bytes() == b"vanilla servers"
    assert (pm.profile_dir("forge-1.20.1") / "mods/forge-mod.jar").read_bytes() == b"forge mod"
    assert not (pm.profile_dir("forge-1.20.1") / "mods/sodium.jar").exists()
    # Worlds and shared folders are never touched.
    assert (mc / "saves/World/level.dat").read_bytes() == b"my world"
    assert (mc / "resourcepacks/pack.zip").read_bytes() == b"pack"
    assert not pm.pending() and not any(p.name.startswith("txn-") for p in pm.switching.iterdir())


def test_files_are_copied_byte_for_byte_with_symlinks(world):
    mc, pm, _ = world
    weird = b"\xff\xfe odd bytes\r\nno newline"
    write(mc, {"options.txt": weird})
    os.symlink("/somewhere/else.jar", mc / "mods" / "linked.jar")
    pm.activate("forge-1.20.1")
    pm.activate("fabric-1.21.1")
    assert (mc / "options.txt").read_bytes() == weird
    assert os.readlink(mc / "mods" / "linked.jar") == "/somewhere/else.jar"


def test_switch_refused_while_minecraft_runs(world):
    mc, _, _ = world
    pm = manager(mc, running=lambda d: [GameProcess(4242, "java")])
    before = live(mc)
    with pytest.raises(ProfileError, match="Minecraft is running.*4242"):
        pm.activate("vanilla-1.21.1")
    assert live(mc) == before and pm.active == "fabric-1.21.1"


def test_process_detection_matches_game_dir(tmp_path):
    d = _real(tmp_path)
    assert _uses(["java", "--gameDir", d], None, d)
    assert _uses(["java", f"--gameDir={d}"], None, d)
    assert _uses(["java"], d, d)
    assert not _uses(["java", "--gameDir", "/elsewhere"], "/", d)


def test_lost_journal_blocks_switching_until_recovered(world):
    mc, pm, _ = world
    pm.journal_path.write_text('{"op": "switch", "phase": "begin", "txn": "txn-0"}')
    with pytest.raises(ProfileError, match="did not finish"):
        pm.activate("vanilla-1.21.1")
    assert pm.recover().action == "undone"
    pm.activate("vanilla-1.21.1")


def crash_points(mc_factory, op):
    seen = []
    mc, pm = mc_factory()
    pm._crash = seen.append
    op(pm, mc)
    return seen


def make_world(tmp_path_factory):
    def factory():
        mc = tmp_path_factory.mktemp("mc") / ".minecraft"
        write(mc, {"saves/W/level.dat": b"world", "options.txt": b"A-old", "mods/a.jar": b"A mod",
                   "config/a.cfg": b"A cfg"})
        pm = manager(mc)
        pm.adopt("A")
        pm.create("B", {}, Inheritance(source=None))
        write(pm.profile_dir("B"), {"options.txt": b"B opts", "servers.dat": b"B servers",
                                    "mods/b.jar": b"B mod"})
        pm.activate("B")
        pm.activate("A")
        # Minecraft (A) changes things since the last save: these must survive.
        write(mc, {"options.txt": b"A-new", "mods/a2.jar": b"A mod 2"})
        (mc / "config" / "a.cfg").unlink()
        return mc, pm
    return factory


def test_crash_at_every_point_of_a_switch_recovers_safely(tmp_path_factory):
    factory = make_world(tmp_path_factory)
    points = crash_points(factory, lambda pm, mc: pm.activate("B"))
    assert len(points) > 15
    for point in points:
        mc, pm = factory()
        a_live, b_saved = live(mc), saved(pm, "B")

        def crash(p, target=point):
            if p == target:
                raise SimulatedCrash(p)

        pm._crash = crash
        with pytest.raises(SimulatedCrash):
            pm.activate("B")
        # The launcher "restarts".
        pm = manager(mc)
        report = pm.recover()
        assert report.action in ("undone", "completed"), (point, report)
        assert not pm.pending(), point
        assert (mc / "saves/W/level.dat").read_bytes() == b"world", point
        if report.action == "completed":
            assert pm.active == "B", point
            assert norm(live(mc)) == norm(b_saved), point
            assert saved(pm, "A") == a_live, point  # A's unsaved changes were kept
        else:
            assert pm.active == "A", point
            assert live(mc) == a_live, point
        assert saved(pm, "B") == b_saved, point
        # Afterwards everything works normally again, and no data was lost.
        pm.activate("B")
        pm.activate("A")
        assert live(mc) == a_live, point
        assert norm(live(mc)) != norm(b_saved)
        leftovers = [p for p in pm.switching.iterdir() if p.name.startswith(("txn-", "new-"))]
        assert leftovers == [], point


def test_crash_while_saving_after_the_game_exits(tmp_path_factory):
    factory = make_world(tmp_path_factory)
    points = crash_points(factory, lambda pm, mc: pm.save_active())
    for point in points:
        mc, pm = factory()
        a_live, a_saved = live(mc), saved(pm, "A")

        def crash(p, target=point):
            if p == target:
                raise SimulatedCrash(p)

        pm._crash = crash
        with pytest.raises(SimulatedCrash):
            pm.save_active()
        pm = manager(mc)
        pm.recover()
        assert live(mc) == a_live and pm.active == "A", point
        assert saved(pm, "A") in (a_live, a_saved), point  # old or new, never partial
        assert (pm.profile_dir("A") / "profile.json").exists(), point


def test_minecraft_crash_during_play_keeps_files(world):
    """The live files are the active profile's truth, even if Minecraft crashed."""
    mc, pm, _ = world
    pm.activate("vanilla-1.21.1")
    write(mc, {"options.txt": b"changed before the crash"})
    # No save_active() (the game crashed, and so did the launcher). Next switch saves first.
    pm = manager(mc)
    assert pm.recover().action == "none"
    pm.activate("forge-1.20.1")
    assert (pm.profile_dir("vanilla-1.21.1") / "options.txt").read_bytes() == b"changed before the crash"


def test_adopting_without_an_owner_keeps_files_in_backups(tmp_path):
    mc = tmp_path / ".minecraft"
    write(mc, {"options.txt": b"orphan", "mods/x.jar": b"x"})
    pm = manager(mc)
    pm.adopt(None)
    pm.create("fresh", {}, Inheritance(source=None))
    pm.activate("fresh")
    assert not (mc / "options.txt").exists() and list((mc / "mods").iterdir()) == []
    kept = [p for p in pm.backups.rglob("x.jar")]
    assert len(kept) == 2  # the adoption baseline and the displaced files
