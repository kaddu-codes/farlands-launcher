"""Mod loaders: version lists, installing, and choosing one in the Add version window."""

import json
import sys
import threading

import pytest
from conftest import FakeResponse, FakeSession, wait_until
from fake_game import make_version

from farlands.minecraft import install_worker, installer, loaders
from farlands.minecraft.loaders import Choices, Loader
from farlands.ui import version_browser
from farlands.ui.version_browser import VersionBrowser


class Text(FakeResponse):
    def __init__(self, text):
        super().__init__(200)
        self.text = text


def test_fabric_and_quilt_lists_are_sorted_and_suggest_a_stable_version():
    body = [{"loader": {"version": v}} for v in ("0.20.0-beta.9", "0.9.1", "0.30.2", "0.31.0-beta.2", "0.20.0")]
    choices = loaders.available("quilt", "1.21.1", FakeSession({"quiltmc.org": FakeResponse(200, body)}))
    assert choices == Choices(["0.30.2", "0.20.0", "0.9.1"], "0.30.2")
    for status in (400, 404):  # unsupported Minecraft version
        assert loaders.available("fabric", "b1.7.3", FakeSession({"fabric": FakeResponse(status, [])})).versions == []
    with pytest.raises(loaders.LoaderError, match="error \\(500\\)"):
        loaders.available("fabric", "1.21.1", FakeSession({"fabric": FakeResponse(500)}))
    with pytest.raises(loaders.LoaderError, match="could not be read"):
        loaders.available("fabric", "1.21.1", FakeSession({"fabric": FakeResponse(200, {"odd": 1})}))


def test_forge_suggests_the_recommended_version():
    xml = Text("<version>1.20.1-47.4.5</version><version>1.20.1-47.10.0</version><version>1.20-46.0.1</version>"
               "<version>1.5.2-7.8.1.738</version>")
    promos = FakeResponse(200, {"promos": {"1.20.1-recommended": "47.4.5"}})
    session = FakeSession({"maven-metadata": xml, "promotions": promos})
    assert loaders.available("forge", "1.20.1", session) == Choices(["47.10.0", "47.4.5"], "47.4.5")
    assert loaders.available("forge", "1.5.2", session).versions == []  # too old
    assert loaders.available("forge", "26w51a", session).versions == []


def test_long_lists_are_cut_but_keep_the_recommended_version():
    xml = Text("".join(f"<version>1.12.2-14.23.5.{n}</version>" for n in range(2500, 2855)))
    promos = FakeResponse(200, {"promos": {"1.12.2-recommended": "14.23.5.2600"}})
    choices = loaders.available("forge", "1.12.2", FakeSession({"maven-metadata": xml, "promotions": promos}))
    assert choices.versions[0] == "14.23.5.2854" and len(choices.versions) == loaders.SHOWN + 1
    assert choices.versions[-1] == choices.suggested == "14.23.5.2600"
    betas = [{"loader": {"version": f"0.1.0-beta.{n}"}} for n in range(40)]  # nothing else exists yet
    choices = loaders.available("quilt", "x", FakeSession({"quiltmc": FakeResponse(200, betas)}))
    assert len(choices.versions) == loaders.SHOWN and choices.suggested == "0.1.0-beta.39"


def test_neoforge_version_numbers():
    f = loaders.neoforge_game_version
    assert [f(v) for v in ("21.1.227", "21.0.5-beta", "26.4.1.5-beta", "26.2.0.95")] == ["1.21.1", "1.21", "26.4.1", "26.2"]
    assert f("0.25w14craftmine.3-beta") is None and f("26.1.0.0-alpha.1+snapshot-1") is None


def test_folder_names():
    assert Loader("fabric", "1.21.1", "0.17.3").version_id == "fabric-loader-0.17.3-1.21.1"
    assert Loader("forge", "1.20.1", "47.4.5").version_id == "1.20.1-forge-47.4.5"
    assert Loader("neoforge", "1.21.1", "21.1.227").version_id == "neoforge-21.1.227"


FABRIC = Loader("fabric", "1.0-test", "0.17.3")
# Stands in for the real worker: notes its arguments and writes the loader's version file.
WORKER = """
import json, sys
from pathlib import Path
vid, mc, *loader = sys.argv[1:]
mc = Path(mc)
with open(mc / "calls.txt", "a") as f: f.write(" ".join([vid, *loader]) + "\\n")
if (mc / "fail").exists():
    print(json.dumps({"error": "server is gone"})); sys.exit(1)
folder = mc / "versions" / vid
folder.mkdir(parents=True, exist_ok=True)
(folder / f"{vid}.json").write_text(json.dumps({"id": vid, "inheritsFrom": loader[1], "mainClass": "x",
    "libraries": [{"name": "net.fabricmc:fabric-loader:0.17.3", "downloads": {}}]}))
(folder / f"{vid}.jar").write_bytes((mc / "versions" / loader[1] / f"{loader[1]}.jar").read_bytes())
print(json.dumps({"done": True}))
"""


