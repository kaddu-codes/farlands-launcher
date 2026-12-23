"""All official and local versions, with filters by type."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from farlands.minecraft import loaders
from farlands.minecraft.versions import TYPE_LABELS
from farlands.services.network import NetworkError
from farlands.services.workers import Worker, submit
from farlands.ui.classic import ClassicDialog
from farlands.ui.style import LINK

TYPE_FILTERS = [("release", "Releases", True), ("snapshot", "Snapshots", False),
                ("old_beta", "Beta", True), ("old_alpha", "Alpha", True)]


class VersionBrowser(ClassicDialog):
    def __init__(self, rows: list[dict], have_manifest: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Add version")
        self.rows = rows
        self.selected_version: str | None = None
        self.selected_loader: loaders.Loader | None = None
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

        layout.addLayout(self._loader_row())
        self.loader_note = QLabel()
        self.loader_note.setWordWrap(True)
        self.loader_note.setOpenExternalLinks(True)
        layout.addWidget(self.loader_note)

        self.buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Cancel)
        self.use_button = self.buttons.addButton("Use this version", QDialogButtonBox.ButtonRole.AcceptRole)
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)
        layout.addWidget(self.buttons)
        self.resize(560, 520)
        self.refilter()

    # --- mod loader --------------------------------------------------------------------

    def _loader_row(self) -> QHBoxLayout:
        row = QHBoxLayout()
        self.loader_combo = QComboBox()
        self.loader_combo.addItem("None", None)
        for loader_id, name in loaders.NAMES.items():
            self.loader_combo.addItem(name, loader_id)
        self.loader_version = QComboBox()
        self.loader_version.setMinimumContentsLength(18)
        self.loader_version.setMaxVisibleItems(loaders.SHOWN + 1)
        self._choices: dict[tuple[str, str], loaders.Choices] = {}
        self._wanted: tuple[str, str] | None = None  # (loader, Minecraft version) being shown
        self._failed = False
        # Moving through the list must not ask the server about every version on the way.
        self._delay = QTimer(self, singleShot=True, interval=250)
        self._delay.timeout.connect(self._fetch_loader)
        self.loader_combo.currentIndexChanged.connect(lambda _i: self._update_buttons())
        row.addWidget(QLabel("Mod loader:"))
        row.addWidget(self.loader_combo)
        row.addWidget(self.loader_version)
        row.addStretch(1)
        return row

    def _update_loader(self, row: dict | None) -> None:
        """Show what the chosen loader offers for the selected version."""
        official = row is not None and row["type"] in TYPE_LABELS and not (row["local"] and row["local"].loader)
        self.loader_combo.setEnabled(official or row is None)
        loader_id = self.loader_combo.currentData()
        wanted = (loader_id, row["id"]) if official and loader_id else None
        if wanted == self._wanted and not self._failed:
            return
        self._wanted, self._failed = wanted, False
        self.loader_version.clear()
        self.loader_version.setEnabled(False)
        self.loader_note.clear()
        self._delay.stop()
        if wanted in self._choices:
            self._show_choices(wanted, self._choices[wanted])
        elif wanted:
            self.loader_note.setText(f"Looking for {loaders.NAMES[loader_id]} versions…")
            self._delay.start()

    def _fetch_loader(self) -> None:
        wanted = self._wanted
        if wanted is None:
            return
        worker = Worker(lambda _progress: loaders.available(*wanted), "loader-versions")
        worker.signals.finished.connect(lambda choices: self._show_choices(wanted, choices))
        worker.signals.failed.connect(lambda exc: self._loader_failed(wanted, exc))
        submit(worker)

    def _show_choices(self, wanted: tuple[str, str], choices: loaders.Choices) -> None:
        self._choices[wanted] = choices
        if wanted != self._wanted:
            return
        name = loaders.NAMES[wanted[0]]
        self.loader_version.addItems(choices.versions)
        self.loader_version.setCurrentText(choices.suggested or "")
        self.loader_version.setEnabled(bool(choices.versions))
        if not choices.versions:
            self.loader_note.setText(f"{name} does not support {wanted[1]}.")
        elif wanted[0] == "forge":
            self.loader_note.setText("Forge is paid for by the ads on its download page. If you like it, "
                                     f"<a style='color:{LINK}' href='https://files.minecraftforge.net/'>visit it</a>.")
        else:
            self.loader_note.clear()
        self._update_buttons()

    def _loader_failed(self, wanted: tuple[str, str], exc: BaseException) -> None:
        if wanted != self._wanted:
            return
        known = isinstance(exc, (loaders.LoaderError, NetworkError))
        self.loader_note.setText(str(exc) if known else f"The versions could not be loaded ({type(exc).__name__}).")
        self._failed = True  # choosing it again tries again

    # --- list ---------------------------------------------------------------------------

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
        usable = item is not None and bool(item.flags() & Qt.ItemFlag.ItemIsEnabled)
        version_id = item.data(Qt.ItemDataRole.UserRole) if usable else None
        self._update_loader(next((r for r in self.rows if r["id"] == version_id), None))
        loader_id = self.loader_combo.currentData() if self.loader_combo.isEnabled() else None
        self.use_button.setText(f"Install {loaders.NAMES[loader_id]}" if loader_id else "Use this version")
        self.use_button.setEnabled(usable and (not loader_id or self.loader_version.count() > 0))

    def accept(self) -> None:
        item = self.list.currentItem()
        if item is None or not self.use_button.isEnabled():
            return
        self.selected_version = item.data(Qt.ItemDataRole.UserRole)
        if self._wanted and self.loader_version.currentText():
            self.selected_loader = loaders.Loader(*self._wanted, self.loader_version.currentText())
        super().accept()
