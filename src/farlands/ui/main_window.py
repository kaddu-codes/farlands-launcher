"""The main window. It IS the application: shown first, populated from cache.

Layout follows the classic launcher: a news area (here: the notice board plus an
installation sidebar) over a textured bottom bar with the logo, the installation and
account fields, and the Settings / Play buttons.
"""

from __future__ import annotations

import html
import logging
import os

from PySide6.QtCore import QByteArray, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QPainter
from PySide6.QtWidgets import (
    QComboBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from farlands import APP_NAME, DISCLAIMER, config
from farlands.ui import textures
from farlands.ui.account import AccountController, AccountState
from farlands.ui.settings_dialog import SettingsDialog
from farlands.ui.style import LINK, STYLESHEET
from farlands.ui.wordmark import Wordmark

log = logging.getLogger(__name__)

REPO_URL = "https://github.com/kaddu-codes/farlands-launcher"
LINKS = [
    ("Minecraft Help Center", "https://help.minecraft.net/"),
    ("Farlands on GitHub", REPO_URL),
    ("Report a problem", f"{REPO_URL}/issues"),
]

SAMPLE_ENV = "FARLANDS_SAMPLE_DATA"
SAMPLE_INSTALLATIONS = [  # temporary layout data, only with FARLANDS_SAMPLE_DATA=1
    "SAMPLE · Release 26.4.1",
    "SAMPLE · Fabric 26.3 · My modded world",
    "SAMPLE · Snapshot 26w51a",
    "SAMPLE · Beta 1.7.3",
    "SAMPLE · Alpha 1.2.6",
]
SAMPLE_NOTICE = (
    "<h1>SAMPLE · Minecraft 26.4.1</h1>"
    "<p><b>SAMPLE TEXT, not a real changelog.</b></p>"
    "<p>* Official release notes for the selected version will appear here<br>"
    "* Versions before 1.13 will say that no official notes exist</p>"
)
EMPTY_NOTICE = (
    "<h1>Notice board</h1>"
    "<p>The official release notes for the selected version will appear here.</p>"
    "<p style='color:#9a9a9a'>Changelogs arrive in a later stage of development.</p>"
)


class TexturedPanel(QWidget):
    """Tiles one of Farlands' textures, optionally darkened for readable text."""

    def __init__(self, texture: str, darken: int = 0, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tile = textures.tile(texture)
        self._darken = darken  # 0–255 alpha of a black overlay
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        if self._tile.isNull():
            p.fillRect(self.rect(), QColor("#2b2b2b"))
        else:
            p.drawTiledPixmap(self.rect(), self._tile)
        if self._darken:
            p.fillRect(self.rect(), QColor(0, 0, 0, self._darken))
        p.end()


class MainWindow(QMainWindow):
    def __init__(self, settings: config.Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.sample_data = os.environ.get(SAMPLE_ENV) == "1"
        self.setWindowTitle(APP_NAME)
        self.setStyleSheet(STYLESHEET)
        self.setMinimumSize(760, 460)
        self.resize(854, 540)

        root = QWidget(objectName="root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_news_area(), 1)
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

    def _build_news_area(self) -> QWidget:
        area = TexturedPanel("stone", darken=110)
        row = QHBoxLayout(area)
        row.setContentsMargins(22, 14, 22, 14)
        row.setSpacing(24)

        self.notice_text = QTextBrowser(objectName="noticeText")
        self.notice_text.setOpenLinks(False)
        self.notice_text.viewport().setAutoFillBackground(False)
        self.notice_text.document().setDefaultStyleSheet(
            f"h1 {{ color: {LINK}; font-size: 20pt; text-decoration: underline; }}"
            f"a {{ color: {LINK}; }}"
        )
        self.notice_text.setHtml(SAMPLE_NOTICE if self.sample_data else EMPTY_NOTICE)
        row.addWidget(self.notice_text, 3)

        self.sidebar = QLabel(objectName="sidebar")
        self.sidebar.setTextFormat(Qt.TextFormat.RichText)
        self.sidebar.setOpenExternalLinks(True)
        self.sidebar.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.sidebar.setWordWrap(True)
        self.sidebar.setMinimumWidth(220)
        self.sidebar.setMaximumWidth(280)
        self._update_sidebar()
        row.addWidget(self.sidebar, 1)
        return area

    def _update_sidebar(self) -> None:
        head = "font-size:15pt; font-weight:bold; color:#ffffff"
        if self.sample_data:
            install = "SAMPLE · Release 26.4.1<br>SAMPLE · Vanilla<br>SAMPLE · never played"
        else:
            install = "<span style='color:#9a9a9a'>No installation selected.</span>"
        game_dir = html.escape(str(self.settings.minecraft_dir()))
        links = "<br>".join(
            f"<a style='color:{LINK}' href='{url}'>{html.escape(text)}</a>" for text, url in LINKS
        )
        self.sidebar.setText(
            f"<p style='{head}'>Installation:</p><p>{install}</p>"
            f"<p style='{head}'>Game directory:</p><p>{game_dir}</p>"
            f"<p style='{head}'>Links:</p><p>{links}</p>"
        )

    def _build_bottom_bar(self) -> QWidget:
        bar = TexturedPanel("dirt", darken=40)
        bar.setObjectName("bottomBar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(22, 12, 22, 12)
        row.setSpacing(16)

        logo = textures.logo(64, self.devicePixelRatioF())
        if logo.isNull():
            row.addWidget(Wordmark(pixel=5), 0, Qt.AlignmentFlag.AlignVCenter)
        else:
            label = QLabel()
            label.setPixmap(logo)
            label.setAccessibleName(APP_NAME)
            label.setToolTip(APP_NAME)
            row.addWidget(label, 0, Qt.AlignmentFlag.AlignVCenter)
        row.addStretch(1)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(6)
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter

        grid.addWidget(QLabel("Installation:", objectName="fieldLabel"), 0, 0, right)
        self.version_combo = QComboBox()
        if self.sample_data:
            self.version_combo.addItems(SAMPLE_INSTALLATIONS)
            self.version_combo.setToolTip("Sample entries for layout testing only.")
        else:
            self.version_combo.setPlaceholderText("No installations loaded")
            self.version_combo.setEnabled(False)
            self.version_combo.setToolTip("The version list arrives in Stage 3.")
        grid.addWidget(self.version_combo, 0, 1)

        grid.addWidget(QLabel("Account:", objectName="fieldLabel"), 1, 0, right)
        self.account_name = QLabel(objectName="accountName")
        grid.addWidget(self.account_name, 1, 1)

        self.account_detail = QLabel(objectName="accountDetail")
        self.account_detail.setWordWrap(True)
        self.account_detail.setMaximumWidth(250)
        self.account_detail.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        account_row = QHBoxLayout()
        account_row.setSpacing(6)
        self.sign_in_button = QPushButton("Sign in")
        self.sign_in_button.clicked.connect(self._on_sign_in_clicked)
        self.skin_button = QPushButton("Skin")
        self.skin_button.setEnabled(False)
        self.skin_button.setToolTip("Skin management arrives in a later stage.")
        account_row.addWidget(self.account_detail, 1)
        account_row.addWidget(self.sign_in_button)
        account_row.addWidget(self.skin_button)
        grid.addLayout(account_row, 2, 0, 1, 2)

        self.settings_button = QPushButton("Settings")
        self.settings_button.clicked.connect(self.open_settings)
        self.play_button = QPushButton("Play", objectName="playButton")
        self.play_button.setEnabled(False)
        self.play_button.setToolTip("Launching arrives in Stage 4.")
        for button in (self.settings_button, self.play_button):
            button.setFixedWidth(150)
        grid.addWidget(self.settings_button, 0, 2)
        grid.addWidget(self.play_button, 1, 2, 2, 1, Qt.AlignmentFlag.AlignTop)
        row.addLayout(grid)
        return bar

    def _build_status_strip(self) -> QWidget:
        strip = QWidget(objectName="statusStrip")
        row = QHBoxLayout(strip)
        row.setContentsMargins(10, 3, 10, 3)
        self.status_label = QLabel("Ready.")
        # Long messages are clipped rather than pushing the disclaimer out of view.
        self.status_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.progress = QProgressBar()
        self.progress.setRange(0, 0)  # busy indicator for real, running work only
        self.progress.setFixedWidth(140)
        self.progress.setTextVisible(False)
        self.progress.hide()
        self.disclaimer = QLabel(DISCLAIMER, objectName="disclaimer")
        self.disclaimer.setToolTip(
            "Farlands Launcher is an independent project. Its makers, not Mojang or "
            "Microsoft, are responsible for it."
        )
        row.addWidget(self.status_label, 1)
        row.addWidget(self.progress)
        row.addWidget(self.disclaimer)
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
            self._update_sidebar()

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
