"""Logging that never writes authentication secrets.

Two layers of protection, both applied to the *fully formatted* record, including
tracebacks, so secrets inside exception messages or URLs are caught too:

1. Exact values registered with :func:`register_secret` (tokens we hold right now).
2. Patterns for anything that looks like a token: JWTs, bearer headers, XBL3.0
   identity tokens, ``--accessToken`` launch arguments and well-known
   token/code fields in query strings, form bodies and JSON.

Over-redaction is accepted; leaking a token is not.
"""

from __future__ import annotations

import logging
import logging.handlers
import re
import threading
from pathlib import Path

REDACTED = "[REDACTED]"

# Secrets shorter than this are not registered: replacing them would mangle
# ordinary text and they are not real tokens anyway.
_MIN_SECRET_LEN = 8

_SECRET_KEYS = (
    "access_token|refresh_token|id_token|accessToken|refreshToken|identityToken"
    "|code_verifier|client_secret|code|token|Token|password|AuthorizationToken"
)

_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Authorization: Bearer <token>
    (re.compile(r"(?i)\b(bearer\s+)[^\s\"',;]+"), r"\1" + REDACTED),
    # XBL3.0 x=<uhs>;<token>
    (re.compile(r"(XBL3\.0\s+x=)[^\s\"',]+"), r"\1" + REDACTED),
    # Minecraft launch argument: --accessToken <token>
    (re.compile(r"(--accessToken[\s=]+)[^\s\"']+"), r"\1" + REDACTED),
    # JSON: "access_token": "..."
    (re.compile(r"(\"(?:" + _SECRET_KEYS + r")\"\s*:\s*\")[^\"]*(\")"), r"\1" + REDACTED + r"\2"),
    # Python repr of dicts: 'access_token': '...'
    (re.compile(r"('(?:" + _SECRET_KEYS + r")'\s*:\s*')[^']*(')"), r"\1" + REDACTED + r"\2"),
    # Query strings / form bodies: access_token=...
    (re.compile(r"(?<![\w-])((?:" + _SECRET_KEYS + r")=)[^&\s\"']+"), r"\1" + REDACTED),
    # Anything shaped like a JWT.
    (re.compile(r"\beyJ[\w-]{5,}\.[\w-]{5,}\.[\w-]*"), REDACTED),
]

_secrets: set[str] = set()
_secrets_lock = threading.Lock()


def register_secret(value: str | None) -> None:
    """Make sure *value* never appears in log output."""
    if value and len(value) >= _MIN_SECRET_LEN:
        with _secrets_lock:
            _secrets.add(value)


def forget_secret(value: str | None) -> None:
    with _secrets_lock:
        _secrets.discard(value or "")


def redact(text: str) -> str:
    """Return *text* with registered secrets and token-like values removed."""
    with _secrets_lock:
        known = sorted(_secrets, key=len, reverse=True)
    for secret in known:
        text = text.replace(secret, REDACTED)
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text


class RedactingFormatter(logging.Formatter):
    """A formatter whose output has passed through :func:`redact`."""

    def format(self, record: logging.LogRecord) -> str:
        return redact(super().format(record))


LOG_FORMAT = "%(asctime)s %(levelname)-7s %(name)s: %(message)s"


def setup_logging(
    log_file: Path | None = None, level: int = logging.INFO, *, console: bool = True
) -> None:
    """Configure the root logger. Every handler it installs redacts."""
    root = logging.getLogger()
    root.setLevel(level)
    formatter = RedactingFormatter(LOG_FORMAT)
    for handler in list(root.handlers):
        if getattr(handler, "_farlands", False):
            root.removeHandler(handler)
            handler.close()
    handlers: list[logging.Handler] = []
    if console:
        handlers.append(logging.StreamHandler())
    if log_file is not None:
        log_file.parent.mkdir(parents=True, exist_ok=True)
        handlers.append(
            logging.handlers.RotatingFileHandler(
                log_file, maxBytes=1_000_000, backupCount=3, encoding="utf-8"
            )
        )
    for handler in handlers:
        handler.setFormatter(formatter)
        handler._farlands = True  # type: ignore[attr-defined]
        root.addHandler(handler)
