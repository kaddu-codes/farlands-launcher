"""The main window. It IS the application: shown first, populated from cache."""

from __future__ import annotations

import logging
import os

from PySide6.QtCore import QByteArray, Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from farlands import APP_NAME, config
from farlands.ui.account import AccountController, AccountState
from farlands.ui.settings_dialog import SettingsDialog
from farlands.ui.style import STYLESHEET
from farlands.ui.wordmark import Wordmark

log = logging.getLogger(__name__)

SAMPLE_ENV = "FARLANDS_SAMPLE_DATA"
SAMPLE_INSTALLATIONS = [  # temporary layout data, only with FARLANDS_SAMPLE_DATA=1
    "SAMPLE · Release 26.4.1",
    "SAMPLE · Fabric 26.3 · My modded world",
    "SAMPLE · Snapshot 26w51a",
    "SAMPLE · Beta 1.7.3",
    "SAMPLE · Alpha 1.2.6",
]
SAMPLE_NOTICE = (
    "<p><b>SAMPLE TEXT, not a real changelog.</b></p>"
    "<p>Official release notes for the selected version will appear here from "
    "Stage 6. For versions before 1.13 the board will say that no official notes "
    "exist.</p>"
)
EMPTY_NOTICE = (
    "<p>The notice board will show the official release notes for the selected "
    "version.</p><p style='color:#6b6457'>Changelogs arrive in a later stage of "
    "development.</p>"
)


