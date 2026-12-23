"""Which profile an installation uses, and whether it needs switching at all."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from farlands.minecraft.installations import Installation, slugify
from farlands.minecraft.versions import Manifest
from farlands.profiles.switching import Inheritance

# 17w43a, the first 1.13 snapshot, saves keys by name (key.keyboard.w) instead of by number
# (17). Newer versions convert old files; older ones skip every key saved the new way.
NAMED_KEYS_SINCE = "2017-10-25"


def profile_id(inst: Installation) -> str:
    """Stable, one profile per installation (e.g. ``vanilla-1.21.1``)."""
    if inst.managed and inst.record is not None:
        return "custom-" + slugify(inst.record.id)
    if inst.local is not None and inst.local.loader:
        return slugify(inst.version_id)  # loader ids name the loader: fabric-loader-…
    return "vanilla-" + slugify(inst.version_id)


def uses_shared_dir(inst: Installation, minecraft_dir: Path) -> bool:
    """Only installations playing in the shared .minecraft are switched."""
    own = inst.record.game_dir if inst.record else None
    return not own or os.path.realpath(own) == os.path.realpath(minecraft_dir)


def profile_meta(inst: Installation) -> dict[str, Any]:
    return {"name": inst.display_name, "version": inst.version_id}


def needs_numeric_keys(inst: Installation, manifest: Manifest | None) -> bool:
    """Whether this Minecraft version cannot read keys saved by 1.13 or newer.

    Goes by the Minecraft version's date: a loader for an old version can be newer.
    False when the date is unknown.
    """
    game = (inst.local.game_version if inst.local else None) or inst.version_id
    official = manifest.by_id.get(game) if manifest else None
    released = official.release_time if official else ""
    if not released and inst.local and not inst.local.inherits_from:
        released = inst.local.release_time or ""
    return bool(released) and released[:10] < NAMED_KEYS_SINCE


@dataclass(frozen=True)
class ProfilePlan:
    """What the launch worker does before starting the game (decided in the GUI)."""

    profile_id: str
    meta: dict[str, Any]
    adopt: bool = False  # first use: back up the live files first
    adopt_owner: str | None = None  # the profile the live files belong to
    adopt_owner_meta: dict[str, Any] | None = None
    inheritance: Inheritance | None = None  # for creating profile_id if missing
