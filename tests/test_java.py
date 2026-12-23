import pytest
from fake_game import fake_java, make_version

from farlands.minecraft import java


def test_probe_and_major(tmp_path):
    j = java.probe(fake_java(tmp_path / "j8" / "java", 8))
    assert (j.major, j.vendor) == (8, "Test Vendor")
    assert java.probe(fake_java(tmp_path / "j21" / "java", 21)).major == 21
    assert java.probe(tmp_path / "missing") is None
    assert java.major_of("1.8") == 8 and java.major_of("25") == 25


def test_requirement_follows_inherits_from(tmp_path):
    import json

    mc = tmp_path / "mc"
    make_version(mc, "1.0-test", java_major=21)
    child = mc / "versions" / "fabric-x"
    child.mkdir(parents=True)
    (child / "fabric-x.json").write_text(json.dumps({"id": "fabric-x", "inheritsFrom": "1.0-test"}))
    assert java.requirement("fabric-x", mc) == java.Requirement("java-runtime-delta", 21)
    assert java.requirement("unknown", mc) == java.Requirement("jre-legacy", 8)


def test_select_order(tmp_path, monkeypatch):
    mc = tmp_path / "mc"
    req = java.Requirement("java-runtime-delta", 21)
    sys8 = java.probe(fake_java(tmp_path / "sys8" / "java", 8))
    sys21 = java.probe(fake_java(tmp_path / "sys21" / "java", 21))
    # Nothing suitable: the Mojang runtime must be downloaded.
    assert java.select(req, mc, system=[sys8]).needs_download
    # A system Java with the same major version.
    assert java.select(req, mc, system=[sys8, sys21]).java.path == sys21.path
    # The version's Mojang runtime wins over system Java.
    plat = java.platform_string()
    runtime = fake_java(mc / "runtime" / "java-runtime-delta" / plat / "java-runtime-delta" / "bin" / "java", 21)
    monkeypatch.setattr(java, "JAVA_NAME", runtime.name)
    choice = java.select(req, mc, system=[sys21])
    assert choice.java.path == str(runtime) and choice.java.source == "mojang"


def test_override_missing_and_incompatible(tmp_path):
    mc = tmp_path / "mc"
    req = java.Requirement("java-runtime-delta", 21)
    with pytest.raises(java.JavaError, match="does not run"):
        java.select(req, mc, override=str(tmp_path / "nope"))
    with pytest.raises(java.JavaError, match="Incompatible Java.*Java 8.*needs Java 21"):
        java.select(req, mc, override=str(fake_java(tmp_path / "o8" / "java", 8)))
    newer = java.select(req, mc, override=str(fake_java(tmp_path / "o25" / "java", 25)))
    assert newer.java.source == "user" and "may not start" in newer.warning
    legacy = java.Requirement("jre-legacy", 8)
    assert java.select(legacy, mc, override=str(fake_java(tmp_path / "o8b" / "java", 8))).warning is None
