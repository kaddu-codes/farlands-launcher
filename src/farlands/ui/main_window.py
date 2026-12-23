"""The main window. It IS the application: shown first, populated from cache.

Layout follows the classic launcher: a news area (here: the notice board plus an
installation sidebar) over a textured bottom bar with the logo, the installation and
account fields, and the Options / Play buttons.
"""

from __future__ import annotations

import html
import logging
import os

from PySide6.QtCore import QByteArray, QRect, QSize, Qt, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QPainter, QPixmap
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QDialog,
    QMessageBox,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QProgressBar,
    QPushButton,
    QScrollArea,
    QScrollBar,
    QSizePolicy,
    QTextBrowser,
    QVBoxLayout,
    QWidget,
)

from farlands import APP_NAME, CONTACT_EMAIL, DISCLAIMER, config
from farlands.ui import textures
from farlands.minecraft import installations
from farlands.minecraft.loaders import Loader
from farlands.profiles.mapping import (
    ProfilePlan,
    needs_numeric_keys,
    profile_id,
    profile_meta,
    uses_shared_dir,
)
from farlands.profiles.switching import Inheritance, ProfileError, ProfileManager
from farlands.services.workers import Worker, submit
from farlands.ui.account import AccountController, AccountState
from farlands.ui.appearance import AppearanceTab
from farlands.ui.classic import TexturedPanel
from farlands.ui.game import GameController, GameState
from farlands.ui.installation_dialog import InstallationDialog, describe
from farlands.ui.library import LibraryController
from farlands.ui.notice import NoticeController
from farlands.ui.version_browser import VersionBrowser
from farlands.ui.settings_dialog import SettingsDialog
from farlands.ui.style import LINK, STYLESHEET, TEXT
from farlands.ui.tray import Tray
from farlands.ui.wordmark import Wordmark
from farlands.utils import paths

log = logging.getLogger(__name__)

REPO_URL = "https://github.com/kaddu-codes/farlands-launcher"
OFFICIAL_LINKS = [
    ("Minecraft.net", "https://www.minecraft.net/"),
    ("Minecraft Help Center", "https://help.minecraft.net/"),
]
FARLANDS_LINKS = [
    ("Farlands on GitHub", REPO_URL),
    ("Report a problem", f"{REPO_URL}/issues"),
    ("Contact", f"mailto:{CONTACT_EMAIL}"),
]

BROWSE = "__browse__"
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
    "<p>The official release notes for the selected installation appear here.</p>"
)


class ElidedLabel(QLabel):
    """One line that ends in "…" when it does not fit; the full text is in the tooltip."""

    def setText(self, text: str) -> None:  # noqa: N802
        super().setText(text)
        self.setToolTip(text)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        rect = self.contentsRect()
        text = self.fontMetrics().elidedText(self.text(), Qt.TextElideMode.ElideRight, rect.width())
        p.setPen(self.palette().color(self.foregroundRole()))
        p.drawText(rect, int(self.alignment() | Qt.AlignmentFlag.AlignVCenter), text)
        p.end()