class MainWindow(QMainWindow):
    def __init__(self, settings: config.Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.sample_data = os.environ.get(SAMPLE_ENV) == "1"
        self.setWindowTitle(APP_NAME)
        self.setStyleSheet(STYLESHEET)
        self.setMinimumSize(720, 440)
        self.resize(854, 520)

        root = QWidget(objectName="root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_header())
        layout.addWidget(self._build_notice_board(), 1)
        layout.addWidget(self._build_bottom_bar())
        layout.addWidget(self._build_status_strip())
        self.setCentralWidget(root)

        self.account = AccountController(settings, self)
        self.account.changed.connect(self._on_account_changed)
        self.account.status.connect(self.set_status)
        self.account.open_url.connect(self._open_url)
        self._on_account_changed(
            AccountState.SIGNED_OUT if not settings.account_name else AccountState.CHECKING,
            settings.account_name or "",
            "Not signed in" if not settings.account_name else "Saved account",
        )
        self._restore_geometry()

    # --- construction --------------------------------------------------------------

    def _build_header(self) -> QWidget:
        header = QWidget(objectName="header")
        row = QHBoxLayout(header)
        row.setContentsMargins(14, 10, 10, 10)
        row.addWidget(Wordmark(pixel=4), 0, Qt.AlignmentFlag.AlignVCenter)
        subtitle = QLabel("Minecraft Java Launcher", objectName="subtitle")
        row.addSpacing(10)
        row.addWidget(subtitle, 0, Qt.AlignmentFlag.AlignBottom)
        row.addStretch(1)
        self.settings_button = QPushButton("Settings")
        self.settings_button.clicked.connect(self.open_settings)
        row.addWidget(self.settings_button, 0, Qt.AlignmentFlag.AlignVCenter)
        return header

    def _build_notice_board(self) -> QWidget:
        board = QFrame(objectName="noticeBoard")
        col = QVBoxLayout(board)
        col.setContentsMargins(0, 0, 0, 0)
        col.setSpacing(0)
        self.notice_title = QLabel("Notice board", objectName="noticeTitle")
        self.notice_text = QTextBrowser(objectName="noticeText")
        self.notice_text.setOpenLinks(False)
        self.notice_text.setHtml(SAMPLE_NOTICE if self.sample_data else EMPTY_NOTICE)
        col.addWidget(self.notice_title)
        col.addWidget(self.notice_text, 1)
        return board

    def _build_bottom_bar(self) -> QWidget:
        bar = QWidget(objectName="bottomBar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(14, 10, 14, 10)
        row.setSpacing(12)

        left = QVBoxLayout()
        left.setSpacing(2)
        left.addWidget(QLabel("Installation", objectName="fieldLabel"))
        self.version_combo = QComboBox()
        if self.sample_data:
            self.version_combo.addItems(SAMPLE_INSTALLATIONS)
            self.version_combo.setToolTip("Sample entries for layout testing only.")
        else:
            self.version_combo.setPlaceholderText("No installations loaded")
            self.version_combo.setEnabled(False)
            self.version_combo.setToolTip("The version list arrives in Stage 3.")
        left.addWidget(self.version_combo)
        row.addLayout(left)

        row.addStretch(1)
        self.play_button = QPushButton("Play", objectName="playButton")
        self.play_button.setEnabled(False)
        self.play_button.setToolTip("Launching arrives in Stage 4.")
        row.addWidget(self.play_button, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch(1)

        right = QVBoxLayout()
        right.setSpacing(2)
        self.account_name = QLabel(objectName="accountName")
        self.account_detail = QLabel(objectName="accountDetail")
        self.account_detail.setWordWrap(True)
        self.account_detail.setMaximumWidth(260)
        buttons = QHBoxLayout()
        buttons.setSpacing(6)
        self.sign_in_button = QPushButton("Sign in")
        self.sign_in_button.clicked.connect(self._on_sign_in_clicked)
        self.skin_button = QPushButton("Skin")
        self.skin_button.setEnabled(False)
        self.skin_button.setToolTip("Skin management arrives in a later stage.")
        buttons.addWidget(self.sign_in_button)
        buttons.addWidget(self.skin_button)
        buttons.addStretch(1)
        right.addWidget(self.account_name)
        right.addWidget(self.account_detail)
        right.addLayout(buttons)
        row.addLayout(right)
        return bar

    def _build_status_strip(self) -> QWidget:
        strip = QWidget(objectName="statusStrip")
        row = QHBoxLayout(strip)
        row.setContentsMargins(10, 3, 10, 3)
        self.status_label = QLabel("Ready.")
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)  # busy indicator for real, running work only
        self.progress.setFixedWidth(140)
        self.progress.setTextVisible(False)
        self.progress.hide()
        row.addWidget(self.status_label, 1)
        row.addWidget(self.progress)
        return strip

    # --- behaviour -----------------------------------------------------------------

    def start_background_jobs(self) -> None:
        """Called once, after the window is visible."""
        self.account.start()

    def set_status(self, message: str, busy: bool = False) -> None:
        self.status_label.setText(message.strip().strip("…") + ("…" if busy else ""))
        self.progress.setVisible(busy)

    def _on_account_changed(self, state: AccountState, name: str, detail: str) -> None:
        self.account_name.setText(name or "Not signed in")
        self.account_detail.setText(detail if detail != "Not signed in" else "")
        self.sign_in_button.setEnabled(state is not AccountState.CHECKING)
        if state is AccountState.SIGNING_IN:
            self.sign_in_button.setText("Cancel")
        elif state in (AccountState.SIGNED_IN, AccountState.AWAITING_APPROVAL, AccountState.OFFLINE) and name:
            self.sign_in_button.setText("Sign out")
        else:
            self.sign_in_button.setText("Sign in")

    def _on_sign_in_clicked(self) -> None:
        text = self.sign_in_button.text()
        if text == "Cancel":
            self.account.cancel()
        elif text == "Sign out":
            self.account.sign_out()
        else:
            self.account.sign_in()

    def _open_url(self, url: str) -> None:
        if not QDesktopServices.openUrl(QUrl(url)):
            self.set_status("Could not open a browser. Copy the sign-in address from the log.")
            log.warning("Open this address to sign in: %s", url)

    def open_settings(self) -> None:
        dialog = SettingsDialog(self.settings, self)
        if dialog.exec():
            dialog.apply()
            self._save_settings()

    def _restore_geometry(self) -> None:
        if self.settings.remember_window and self.settings.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(self.settings.window_geometry.encode()))

    def _save_settings(self) -> None:
        try:
            config.save(self.settings)
        except OSError as exc:
            self.set_status(f"Could not save settings: {exc}")

    def closeEvent(self, event) -> None:  # noqa: N802
        self.account.shutdown()
        if self.settings.remember_window:
            self.settings.window_geometry = bytes(self.saveGeometry().toBase64()).decode()
        else:
            self.settings.window_geometry = None
        self._save_settings()
        super().closeEvent(event)
