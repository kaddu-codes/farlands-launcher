"""All official and local versions, with filters by type."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from farlands.minecraft.versions import TYPE_LABELS
from farlands.ui.classic import ClassicDialog

TYPE_FILTERS = [("release", "Releases", True), ("snapshot", "Snapshots", False),
                ("old_beta", "Beta", True), ("old_alpha", "Alpha", True)]


class VersionBrowser(ClassicDialog):
    def __init__(self, rows: list[dict], have_manifest: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add version")
        self.rows = rows
        self.selected_version: str | None = None
        layout = QVBoxLayout(self)

        filters = QHBoxLayout()
        self.type_boxes: dict[str, QCheckBox] = {}
        for key, label, default in TYPE_FILTERS:
            box = QCheckBox(label)
            box.setChecked(default)
            box.toggled.connect(self.refilter)
            self.type_boxes[key] = box
            filters.addWidget(box)
        filters.addSpacing(12)
        self.installed_only = QCheckBox("Installed")
        self.favourites_only = QCheckBox("Favourites")
        self.recent_only = QCheckBox("Recently played")
        for box in (self.installed_only, self.favourites_only, self.recent_only):
            box.toggled.connect(self.refilter)
            filters.addWidget(box)
        filters.addStretch(1)
        layout.addLayout(filters)

        self.search = QLineEdit(placeholderText="Search versions")
        self.search.textChanged.connect(self.refilter)
        layout.addWidget(self.search)

        self.list = QListWidget()
        self.list.itemDoubleClicked.connect(lambda _i: self.accept())
        self.list.currentItemChanged.connect(lambda *_: self._update_buttons())
        layout.addWidget(self.list, 1)

        self.count = QLabel()
        layout.addWidget(self.count)
        if not have_manifest:
            note = QLabel("The official version list is not available yet (are you offline?). "
                          "Only versions found on this computer are listed.")
            note.setWordWrap(True)
            layout.addWidget(note)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.use_button = self.buttons.addButton("Use this version", QDialogButtonBox.ButtonRole.AcceptRole)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.resize(560, 520)
        self.refilter()

    def visible_rows(self) -> list[dict]:
        types = {k for k, box in self.type_boxes.items() if box.isChecked()}
        text = self.search.text().strip().lower()
        out = []
        for row in self.rows:
            if row["type"] in TYPE_LABELS and row["type"] not in types:
                continue
            if self.installed_only.isChecked() and not row["installed"]:
                continue
            if self.favourites_only.isChecked() and not row["favourite"]:
                continue
            if self.recent_only.isChecked() and not row["played"]:
                continue
            if text and text not in row["id"].lower():
                continue
            out.append(row)
        return out

    def refilter(self) -> None:
        self.list.clear()
        rows = self.visible_rows()
        for row in rows:
            bits = [TYPE_LABELS.get(row["type"], "Other")]
            local = row["local"]
            if local is not None and local.loader:
                bits.append(local.loader)
            if row["installed"]:
                bits.append("installed" + (", hidden" if row["hidden"] else ""))
            elif local is not None:
                bits.append("unrecognised" if not local.recognised
                            else "not downloaded" if not local.downloaded else "incomplete")
            star = "★ " if row["favourite"] else ""
            item = QListWidgetItem(f"{star}{row['id']}    ·  {' · '.join(bits)}")
            item.setData(Qt.ItemDataRole.UserRole, row["id"])
            if local is not None and not local.recognised:
                item.setFlags(item.flags() & ~Qt.ItemFlag.ItemIsEnabled)
                item.setToolTip(local.problem or "")
            self.list.addItem(item)
        if self.recent_only.isChecked() and not rows:
            self.count.setText("Nothing has been played with Farlands yet.")
        else:
            self.count.setText(f"{len(rows)} of {len(self.rows)} versions")
        self._update_buttons()

    def _update_buttons(self) -> None:
        item = self.list.currentItem()
        self.use_button.setEnabled(item is not None and bool(item.flags() & Qt.ItemFlag.ItemIsEnabled))

    def accept(self) -> None:
        item = self.list.currentItem()
        if item is None or not item.flags() & Qt.ItemFlag.ItemIsEnabled:
            return
        self.selected_version = item.data(Qt.ItemDataRole.UserRole)
        super().accept()
