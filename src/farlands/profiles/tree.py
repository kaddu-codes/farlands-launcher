"""Copying and comparing the profile items (files and whole directories)."""

from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path

Manifest = dict[str, tuple]


def _sha1(path: Path) -> str:
    digest = hashlib.sha1()
    with open(path, "rb") as handle:
        for block in iter(lambda: handle.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


def manifest(path: Path) -> Manifest | None:
    """Every entry under *path* with type, size and SHA-1; None if *path* is absent.

    Symlinks are recorded, never followed.
    """
    if not os.path.lexists(path):
        return None
    if path.is_symlink():
        return {"": ("l", os.readlink(path))}
    if path.is_file():
        return {"": ("f", path.stat().st_size, _sha1(path))}
    out: Manifest = {"": ("d",)}
    for dirpath, dirnames, filenames in os.walk(path, followlinks=False):
        base = Path(dirpath)
        for name in dirnames + filenames:
            p = base / name
            rel = str(p.relative_to(path))
            if p.is_symlink():
                out[rel] = ("l", os.readlink(p))
            elif p.is_dir():
                out[rel] = ("d",)
            else:
                out[rel] = ("f", p.stat().st_size, _sha1(p))
    return out


def copy(src: Path, dst: Path) -> None:
    """Copy a file or directory tree (with metadata, symlinks as symlinks)."""
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_symlink():
        os.symlink(os.readlink(src), dst, target_is_directory=src.is_dir())
    elif src.is_dir():
        shutil.copytree(src, dst, symlinks=True)
    else:
        shutil.copy2(src, dst, follow_symlinks=False)


def remove(path: Path) -> None:
    if path.is_symlink() or path.is_file():
        path.unlink()
    elif path.is_dir():
        shutil.rmtree(path)


def total_size(path: Path) -> int:
    m = manifest(path) or {}
    return sum(e[1] for e in m.values() if e[0] == "f")
