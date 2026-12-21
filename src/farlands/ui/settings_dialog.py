"""Settings. Only options that already work are shown."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from farlands import APP_NAME, AUTHOR, CONTACT_EMAIL, DISCLAIMER, __version__, config
from farlands.utils import paths


class SettingsDialog(QDialog):
    def __init__(self, settings: config.Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Settings")
        self.setModal(True)
        self.settings = settings
        self._game_dir = settings.game_dir

        layout = QVBoxLayout(self)

        game = QGroupBox("Game directory")
        row = QHBoxLayout(game)
        self.game_dir_edit = QLineEdit(readOnly=True)
        browse = QPushButton("Browse…")
        default = QPushButton("Default")
        browse.clicked.connect(self._browse)
        default.clicked.connect(self._use_default)
        row.addWidget(self.game_dir_edit, 1)
        row.addWidget(browse)
        row.addWidget(default)
        layout.addWidget(game)

        appearance = QGroupBox("Appearance")
        col = QVBoxLayout(appearance)
        self.remember_window = QCheckBox("Remember window size and position")
        self.remember_window.setChecked(settings.remember_window)
        col.addWidget(self.remember_window)
        layout.addWidget(appearance)

        about = QGroupBox("About")
        about_col = QVBoxLayout(about)
        self.about_text = QLabel(
            f"<b>{APP_NAME}</b> {__version__}<br>"
            f"Made and published by {AUTHOR}, who is responsible for it.<br>"
            f"Contact: <a href='mailto:{CONTACT_EMAIL}'>{CONTACT_EMAIL}</a><br>"
            "Code: GPL-3.0-or-later · Artwork: CC BY 4.0<br><br>"
            f"<b>{DISCLAIMER}</b>"
        )
        self.about_text.setWordWrap(True)
        self.about_text.setOpenExternalLinks(True)
        about_col.addWidget(self.about_text)
        layout.addWidget(about)

        note = QLabel("Java, game window and profile options arrive with the stages that use them.")
        note.setWordWrap(True)
        note.setEnabled(False)
        layout.addWidget(note)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self._refresh()
        self.resize(520, self.sizeHint().height())

    def _refresh(self) -> None:
        shown = self._game_dir or f"{paths.default_minecraft_dir()} (default)"
        self.game_dir_edit.setText(shown)

    def _browse(self) -> None:
        start = self._game_dir or str(paths.default_minecraft_dir())
        chosen = QFileDialog.getExistingDirectory(self, "Choose the Minecraft game directory", start)
        if chosen:
            self._game_dir = None if Path(chosen) == paths.default_minecraft_dir() else chosen
            self._refresh()

    def _use_default(self) -> None:
        self._game_dir = None
        self._refresh()

    def apply(self) -> None:
        """Copy the dialog's values into the settings object (caller saves)."""
        self.settings.game_dir = self._game_dir
        self.settings.remember_window = self.remember_window.isChecked()
