"""Create or edit an installation: name, game directory, favourite, remove-from-list."""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from farlands.minecraft.installations import Installation
from farlands.minecraft.versions import TYPE_LABELS
from farlands.ui.classic import ClassicDialog
from farlands.utils import paths


def describe(inst: Installation, minecraft_dir: Path | None = None) -> list[tuple[str, str]]:
    """Facts about an installation for dialogs and the sidebar."""
    rows = [("Version", inst.version_id),
            ("Type", TYPE_LABELS.get(inst.version_type or "", "Unknown")),
            ("Loader", inst.loader_label)]
    if inst.managed:
        rows.append(("Source", "Farlands installation"))
    elif inst.local is not None:
        rows.append(("Source", "Found in versions/"))
    if inst.local is None:
        rows.append(("Status", "Not installed"))
    elif inst.local.problem:
        rows.append(("Status", inst.local.problem))
    elif not inst.local.downloaded:
        rows.append(("Status", "Game files not downloaded yet"))
    else:
        rows.append(("Status", "Installed"))
    played = inst.last_played
    rows.append(("Last played", time.strftime("%d %b %Y", time.localtime(played)) if played else "Never with Farlands"))
    if inst.local is not None and inst.local.size_bytes:
        mb = inst.local.size_bytes / 1_048_576
        rows.append(("Size", f"{mb:.0f} MB (version files)" if mb >= 1 else "under 1 MB (version files)"))
    if minecraft_dir is not None:
        from farlands.profiles.mapping import profile_id, uses_shared_dir

        if not uses_shared_dir(inst, minecraft_dir):
            rows.append(("Profile", "Not needed: uses its own game directory"))
        else:
            pid = profile_id(inst)
            exists = (minecraft_dir / ".farlands" / "profiles" / pid / "profile.json").is_file()
            rows.append(("Profile", f".farlands/profiles/{pid}" if exists else "Created when you first play it"))
    return rows


class InstallationDialog(ClassicDialog):
    """``result_action`` is "save", "remove", "verify", "repair", "backup" or None."""

    def __init__(self, inst: Installation, shared_dir: Path, new: bool = False,
                 parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.inst = inst
        self.shared_dir = shared_dir
        self.result_action: str | None = None
        self.setWindowTitle("New installation" if new else "Edit installation")
        record = inst.record
        self._game_dir = record.game_dir if record else None

        layout = QVBoxLayout(self)
        form = QFormLayout()
        self.name_edit = QLineEdit(record.name if record and record.name else "")
        self.name_edit.setPlaceholderText(inst.default_name)
        form.addRow("Name:", self.name_edit)
        for label, value in describe(inst, shared_dir):
            text = QLabel(value)
            text.setWordWrap(True)
            form.addRow(f"{label}:", text)

        dir_row = QHBoxLayout()
        self.dir_label = QLabel()
        self.dir_label.setWordWrap(True)
        browse = QPushButton("Browse…")
        shared = QPushButton("Shared")
        browse.clicked.connect(self._browse)
        shared.clicked.connect(self._use_shared)
        dir_row.addWidget(self.dir_label, 1)
        dir_row.addWidget(browse)
        dir_row.addWidget(shared)
        form.addRow("Game directory:", dir_row)
        self.favourite = QCheckBox("Favourite")
        self.favourite.setChecked(inst.favourite)
        form.addRow("", self.favourite)
        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        if not new and inst.local is not None and inst.local.recognised:
            verify = buttons.addButton("Verify files", QDialogButtonBox.ButtonRole.ActionRole)
            verify.setToolTip("Check every game file against Mojang's checksums.")
            verify.clicked.connect(lambda: self._finish("verify"))
            repair = buttons.addButton("Repair", QDialogButtonBox.ButtonRole.ActionRole)
            repair.setToolTip("Download missing or damaged files again. Modified official files "
                              "are moved to .farlands/backups first.")
            repair.clicked.connect(lambda: self._finish("repair"))
        if not new and inst.local is not None and inst.local.recognised:
            from farlands.profiles.mapping import profile_id, uses_shared_dir

            if uses_shared_dir(inst, shared_dir) and (
                    shared_dir / ".farlands" / "profiles" / profile_id(inst) / "profile.json").is_file():
                backup = buttons.addButton("Back up profile", QDialogButtonBox.ButtonRole.ActionRole)
                backup.setToolTip("Copy this installation's mods, config, options.txt and server "
                                  "list to .farlands/backups. Backups are never deleted.")
                backup.clicked.connect(lambda: self._finish("backup"))
        if not new:
            remove = buttons.addButton("Remove from list", QDialogButtonBox.ButtonRole.DestructiveRole)
            remove.setToolTip("Removes it from Farlands' list only. No files are deleted.")
            remove.clicked.connect(self._remove)
        buttons.accepted.connect(self._save)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._refresh()
        self.resize(500, self.sizeHint().height())

    @property
    def name(self) -> str | None:
        return self.name_edit.text().strip() or None

    @property
    def game_dir(self) -> str | None:
        return self._game_dir

    def _refresh(self) -> None:
        self.dir_label.setText(self._game_dir or f"Shared: {paths.display(self.shared_dir)}")

    def _browse(self) -> None:
        chosen = QFileDialog.getExistingDirectory(self, "Game directory for this installation",
                                                  self._game_dir or str(self.shared_dir))
        if chosen:
            self._game_dir = None if Path(chosen) == self.shared_dir else chosen
            self._refresh()

    def _use_shared(self) -> None:
        self._game_dir = None
        self._refresh()

    def _save(self) -> None:
        self._finish("save")

    def _finish(self, action: str) -> None:
        self.result_action = action
        self.accept()

    def _remove(self) -> None:
        answer = QMessageBox.question(
            self, "Remove from list",
            f"Remove “{self.inst.display_name}” from Farlands' list?\n\n"
            "No files are deleted. A version found in versions/ can be shown again "
            "from the Versions list.",
        )
        if answer == QMessageBox.StandardButton.Yes:
            self.result_action = "remove"
            self.accept()
