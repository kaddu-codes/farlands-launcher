"""Differences between Linux and Windows, and between source and bundled builds."""

import subprocess
import sys

import pytest

from farlands.auth import token_store
from farlands.utils import system


def test_long_tokens_are_split_for_windows(monkeypatch, memory_keyring):
    monkeypatch.setattr(token_store, "WINDOWS", True)
    token = "".join(chr(65 + i % 26) for i in range(3500))
    assert token_store.save_refresh_token(token)
    assert len(memory_keyring.store) == 5 and max(map(len, memory_keyring.store.values())) <= 1280
    assert token_store.load_refresh_token() == token
    token_store.delete_refresh_token()
    assert memory_keyring.store == {}
    assert token_store.save_refresh_token("short") and token_store.load_refresh_token() == "short"


def test_lock_is_exclusive_and_released(tmp_path):
    path = tmp_path / "lock"
    with open(path, "w") as first, open(path, "w") as second:
        with system.exclusive_lock(first):
            with pytest.raises(BlockingIOError), system.exclusive_lock(second):
                pass
        with system.exclusive_lock(second):
            pass


def test_bundled_build_starts_itself_as_installer(monkeypatch):
    assert system.install_worker_command()[1:] == ["-m", "farlands.minecraft.install_worker"]
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    assert system.install_worker_command() == [sys.executable, system.INSTALL_WORKER]


def test_install_worker_argument_reaches_the_worker(tmp_path):
    out = subprocess.run([sys.executable, "-m", "farlands", system.INSTALL_WORKER, "no-such-version", str(tmp_path)],
                         capture_output=True, text=True, timeout=60,
                         env={**__import__("os").environ, "HTTPS_PROXY": "http://127.0.0.1:9"})
    assert out.returncode == 1 and '"error"' in out.stdout


@pytest.mark.skipif(system.WINDOWS, reason="Linux only")
def test_bundle_libraries_are_kept_from_other_programs(monkeypatch):
    import os

    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("LD_LIBRARY_PATH", "/bundle")
    monkeypatch.setenv("LD_LIBRARY_PATH_ORIG", "/theirs")
    system.restore_library_path()
    assert os.environ["LD_LIBRARY_PATH"] == "/theirs"
    system.restore_library_path()
    assert "LD_LIBRARY_PATH" not in os.environ
