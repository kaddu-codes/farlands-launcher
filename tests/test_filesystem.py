import os

import pytest

from farlands.utils.filesystem import atomic_write_text


def test_creates_and_replaces(tmp_path):
    target = tmp_path / "a" / "b.json"
    atomic_write_text(target, "one")
    atomic_write_text(target, "two")
    assert target.read_text() == "two"
    assert os.listdir(target.parent) == ["b.json"]  # no temp files left


def test_failure_keeps_original_and_cleans_up(tmp_path, monkeypatch):
    target = tmp_path / "s.json"
    target.write_text("original")

    def boom(src, dst):
        raise OSError("disk full")

    monkeypatch.setattr(os, "replace", boom)
    with pytest.raises(OSError):
        atomic_write_text(target, "new")
    assert target.read_text() == "original"
    assert os.listdir(tmp_path) == ["s.json"]
