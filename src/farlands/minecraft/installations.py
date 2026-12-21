"""Farlands' installation list: discovered versions plus the user's own installations.

Records live in ``<.minecraft>/.farlands/installations.json``. Files of an
installation are never touched here: "remove" only hides a discovered version or
deletes Farlands' own record.
"""

from __future__ import annotations

import json
import re
import secrets
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from farlands.minecraft.discovery import LocalVersion
from farlands.minecraft.versions import TYPE_LABELS, Manifest, ManifestVersion
from farlands.utils.filesystem import atomic_write_text
from farlands.utils.jsonfile import read_object

FILE_NAME = "installations.json"
FORMAT_VERSION = 1
_SLUG = re.compile(r"[^a-z0-9._-]+")


@dataclass
class InstallationRecord:
    id: str
    version_id: str
    source: str = "custom"  # "custom" (made in Farlands) | "discovered" (found in versions/)
    name: str | None = None
    game_dir: str | None = None  # None: the shared game directory
    favourite: bool = False
    hidden: bool = False  # discovered versions removed from the list (files untouched)
    last_played: float | None = None
    extra: dict[str, Any] = field(default_factory=dict, repr=False)


@dataclass
class Installation:
    """What the UI shows: a record and/or a local version and/or a manifest entry."""

    key: str
    version_id: str
    record: InstallationRecord | None
    local: LocalVersion | None
    official: ManifestVersion | None

    @property
    def managed(self) -> bool:
        return self.record is not None and self.record.source == "custom"

    @property
    def installed(self) -> bool:
        return self.local is not None and self.local.downloaded and self.local.problem is None

    @property
    def favourite(self) -> bool:
        return bool(self.record and self.record.favourite)

    @property
    def last_played(self) -> float | None:
        return self.record.last_played if self.record else None

    @property
    def version_type(self) -> str | None:
        if self.local and self.local.type and not self.local.loader:
            return self.local.type
        if self.official:
            return self.official.type
        return self.local.type if self.local else None

    @property
    def default_name(self) -> str:
        local = self.local
        if local and local.loader:
            base = f"{local.loader} {local.loader_version}" if local.loader_version else local.loader
            return f"{base} · {local.game_version}" if local.game_version else base
        if local and not local.recognised:
            return local.id
        label = TYPE_LABELS.get(self.version_type or "", "")
        vid = self.version_id
        if self.version_type == "snapshot":
            if "-rc" in vid:
                label = "Release Candidate"
            elif "-pre" in vid:
                label = "Pre-release"
        # "b1.7.3" → "Beta 1.7.3", "a1.2.6" → "Alpha 1.2.6"
        if self.version_type in ("old_beta", "old_alpha") and vid[:1] in "ab" and vid[1:2].isdigit():
            vid = vid[1:]
        return f"{label} {vid}".strip()

    @property
    def display_name(self) -> str:
        return (self.record.name if self.record and self.record.name else None) or self.default_name

    @property
    def loader_label(self) -> str:
        if self.local and self.local.loader:
            return f"{self.local.loader} {self.local.loader_version or ''}".strip()
        return "Vanilla" if self.local is None or self.local.recognised else "Unknown"


def slugify(text: str) -> str:
    slug = _SLUG.sub("-", text.lower()).strip("-.")[:48]
    return slug or "installation"


