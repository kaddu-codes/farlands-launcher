"""One launcher per user: starting it again shows the window that already exists."""

from __future__ import annotations

import hashlib
import logging
import os

from PySide6.QtCore import QObject, Signal
from PySide6.QtNetwork import QLocalServer, QLocalSocket

from farlands import APP_ID
from farlands.utils import paths

log = logging.getLogger(__name__)

TOKEN_VAR = "XDG_ACTIVATION_TOKEN"  # Wayland: permission to come to the front
_MAX_MESSAGE = 1000


class SingleInstance(QObject):
    show_requested = Signal()

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        # Separate settings folders are separate launchers.
        self.name = f"{APP_ID}-{hashlib.sha256(str(paths.config_dir()).encode()).hexdigest()[:16]}"
        self._sockets: list[QLocalSocket] = []
        self._server = QLocalServer(self)
        self._server.setSocketOptions(QLocalServer.SocketOption.UserAccessOption)
        self._server.newConnection.connect(self._on_connection)

    def hand_over(self) -> bool:
        """Ask a running launcher to show itself. False if there is none."""
        socket = QLocalSocket()
        socket.connectToServer(self.name)
        if not socket.waitForConnected(500):
            return False
        socket.write(f"show {os.environ.get(TOKEN_VAR, '')}\n".encode())
        # Only an answer counts: a launcher that hangs must not keep a new one from starting.
        return socket.waitForBytesWritten(1000) and socket.waitForReadyRead(2000)

    def listen(self) -> None:
        if not self._server.listen(self.name):
            QLocalServer.removeServer(self.name)  # left behind by a crash
            if not self._server.listen(self.name):
                log.warning("Cannot notice a second start: %s", self._server.errorString())

    def close(self) -> None:
        self._server.close()

    def _on_connection(self) -> None:
        while (socket := self._server.nextPendingConnection()) is not None:
            # No lambda holding the socket: together with deleteLater that crashed on Windows
            # when the launcher ended just after a second start.
            self._sockets.append(socket)
            socket.readyRead.connect(self._on_ready)
            socket.disconnected.connect(self._on_disconnected)
            if socket.bytesAvailable():
                self._on_message(socket)

    def _on_ready(self) -> None:
        for socket in list(self._sockets):
            if socket.bytesAvailable():
                self._on_message(socket)

    def _on_disconnected(self) -> None:
        for socket in list(self._sockets):
            if socket.state() == QLocalSocket.LocalSocketState.UnconnectedState:
                self._sockets.remove(socket)
                socket.deleteLater()

    def _on_message(self, socket: QLocalSocket) -> None:
        if not socket.canReadLine():
            return
        words = bytes(socket.readLine(_MAX_MESSAGE)).decode("utf-8", "replace").split()
        if words[:1] != ["show"]:
            return
        socket.write(b"ok\n")
        socket.flush()
        if len(words) > 1:
            os.environ[TOKEN_VAR] = words[1]
        self.show_requested.emit()
        os.environ.pop(TOKEN_VAR, None)  # valid once, and not meant for Java
