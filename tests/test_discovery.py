import fake_minecraft
import pytest

from farlands.minecraft.discovery import discover


@pytest.fixture
def mc(tmp_path):
    return fake_minecraft.make(tmp_path / ".minecraft")


def by_id(versions):
    return {v.id: v for v in versions}


def test_kinds_and_loaders(mc):
    v = by_id(discover(mc))
    assert "version_manifest_v2.json" not in v  # loose files ignored
    assert (v["26.4.1"].kind, v["26.4.1"].type, v["26.4.1"].game_version, v["26.4.1"].problem) == ("vanilla", "release", "26.4.1", None)
    assert v["b1.7.3"].type == "old_beta" and v["b1.7.3"].java_major == 8
    assert v["a1.2.6"].type == "old_alpha"
    assert v["26.4-snapshot-8"].type == "snapshot"
    f = v["fabric-loader-0.17.3-1.21.10"]
    assert (f.kind, f.loader, f.loader_version, f.game_version) == ("fabric", "Fabric", "0.17.3", "1.21.10")
    assert (v["quilt-loader-0.29.0-1.21.10"].kind, v["quilt-loader-0.29.0-1.21.10"].loader_version) == ("quilt", "0.29.0")
    n = v["neoforge-21.1.227"]
    assert (n.kind, n.loader, n.loader_version, n.game_version) == ("neoforge", "NeoForge", "21.1.227", "1.21.1")
    assert (v["1.20.1-forge-47.3.0"].kind, v["1.20.1-forge-47.3.0"].loader_version) == ("forge", "47.3.0")
    old = v["1.12.2-forge-14.23.5.2860"]
    assert (old.kind, old.loader_version, old.game_version) == ("forge", "14.23.5.2860", "1.12.2")
    assert v["1.20.1-OptiFine_HD_U_I6"].kind == "optifine"


def test_unrecognised_are_listed_with_reasons(mc):
    v = by_id(discover(mc))
    for vid in ("Beta 1.7.3 - Nostalgia Patch", "broken-json", "empty-folder", "not-a-version"):
        assert v[vid].kind == "unrecognised" and v[vid].problem, vid
    assert "Prism" in v["Beta 1.7.3 - Nostalgia Patch"].problem
    # Metadata without a (non-empty) JAR is normal for the official launcher, not damage.
    assert v["1.19.4"].kind == "vanilla" and v["1.19.4"].problem is None and not v["1.19.4"].downloaded
    assert v["26.4.1"].downloaded and v["neoforge-21.1.227"].downloaded


def test_discovery_modifies_nothing(mc):
    before = fake_minecraft.snapshot(mc)
    discover(mc)
    discover(mc)
    assert fake_minecraft.snapshot(mc) == before


def test_missing_versions_dir(tmp_path):
    assert discover(tmp_path / "nothing") == []


def test_unreadable_folder_is_reported_not_fatal(mc):
    import os

    locked = mc / "versions" / "26.4.1"
    os.chmod(locked, 0)
    try:
        v = by_id(discover(mc))
        assert "26.4.1" in v and "1.21.10" in v
    finally:
        os.chmod(locked, 0o755)
