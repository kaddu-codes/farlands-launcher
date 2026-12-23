"""A simple viewer for launcher, game and install logs."""

from __future__ import annotations

import time
from pathlib import Path

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices, QFontDatabase
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPlainTextEdit,
    QPushButton,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from farlands.ui.classic import ClassicDialog
from farlands.utils import paths

TAIL_BYTES = 1024 * 1024  # show the last 1 MB of big logs


def find_logs(minecraft_dir: Path) -> list[tuple[str, Path]]:
    """(group, path) for every log, newest first within each group."""
    farlands_logs = paths.game_data_dir(minecraft_dir) / "logs"
    groups = [
        ("Game", sorted(farlands_logs.glob("game-*.log"))),
        ("Minecraft", [p for p in [minecraft_dir / "logs" / "latest.log"] if p.is_file()]),
        ("Install", sorted(farlands_logs.glob("install-*.log"))),
        ("Launcher", sorted(paths.log_dir().glob("*.log*"))),
    ]
    out = []
    for group, files in groups:
        files = [f for f in files if f.is_file()]
        files.sort(key=lambda f: f.stat().st_mtime, reverse=True)
        out += [(group, f) for f in files]
    return out


def read_tail(path: Path, limit: int = TAIL_BYTES) -> str:
    with open(path, "rb") as handle:
        handle.seek(0, 2)
        size = handle.tell()
        handle.seek(max(0, size - limit))
        data = handle.read()
    text = data.decode("utf-8", errors="replace").replace("\r\n", "\n")
    if size > limit:
        text = f"[showing the last {limit // 1024} KB of {size // 1024} KB]\n" + text.split("\n", 1)[-1]
    return text


class LogViewer(ClassicDialog):
    def __init__(self, minecraft_dir: Path, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Logs")
        self.minecraft_dir = minecraft_dir
        self.resize(900, 560)
        layout = QVBoxLayout(self)
        split = QSplitter(Qt.Orientation.Horizontal)
        self.list = QListWidget()
        self.text = QPlainTextEdit(readOnly=True)
        self.text.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.text.setFont(QFontDatabase.systemFont(QFontDatabase.SystemFont.FixedFont))
        split.addWidget(self.list)
        split.addWidget(self.text)
        split.setSizes([260, 640])
        layout.addWidget(split, 1)
        note = QLabel("Sign-in tokens are removed from Farlands' logs. Minecraft's own latest.log "
                      "is shown as Minecraft wrote it.")
        note.setEnabled(False)
        note.setWordWrap(True)
        layout.addWidget(note)
        row = QHBoxLayout()
        refresh = QPushButton("Refresh")
        refresh.clicked.connect(self.reload)
        self.folder_button = QPushButton("Open folder")
        self.folder_button.clicked.connect(self.open_folder)
        close = QPushButton("Close")
        close.clicked.connect(self.close)
        row.addWidget(refresh)
        row.addWidget(self.folder_button)
        row.addStretch(1)
        row.addWidget(close)
        layout.addLayout(row)
        self.list.currentItemChanged.connect(lambda item, _prev: self.show_log(item))
        self.reload()

    def reload(self) -> None:
        current = self.list.currentItem().data(Qt.ItemDataRole.UserRole) if self.list.currentItem() else None
        self.list.clear()
        for group, path in find_logs(self.minecraft_dir):
            stamp = time.strftime("%d %b %H:%M", time.localtime(path.stat().st_mtime))
            item = QListWidgetItem(f"{group} · {path.name}\n{stamp}")
            item.setData(Qt.ItemDataRole.UserRole, str(path))
            item.setToolTip(paths.display(path))
            self.list.addItem(item)
            if str(path) == current:
                self.list.setCurrentItem(item)
        if self.list.count() == 0:
            self.text.setPlainText("No logs yet.")
        elif self.list.currentItem() is None:
            self.list.setCurrentRow(0)
        else:
            self.show_log(self.list.currentItem())

    def show_log(self, item: QListWidgetItem | None) -> None:
        if item is None:
            return
        try:
            self.text.setPlainText(read_tail(Path(item.data(Qt.ItemDataRole.UserRole))))
        except OSError as exc:
            self.text.setPlainText(f"This log cannot be read: {exc}")
        bar = self.text.verticalScrollBar()
        bar.setValue(bar.maximum())

    def open_folder(self) -> None:
        item = self.list.currentItem()
        folder = Path(item.data(Qt.ItemDataRole.UserRole)).parent if item else paths.log_dir()
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))
