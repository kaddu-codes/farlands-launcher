"""A fake .minecraft with one example of every format discovery must handle."""

import json
import os
from pathlib import Path


def _version(root: Path, vid: str, data: dict | None, jar: bytes | None = b"PK\x03\x04jar"):
    folder = root / "versions" / vid
    folder.mkdir(parents=True)
    if data is not None:
        (folder / f"{vid}.json").write_text(json.dumps({"id": vid, **data}))
    if jar is not None:
        (folder / f"{vid}.jar").write_bytes(jar)
    return folder


def make(root: Path) -> Path:
    v = lambda vtype, t: {"type": vtype, "mainClass": "net.minecraft.client.main.Main", "releaseTime": t,
                          "downloads": {"client": {}}, "javaVersion": {"majorVersion": 21}}
    _version(root, "26.4.1", v("release", "2026-12-17T14:36:40+00:00"))
    _version(root, "1.21.10", v("release", "2025-10-07T09:17:23+00:00"))
    _version(root, "26.4-snapshot-8", v("snapshot", "2026-11-20T10:00:00+00:00"))
    _version(root, "b1.7.3", {"type": "old_beta", "mainClass": "net.minecraft.launchwrapper.Launch",
                              "releaseTime": "2011-07-07T22:00:00+00:00", "minecraftArguments": "${auth_player_name}",
                              "javaVersion": {"component": "jre-legacy", "majorVersion": 8}})
    _version(root, "a1.2.6", {"type": "old_alpha", "mainClass": "net.minecraft.launchwrapper.Launch",
                              "releaseTime": "2010-12-03T22:00:00+00:00"})
    _version(root, "fabric-loader-0.17.3-1.21.10", {
        "type": "release", "inheritsFrom": "1.21.10", "mainClass": "net.fabricmc.loader.impl.launch.knot.KnotClient",
        "releaseTime": "2025-10-10T06:07:30+0000",
        "libraries": [{"name": "net.fabricmc:sponge-mixin:0.16.5"}, {"name": "net.fabricmc:fabric-loader:0.17.3"}]})
    _version(root, "quilt-loader-0.29.0-1.21.10", {
        "type": "release", "inheritsFrom": "1.21.10", "mainClass": "org.quiltmc.loader.impl.launch.knot.KnotClient",
        "libraries": [{"name": "org.quiltmc:quilt-loader:0.29.0"}]})
    _version(root, "neoforge-21.1.227", {
        "type": "release", "inheritsFrom": "1.21.1", "mainClass": "cpw.mods.bootstraplauncher.BootstrapLauncher",
        "releaseTime": "2026-04-18T22:39:27.742982667",
        "libraries": [{"name": "net.neoforged.fancymodloader:loader:4.0.42"}],
        "arguments": {"game": ["--fml.neoForgeVersion", "21.1.227", "--launchTarget", "forgeclient"]}})
    _version(root, "1.20.1-forge-47.3.0", {
        "type": "release", "inheritsFrom": "1.20.1", "mainClass": "cpw.mods.bootstraplauncher.BootstrapLauncher",
        "arguments": {"game": ["--fml.forgeVersion", "47.3.0", "--fml.mcVersion", "1.20.1"]}})
    _version(root, "1.12.2-forge-14.23.5.2860", {
        "type": "release", "inheritsFrom": "1.12.2", "mainClass": "net.minecraft.launchwrapper.Launch",
        "minecraftArguments": "--tweakClass net.minecraftforge.fml.common.launcher.FMLTweaker",
        "libraries": [{"name": "net.minecraftforge:forge:1.12.2-14.23.5.2860"}]})
    _version(root, "1.20.1-OptiFine_HD_U_I6", {
        "type": "release", "inheritsFrom": "1.20.1", "mainClass": "net.minecraft.launchwrapper.Launch",
        "libraries": [{"name": "optifine:OptiFine:1.20.1_HD_U_I6"}]})
    prism = root / "versions" / "Beta 1.7.3 - Nostalgia Patch"
    prism.mkdir()
    (prism / "instance.cfg").write_text("InstanceType=OneSix\n")
    (prism / "mmc-pack.json").write_text('{"components": [], "formatVersion": 1}')
    _version(root, "broken-json", None, jar=None).joinpath("broken-json.json").write_text("{nope")
    _version(root, "1.19.4", v("release", "2023-03-14T12:56:18+00:00"), jar=b"")  # empty jar
    _version(root, "empty-folder", None, jar=None)
    _version(root, "not-a-version", {"components": []}, jar=None)
    (root / "versions" / "version_manifest_v2.json").write_text("{}")  # loose cache file
    return root


def snapshot(root: Path) -> dict:
    """Every path with its size, mtime and content, to prove nothing changed."""
    out = {}
    for dirpath, dirnames, filenames in os.walk(root):
        for name in dirnames + filenames:
            path = Path(dirpath) / name
            st = path.lstat()
            out[str(path.relative_to(root))] = (
                st.st_size, st.st_mtime_ns, path.read_bytes() if path.is_file() else None)
    return out