def test_interrupted_loader_install_resumes_with_the_loader(tmp_path):
    mc = tmp_path / "mc"
    make_version(mc)
    cmd = [sys.executable, "-c", WORKER, FABRIC.version_id, str(mc)]
    run = lambda **kw: installer.install(FABRIC.version_id, mc, None, lambda *a: None, threading.Event(),
                                         worker_cmd=cmd, **kw)
    (mc / "fail").touch()
    with pytest.raises(installer.InstallError, match="server is gone"):
        run(loader=FABRIC)
    marker = installer.marker_path(mc, FABRIC.version_id)
    assert json.loads(marker.read_text())["loader"] == {"id": "fabric", "game_version": "1.0-test", "version": "0.17.3"}
    (mc / "fail").unlink()
    run()  # what the Install button does: it only knows the version
    assert not marker.exists()
    line = f"{FABRIC.version_id} fabric 1.0-test 0.17.3"
    assert (mc / "calls.txt").read_text().splitlines() == [line, line]


def test_repairing_forge_runs_its_installer_again(tmp_path):
    folder = tmp_path / "versions" / "1.20.1-forge-47.3.0"
    folder.mkdir(parents=True)
    (folder / "1.20.1-forge-47.3.0.json").write_text(json.dumps({
        "id": "1.20.1-forge-47.3.0", "inheritsFrom": "1.20.1", "mainClass": "x",
        "arguments": {"game": ["--fml.forgeVersion", "47.3.0"]}}))
    assert installer._unfinished_loader("1.20.1-forge-47.3.0", tmp_path, repair=False) is None
    assert installer._unfinished_loader("1.20.1-forge-47.3.0", tmp_path, repair=True) == Loader("forge", "1.20.1", "47.3.0")


def test_loader_profile_must_be_the_one_asked_for(tmp_path, monkeypatch):
    import requests

    class Answer(FakeResponse):
        def raise_for_status(self):
            pass

    body = {"id": FABRIC.version_id, "inheritsFrom": "1.0-test", "mainClass": "x"}
    monkeypatch.setattr(requests, "get", lambda url: Answer(200, {**body, "id": "../evil"}))
    with pytest.raises(RuntimeError, match="unexpected"):
        install_worker._write_loader_profile(FABRIC, tmp_path)
    assert not (tmp_path / "versions").exists()
    monkeypatch.setattr(requests, "get", lambda url: Answer(200, body))
    install_worker._write_loader_profile(FABRIC, tmp_path)
    assert (tmp_path / "versions" / FABRIC.version_id / f"{FABRIC.version_id}.json").is_file()


def row(vid, kind="release"):
    return {"id": vid, "type": kind, "release_time": "", "installed": False, "local": None,
            "favourite": False, "played": False, "hidden": False}


def test_choosing_a_loader_in_the_add_version_window(qapp, monkeypatch):
    asked = []

    def available(loader_id, game):
        asked.append((loader_id, game))
        return Choices(["0.18.0", "0.17.3"], "0.17.3") if game != "b1.7.3" else Choices([])

    monkeypatch.setattr(version_browser.loaders, "available", available)
    d = VersionBrowser([row("1.21.1"), row("1.20.1"), row("b1.7.3", "old_beta")], True)
    d.list.setCurrentRow(0)
    assert d.use_button.isEnabled() and d.use_button.text() == "Use this version"
    d.loader_combo.setCurrentIndex(d.loader_combo.findData("fabric"))
    assert d.use_button.text() == "Install Fabric" and not d.use_button.isEnabled()  # list not here yet
    d.list.setCurrentRow(1)
    d.list.setCurrentRow(0)
    assert wait_until(d.use_button.isEnabled)
    assert asked == [("fabric", "1.21.1")]  # not one request per row passed
    assert d.loader_version.currentText() == "0.17.3"
    d.list.setCurrentRow(2)
    assert wait_until(lambda: "does not support b1.7.3" in d.loader_note.text())
    assert not d.use_button.isEnabled()
    d.list.setCurrentRow(0)
    d.accept()
    assert d.selected_loader == Loader("fabric", "1.21.1", "0.17.3")


def test_unreachable_loader_server_is_explained(qapp, monkeypatch):
    def available(*_):
        raise version_browser.NetworkError("Could not reach meta.fabricmc.net: ConnectionError")

    monkeypatch.setattr(version_browser.loaders, "available", available)
    d = VersionBrowser([row("1.21.1")], True)
    d.list.setCurrentRow(0)
    d.loader_combo.setCurrentIndex(1)
    assert wait_until(lambda: "Could not reach meta.fabricmc.net" in d.loader_note.text())
    assert not d.use_button.isEnabled()
    d.loader_combo.setCurrentIndex(0)
    assert d.use_button.isEnabled() and d.loader_note.text() == ""


def test_jar_made_by_forge_is_judged_by_its_contents(tmp_path):
    import io
    import zipfile

    make_version(tmp_path)
    path = tmp_path / "versions" / "1.0-test" / "1.0-test.json"
    data = json.loads(path.read_text())
    data["libraries"].append({"name": "net.minecraftforge:forge:1:client", "downloads": {"artifact": {
        "path": "forge-client.jar", "url": "", "sha1": "0" * 40, "size": 12345}}})
    path.write_text(json.dumps(data))
    jar = tmp_path / "libraries" / "forge-client.jar"
    check = lambda deep: installer.verify("1.0-test", tmp_path, None, deep=deep)
    assert "missing" in check(False)[0]
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        z.writestr("a.class", b"x" * 100)
    jar.write_bytes(buffer.getvalue())  # not the size or checksum Forge names, but whole
    assert check(False) == check(True) == []
    jar.write_bytes(buffer.getvalue().replace(b"x" * 100, b"x" * 99 + b"y"))
    assert "damaged" in check(True)[0]
    jar.write_bytes(b"half a file")
    assert "damaged" in check(False)[0]
