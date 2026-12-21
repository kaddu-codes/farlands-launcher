"""Which profile an installation uses, and whether it needs switching at all."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from farlands.minecraft.installations import Installation, slugify
from farlands.profiles.switching import Inheritance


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


@dataclass(frozen=True)
class ProfilePlan:
    """What the launch worker does before starting the game (decided in the GUI)."""

    profile_id: str
    meta: dict[str, Any]
    adopt: bool = False  # first use: back up the live files first
    adopt_owner: str | None = None  # the profile the live files belong to
    adopt_owner_meta: dict[str, Any] | None = None
    inheritance: Inheritance | None = None  # for creating profile_id if missing
