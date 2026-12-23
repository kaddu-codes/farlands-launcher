"""Account state for the main window, driving the real sign-in chain in workers."""

from __future__ import annotations

import enum
import logging
import threading

from PySide6.QtCore import QObject, Signal

from farlands import config
from farlands.auth.errors import AuthError, SessionExpired, SignInCancelled
from farlands.services.network import NetworkError
from farlands.services.workers import Worker, submit

log = logging.getLogger(__name__)


def _flow():
    """The sign-in chain, imported on first use (keeps start-up fast)."""
    from farlands.auth import flow

    return flow


class AccountState(enum.Enum):
    CHECKING = "checking"
    SIGNED_OUT = "signed_out"
    SIGNING_IN = "signing_in"
    AWAITING_APPROVAL = "awaiting_approval"  # Microsoft/Xbox OK, Mojang refuses the app ID
    SIGNED_IN = "signed_in"
    OFFLINE = "offline"


class AccountController(QObject):
    """Owns account state. Emits ``changed`` with (state, name, detail)."""

    changed = Signal(object, str, str)
    status = Signal(str, bool)  # message, busy
    routine_status = Signal(str, bool)  # the automatic sign-in going as usual; may be ignored
    open_url = Signal(str)

    def __init__(self, settings: config.Settings, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self.settings = settings
        self.state = AccountState.SIGNED_OUT
        self.profile = None  # minecraft.Profile while signed in
        self.minecraft_token = None  # minecraft.MinecraftToken, memory only
        self.token_time = 0.0
        self._cancel: threading.Event | None = None
        self._automatic = False  # this sign-in was not started by the user

    # --- public actions ------------------------------------------------------------

    def start(self) -> None:
        """Background refresh from the keyring, called after the window is shown."""
        self._automatic = True
        self._set(AccountState.CHECKING, self.settings.account_name or "", "Checking sign-in…")
        worker = Worker(lambda progress: _flow().resume(on_step=progress), "resume")
        self._run(worker)

    def sign_in(self) -> None:
        if self.state is AccountState.SIGNING_IN:
            return
        self._automatic = False
        self._cancel = threading.Event()
        cancel = self._cancel
        self._set(AccountState.SIGNING_IN, "", "Finish signing in in your browser.")
        worker = Worker(
            lambda progress: _flow().sign_in(
                on_step=progress, open_url=self._request_open_url, cancel=cancel
            ),
            "sign-in",
        )
        self._run(worker)

    def cancel(self) -> None:
        if self._cancel is not None:
            self._cancel.set()

    def sign_out(self) -> None:
        self.cancel()
        worker = Worker(lambda _progress: _flow().sign_out(), "sign-out")
        worker.signals.finished.connect(lambda _r: self.status.emit("Signed out.", False))
        worker.signals.failed.connect(lambda e: self.status.emit(f"Sign-out failed: {e}", False))
        submit(worker)
        self._remember(None, None)
        self._set(AccountState.SIGNED_OUT, "", "Not signed in")

    def shutdown(self) -> None:
        self.cancel()

    # --- internals -----------------------------------------------------------------

    def _request_open_url(self, url: str) -> bool:
        self.open_url.emit(url)  # opened on the GUI thread
        return True

    def _say(self, message: str, busy: bool = False) -> None:
        (self.routine_status if self._automatic else self.status).emit(message, busy)

    def _run(self, worker: Worker) -> None:
        worker.signals.progress.connect(lambda text: self._say(text, True))
        worker.signals.finished.connect(self._on_result)
        worker.signals.failed.connect(self._on_error)
        submit(worker)

    def _on_result(self, result) -> None:  # flow.SignInResult | None
        if result is None:
            self._set(AccountState.SIGNED_OUT, "", "Not signed in")
            self._say("Ready.")
            return
        if result.profile is None:
            self._set(
                AccountState.AWAITING_APPROVAL,
                "Microsoft account",
                "Signed in. Minecraft sign-in awaits Mojang's approval of this launcher.",
            )
        else:
            import time

            self.profile, self.minecraft_token, self.token_time = result.profile, result.minecraft_token, time.time()
            self._remember(result.profile.name, result.profile.uuid)
            self._set(AccountState.SIGNED_IN, result.profile.name, "Minecraft: Java Edition")
        if result.stored_in_keyring:
            self._say("Signed in.")
        else:
            self.status.emit("Signed in. No keyring available: sign-in will not be remembered.", False)

    def _on_error(self, exc: BaseException) -> None:
        cached = self.settings.account_name
        if isinstance(exc, NetworkError):
            if cached:
                self._set(AccountState.OFFLINE, cached, "Offline. Using the saved account.")
            else:
                self._set(AccountState.OFFLINE, "", "Offline. Sign-in is unavailable.")
            self._say("No connection to the sign-in services.")
            return
        if isinstance(exc, SignInCancelled):
            self._set(AccountState.SIGNED_OUT, "", "Not signed in")
            self.status.emit(str(exc), False)
            return
        if isinstance(exc, SessionExpired):
            self._remember(None, None)
        self._set(AccountState.SIGNED_OUT, "", "Not signed in")
        message = str(exc) if isinstance(exc, AuthError) else f"Unexpected error: {type(exc).__name__}"
        if not isinstance(exc, AuthError):
            log.error("Sign-in failed unexpectedly", exc_info=exc)
        self.status.emit(message, False)

    def _remember(self, name: str | None, uuid: str | None) -> None:
        if (self.settings.account_name, self.settings.account_uuid) == (name, uuid):
            return
        self.settings.account_name, self.settings.account_uuid = name, uuid
        try:
            config.save(self.settings)
        except OSError as exc:
            log.warning("Could not save settings: %s", exc)

    def token_valid(self) -> bool:
        import time

        t = self.minecraft_token
        return bool(t) and time.time() - self.token_time < max(60, t.expires_in - 300)

    def _set(self, state: AccountState, name: str, detail: str) -> None:
        if state is not AccountState.SIGNED_IN:
            self.profile = self.minecraft_token = None
        self.state = state
        self.changed.emit(state, name, detail)
