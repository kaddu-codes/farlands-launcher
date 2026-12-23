"""Microsoft OAuth 2.0 authorization-code flow with PKCE and a loopback redirect.

The user signs in in their own browser. We listen on a random localhost port for the
redirect, validate ``state`` and exchange the code. Entra ignores the port of loopback
redirect URIs, so the registered ``http://localhost`` matches ``http://localhost:<port>``.
"""

from __future__ import annotations

import base64
import hashlib
import http.server
import logging
import secrets
import socket
import threading
import urllib.parse
from dataclasses import dataclass
from typing import Any

from farlands.auth.errors import MicrosoftError, SessionExpired, SignInCancelled, StateMismatch
from farlands.services.network import new_session, request
from farlands.utils.logging import register_secret
from farlands.utils.system import WINDOWS

log = logging.getLogger(__name__)

# Farlands Launcher's Azure application (client) ID. Client IDs are public, not secrets,
# but they are tied to Mojang's approval of *this* project: forks and other launchers
# must register and use their own.
CLIENT_ID = "80355716-1347-4236-9554-84662f046719"

AUTHORIZE_URL = "https://login.microsoftonline.com/consumers/oauth2/v2.0/authorize"
TOKEN_URL = "https://login.microsoftonline.com/consumers/oauth2/v2.0/token"
SCOPE = "XboxLive.signin offline_access"


@dataclass(frozen=True)
class MicrosoftTokens:
    access_token: str
    refresh_token: str
    expires_in: int

    def __repr__(self) -> str:  # never show tokens in reprs/tracebacks
        return f"MicrosoftTokens(expires_in={self.expires_in})"


@dataclass(frozen=True)
class AuthRequest:
    url: str
    state: str
    code_verifier: str
    redirect_uri: str

    def __repr__(self) -> str:
        return f"AuthRequest(redirect_uri={self.redirect_uri!r})"


def pkce_challenge(verifier: str) -> str:
    """S256 code challenge for *verifier* (RFC 7636 §4.2)."""
    digest = hashlib.sha256(verifier.encode("ascii")).digest()
    return base64.urlsafe_b64encode(digest).rstrip(b"=").decode("ascii")


def build_auth_request(redirect_uri: str, client_id: str = CLIENT_ID) -> AuthRequest:
    verifier = secrets.token_urlsafe(64)  # 86 chars, within RFC 7636's 43–128
    state = secrets.token_urlsafe(24)
    register_secret(verifier)
    query = urllib.parse.urlencode(
        {
            "client_id": client_id,
            "response_type": "code",
            "redirect_uri": redirect_uri,
            "response_mode": "query",
            "scope": SCOPE,
            "state": state,
            "code_challenge": pkce_challenge(verifier),
            "code_challenge_method": "S256",
            "prompt": "select_account",
        }
    )
    return AuthRequest(f"{AUTHORIZE_URL}?{query}", state, verifier, redirect_uri)


# --- loopback receiver -------------------------------------------------------------

_DONE_PAGE = (
    "<!DOCTYPE html><html><head><meta charset='utf-8'><title>Farlands Launcher</title>"
    "</head><body style='font-family:sans-serif;margin:3em'><h2>{title}</h2>"
    "<p>{text}</p></body></html>"
)


