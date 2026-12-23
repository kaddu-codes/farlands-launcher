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
    broken = tmp_path / "versions" / "broken" / "broken.json"  # fails without using the network
    broken.parent.mkdir(parents=True)
    broken.write_text("{nope")
    out = subprocess.run([sys.executable, "-m", "farlands", system.INSTALL_WORKER, "broken", str(tmp_path)],
                         capture_output=True, text=True, timeout=60)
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


def test_downloads_are_tried_again_when_a_server_does_not_answer(monkeypatch):
    import requests

    from farlands.minecraft import install_worker

    calls = []

    def flaky(self, method, url, **kwargs):
        calls.append(kwargs["timeout"])
        if len(calls) < 3:
            raise requests.ReadTimeout("no answer")
        return "answer"

    monkeypatch.setattr(requests.sessions.Session, "request", flaky)
    install_worker._patch_requests(waits=(0, 0, 0))
    assert requests.Session().get("https://example.invalid/") == "answer" and len(calls) == 3
    monkeypatch.setattr(requests.sessions.Session, "request",
                        lambda self, *a, **k: (_ for _ in ()).throw(requests.ConnectionError("down")))
    install_worker._patch_requests(waits=(0, 0))
    with pytest.raises(requests.ConnectionError):  # but not forever
        requests.Session().get("https://example.invalid/")


def test_a_library_listed_twice_is_not_downloaded_into_the_same_file_at_once(tmp_path):
    import threading
    import time
    import types
    from concurrent.futures import ThreadPoolExecutor

    from minecraft_launcher_lib.exceptions import InvalidChecksum

    from farlands.minecraft import install_worker

    busy, clashes, calls = set(), [], []
    other_file = threading.Event()

    def download_file(url, path, callback=None):
        if path in busy:
            clashes.append(path)
        busy.add(path)
        calls.append(path)
        if path == "a":
            assert other_file.wait(5)  # different files still download side by side
        else:
            other_file.set()
        time.sleep(0.02)
        busy.discard(path)
        if calls.count(path) == 1:
            raise InvalidChecksum(url, path, "expected", "found")  # damaged the first time
        return True

    module = types.SimpleNamespace(download_file=download_file)
    install_worker._patch_downloads(module)
    with ThreadPoolExecutor(4) as pool:
        assert all(pool.map(lambda path: module.download_file("url", path), ["a", "a", "b"]))
    assert not clashes and calls.count("a") == 3 and calls.count("b") == 2

    def broken(url, path):
        raise InvalidChecksum(url, path, "expected", "found")

    module = types.SimpleNamespace(download_file=broken)
    install_worker._patch_downloads(module)
    with pytest.raises(InvalidChecksum):
        module.download_file("url", "a")
