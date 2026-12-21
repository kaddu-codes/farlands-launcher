import json
import sys
import threading

import pytest
from fake_game import make_version

from farlands.minecraft import installer
from farlands.minecraft.discovery import INTERRUPTED, discover
from farlands.minecraft.versions import Manifest, ManifestVersion


def manifest_for(vid, sha1):
    return Manifest(vid, vid, [ManifestVersion(vid, "release", "https://x", sha1, "2026-01-01")])


def worker(script: str) -> list[str]:
    return [sys.executable, "-c", script]


DONE = 'import json; print(json.dumps({"status": "Download x"})); print(json.dumps({"progress": 5, "max": 10})); print(json.dumps({"done": True}))'


def test_verify_clean_and_damaged(tmp_path):
    mc = tmp_path / "mc"
    info = make_version(mc)
    m = manifest_for("1.0-test", info["json_sha1"])
    assert installer.verify("1.0-test", mc, m, deep=True) == []
    (mc / "libraries/org/example/lib/1.0/lib-1.0.jar").unlink()
    obj = next((mc / "assets" / "objects").rglob("*"))
    for p in (mc / "assets" / "objects").rglob("*"):
        if p.is_file():
            p.write_bytes(b"bad!!")
    problems = installer.verify("1.0-test", mc, m, deep=True)
    assert any("librar" in p for p in problems) and any("asset" in p for p in problems)
    assert obj  # windows-only library is ignored by the rules


def test_successful_install_removes_marker_and_reports_progress(tmp_path):
    mc = tmp_path / "mc"
    info = make_version(mc)
    seen = []
    installer.install("1.0-test", mc, manifest_for("1.0-test", info["json_sha1"]),
                      lambda t, v, m: seen.append((t, v, m)), threading.Event(), worker_cmd=worker(DONE))
    assert ("Download x", 5, 10) in seen
    assert not installer.marker_path(mc, "1.0-test").exists()


def test_failed_or_cancelled_install_leaves_marker_and_shows_interrupted(tmp_path):
    mc = tmp_path / "mc"
    info = make_version(mc)
    m = manifest_for("1.0-test", info["json_sha1"])
    fail = worker('import json; print(json.dumps({"error": "ConnectionError: offline"}))')
    with pytest.raises(installer.InstallError, match="offline"):
        installer.install("1.0-test", mc, m, lambda *a: None, threading.Event(), worker_cmd=fail)
    assert installer.marker_path(mc, "1.0-test").exists()
    assert {v.id: v for v in discover(mc)}["1.0-test"].problem == INTERRUPTED

    cancel = threading.Event()
    cancel.set()
    slow = worker("import time; time.sleep(30)")
    with pytest.raises(installer.InstallCancelled):
        installer.install("1.0-test", mc, m, lambda *a: None, cancel, worker_cmd=slow)
    crash = worker("import sys; sys.exit(3)")
    with pytest.raises(installer.InstallError, match="exit code 3"):
        installer.install("1.0-test", mc, m, lambda *a: None, threading.Event(), worker_cmd=crash)


def test_install_resumes_after_interruption(tmp_path):
    mc = tmp_path / "mc"
    info = make_version(mc)
    m = manifest_for("1.0-test", info["json_sha1"])
    installer.marker_path(mc, "1.0-test").parent.mkdir(parents=True)
    installer.marker_path(mc, "1.0-test").write_text("{}")
    installer.install("1.0-test", mc, m, lambda *a: None, threading.Event(), worker_cmd=worker(DONE))
    assert {v.id: v for v in discover(mc)}["1.0-test"].problem is None


def test_modified_official_files_are_never_overwritten_without_repair(tmp_path):
    mc = tmp_path / "mc"
    info = make_version(mc)
    m = manifest_for("1.0-test", info["json_sha1"])
    jar = mc / "versions/1.0-test/1.0-test.jar"
    jar.write_bytes(b"my jar mod")
    with pytest.raises(installer.InstallError, match="will not overwrite"):
        installer.install("1.0-test", mc, m, lambda *a: None, threading.Event(), worker_cmd=worker(DONE))
    assert jar.read_bytes() == b"my jar mod"
    assert not installer.marker_path(mc, "1.0-test").exists()
    # Repair moves the modified jar to backups before reinstalling (the fake worker
    # does not download, so verification then reports the missing jar).
    with pytest.raises(installer.InstallError, match="JAR is missing"):
        installer.install("1.0-test", mc, m, lambda *a: None, threading.Event(), repair=True, worker_cmd=worker(DONE))
    backups = list((mc / ".farlands" / "backups").iterdir())
    assert len(backups) == 1
    assert (backups[0] / "versions/1.0-test/1.0-test.jar").read_bytes() == b"my jar mod"
    assert "Nothing here is deleted" in (backups[0] / "README.txt").read_text()


def test_mod_loader_json_is_not_compared(tmp_path):
    mc = tmp_path / "mc"
    make_version(mc)
    child = mc / "versions" / "fabric-x"
    child.mkdir(parents=True)
    (child / "fabric-x.json").write_text(json.dumps({"id": "fabric-x", "inheritsFrom": "1.0-test", "mainClass": "x"}))
    assert installer.unfamiliar_files("fabric-x", mc, None) == []
    # A loader version launches with its own JAR (a copy of the parent's).
    assert installer.verify("fabric-x", mc) == ["The game JAR is missing."]
    (child / "fabric-x.jar").write_bytes((mc / "versions/1.0-test/1.0-test.jar").read_bytes())
    assert installer.verify("fabric-x", mc) == []
    orphan = mc / "versions" / "orphan"
    orphan.mkdir()
    (orphan / "orphan.json").write_text(json.dumps({"id": "orphan", "inheritsFrom": "9.9", "mainClass": "x"}))
    assert installer.verify("orphan", mc) == ["orphan needs Minecraft 9.9, which is not installed."]


def test_worker_provides_missing_loader_jar(tmp_path):
    from farlands.minecraft import install_worker

    mc = tmp_path / "mc"
    make_version(mc)
    child = mc / "versions" / "fabric-x"
    child.mkdir(parents=True)
    (child / "fabric-x.json").write_text(json.dumps({"id": "fabric-x", "inheritsFrom": "1.0-test", "mainClass": "x"}))

    class FakeMll:
        installed = []

        @staticmethod
        def install_minecraft_version(vid, path, callback=None):
            FakeMll.installed.append(vid)

    install_worker._provide_loader_jar("fabric-x", mc, FakeMll, {})
    assert FakeMll.installed == ["1.0-test"]
    assert (child / "fabric-x.jar").read_bytes() == (mc / "versions/1.0-test/1.0-test.jar").read_bytes()
    before = (child / "fabric-x.jar").stat().st_mtime_ns
    install_worker._provide_loader_jar("fabric-x", mc, FakeMll, {})  # never overwrites
    assert (child / "fabric-x.jar").stat().st_mtime_ns == before