class LoopbackReceiver:
    """One-shot HTTP listener for the OAuth redirect on localhost.

    Listens on 127.0.0.1 and, where available, on ::1 with the same port, because
    browsers may resolve ``localhost`` to either. It only ever binds loopback.
    """

    def __init__(self, expected_state: str | None = None) -> None:
        self._expected_state = expected_state
        self._result: dict[str, str] | None = None
        self._done = threading.Event()
        self._servers: list[http.server.HTTPServer] = []
        self._start()

    @property
    def port(self) -> int:
        return self._servers[0].server_address[1]

    @property
    def redirect_uri(self) -> str:
        return f"http://localhost:{self.port}"

    def set_expected_state(self, state: str) -> None:
        self._expected_state = state

    def _start(self) -> None:
        receiver = self

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self) -> None:  # noqa: N802
                params = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
                if not ({"code", "error", "state"} & params.keys()):
                    self.send_error(404)  # favicon.ico and the like
                    return
                ok = "code" in params and params.get("state") == receiver._expected_state
                self._page(
                    "Signed in" if ok else "Sign-in did not complete",
                    "You can close this tab and return to Farlands Launcher."
                    if ok
                    else "Return to Farlands Launcher for details.",
                )
                if not receiver._done.is_set():
                    receiver._result = params
                    receiver._done.set()

            def _page(self, title: str, text: str) -> None:
                body = _DONE_PAGE.format(title=title, text=text).encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args: Any) -> None:  # the query holds the code
                pass

        class V4(http.server.ThreadingHTTPServer):
            address_family = socket.AF_INET
            allow_reuse_address = not WINDOWS  # there it would let another program share the port

        class V6(http.server.ThreadingHTTPServer):
            address_family = socket.AF_INET6
            allow_reuse_address = not WINDOWS  # there it would let another program share the port

        first = V4(("127.0.0.1", 0), Handler)
        self._servers.append(first)
        try:
            self._servers.append(V6(("::1", first.server_address[1]), Handler))
        except OSError:
            log.debug("IPv6 loopback unavailable; listening on 127.0.0.1 only")
        for server in self._servers:
            threading.Thread(target=server.serve_forever, daemon=True).start()
        self._servers_active = list(self._servers)

    def wait(self, timeout: float | None = 300.0, cancel: threading.Event | None = None) -> str:
        """Block until the redirect arrives; return the authorization code."""
        try:
            step = 0.2
            waited = 0.0
            while not self._done.wait(step):
                waited += step
                if cancel is not None and cancel.is_set():
                    raise SignInCancelled("Sign-in was cancelled.")
                if timeout is not None and waited >= timeout:
                    raise SignInCancelled("Sign-in timed out. Please try again.")
        finally:
            self.close()
        params = self._result or {}
        if "error" in params:
            if params["error"] == "access_denied":
                raise SignInCancelled("Sign-in was cancelled in the browser.")
            raise MicrosoftError(
                f"Microsoft sign-in failed: {params.get('error_description') or params['error']}"
            )
        if params.get("state") != self._expected_state:
            raise StateMismatch()
        if "code" not in params:
            raise MicrosoftError("Microsoft did not return an authorization code.")
        register_secret(params["code"])
        return params["code"]

    def close(self) -> None:
        servers, self._servers_active = self._servers_active, []
        for server in servers:
            server.shutdown()
            server.server_close()


# --- token endpoint ----------------------------------------------------------------


def _token_request(session: Any, data: dict[str, str]) -> MicrosoftTokens:
    resp = request(session, "POST", TOKEN_URL, data=data)
    try:
        body = resp.json()
    except ValueError:
        body = {}
    if resp.status_code != 200 or "access_token" not in body:
        error = body.get("error", f"HTTP {resp.status_code}")
        if error == "invalid_grant" and data.get("grant_type") == "refresh_token":
            raise SessionExpired()
        raise MicrosoftError(
            f"Microsoft sign-in failed ({error}). "
            + (body.get("error_description", "").split("\r\n")[0] or "")
        )
    tokens = MicrosoftTokens(
        body["access_token"], body.get("refresh_token", ""), int(body.get("expires_in", 0))
    )
    register_secret(tokens.access_token)
    register_secret(tokens.refresh_token)
    if not tokens.refresh_token:
        raise MicrosoftError("Microsoft did not return a refresh token (offline_access).")
    return tokens


def exchange_code(
    auth: AuthRequest, code: str, session: Any = None, client_id: str = CLIENT_ID
) -> MicrosoftTokens:
    return _token_request(
        session or new_session(),
        {
            "client_id": client_id,
            "grant_type": "authorization_code",
            "code": code,
            "redirect_uri": auth.redirect_uri,
            "code_verifier": auth.code_verifier,
            "scope": SCOPE,
        },
    )


def refresh(refresh_token: str, session: Any = None, client_id: str = CLIENT_ID) -> MicrosoftTokens:
    register_secret(refresh_token)
    return _token_request(
        session or new_session(),
        {
            "client_id": client_id,
            "grant_type": "refresh_token",
            "refresh_token": refresh_token,
            "scope": SCOPE,
        },
    )
