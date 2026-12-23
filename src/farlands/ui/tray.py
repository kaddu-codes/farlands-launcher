"""The system tray icon, shown while "keep running in the tray" is on."""

from __future__ import annotations

from PySide6.QtCore import QObject, Signal
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QWidget

from farlands import APP_NAME


class Tray(QObject):
    show_requested = Signal()
    toggle_requested = Signal()
    quit_requested = Signal()

    def __init__(self, icon: QIcon, parent: QWidget) -> None:
        super().__init__(parent)
        self._told = False
        self.menu = QMenu(parent)
        self.menu.addAction(f"Show {APP_NAME}", self.show_requested.emit)
        self.menu.addSeparator()
        self.menu.addAction("Quit", self.quit_requested.emit)
        self.icon = QSystemTrayIcon(icon, self)
        self.icon.setToolTip(APP_NAME)
        self.icon.setContextMenu(self.menu)
        self.icon.activated.connect(self._on_activated)

    def set_enabled(self, enabled: bool) -> None:
        self.icon.setVisible(enabled and QSystemTrayIcon.isSystemTrayAvailable())

    def ready(self) -> bool:
        """Whether there is an icon to come back from. Without one, never hide the window."""
        return self.icon.isVisible() and QSystemTrayIcon.isSystemTrayAvailable()

    def explain_once(self) -> None:
        if not self._told:
            self._told = True
            self.icon.showMessage(APP_NAME, "Still running here. Right-click the icon to quit.", self.icon.icon(), 5000)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason is QSystemTrayIcon.ActivationReason.Trigger:
            self.toggle_requested.emit()
