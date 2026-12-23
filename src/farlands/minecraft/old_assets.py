"""Sounds and language files where Minecraft before 1.7.3 looks for them.

Assets are stored by hash. Newer versions read them that way, older ones need real file
names, and the asset index says which kind it is:

- ``map_to_resources`` (before 1.6): ``resources/`` in the game directory
- ``virtual`` (1.6 to 1.7.2): ``assets/virtual/legacy/``
"""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Any

from farlands.utils.system import replace


def _index(data: dict[str, Any], minecraft_dir: Path) -> dict[str, Any]:
    info = data.get("assetIndex")
    name = data.get("assets") or (info.get("id") if isinstance(info, dict) else None)
    if not isinstance(name, str):
        return {}
    try:
        index = json.loads((minecraft_dir / "assets" / "indexes" / f"{name}.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return index if isinstance(index, dict) else {}


def virtual_dir(minecraft_dir: Path) -> Path:
    return minecraft_dir / "assets" / "virtual" / "legacy"


def folder(data: dict[str, Any], minecraft_dir: Path, game_dir: Path) -> Path | None:
    """Where this version wants its assets by name; None if it reads them by hash."""
    index = _index(data, minecraft_dir)
    if index.get("map_to_resources"):
        return game_dir / "resources"
    return virtual_dir(minecraft_dir) if index.get("virtual") else None


def prepare(data: dict[str, Any], minecraft_dir: Path, game_dir: Path,
            progress: Callable[[str], None] = lambda text: None) -> int:
    """Copy the missing files into place; existing files are never touched. Returns the count."""
    target = folder(data, minecraft_dir, game_dir)
    if target is None:
        return 0
    copied = 0
    for name, obj in _index(data, minecraft_dir).get("objects", {}).items():
        rel = PurePosixPath(name)
        if rel.is_absolute() or ".." in rel.parts or not isinstance(obj, dict):
            continue
        dest = target / rel
        source = minecraft_dir / "assets" / "objects" / str(obj.get("hash"))[:2] / str(obj.get("hash"))
        if os.path.lexists(dest) or not source.is_file():
            continue
        if not copied:
            progress("Preparing sounds for this old version…")
        dest.parent.mkdir(parents=True, exist_ok=True)
        # Copies, not links: a player may edit these, and the originals are shared.
        partial = dest.with_name(dest.name + ".farlands-tmp")
        shutil.copyfile(source, partial)
        replace(partial, dest)
        copied += 1
    return copied
