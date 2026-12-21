"""Mojang's official version manifest, cached and revalidated.

The cache lives in ``<.minecraft>/.farlands/cache/``. Start-up reads only the cache;
``ManifestCache.refresh`` runs in the background with a conditional request, and a
failed or invalid download never replaces a good cache.
"""

from __future__ import annotations

import json
import logging
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from farlands.services.network import new_session, request
from farlands.utils.filesystem import atomic_write_text
from farlands.utils.jsonfile import read_object

log = logging.getLogger(__name__)

MANIFEST_URL = "https://piston-meta.mojang.com/mc/game/version_manifest_v2.json"
TYPES = ("release", "snapshot", "old_beta", "old_alpha")
TYPE_LABELS = {"release": "Release", "snapshot": "Snapshot", "old_beta": "Beta", "old_alpha": "Alpha"}


class ManifestError(Exception):
    """The downloaded manifest is not usable."""


@dataclass(frozen=True)
class ManifestVersion:
    id: str
    type: str
    url: str
    sha1: str
    release_time: str


@dataclass
class Manifest:
    latest_release: str | None
    latest_snapshot: str | None
    versions: list[ManifestVersion]
    fetched_at: float | None = None  # epoch seconds of the last successful check
    by_id: dict[str, ManifestVersion] = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self.by_id = {v.id: v for v in self.versions}


def parse(data: Any) -> Manifest:
    if not isinstance(data, dict) or not isinstance(data.get("versions"), list):
        raise ManifestError("not a version manifest")
    versions = []
    for entry in data["versions"]:
        try:
            versions.append(
                ManifestVersion(
                    str(entry["id"]), str(entry["type"]), str(entry["url"]),
                    str(entry.get("sha1", "")), str(entry.get("releaseTime", "")),
                )
            )
        except (KeyError, TypeError):
            continue  # skip malformed entries, keep the rest
    if not versions:
        raise ManifestError("the manifest lists no versions")
    latest = data.get("latest") if isinstance(data.get("latest"), dict) else {}
    return Manifest(latest.get("release"), latest.get("snapshot"), versions)


@dataclass
class RefreshResult:
    manifest: Manifest
    changed: bool


class ManifestCache:
    def __init__(self, cache_dir: Path) -> None:
        self.path = cache_dir / "version_manifest_v2.json"
        self.meta_path = cache_dir / "version_manifest_v2.meta.json"

    def load(self) -> Manifest | None:
        """The cached manifest, or None. Never touches the network."""
        data = read_object(self.path, keep_corrupt=False)  # a cache can be re-downloaded
        if data is None:
            return None
        try:
            manifest = parse(data)
        except ManifestError:
            return None
        meta = read_object(self.meta_path, keep_corrupt=False) or {}
        fetched = meta.get("fetched_at")
        manifest.fetched_at = float(fetched) if isinstance(fetched, (int, float)) else None
        return manifest

    def refresh(self, session: Any = None) -> RefreshResult:
        """Revalidate against Mojang. Raises NetworkError or ManifestError on failure."""
        meta = read_object(self.meta_path, keep_corrupt=False) or {}
        cached = self.load()
        headers = {}
        if cached is not None:
            if isinstance(meta.get("etag"), str):
                headers["If-None-Match"] = meta["etag"]
            if isinstance(meta.get("last_modified"), str):
                headers["If-Modified-Since"] = meta["last_modified"]
        resp = request(session or new_session(), "GET", MANIFEST_URL, headers=headers)
        now = time.time()
        if resp.status_code == 304 and cached is not None:
            meta["fetched_at"] = now
            self._write_meta(meta)
            cached.fetched_at = now
            return RefreshResult(cached, changed=False)
        if resp.status_code != 200:
            raise ManifestError(f"Mojang answered HTTP {resp.status_code}")
        try:
            data = resp.json()
        except ValueError:
            raise ManifestError("Mojang sent an unreadable manifest") from None
        manifest = parse(data)
        atomic_write_text(self.path, json.dumps(data, separators=(",", ":")))
        self._write_meta({
            "etag": resp.headers.get("ETag"),
            "last_modified": resp.headers.get("Last-Modified"),
            "fetched_at": now,
        })
        manifest.fetched_at = now
        changed = cached is None or [v.id for v in cached.versions] != [v.id for v in manifest.versions]
        return RefreshResult(manifest, changed)

    def _write_meta(self, meta: dict[str, Any]) -> None:
        atomic_write_text(self.meta_path, json.dumps(meta, indent=2) + "\n")