class LogoLabel(QWidget):
    """The logo at full size when there is room, scaled down (never cut) when there is not."""

    def __init__(self, pixmap: QPixmap, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.set_pixmap(pixmap)

    def set_pixmap(self, pixmap: QPixmap) -> None:
        self._pixmap = pixmap
        self._natural = pixmap.deviceIndependentSize().toSize()
        self.setFixedHeight(self._natural.height())
        self.updateGeometry()
        self.update()

    def sizeHint(self) -> QSize:  # noqa: N802
        return self._natural

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        # The same for every logo, so that choosing one never makes the window too small.
        return QSize(min(self._natural.width(), textures.LOGO_ROOM.width() // 2), self._natural.height())

    def paintEvent(self, _event) -> None:  # noqa: N802
        size = self._natural
        if size.width() > self.width() or size.height() > self.height():
            size = size.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatio)
        target = QRect(0, (self.height() - size.height()) // 2, size.width(), size.height())
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawPixmap(target, self._pixmap)
        p.end()


class MainWindow(QMainWindow):
    closed = Signal()  # really closed, not hidden in the tray

    def __init__(self, settings: config.Settings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.sample_data = os.environ.get(SAMPLE_ENV) == "1"
        self.setWindowTitle(APP_NAME)
        # Sent with the window: the desktop may not know our menu entry (yet).
        self.setWindowIcon(textures.window_icon())
        self.setStyleSheet(STYLESHEET)
        self.setMinimumSize(760, 460)
        self.resize(960, 600)

        root = QWidget(objectName="root")
        layout = QVBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._build_news_area(), 1)
        layout.addWidget(self._build_bottom_bar())
        layout.addWidget(self._build_status_strip())
        self.setCentralWidget(root)

        self.library = LibraryController(settings.minecraft_dir(), self)
        self.library.changed.connect(self._on_installations)
        self.library.status.connect(self.set_status)
        self._keep_status = False  # an important message is showing
        self.library.routine_status.connect(self._set_routine_status)

        self.notice = NoticeController(settings.minecraft_dir(), self)
        self.notice.html_changed.connect(self.notice_text.setHtml)
        self.notice_text.anchorClicked.connect(self._on_notice_link)

        self.game = GameController(settings, self)
        self.game.state_changed.connect(lambda _s: self._update_play())
        self.game.progress.connect(self.set_progress)
        self.game.message.connect(self.set_status)
        self.game.installed.connect(self._on_installed)
        self.game.game_started.connect(self._on_game_started)
        self.game.game_exited.connect(self._on_game_exited)
        self.game.verified.connect(self._on_verified)
        self._launched_key: str | None = None
        self._select_next: str | None = None  # an installation to select once it exists

        self.tray = Tray(self.windowIcon(), self)
        self.tray.show_requested.connect(self.bring_to_front)
        self.tray.toggle_requested.connect(self._toggle_window)
        self.tray.quit_requested.connect(self.quit)
        self.tray.set_enabled(settings.close_to_tray)
        self._quitting = self._closed = False
        self._hidden_for_game = False

        self.account = AccountController(settings, self)
        self.account.changed.connect(self._on_account_changed)
        self.account.status.connect(self.set_status)
        self.account.routine_status.connect(self._set_routine_status)
        self.account.open_url.connect(self._open_url)
        self._on_account_changed(
            AccountState.SIGNED_OUT if not settings.account_name else AccountState.CHECKING,
            settings.account_name or "",
            "Not signed in" if not settings.account_name else "Saved account",
        )
        self._update_sidebar()
        # Never smaller than what the layout needs; below that Qt would overlap widgets.
        needed = root.minimumSizeHint()
        self.setMinimumSize(max(760, needed.width()), max(460, needed.height()))
        self._restore_geometry()

    # --- construction --------------------------------------------------------------

    def _build_news_area(self) -> QWidget:
        area = TexturedPanel("stone", darken=125)
        row = QHBoxLayout(area)
        row.setContentsMargins(14, 0, 0, 0)
        row.setSpacing(24)

        self.notice_text = QTextBrowser(objectName="noticeText")
        self.notice_text.setOpenLinks(False)
        self.notice_text.document().setDocumentMargin(14)
        self.notice_text.viewport().setAutoFillBackground(False)
        self.notice_text.document().setDefaultStyleSheet(
            f"h1 {{ color: {LINK}; font-size: 17pt; font-weight: 600; text-decoration: underline; }}"
            f"a {{ color: {LINK}; }}"
        )
        self.notice_text.setHtml(SAMPLE_NOTICE if self.sample_data else EMPTY_NOTICE)
        row.addWidget(self.notice_text, 3)

        self.sidebar = QLabel(objectName="sidebar")
        self.sidebar.setTextFormat(Qt.TextFormat.RichText)
        self.sidebar.setOpenExternalLinks(True)
        self.sidebar.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.sidebar.setWordWrap(True)
        side = QWidget()
        side.setMinimumWidth(220)
        side.setMaximumWidth(270)
        column = QVBoxLayout(side)
        column.setContentsMargins(0, 14, 0, 8)
        column.setSpacing(6)
        scroll = QScrollArea(objectName="sidebarScroll")  # small windows: nothing is cut off
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.viewport().setAutoFillBackground(False)
        scroll.setWidget(self.sidebar)
        column.addWidget(scroll, 1)
        row.addWidget(side, 1)

        # One scroll bar at the window's edge, as the old launcher had.
        self.notice_text.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        inner = self.notice_text.verticalScrollBar()
        self.notice_scroll = QScrollBar(Qt.Orientation.Vertical)

        def follow(_low: int = 0, _high: int = 0) -> None:
            self.notice_scroll.setPageStep(inner.pageStep())
            self.notice_scroll.setSingleStep(inner.singleStep())
            self.notice_scroll.setRange(inner.minimum(), inner.maximum())
            self.notice_scroll.setValue(inner.value())
            self.notice_scroll.setVisible(inner.maximum() > inner.minimum())

        inner.rangeChanged.connect(follow)
        inner.valueChanged.connect(self.notice_scroll.setValue)
        self.notice_scroll.valueChanged.connect(inner.setValue)
        row.addWidget(self.notice_scroll)
        follow()
        return area

    def _update_sidebar(self) -> None:
        head = f"font-size:13pt; font-weight:600; color:{TEXT}"
        inst = self.current_installation()
        if self.sample_data and inst is None:
            install = "SAMPLE · Release 26.4.1<br>SAMPLE · Vanilla<br>SAMPLE · never played"
        elif inst is None:
            install = "<span style='color:#9a9a9a'>No installation selected.</span>"
        else:
            install = f"<b>{html.escape(inst.display_name)}</b><br>" + "<br>".join(
                f"<span style='color:#9a9a9a'>{html.escape(k)}:</span> {html.escape(v)}"
                for k, v in describe(inst)
            )
        own_dir = inst.record.game_dir if inst and inst.record and inst.record.game_dir else None
        game_dir = html.escape(paths.display(own_dir or self.settings.minecraft_dir()))

        def links(entries: list[tuple[str, str]]) -> str:
            return "<br>".join(f"<a style='color:{LINK}' href='{url}'>{html.escape(text)}</a>"
                               for text, url in entries)

        self.sidebar.setText(
            f"<p style='{head}'>Official links:</p><p>{links(OFFICIAL_LINKS)}</p>"
            f"<p style='{head}'>Farlands links:</p><p>{links(FARLANDS_LINKS)}</p>"
            f"<p style='{head}'>Installation:</p><p>{install}</p>"
            f"<p style='{head}'>Game directory:</p><p>{game_dir}</p>"
        )
        self._update_notice(inst)

    def _update_notice(self, inst: installations.Installation | None) -> None:
        if self.sample_data or not hasattr(self, "notice"):
            return
        if inst is None:
            self.notice.show(None)
            return
        from farlands.minecraft.changelog import game_version_of

        version = game_version_of(inst)
        release = None
        manifest = self.library.manifest
        if manifest is not None and version in manifest.by_id:
            release = manifest.by_id[version].release_time
        elif inst.local is not None and inst.local.game_version in (None, version):
            release = inst.local.release_time
        self.notice.show(version, release)

    def _on_notice_link(self, url: QUrl) -> None:
        if url.scheme() == "https":
            QDesktopServices.openUrl(url)

    def _build_bottom_bar(self) -> QWidget:
        """Like the launcher before 1.6: logo, a two-row form, two buttons, links below."""
        bar = TexturedPanel("dirt", darken=158, raised=True)
        bar.setObjectName("bottomBar")
        row = QHBoxLayout(bar)
        row.setContentsMargins(30, 14, 30, 10)
        row.setSpacing(24)
        logo = textures.logo(self.devicePixelRatioF())
        if logo.isNull():
            row.addWidget(Wordmark(pixel=5), 0, Qt.AlignmentFlag.AlignVCenter)
        else:
            self.logo = LogoLabel(logo)
            self.logo.setAccessibleName(APP_NAME)
            self.logo.setToolTip(APP_NAME)
            row.addWidget(self.logo, 1, Qt.AlignmentFlag.AlignVCenter)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(8)
        right = Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter
        grid.addWidget(QLabel("Installation:", objectName="fieldLabel"), 0, 0, right)
        grid.addWidget(self._build_version_combo(), 0, 1)
        grid.addWidget(QLabel("Account:", objectName="fieldLabel"), 1, 0, right)
        grid.addWidget(self._build_account_field(), 1, 1)

        self.settings_button = QPushButton("Options")
        self.settings_button.clicked.connect(self.open_settings)
        self.play_button = QPushButton("Play", objectName="playButton")
        self.play_button.setEnabled(False)
        self.play_button.clicked.connect(self._on_play)
        for line, button in enumerate((self.settings_button, self.play_button)):
            button.setFixedSize(110, 28)
            grid.addWidget(button, line, 3)
        grid.setColumnMinimumWidth(2, 8)

        self.add_button = self._link_button("Add version…", self.browse_versions)
        self.add_button.setToolTip("Choose from every Minecraft version and install it.")
        self.edit_button = self._link_button("Edit…", self.edit_installation)
        self.edit_button.setToolTip("Name, game directory, favourite, verify and repair for this installation.")
        self.skin_button = self._link_button("Skin…", self.open_skins)
        for button in (self.add_button, self.edit_button, self.skin_button):
            button.setEnabled(False)
        links = QHBoxLayout()
        links.setSpacing(16)
        for button in (self.add_button, self.edit_button, self.skin_button):
            links.addWidget(button)
        links.addStretch(1)
        grid.addLayout(links, 2, 1)
        self.sign_in_button = self._link_button("Sign in", self._on_sign_in_clicked)
        grid.addWidget(self.sign_in_button, 2, 3, Qt.AlignmentFlag.AlignHCenter)
        row.addLayout(grid)
        self._populating = False
        return bar

    @staticmethod
    def _link_button(text: str, slot) -> QPushButton:
        button = QPushButton(text, objectName="linkButton")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.clicked.connect(slot)
        return button

    def _build_version_combo(self) -> QComboBox:
        self.version_combo = QComboBox()
        self.version_combo.setFixedSize(250, 28)  # long names must not widen the bar
        if self.sample_data:
            self.version_combo.addItems(SAMPLE_INSTALLATIONS)
            self.version_combo.setToolTip("Sample entries for layout testing only.")
        else:
            # Until discovery finishes, show the last selection from the cache.
            if self.settings.last_installation_label:
                self.version_combo.addItem(self.settings.last_installation_label)
            else:
                self.version_combo.setPlaceholderText("Looking for installations")
            self.version_combo.setEnabled(False)
        self.version_combo.currentIndexChanged.connect(self._on_combo_changed)
        return self.version_combo

    def _build_account_field(self) -> QWidget:
        """The old user name box; it also says why an account is not ready to play."""
        field = QFrame(objectName="accountField")
        field.setFixedSize(250, 28)
        row = QHBoxLayout(field)
        row.setContentsMargins(6, 0, 6, 0)
        row.setSpacing(8)
        self.account_name = QLabel(objectName="accountName")
        self.account_detail = ElidedLabel(objectName="accountDetail")
        self.account_detail.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        row.addWidget(self.account_name)
        row.addWidget(self.account_detail, 1)
        return field

    def _build_status_strip(self) -> QWidget:
        strip = QWidget(objectName="statusStrip")
        row = QHBoxLayout(strip)
        row.setContentsMargins(10, 3, 10, 3)
        self.status_label = ElidedLabel("Ready.")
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
        if not self.sample_data:
            self.library.start()
            self.notice.start()
            self.recover_profiles()

    def recover_profiles(self) -> None:
        """Finish or undo a profile switch interrupted by a crash."""
        manager = ProfileManager(self.settings.minecraft_dir())
        if not manager.pending():
            return
        worker = Worker(lambda progress: manager.recover(), "profile-recovery")
        worker.signals.finished.connect(self._on_recovered)
        worker.signals.failed.connect(lambda exc: self._on_recovered(None, exc))
        submit(worker)

    def _on_recovered(self, report, exc: BaseException | None = None) -> None:
        if report is not None and report.action in ("undone", "completed"):
            self.set_status(report.message)
            self._keep_status = True
            return
        message = report.message if report is not None else f"{type(exc).__name__}: {exc}"
        self.set_status("Profile switching needs your attention.")
        self._keep_status = True
        QMessageBox.warning(self, "Profiles", "Farlands was interrupted while switching profiles and "
                            "could not finish safely on its own:\n\n" + message +
                            "\n\nNo files were deleted. Profile switching is paused until this is "
                            "resolved; installations with their own game directory still work.")

    # --- installations ---------------------------------------------------------------

    def current_installation(self) -> installations.Installation | None:
        key = self.version_combo.currentData()
        return self.library.find(key) if isinstance(key, str) and key != BROWSE else None

    def _on_installations(self, items: list) -> None:
        self._populating = True
        wanted = self.version_combo.currentData() or self.settings.last_installation
        if self._select_next and any(inst.key == self._select_next for inst in items):
            wanted, self._select_next = self._select_next, None
        self.version_combo.clear()
        self.version_combo.setPlaceholderText("No installations yet")
        for inst in items:
            text = inst.display_name
            if inst.favourite:
                text = f"★ {text}"
            if inst.local is None:
                text += "  (not installed)"
            elif not inst.local.recognised:
                text += "  (unrecognised)"
            elif not inst.local.downloaded:
                text += "  (not downloaded)"
            elif inst.local.problem:
                text += "  (incomplete)"
            self.version_combo.addItem(text, inst.key)
        self.version_combo.insertSeparator(self.version_combo.count())
        self.version_combo.addItem("Add version…", BROWSE)
        # findData(None) would find the separator, which has no data.
        index = self.version_combo.findData(wanted) if wanted else -1
        self.version_combo.setCurrentIndex(index if index >= 0 else (0 if items else -1))
        self.version_combo.setEnabled(True)
        self._populating = False
        self._on_combo_changed()

    def _on_combo_changed(self, _index: int = -1) -> None:
        if self._populating:
            return
        if self.version_combo.currentData() == BROWSE:
            self._populating = True
            index = self.version_combo.findData(self.settings.last_installation)
            self.version_combo.setCurrentIndex(index)
            self._populating = False
            self.browse_versions()
            return
        inst = self.current_installation()
        self._update_play()
        if inst is not None:
            if (self.settings.last_installation, self.settings.last_installation_label) != (inst.key, inst.display_name):
                self.settings.last_installation = inst.key
                self.settings.last_installation_label = inst.display_name
                self._save_settings()
        self._update_sidebar()

    def select_installation(self, key: str) -> None:
        index = self.version_combo.findData(key)
        if index >= 0:
            self.version_combo.setCurrentIndex(index)

    def browse_versions(self) -> None:
        lib = self.library
        rows = installations.version_rows(lib.local, lib.manifest, lib.store)
        dialog = VersionBrowser(rows, lib.manifest is not None, self)
        if not dialog.exec() or not dialog.selected_version:
            return
        version_id = dialog.selected_version
        if dialog.selected_loader:
            self.install_loader(dialog.selected_loader)
            return
        key = lib.show_version(version_id)
        if key is None:  # not on this computer: create a Farlands installation for it
            draft = installations.Installation("new", version_id, None, None,
                                               lib.manifest.by_id.get(version_id) if lib.manifest else None)
            edit = InstallationDialog(draft, self.settings.minecraft_dir(), new=True, parent=self)
            if not edit.exec() or edit.result_action != "save":
                return
            key = lib.add(version_id, edit.name, edit.game_dir, edit.favourite.isChecked())
        self.select_installation(key)

    def install_loader(self, loader: Loader) -> None:
        existing = next((v for v in self.library.local if v.id == loader.version_id), None)
        if existing is not None and existing.recognised and not existing.problem:
            self.select_installation(self.library.show_version(existing.id))
            self.set_status(f"{loader.name} {loader.version} for {loader.game_version} is already installed.")
            return
        self.library.unhide(loader.version_id)
        self._select_next = f"v:{loader.version_id}"
        self.game.install_loader(loader, self.settings.minecraft_dir(), self.library.manifest)

    def edit_installation(self) -> None:
        inst = self.current_installation()
        if inst is None:
            return
        dialog = InstallationDialog(inst, self.settings.minecraft_dir(), parent=self)
        if not dialog.exec():
            return
        if dialog.result_action == "remove":
            self.library.remove(inst)
        elif dialog.result_action == "verify":
            self.game.verify(inst, self.settings.minecraft_dir(), self.library.manifest)
        elif dialog.result_action == "repair":
            self.game.install(inst, self.settings.minecraft_dir(), self.library.manifest, repair=True)
        elif dialog.result_action == "backup":
            self.backup_profile(inst)
        elif dialog.result_action == "save":
            self.library.update(inst, dialog.name, dialog.game_dir, dialog.favourite.isChecked())
            self.select_installation(inst.key)

    def _set_routine_status(self, message: str, busy: bool) -> None:
        if not self._keep_status:
            self.set_status(message, busy)

    def set_status(self, message: str, busy: bool = False) -> None:
        self._keep_status = False
        self.status_label.setText(message.strip().strip("…") + ("…" if busy else ""))
        self.progress.setVisible(busy or self.game.state is GameState.INSTALLING)

    def set_progress(self, text: str, value: int, maximum: int) -> None:
        """Real progress from the installer: -1 keeps the bar, 0/0 is 'working'."""
        if value >= 0:
            self.progress.setRange(0, max(maximum, 0))
            if maximum > 0:
                self.progress.setValue(min(value, maximum))
        self.progress.setVisible(True)
        suffix = f" ({value}/{maximum})" if maximum > 0 and value >= 0 else ""
        self.status_label.setText(f"{text}{suffix}")

    # --- play / install ----------------------------------------------------------------

    def _play_state(self) -> tuple[str, bool, str]:
        """(button text, enabled, tooltip) for the current selection and state."""
        game, inst = self.game.state, self.current_installation()
        if game is GameState.INSTALLING:
            return "Cancel", True, "Stop the installation. It can be resumed later."
        if game in (GameState.STARTING, GameState.RUNNING):
            return "Running", False, "Minecraft is running."
        if inst is None:
            return "Play", False, "Choose an installation first."
        local = inst.local
        if local is not None and not local.recognised:
            return "Play", False, local.problem or "Farlands does not recognise this installation."
        if not inst.installed:
            if self.library.manifest is None and not (local and local.recognised):
                return "Install", False, "Installing needs the official version list. Connect to the internet."
            why = local.problem if local and local.problem else "Download this version from Mojang."
            return "Install", True, why
        state = self.account.state
        if state is AccountState.SIGNED_IN and self.account.minecraft_token:
            return "Play", True, f"Start {inst.display_name}."
        if state is AccountState.OFFLINE and self.settings.account_name:
            return "Play", True, ("You are offline. Starting the game needs an online Minecraft "
                                  "sign-in; pressing Play tries to reconnect.")
        reasons = {
            AccountState.AWAITING_APPROVAL: "Minecraft sign-in awaits Mojang's approval of this launcher, so the game cannot start yet.",
            AccountState.OFFLINE: "Starting the game needs an online Minecraft sign-in. Connect to the internet.",
            AccountState.CHECKING: "Checking your sign-in.",
            AccountState.SIGNING_IN: "Finish signing in in your browser.",
        }
        return "Play", False, reasons.get(state, "Sign in to play.")

    def _update_play(self) -> None:
        text, enabled, tip = self._play_state()
        self.play_button.setText(text)
        self.play_button.setEnabled(enabled)
        self.play_button.setToolTip(tip)
        busy = self.game.state is not GameState.IDLE
        self.version_combo.setEnabled(not busy and self.library.loaded or self.sample_data)
        self.add_button.setEnabled(not busy and self.library.loaded)
        self.edit_button.setEnabled(not busy and self.current_installation() is not None)

    def _on_play(self) -> None:
        inst = self.current_installation()
        text = self.play_button.text()
        if text == "Cancel":
            self.game.cancel()
        elif inst is None:
            return
        elif text == "Install":
            self.game.install(inst, self.settings.minecraft_dir(), self.library.manifest)
        elif text == "Play":
            if not self.account.token_valid():
                self.set_status("Trying to reach the sign-in services…" if self.account.state is AccountState.OFFLINE
                                else "Your Minecraft sign-in has expired. Refreshing it; press Play again.")
                self.account.start()
                return
            plan = self.profile_plan(inst)
            if plan is False:
                return
            self._launched_key = inst.key
            self.library.mark_played(inst)
            self.game.launch(inst, self.settings.minecraft_dir(), self.account.profile,
                             self.account.minecraft_token, plan=plan)

    def backup_profile(self, inst: installations.Installation) -> None:
        manager = ProfileManager(self.settings.minecraft_dir())
        pid = profile_id(inst)
        self.set_status(f"Backing up the {inst.display_name} profile…")
        worker = Worker(lambda progress: manager.backup(pid), "profile-backup")
        worker.signals.finished.connect(lambda path: self.set_status(
            f"Backed up {inst.display_name} to {paths.display(path)}."))
        worker.signals.failed.connect(lambda exc: self.set_status(
            f"Backup failed: {exc}" if isinstance(exc, (ProfileError, OSError)) else f"Backup failed: {type(exc).__name__}"))
        self._backup_worker = submit(worker)

    def profile_plan(self, inst: installations.Installation) -> ProfilePlan | None | bool:
        """The profile to switch to; None for own game directories, False if cancelled."""
        from farlands.ui.profile_dialog import ProfileSetupDialog

        mc = self.settings.minecraft_dir()
        if not uses_shared_dir(inst, mc):
            return None
        manager = ProfileManager(mc)
        pid, meta = profile_id(inst), profile_meta(inst)
        try:
            adopted, exists = manager.adopted, manager.exists(pid)
            active, existing = manager.active, manager.all_profiles()
        except ProfileError as exc:
            QMessageBox.warning(self, "Profiles", str(exc))
            return False
        if adopted and exists:
            return ProfilePlan(pid, meta)
        live = manager.live_has_content()
        if not adopted and not live and not existing:
            return ProfilePlan(pid, meta, adopt=True, adopt_owner=pid, adopt_owner_meta=meta)
        old_keys = needs_numeric_keys(inst, self.library.manifest)
        mode = self.settings.new_profile_mode
        if adopted and mode in ("last", "defaults"):  # Options → Profiles: don't ask
            source = active if mode == "last" and active and manager.exists(active) else None
            readable = source is None or not (old_keys and manager.has_modern_keys(source))
            return ProfilePlan(pid, meta, inheritance=Inheritance(source=source, options=readable))
        others, seen = [], {pid}
        for other in self.library.items:
            other_id = profile_id(other)
            if other_id not in seen and other.local is not None and other.local.recognised \
                    and uses_shared_dir(other, mc):
                seen.add(other_id)
                others.append((other_id, profile_meta(other)))
        sources = {p["id"] for p in existing} | {other_id for other_id, _ in others}
        unreadable = frozenset(s for s in sources if old_keys and manager.has_modern_keys(s))
        dialog = ProfileSetupDialog(pid, meta, first_use=not adopted, live_files=live,
                                    existing=existing, others=others, active=active,
                                    unreadable_keys=unreadable, parent=self)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return False
        return dialog.plan()

    def _on_installed(self, key: str) -> None:
        if key:
            self.settings.last_installation = key
        self.library.start()  # rescan: shows the new state (or "interrupted")

    def _on_game_started(self) -> None:
        if self.settings.close_on_launch and self.isVisible():
            self._hidden_for_game = True
            self.hide()

    def _on_game_exited(self, _code: int) -> None:
        if self.isVisible() or not self._hidden_for_game:
            return  # also when it was closed to the tray: leave it there
        self._hidden_for_game = False
        if self.settings.reopen_on_exit:
            self.bring_to_front()
        elif not self.tray.ready():
            self.quit()

    # --- tray --------------------------------------------------------------------------

    def bring_to_front(self) -> None:
        self._hidden_for_game = False
        self.setWindowState(self.windowState() & ~Qt.WindowState.WindowMinimized)
        self.show()
        self.raise_()
        self.activateWindow()

    def _toggle_window(self) -> None:
        if self.isVisible() and self.isActiveWindow() and QApplication.activeModalWidget() is None:
            self.hide()
        else:
            self.bring_to_front()

    def quit(self) -> None:
        self._quitting = True
        self.close()
        if not self._closed:  # Qt may not send a close event to a hidden window
            self._shut_down()

    def _on_verified(self, key: str, problems: list) -> None:
        inst = self.library.find(key)
        name = inst.display_name if inst else key
        if problems:
            self.set_status(f"{name}: {len(problems)} problem(s) found. Use Repair to fix them.")
            QMessageBox.warning(self, "Verify", f"{name}:\n\n" + "\n".join(f"• {p}" for p in problems)
                                + "\n\nRepair downloads the missing or damaged files again. Modified "
                                "official files are moved to .farlands/backups first.")
        else:
            self.set_status(f"{name}: all files verified.")

    def open_skins(self) -> None:
        from farlands.ui.skin_dialog import SkinDialog

        if not self.account.token_valid():
            self.set_status("Your Minecraft sign-in has expired. Refreshing it; press Skin again.")
            self.account.start()
            return
        self._skin_dialog = SkinDialog(self.account.profile, self.account.minecraft_token, self)
        self._skin_dialog.exec()
        if self._skin_dialog.profile is not self.account.profile:
            self.account.profile = self._skin_dialog.profile

    def _update_skin_button(self, state: AccountState) -> None:
        ready = state is AccountState.SIGNED_IN and self.account.profile is not None
        self.skin_button.setEnabled(ready)
        self.skin_button.setToolTip(
            "View or change your Minecraft skin." if ready else
            "Needs the Minecraft sign-in, which is waiting for Mojang's approval of Farlands."
            if state is AccountState.AWAITING_APPROVAL else
            "Connect to the internet to change your skin." if state is AccountState.OFFLINE else
            "Sign in to view or change your skin.")

    def _on_account_changed(self, state: AccountState, name: str, detail: str) -> None:
        if hasattr(self, "skin_button"):
            self._update_skin_button(state)
        if hasattr(self, "game"):
            self._update_play()
        self.account_name.setText(name or "Not signed in")
        self.account_detail.setVisible(state is not AccountState.SIGNED_IN)  # nothing to explain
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
            old_dir = self.settings.minecraft_dir()
            dialog.apply()
            self._save_settings()
            self._apply_appearance(dialog.appearance)
            self.tray.set_enabled(self.settings.close_to_tray)
            if self.settings.minecraft_dir() != old_dir and not self.sample_data:
                self.library.rescan(self.settings.minecraft_dir())
                self.notice.set_directory(self.settings.minecraft_dir())
                self.notice.start()
            self._update_sidebar()

    def _apply_appearance(self, appearance: AppearanceTab) -> None:
        try:
            changed = appearance.apply()
        except OSError as exc:
            self.set_status(f"Could not save the launcher images: {exc}")
            changed = True  # some may have been saved
        if changed:
            self.setWindowIcon(textures.window_icon())
            self.tray.icon.setIcon(self.windowIcon())
            if hasattr(self, "logo"):
                self.logo.set_pixmap(textures.logo(self.devicePixelRatioF()))
            for panel in self.findChildren(TexturedPanel):
                panel.update()

    def _restore_geometry(self) -> None:
        if self.settings.remember_window and self.settings.window_geometry:
            self.restoreGeometry(QByteArray.fromBase64(self.settings.window_geometry.encode()))

    def _save_settings(self) -> None:
        try:
            config.save(self.settings)
        except OSError as exc:
            self.set_status(f"Could not save settings: {exc}")

    def closeEvent(self, event) -> None:  # noqa: N802
        if self.settings.close_to_tray and not self._quitting and self.tray.ready() \
                and not QApplication.instance().isSavingSession():
            event.ignore()
            self.hide()
            self.tray.explain_once()
            return
        self._shut_down()
        super().closeEvent(event)

    def _shut_down(self) -> None:
        self._closed = True
        self.account.shutdown()
        self.game.cancel()
        if self.settings.remember_window:
            self.settings.window_geometry = bytes(self.saveGeometry().toBase64()).decode()
        else:
            self.settings.window_geometry = None
        self._save_settings()
        self.tray.set_enabled(False)
        self.closed.emit()
