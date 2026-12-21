import os
import shutil
import subprocess
import sys

import pytest

from farlands import __version__
from farlands.__main__ import main


def test_version(capsys):
    assert main(["--version"]) == 0
    assert __version__ in capsys.readouterr().out


def _unshare_works():
    if not shutil.which("unshare"):
        return False
    return subprocess.run(["unshare", "-rn", "true"], capture_output=True).returncode == 0


def _startup(tmp_path, prefix=()):
    env = dict(
        os.environ,
        QT_QPA_PLATFORM="offscreen",
        XDG_CONFIG_HOME=str(tmp_path / "cfg"),
        XDG_STATE_HOME=str(tmp_path / "state"),
        PYTHON_KEYRING_BACKEND="keyring.backends.null.Keyring",
    )
    return subprocess.run(
        [*prefix, sys.executable, "-m", "farlands", "--measure-startup"],
        env=env, capture_output=True, text=True, timeout=30,
    )


def _shown_ms(out):
    line = next(l for l in out.splitlines() if l.startswith("startup:"))
    return int(line.split("shown=")[1].split("ms")[0])


def test_gui_starts_and_quits(tmp_path):
    result = _startup(tmp_path)
    assert result.returncode == 0, result.stderr
    assert _shown_ms(result.stdout) < 1500  # generous for CI; real target is ~300 ms warm
    assert "account=signed_out" in result.stdout


@pytest.mark.skipif(not _unshare_works(), reason="unprivileged network namespaces unavailable")
def test_gui_starts_with_networking_disabled(tmp_path):
    """Start-up with the internet disconnected (no network namespace at all)."""
    result = _startup(tmp_path, prefix=("unshare", "-rn"))
    assert result.returncode == 0, result.stderr
    assert _shown_ms(result.stdout) < 1500
    assert "account=signed_out" in result.stdout


def test_startup_does_not_import_network_code():
    code = "import sys, farlands.application as a; print(sorted(m for m in ('requests','http.server','farlands.auth.flow') if m in sys.modules))"
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, timeout=30,
                         env=dict(os.environ, QT_QPA_PLATFORM="offscreen"))
    assert out.stdout.strip() == "[]", out.stderr