class InstallationStore:
    def __init__(self, farlands_dir: Path) -> None:
        self.path = farlands_dir / FILE_NAME
        self.records: list[InstallationRecord] = []
        self._extra: dict[str, Any] = {}

    def load(self) -> InstallationStore:
        data = read_object(self.path) or {}
        self.records = []
        for raw in data.pop("installations", []) if isinstance(data.get("installations"), list) else []:
            if not isinstance(raw, dict) or not isinstance(raw.get("id"), str) or not isinstance(raw.get("version_id"), str):
                continue
            known = {k: raw.pop(k) for k in list(raw) if k in InstallationRecord.__dataclass_fields__ and k != "extra"}
            try:
                record = InstallationRecord(**known, extra=raw)
            except TypeError:
                continue
            self.records.append(record)
        data.pop("format_version", None)
        self._extra = data
        return self

    def save(self) -> None:
        out = dict(self._extra)
        out["format_version"] = FORMAT_VERSION
        rows = []
        for r in self.records:
            row = {k: v for k, v in asdict(r).items() if k != "extra"}
            rows.append({**r.extra, **row})
        out["installations"] = rows
        atomic_write_text(self.path, json.dumps(out, indent=2) + "\n")

    # --- queries -------------------------------------------------------------------

    def get(self, record_id: str) -> InstallationRecord | None:
        return next((r for r in self.records if r.id == record_id), None)

    def discovered_record(self, version_id: str) -> InstallationRecord | None:
        return next((r for r in self.records if r.source == "discovered" and r.version_id == version_id), None)

    # --- changes (caller saves) ----------------------------------------------------

    def add_custom(self, version_id: str, name: str | None, game_dir: str | None) -> InstallationRecord:
        base = slugify(name or version_id)
        rid = base
        while self.get(rid):
            rid = f"{base}-{secrets.token_hex(2)}"
        record = InstallationRecord(rid, version_id, "custom", name or None, game_dir or None)
        self.records.append(record)
        return record

    def record_for(self, inst: Installation) -> InstallationRecord:
        """The record behind *inst*, creating a 'discovered' record if needed."""
        if inst.record is not None:
            return inst.record
        record = InstallationRecord(f"discovered-{slugify(inst.version_id)}", inst.version_id, "discovered")
        while self.get(record.id):
            record.id = f"discovered-{slugify(inst.version_id)}-{secrets.token_hex(2)}"
        self.records.append(record)
        inst.record = record
        return record

    def remove_from_list(self, inst: Installation) -> None:
        """Remove from Farlands only. Never deletes game files."""
        if inst.managed:
            self.records = [r for r in self.records if r is not inst.record]
        else:
            self.record_for(inst).hidden = True

    def unhide(self, version_id: str) -> None:
        record = self.discovered_record(version_id)
        if record:
            record.hidden = False

    def show_discovered(self, version_id: str) -> None:
        """Make a discovered version appear in the selector (creating its record)."""
        record = self.discovered_record(version_id)
        if record is None:
            record = InstallationRecord(f"discovered-{slugify(version_id)}", version_id, "discovered")
            while self.get(record.id):
                record.id = f"discovered-{slugify(version_id)}-{secrets.token_hex(2)}"
            self.records.append(record)
        record.hidden = False


def build(
    store: InstallationStore, local: list[LocalVersion], manifest: Manifest | None
) -> list[Installation]:
    """Installations for the selector: favourites, then recent, then the rest."""
    by_id = {v.id: v for v in local}
    official = manifest.by_id if manifest else {}
    items: list[Installation] = []
    for record in store.records:
        if record.source == "custom":
            items.append(Installation(f"i:{record.id}", record.version_id, record,
                                      by_id.get(record.version_id), official.get(record.version_id)))
    for version in local:
        record = store.discovered_record(version.id)
        if record and record.hidden:
            continue
        if not version.downloaded and version.recognised and record is None:
            continue  # metadata only: listed in the Versions browser, not the selector
        items.append(Installation(f"v:{version.id}", version.id, record, version, official.get(version.id)))

    # Newest release first, then (stable sort) favourites, recently played, own installs.
    items.sort(key=_release_time, reverse=True)
    items.sort(key=lambda i: (not i.favourite, -(i.last_played or 0), not i.managed))
    return items


def _release_time(inst: Installation) -> str:
    """ISO date prefix (YYYY-MM-DDTHH:MM:SS); formats differ after the seconds."""
    if inst.local and inst.local.release_time:
        return inst.local.release_time[:19]
    return inst.official.release_time[:19] if inst.official else ""


def version_rows(local: list[LocalVersion], manifest: Manifest | None, store: InstallationStore) -> list[dict[str, Any]]:
    """Every version for the browser: the manifest plus local-only versions."""
    by_id = {v.id: v for v in local}
    favourites = {r.version_id for r in store.records if r.favourite}
    played = {r.version_id for r in store.records if r.last_played}
    hidden = {r.version_id for r in store.records if r.source == "discovered" and r.hidden}
    rows = []
    seen = set()
    for v in manifest.versions if manifest else []:
        lv = by_id.get(v.id)
        rows.append({"id": v.id, "type": v.type, "release_time": v.release_time,
                     "installed": bool(lv and lv.downloaded and lv.problem is None),
                     "local": lv, "favourite": v.id in favourites, "played": v.id in played,
                     "hidden": v.id in hidden})
        seen.add(v.id)
    for lv in local:
        if lv.id in seen:
            continue
        vtype = lv.type
        if lv.loader and manifest and lv.game_version in manifest.by_id:
            vtype = manifest.by_id[lv.game_version].type  # a loader takes its game's type
        rows.append({"id": lv.id, "type": vtype, "release_time": lv.release_time or "",
                     "installed": lv.downloaded and lv.problem is None, "local": lv,
                     "favourite": lv.id in favourites, "played": lv.id in played,
                     "hidden": lv.id in hidden})
    return rows
