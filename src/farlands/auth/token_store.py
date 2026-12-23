"""Refresh-token storage in the system keyring. There is never a plaintext fallback."""

from __future__ import annotations

import logging

import keyring
import keyring.errors
from keyring.backends.fail import Keyring as FailKeyring

from farlands import APP_ID
from farlands.utils.system import WINDOWS

log = logging.getLogger(__name__)

SERVICE = APP_ID
PART_LENGTH = 1000
PARTS_MARK = "farlands-parts:"
DEFAULT_ACCOUNT = "default"  # single-account for now; multi-account later


def _key(account: str) -> str:
    return f"ms-refresh-token:{account}"


def _part(key: str, number: int) -> str:
    return f"{key}:{number}"


def _write(key: str, token: str) -> None:
    """Windows limits an entry to 1280 characters, so a longer token is stored in parts."""
    if not WINDOWS or len(token) <= PART_LENGTH:
        keyring.set_password(SERVICE, key, token)
        return
    parts = [token[i:i + PART_LENGTH] for i in range(0, len(token), PART_LENGTH)]
    for number, part in enumerate(parts):
        keyring.set_password(SERVICE, _part(key, number), part)
    keyring.set_password(SERVICE, key, f"{PARTS_MARK}{len(parts)}")


def _part_count(stored: str | None) -> int:
    return int(stored[len(PARTS_MARK):]) if stored and stored.startswith(PARTS_MARK) else 0


def _read(key: str) -> str | None:
    stored = keyring.get_password(SERVICE, key)
    if not (count := _part_count(stored)):
        return stored
    parts = [keyring.get_password(SERVICE, _part(key, number)) for number in range(count)]
    return None if None in parts else "".join(parts)


def _delete(key: str) -> None:
    count = _part_count(keyring.get_password(SERVICE, key))
    keyring.delete_password(SERVICE, key)
    for number in range(count):
        keyring.delete_password(SERVICE, _part(key, number))


def available() -> bool:
    backend = keyring.get_keyring()
    return not isinstance(backend, FailKeyring) and backend.priority > 0


def save_refresh_token(token: str, account: str = DEFAULT_ACCOUNT) -> bool:
    """Store the token. Returns False (and stores nothing) if no keyring is usable."""
    if not available():
        return False
    try:
        _write(_key(account), token)
    except Exception as exc:  # Windows' backend also raises errors of its own
        log.warning("Could not save to the keyring: %s", type(exc).__name__)
        return False
    return True


def load_refresh_token(account: str = DEFAULT_ACCOUNT) -> str | None:
    if not available():
        return None
    try:
        return _read(_key(account))
    except Exception as exc:
        log.warning("Could not read the keyring: %s", type(exc).__name__)
        return None


def delete_refresh_token(account: str = DEFAULT_ACCOUNT) -> None:
    if not available():
        return
    try:
        _delete(_key(account))
    except keyring.errors.PasswordDeleteError:
        pass  # nothing stored
