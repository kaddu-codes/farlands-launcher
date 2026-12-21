import pytest
from fake_game import fake_java, make_version

from farlands.minecraft import launcher

TOKEN = "eyJhbGciOiJIUzI1NiJ9.eyJ4c3RzIjoic2VjcmV0In0.c2lnbmF0dXJlLXRva2Vu"


def spec_for(mc, java_path, vid="1.0-test", **kw):
    return launcher.LaunchSpec(vid, mc, mc / "game", str(java_path), "Notch",
                               "069a79f444e94726a5befca90e38aaf5", TOKEN, ["-Xmx1G"], **kw)


@pytest.mark.parametrize("legacy", [False, True])
def test_command_and_readiness(tmp_path, legacy):
    mc = tmp_path / "mc"
    make_version(mc, legacy=legacy)
    java = fake_java(tmp_path / "jdk" / "java", 21)
    spec = spec_for(mc, java, width=1280, height=720)
    cmd = launcher.build_command(spec)
    assert cmd[0] == str(java) and "-Xmx1G" in cmd and "net.minecraft.client.main.Main" in cmd
    assert "Notch" in cmd and str(mc / "game") in cmd
    assert TOKEN in cmd  # the game needs it...
    assert launcher.check_ready(spec, cmd) == []
    if not legacy:
        assert "--width" in cmd and "1280" in cmd


def test_fullscreen_only_for_modern_versions(tmp_path):
    mc = tmp_path / "mc"
    make_version(mc, "modern")
    make_version(mc, "legacy", legacy=True)
    java = fake_java(tmp_path / "jdk" / "java", 21)
    assert "--fullscreen" in launcher.build_command(spec_for(mc, java, "modern", fullscreen=True))
    assert "--fullscreen" not in launcher.build_command(spec_for(mc, java, "legacy", fullscreen=True))


def test_readiness_catches_missing_files(tmp_path):
    mc = tmp_path / "mc"
    make_version(mc)
    spec = spec_for(mc, tmp_path / "nojava")
    cmd = launcher.build_command(spec)
    (mc / "libraries/org/example/lib/1.0/lib-1.0.jar").unlink()
    problems = launcher.check_ready(spec, cmd)
    assert any("Java not found" in p for p in problems) and any("classpath" in p for p in problems)


def test_run_logs_output_without_the_token(tmp_path):
    mc = tmp_path / "mc"
    make_version(mc)
    # A fake "game" that echoes its arguments (including the token) and fails.
    java = fake_java(tmp_path / "jdk" / "java", 21, extra='echo "args: $*"; echo "Session ID is token:$TOKEN_IN_ENV"; exit 7')
    spec = spec_for(mc, java)
    cmd = launcher.build_command(spec)
    pids = []
    result = launcher.run(spec, cmd, tmp_path / "logs", on_started=pids.append)
    text = result.log_path.read_text()
    assert result.exit_code == 7 and pids
    assert "args:" in text and TOKEN not in text and "[REDACTED]" in text
    assert all(TOKEN not in line for line in result.tail)
    assert (mc / "game").is_dir()  # the game directory is created for the game


def test_spec_repr_hides_token(tmp_path):
    assert TOKEN not in repr(spec_for(tmp_path, "java"))
