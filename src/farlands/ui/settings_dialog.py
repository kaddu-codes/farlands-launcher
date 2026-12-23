"""Options: kept small. General, Appearance, Profiles and logs, About."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialogButtonBox,
    QFileDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QSystemTrayIcon,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from farlands.minecraft.java import java_folders
from farlands import APP_NAME, AUTHOR, CONTACT_EMAIL, DISCLAIMER, __version__, config
from farlands.ui.appearance import AppearanceTab
from farlands.ui.classic import ClassicDialog
from farlands.ui.style import LINK
from farlands.utils import paths


class SettingsDialog(ClassicDialog):
    def __init__(self, settings: config.Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Options")
        self.setModal(True)
        self.settings = settings
        self._game_dir = settings.game_dir

        outer = QVBoxLayout(self)
        tabs = QTabWidget()
        outer.addWidget(tabs)
        general = QWidget()
        layout = QVBoxLayout(general)
        tabs.addTab(general, "General")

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
        self.close_to_tray = QCheckBox("Keep running in the system tray when I close the window")
        self.close_to_tray.setChecked(settings.close_to_tray)
        if not QSystemTrayIcon.isSystemTrayAvailable():
            self.close_to_tray.setEnabled(False)
            self.close_to_tray.setText(self.close_to_tray.text() + " (this desktop has no tray)")
        behaviour_col.addWidget(self.close_to_tray)
        layout.addWidget(behaviour)

        self.remember_window = QCheckBox("Remember window size and position")
        self.remember_window.setChecked(settings.remember_window)
        behaviour_col.addWidget(self.remember_window)
        layout.addStretch(1)

        self.appearance = AppearanceTab()
        tabs.addTab(self.appearance, "Appearance")
        tabs.addTab(self._profiles_tab(settings), "Profiles and logs")

        about_tab = QWidget()
        layout = QVBoxLayout(about_tab)
        tabs.addTab(about_tab, "About")
        about = QGroupBox("About")
        about_col = QVBoxLayout(about)
        self.about_text = QLabel(
            f"<b>{APP_NAME}</b> {__version__}<br>"
            f"Made and published by {AUTHOR}, who is responsible for it.<br>"
            f"Contact: <a style='color:{LINK}' href='mailto:{CONTACT_EMAIL}'>{CONTACT_EMAIL}</a><br>"
            "Code: GPL-3.0-or-later · Artwork: CC BY 4.0<br><br>"
            f"<b>{DISCLAIMER}</b>"
        )
        self.about_text.setWordWrap(True)
        self.about_text.setOpenExternalLinks(True)
        about_col.addWidget(self.about_text)
        layout.addWidget(about)

        layout.addStretch(1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        outer.addWidget(buttons)
        self._refresh()
        self.resize(520, self.sizeHint().height())

    def _profiles_tab(self, settings: config.Settings) -> QWidget:
        tab = QWidget()
        col = QVBoxLayout(tab)
        new = QGroupBox("When an installation is played for the first time")
        form = QVBoxLayout(new)
        self.new_profile_mode = QComboBox()
        for label, mode in (("Ask how to set up its settings", "ask"),
                            ("Copy options and servers from the last used installation", "last"),
                            ("Start with Minecraft's default settings", "defaults")):
            self.new_profile_mode.addItem(label, mode)
        self.new_profile_mode.setCurrentIndex(max(0, self.new_profile_mode.findData(settings.new_profile_mode)))
        form.addWidget(self.new_profile_mode)
        hint = QLabel("Mods are never copied automatically. On the very first use Farlands always "
                      "asks which installation your current files belong to. Options from 1.13 or newer are "
                      "not copied to older versions, which cannot read their controls.")
        hint.setWordWrap(True)
        hint.setEnabled(False)
        form.addWidget(hint)
        col.addWidget(new)

        shared = QGroupBox("Separate and shared")
        shared_col = QVBoxLayout(shared)
        text = QLabel("<b>Separate for each installation:</b> mods, config, options.txt, servers.dat<br>"
                      "<b>Shared by all:</b> worlds, resource packs, shader packs, screenshots and "
                      "everything else in the game directory<br><br>"
                      "Profiles are stored in .minecraft/.farlands/profiles. Choosing other folders "
                      "to keep separate is planned for a later version.")
        text.setWordWrap(True)
        shared_col.addWidget(text)
        col.addWidget(shared)

        files = QGroupBox("Backups and logs")
        row = QHBoxLayout(files)
        self.backups_button = QPushButton("Open backups folder")
        self.backups_button.clicked.connect(self._open_backups)
        self.logs_button = QPushButton("View logs…")
        self.logs_button.clicked.connect(self._open_logs)
        row.addWidget(self.backups_button)
        row.addWidget(self.logs_button)
        row.addStretch(1)
        col.addWidget(files)
        note = QLabel("Back up one installation's profile from its Edit dialog. Farlands never "
                      "deletes backups.")
        note.setWordWrap(True)
        note.setEnabled(False)
        col.addWidget(note)
        col.addStretch(1)
        return tab

    def _minecraft_dir(self) -> Path:
        return Path(self._game_dir) if self._game_dir else paths.default_minecraft_dir()

    def _open_backups(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        folder = paths.game_data_dir(self._minecraft_dir()) / "backups"
        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _open_logs(self) -> None:
        from farlands.ui.log_viewer import LogViewer

        self._log_viewer = LogViewer(self._minecraft_dir(), self)
        self._log_viewer.show()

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
        chosen, _ = QFileDialog.getOpenFileName(self, "Choose a java executable", str(java_folders()[0]))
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
        self.settings.close_to_tray = self.close_to_tray.isChecked()
        self.settings.close_on_launch = self.close_on_launch.isChecked()
        self.settings.reopen_on_exit = self.reopen_on_exit.isChecked()
        self.settings.new_profile_mode = self.new_profile_mode.currentData()
