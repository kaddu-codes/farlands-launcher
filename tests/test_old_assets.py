"""Old versions read sounds by file name, from folders the launcher has to fill."""

import json

import pytest
from fake_game import fake_java, make_version, sha1

from farlands.minecraft import launcher, old_assets


@pytest.fixture
def version(tmp_path):
    def build(**flags):
        mc = tmp_path / "mc"
        data = make_version(mc, legacy=True)["data"]
        data["minecraftArguments"] = "${auth_player_name} --gameDir ${game_directory} --assetsDir ${game_assets}"
        (mc / "versions/1.0-test/1.0-test.json").write_text(json.dumps(data))
        path = mc / "assets/indexes/test.json"
        index = json.loads(path.read_text())
        index["objects"]["../../outside.txt"] = {"hash": sha1(b"sound"), "size": 5}
        path.write_text(json.dumps({**index, **flags}))
        return mc, data
    return build


@pytest.mark.parametrize(("flags", "where"), [
    ({"map_to_resources": True}, "game/resources"), ({"virtual": True}, "assets/virtual/legacy")])
def test_files_are_put_where_the_version_looks(version, tmp_path, flags, where):
    mc, data = version(**flags)
    messages = []
    assert old_assets.prepare(data, mc, mc / "game", messages.append) == 1 and len(messages) == 1
    assert (mc / where / "minecraft/sounds/x.ogg").read_bytes() == b"sound"
    assert not list(tmp_path.rglob("outside.txt"))  # names cannot escape the folder
    assert not list(mc.rglob("*.farlands-tmp"))
    spec = launcher.LaunchSpec("1.0-test", mc, mc / "game", str(fake_java(tmp_path / "java", 8)), "Notch", "u", "t")
    command = launcher.build_command(spec)
    assert command[command.index("--assetsDir") + 1] == str(mc / where)
    # Again: nothing to do, and a player's own sound stays.
    (mc / where / "minecraft/sounds/x.ogg").write_bytes(b"mine")
    assert old_assets.prepare(data, mc, mc / "game", messages.append) == 0 and len(messages) == 1
    assert (mc / where / "minecraft/sounds/x.ogg").read_bytes() == b"mine"


def test_modern_versions_are_left_alone(version):
    mc, data = version()
    assert old_assets.prepare(data, mc, mc / "game") == 0
    assert not (mc / "game").exists() and not (mc / "assets/virtual").exists()
