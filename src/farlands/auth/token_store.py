"""Refresh-token storage in the system keyring. There is never a plaintext fallback."""

from __future__ import annotations

import logging

import keyring
import keyring.errors
from keyring.backends.fail import Keyring as FailKeyring

from farlands import APP_ID

log = logging.getLogger(__name__)

SERVICE = APP_ID
DEFAULT_ACCOUNT = "default"  # single-account for now; multi-account later


def _key(account: str) -> str:
    return f"ms-refresh-token:{account}"


def available() -> bool:
    backend = keyring.get_keyring()
    return not isinstance(backend, FailKeyring) and backend.priority > 0


def save_refresh_token(token: str, account: str = DEFAULT_ACCOUNT) -> bool:
    """Store the token. Returns False (and stores nothing) if no keyring is usable."""
    if not available():
        return False
    try:
        keyring.set_password(SERVICE, _key(account), token)
    except keyring.errors.KeyringError as exc:
        log.warning("Could not save to the keyring: %s", type(exc).__name__)
        return False
    return True


def load_refresh_token(account: str = DEFAULT_ACCOUNT) -> str | None:
    if not available():
        return None
    try:
        return keyring.get_password(SERVICE, _key(account))
    except keyring.errors.KeyringError as exc:
        log.warning("Could not read the keyring: %s", type(exc).__name__)
        return None


def delete_refresh_token(account: str = DEFAULT_ACCOUNT) -> None:
    if not available():
        return
    try:
        keyring.delete_password(SERVICE, _key(account))
    except keyring.errors.PasswordDeleteError:
        pass  # nothing stored
