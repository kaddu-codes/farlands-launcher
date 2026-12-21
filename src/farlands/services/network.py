"""HTTP helpers. Every request has a timeout; transport failures become NetworkError."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from farlands import __version__

if TYPE_CHECKING:
    import requests

# `requests` is imported on first use so that start-up does not pay for it.

# The project address lets services such as the Minecraft Wiki see who is calling.
USER_AGENT = f"FarlandsLauncher/{__version__} (+https://github.com/kaddu-codes/farlands-launcher)"
DEFAULT_TIMEOUT = (5.0, 20.0)  # (connect, read) seconds


class NetworkError(Exception):
    """The server could not be reached or did not answer in time."""


def new_session() -> requests.Session:
    import requests

    session = requests.Session()
    session.headers["User-Agent"] = USER_AGENT
    return session


def request(session: Any, method: str, url: str, **kwargs: Any) -> requests.Response:
    import requests

    kwargs.setdefault("timeout", DEFAULT_TIMEOUT)
    try:
        return session.request(method, url, **kwargs)
    except requests.RequestException as exc:
        # Deliberately not chaining the original: its message can contain the
        # request body. Logs redact anyway, this keeps user-facing text clean.
        raise NetworkError(f"Could not reach {_host(url)}: {type(exc).__name__}") from None


def _host(url: str) -> str:
    return url.split("/")[2] if "://" in url else url
