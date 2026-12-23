"""First play of an installation: set up its profile."""

from __future__ import annotations

from typing import Any

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QLabel,
    QVBoxLayout,
    QWidget,
)

from farlands.profiles.mapping import ProfilePlan
from farlands.profiles.switching import Inheritance
from farlands.ui.classic import ClassicDialog

NO_OWNER = "\x00none"
DEFAULTS = "\x00defaults"


class ProfileSetupDialog(ClassicDialog):
    """Asks only what cannot be guessed safely; ``plan()`` gives the result."""

    def __init__(self, profile_id: str, meta: dict[str, Any], *, first_use: bool, live_files: bool,
                 existing: list[dict[str, Any]], others: list[tuple[str, dict[str, Any]]],
                 active: str | None, unreadable_keys: frozenset[str] = frozenset(),
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("New profile")
        self.profile_id, self.meta = profile_id, meta
        self.first_use = first_use
        self._unreadable_keys = unreadable_keys  # sources whose controls this version can't read
        name = meta.get("name", profile_id)
        layout = QVBoxLayout(self)
        intro = QLabel(f"<b>{name}</b> gets its own mods, config, options.txt and server list, kept "
                       "apart from your other installations. Worlds, resource packs and everything "
                       "else stay shared.")
        intro.setWordWrap(True)
        layout.addWidget(intro)

        # First use: who owns the files currently in .minecraft?
        self.owner = QComboBox()
        self.owner_box = QGroupBox("Your current files")
        if first_use and live_files:
            form = QVBoxLayout(self.owner_box)
            text = QLabel("Your .minecraft already has mods, config, options.txt or servers.dat. "
                          "Which installation are they from? A backup copy is kept in "
                          ".minecraft/.farlands/backups either way.")
            text.setWordWrap(True)
            form.addWidget(text)
            self.owner.addItem(f"{name} (this one)", profile_id)
            for pid, other in others:
                self.owner.addItem(other.get("name", pid), pid)
            self.owner.addItem("None of them: start fresh, keep only the backup", NO_OWNER)
            form.addWidget(self.owner)
            layout.addWidget(self.owner_box)
        self._others = dict(others)

        # Where the new profile's files come from.
        self.inherit_box = QGroupBox("Start its settings from")
        form = QFormLayout(self.inherit_box)
        self.source = QComboBox()
        self._existing = existing
        form.addRow("Copy from:", self.source)
        self.copy_options = QCheckBox("options.txt (video, controls, sound…)")
        self.copy_servers = QCheckBox("Server list")
        self.copy_mods = QCheckBox("Mods and config (only for the same mod loader and version)")
        self.copy_options.setChecked(True)
        self.copy_servers.setChecked(True)
        for box in (self.copy_options, self.copy_servers, self.copy_mods):
            form.addRow(box)
        self.keys_note = QLabel(f"{name} is too old to read controls saved by Minecraft 1.13 or newer, so "
                                "your key bindings would go back to its defaults.")
        self.keys_note.setWordWrap(True)
        form.addRow(self.keys_note)
        note = QLabel("This is a one-time copy: afterwards the profiles are independent.")
        note.setEnabled(False)
        form.addRow(note)
        layout.addWidget(self.inherit_box)
        self._active = active
        self._keys_unreadable = False
        self._fill_sources()
        self.owner.currentIndexChanged.connect(self._fill_sources)
        self.source.currentIndexChanged.connect(self._update_checks)
        self._source_chosen = False  # once the user picks a source, keep it
        self.source.activated.connect(lambda _i: setattr(self, "_source_chosen", True))

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QDialogButtonBox.StandardButton.Ok).setText("Continue")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _owner(self) -> str | None:
        if not (self.first_use and self.owner.count()):
            return self.profile_id if self.first_use else None
        data = self.owner.currentData()
        return None if data == NO_OWNER else data

    def _fill_sources(self) -> None:
        owner = self._owner()
        self.inherit_box.setVisible(not (self.first_use and owner == self.profile_id))
        previous = self.source.currentData()
        self.source.blockSignals(True)
        self.source.clear()
        self.source.addItem("Minecraft defaults (nothing copied)", DEFAULTS)
        choices = [(p["id"], p.get("name") or p["id"]) for p in self._existing]
        if self.first_use and owner not in (None, self.profile_id) and owner not in dict(choices):
            choices.append((owner, self._others.get(owner, {}).get("name", owner)))
        for pid, label in choices:
            self.source.addItem(label + ("  (last used)" if pid == (self._active or owner) else ""), pid)
        # Default: the profile played last (like Minecraft carrying settings over), never
        # "the highest version"; the user can pick any other. If this version couldn't read
        # that profile's controls, Minecraft's defaults are the better suggestion.
        chosen = getattr(self, "_source_chosen", False)
        wanted = previous if chosen else (self._active if not self.first_use else owner)
        if not chosen and wanted in self._unreadable_keys:
            wanted = DEFAULTS
        index = self.source.findData(wanted) if wanted else -1
        self.source.setCurrentIndex(max(index, 0))
        self.source.blockSignals(False)
        self._update_checks()

    def _update_checks(self) -> None:
        copying = self.source.currentData() != DEFAULTS
        for box in (self.copy_options, self.copy_servers, self.copy_mods):
            box.setEnabled(copying)
        unreadable = self.source.currentData() in self._unreadable_keys
        if unreadable != self._keys_unreadable:  # suggest once per change; the user may differ
            self.copy_options.setChecked(not unreadable)
            self._keys_unreadable = unreadable
        self.keys_note.setVisible(unreadable)
        self._fit_height()

    def _fit_height(self) -> None:
        """Grow for the wrapped note: Qt does not resize an open dialog by itself."""
        layout = self.layout()
        if self.isVisible():
            self.inherit_box.layout().activate()
            layout.activate()
            self.resize(self.width(), max(self.height(), layout.totalHeightForWidth(self.width())))

    def plan(self) -> ProfilePlan:
        owner = self._owner()
        source = self.source.currentData()
        inheritance = None
        if self.inherit_box.isVisibleTo(self) or not self.first_use:
            inheritance = Inheritance(
                source=None if source == DEFAULTS else source,
                options=self.copy_options.isChecked(), servers=self.copy_servers.isChecked(),
                mods_and_config=self.copy_mods.isChecked())
        owner_meta = self.meta if owner == self.profile_id else self._others.get(owner or "", None)
        return ProfilePlan(self.profile_id, self.meta, adopt=self.first_use, adopt_owner=owner,
                           adopt_owner_meta=owner_meta, inheritance=inheritance)
