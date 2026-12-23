"""Mod loaders: which versions exist for a Minecraft version, and what they install as."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any

from farlands.services import network

NAMES = {"fabric": "Fabric", "quilt": "Quilt", "forge": "Forge", "neoforge": "NeoForge"}
META = {"fabric": "https://meta.fabricmc.net/v2/versions/loader",
        "quilt": "https://meta.quiltmc.org/v3/versions/loader"}
FORGE_VERSIONS = "https://maven.minecraftforge.net/net/minecraftforge/forge/maven-metadata.xml"
FORGE_RECOMMENDED = "https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json"
NEOFORGE_VERSIONS = "https://maven.neoforged.net/api/maven/versions/releases/net/neoforged/neoforge"
SHOWN = 15
OLDEST_FORGE = (1, 7, 10)  # older ones use formats that need special treatment


class LoaderError(Exception):
    """The list of versions could not be read. The message is user-readable."""


@dataclass(frozen=True)
class Loader:
    """One version of one mod loader, for one Minecraft version."""

    id: str
    game_version: str
    version: str

    @property
    def name(self) -> str:
        return NAMES[self.id]

    @property
    def version_id(self) -> str:
        """The name of its folder in ``versions/``, as the loaders' own installers choose it."""
        if self.id == "forge":
            return f"{self.game_version}-forge-{self.version}"
        if self.id == "neoforge":
            return f"neoforge-{self.version}"
        return f"{self.id}-loader-{self.version}-{self.game_version}"


@dataclass(frozen=True)
class Choices:
    versions: list[str]  # the newest few, newest first; empty: the loader does not support this Minecraft version
    suggested: str | None = None


def _order(version: str) -> tuple:
    """Sorts 0.20.0-beta.9 before 0.20.0, and 0.9 before 0.10."""
    numbers, _, extra = version.partition("-")
    prerelease = re.search(r"alpha|beta|pre|rc", extra) is not None
    return ([int(n) for n in re.findall(r"\d+", numbers)], not prerelease,
            [int(n) for n in re.findall(r"\d+", extra)])


def _stable(version: str) -> bool:
    return _order(version)[1]


def neoforge_game_version(version: str) -> str | None:
    """21.1.227 → 1.21.1, 26.4.1.5-beta → 26.4.1; None for experiments."""
    m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:\.(\d+))?(?:-beta)?", version)
    if not m or m[1] == "0":
        return None
    if int(m[1]) >= 26:  # Minecraft's version numbers start with the year since 26.1
        return f"{m[1]}.{m[2]}" + (f".{m[3]}" if m[3] != "0" else "")
    return f"1.{m[1]}" + (f".{m[2]}" if m[2] != "0" else "")


def available(loader_id: str, game_version: str, session: Any = None) -> Choices:
    """The versions of *loader_id* for *game_version*. Uses the network."""
    session = session or network.new_session()
    try:
        if loader_id in META:
            found = _from_meta(session, loader_id, game_version)
        elif loader_id == "forge":
            found = _forge(session, game_version)
        else:
            found = [v for v in _get(session, NEOFORGE_VERSIONS).json()["versions"]
                     if neoforge_game_version(v) == game_version]
        found = sorted(set(found), key=_order, reverse=True)
        suggested = _forge_recommended(session, game_version) if loader_id == "forge" and found else None
    except (ValueError, KeyError, TypeError, AttributeError):
        raise LoaderError(f"The list of {NAMES[loader_id]} versions could not be read.") from None
    if suggested not in found:
        suggested = next((v for v in found if _stable(v)), found[0] if found else None)
    return Choices(_shortlist(found, suggested), suggested)


def _shortlist(found: list[str], suggested: str | None) -> list[str]:
    """The newest few: some Minecraft versions have hundreds. Betas only if there is nothing else."""
    short = ([v for v in found if _stable(v)] or found)[:SHOWN]
    return short if suggested is None or suggested in short else [*short, suggested]


def _get(session: Any, url: str):
    response = network.request(session, "GET", url)
    if response.status_code != 200:
        raise LoaderError(f"{url.split('/')[2]} answered with an error ({response.status_code}). Try again later.")
    return response


def _from_meta(session: Any, loader_id: str, game_version: str) -> list[str]:
    response = network.request(session, "GET", f"{META[loader_id]}/{game_version}")
    if response.status_code in (400, 404):  # how the two say "not supported"
        return []
    if response.status_code != 200:
        raise LoaderError(f"{NAMES[loader_id]}'s server answered with an error ({response.status_code}). Try again later.")
    return [entry["loader"]["version"] for entry in response.json()]


def _forge(session: Any, game_version: str) -> list[str]:
    numbers = tuple(int(n) for n in re.findall(r"\d+", game_version))
    if not re.fullmatch(r"[\d.]+", game_version) or numbers < OLDEST_FORGE:
        return []
    everything = re.findall(r"<version>([^<]+)</version>", _get(session, FORGE_VERSIONS).text)
    if not everything:
        raise ValueError("no versions")
    return [v.split("-", 1)[1] for v in everything if v.startswith(f"{game_version}-")]


def _forge_recommended(session: Any, game_version: str) -> str | None:
    try:
        return _get(session, FORGE_RECOMMENDED).json()["promos"].get(f"{game_version}-recommended")
    except (network.NetworkError, LoaderError):
        return None  # only a suggestion
