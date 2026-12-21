"""Authentication errors. ``str(error)`` is always safe to show to the user."""

from __future__ import annotations


class AuthError(Exception):
    """Base class. The message is user-readable and contains no secrets."""


class SignInCancelled(AuthError):
    pass


class StateMismatch(AuthError):
    def __init__(self) -> None:
        super().__init__(
            "The sign-in response did not match this sign-in attempt and was rejected. "
            "Please try again."
        )


class SessionExpired(AuthError):
    """The refresh token is no longer valid (expired, revoked or password changed)."""

    def __init__(self) -> None:
        super().__init__("Your Microsoft session has expired. Please sign in again.")


class MicrosoftError(AuthError):
    pass


class XboxError(AuthError):
    def __init__(self, message: str, xerr: int | None = None) -> None:
        super().__init__(message)
        self.xerr = xerr


class AppNotApproved(AuthError):
    """Minecraft Services rejected our Azure client ID (not on Mojang's allow-list)."""

    def __init__(self) -> None:
        super().__init__(
            "This build's application ID has not been approved by Mojang yet, so Minecraft "
            "sign-in is not possible. Microsoft and Xbox sign-in worked."
        )


class MinecraftServicesError(AuthError):
    pass


class GameNotOwned(AuthError):
    def __init__(self) -> None:
        super().__init__("This Microsoft account does not own Minecraft: Java Edition.")


class NoProfile(AuthError):
    def __init__(self) -> None:
        super().__init__(
            "This account owns Minecraft but has no Java Edition profile yet. Create one "
            "at minecraft.net, then sign in again."
        )
