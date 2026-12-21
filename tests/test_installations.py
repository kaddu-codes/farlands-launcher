import json

import fake_minecraft
import pytest

from farlands.minecraft import installations as inst_mod
from farlands.minecraft.discovery import discover
from farlands.minecraft.installations import InstallationStore, build, version_rows
from farlands.minecraft.versions import parse
from test_versions import DATA


@pytest.fixture
def mc(tmp_path):
    return fake_minecraft.make(tmp_path / ".minecraft")


@pytest.fixture
def store(mc):
    return InstallationStore(mc / ".farlands").load()


def test_build_names_and_flags(mc, store):
    items = {i.key: i for i in build(store, discover(mc), parse(DATA))}
    assert items["v:26.4.1"].display_name == "Release 26.4.1" and items["v:26.4.1"].installed
    assert items["v:b1.7.3"].display_name == "Beta 1.7.3"
    assert items["v:a1.2.6"].display_name == "Alpha 1.2.6"
    assert items["v:fabric-loader-0.17.3-1.21.10"].display_name == "Fabric 0.17.3 · 1.21.10"
    assert items["v:neoforge-21.1.227"].display_name == "NeoForge 21.1.227 · 1.21.1"
    prism = items["v:Beta 1.7.3 - Nostalgia Patch"]
    assert not prism.installed and prism.loader_label == "Unknown"
    assert not any(i.managed for i in items.values())
    assert "v:1.19.4" not in items  # metadata only: browser, not selector
    store.show_discovered("1.19.4")
    items = {i.key: i for i in build(store, discover(mc), parse(DATA))}
    assert "v:1.19.4" in items and not items["v:1.19.4"].installed


def test_release_candidate_and_pre_release_names(tmp_path, store):
    from farlands.minecraft.installations import Installation
    from farlands.minecraft.versions import ManifestVersion

    def name(vid):
        return Installation("k", vid, None, None, ManifestVersion(vid, "snapshot", "", "", "")).default_name

    assert name("26.4.1-rc-3") == "Release Candidate 26.4.1-rc-3"
    assert name("26.4-pre-1") == "Pre-release 26.4-pre-1"
    assert name("26w14a") == "Snapshot 26w14a"


def test_custom_installation_rename_favourite_and_order(mc, store):
    local = discover(mc)
    store.add_custom("rd-132211", "First ever", "/games/rd")
    fav = next(i for i in build(store, local, parse(DATA)) if i.key == "v:b1.7.3")
    store.record_for(fav).favourite = True
    store.record_for(fav).name = "Golden age"
    store.save()

    store2 = InstallationStore(mc / ".farlands").load()
    items = build(store2, local, parse(DATA))
    assert items[0].display_name == "Golden age" and items[0].favourite
    custom = next(i for i in items if i.managed)
    assert custom.display_name == "First ever" and custom.local is None and not custom.installed
    assert custom.record.game_dir == "/games/rd" and custom.key.startswith("i:first-ever")


def test_remove_never_touches_files(mc, store):
    before = fake_minecraft.snapshot(mc / "versions")
    local = discover(mc)
    items = {i.key: i for i in build(store, local, None)}
    store.remove_from_list(items["v:26.4.1"])
    custom = store.add_custom("26.4.1", "Mine", None)
    store.save()
    items = {i.key: i for i in build(store, local, None)}
    assert "v:26.4.1" not in items and f"i:{custom.id}" in items
    store.remove_from_list(items[f"i:{custom.id}"])
    store.unhide("26.4.1")
    store.save()
    assert "v:26.4.1" in {i.key for i in build(InstallationStore(mc / ".farlands").load(), local, None)}
    assert fake_minecraft.snapshot(mc / "versions") == before


def test_store_preserves_unknown_and_keeps_corrupt(mc):
    path = mc / ".farlands" / "installations.json"
    path.parent.mkdir(parents=True)
    path.write_text(json.dumps({"future": 1, "installations": [
        {"id": "x", "version_id": "26.4.1", "source": "custom", "colour": "red"}, {"bad": True}]}))
    store = InstallationStore(mc / ".farlands").load()
    assert [r.id for r in store.records] == ["x"]
    store.save()
    data = json.loads(path.read_text())
    assert data["future"] == 1 and data["installations"][0]["colour"] == "red"
    path.write_text("{corrupt")
    assert InstallationStore(mc / ".farlands").load().records == []
    assert any(p.name.startswith("installations.json.corrupt-") for p in path.parent.iterdir())


def test_slugify_and_unique_ids(store):
    a = store.add_custom("1.0", "My World!", None)
    b = store.add_custom("1.0", "My World!", None)
    assert a.id == "my-world" and b.id != a.id and inst_mod.slugify("../..") == "installation"


def test_version_rows_merge_manifest_and_local(mc, store):
    rows = {r["id"]: r for r in version_rows(discover(mc), parse(DATA), store)}
    assert rows["26.4.1"]["installed"] and not rows["26w14a"]["installed"]
    assert rows["rd-132211"]["type"] == "old_alpha"
    assert rows["fabric-loader-0.17.3-1.21.10"]["type"] == "release"  # local-only versions included
    assert rows["Beta 1.7.3 - Nostalgia Patch"]["installed"] is False
