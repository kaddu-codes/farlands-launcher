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
    QSpinBox,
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

        java_box = QGroupBox("Java")
        java_col = QVBoxLayout(java_box)
        self.java_auto = QCheckBox("Choose Java automatically (recommended)")
        self.java_auto.setChecked(not settings.java_path)
        java_row = QHBoxLayout()
        self.java_edit = QLineEdit(settings.java_path or "")
        self.java_edit.setPlaceholderText("Path to a java executable")
        java_browse = QPushButton("Browse…")
        java_browse.clicked.connect(self._browse_java)
        java_row.addWidget(self.java_edit, 1)
        java_row.addWidget(java_browse)
        self.java_auto.toggled.connect(lambda auto: (self.java_edit.setEnabled(not auto), java_browse.setEnabled(not auto)))
        self.java_auto.toggled.emit(self.java_auto.isChecked())
        self.jvm_args = QLineEdit(settings.jvm_args)
        self.jvm_args.setPlaceholderText("e.g. -Xmx4G")
        java_col.addWidget(self.java_auto)
        java_col.addLayout(java_row)
        java_col.addWidget(QLabel("JVM arguments:"))
        java_col.addWidget(self.jvm_args)
        layout.addWidget(java_box)

        game_box = QGroupBox("Game")
        game_row = QHBoxLayout(game_box)
        self.width = QSpinBox(minimum=320, maximum=7680, value=settings.game_width)
        self.height = QSpinBox(minimum=240, maximum=4320, value=settings.game_height)
        self.fullscreen = QCheckBox("Fullscreen")
        self.fullscreen.setChecked(settings.fullscreen)
        self.fullscreen.setToolTip("Used by versions from 1.13 on. Older versions start in a window.")
        game_row.addWidget(QLabel("Window:"))
        game_row.addWidget(self.width)
        game_row.addWidget(QLabel("×"))
        game_row.addWidget(self.height)
        game_row.addSpacing(12)
        game_row.addWidget(self.fullscreen)
        game_row.addStretch(1)
        layout.addWidget(game_box)

        behaviour = QGroupBox("Behaviour")
        behaviour_col = QVBoxLayout(behaviour)
        self.close_on_launch = QCheckBox("Hide the launcher while Minecraft runs")
        self.close_on_launch.setChecked(settings.close_on_launch)
        self.reopen_on_exit = QCheckBox("Show the launcher again when Minecraft closes")
        self.reopen_on_exit.setChecked(settings.reopen_on_exit)
        behaviour_col.addWidget(self.close_on_launch)
        behaviour_col.addWidget(self.reopen_on_exit)
        layout.addWidget(behaviour)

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

        note = QLabel("Each installation keeps its own mods, config, options.txt and server list "
                      "in .minecraft/.farlands/profiles; worlds and resource packs stay shared. "
                      "Choosing which folders are shared comes later.")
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

    def _browse_java(self) -> None:
        chosen, _ = QFileDialog.getOpenFileName(self, "Choose a java executable", "/usr/lib/jvm")
        if chosen:
            self.java_edit.setText(chosen)

    def _use_default(self) -> None:
        self._game_dir = None
        self._refresh()

    def apply(self) -> None:
        """Copy the dialog's values into the settings object (caller saves)."""
        self.settings.game_dir = self._game_dir
        self.settings.remember_window = self.remember_window.isChecked()
        manual = self.java_edit.text().strip()
        self.settings.java_path = None if self.java_auto.isChecked() or not manual else manual
        self.settings.jvm_args = self.jvm_args.text().strip()
        self.settings.game_width, self.settings.game_height = self.width.value(), self.height.value()
        self.settings.fullscreen = self.fullscreen.isChecked()
        self.settings.close_on_launch = self.close_on_launch.isChecked()
        self.settings.reopen_on_exit = self.reopen_on_exit.isChecked()
