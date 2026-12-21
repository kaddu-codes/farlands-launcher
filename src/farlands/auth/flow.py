"""The full sign-in chain, independent of any UI.

``sign_in`` (browser) and ``resume`` (stored refresh token) both run:
Microsoft → Xbox Live → XSTS → Minecraft Services → ownership → profile.
They report progress through ``on_step`` so a UI or CLI can show it.
"""

from __future__ import annotations

import threading
import webbrowser
from collections.abc import Callable
from dataclasses import dataclass

from farlands.auth import microsoft, minecraft, token_store, xbox
from farlands.auth.errors import AppNotApproved
from farlands.services.network import new_session

StepCallback = Callable[[str], None]


@dataclass
class SignInResult:
    xbox_ok: bool
    profile: minecraft.Profile | None = None
    minecraft_token: minecraft.MinecraftToken | None = None
    stored_in_keyring: bool = False
    blocked_reason: str | None = None  # e.g. app not approved by Mojang yet


def _noop(_: str) -> None:
    pass


def sign_in(
    on_step: StepCallback = _noop,
    open_url: Callable[[str], object] = webbrowser.open,
    cancel: threading.Event | None = None,
    timeout: float = 300.0,
) -> SignInResult:
    receiver = microsoft.LoopbackReceiver()
    auth = microsoft.build_auth_request(receiver.redirect_uri)
    receiver.set_expected_state(auth.state)
    on_step("Opening Microsoft sign-in in your browser…")
    if not open_url(auth.url):
        on_step(f"Could not open a browser. Open this address yourself:\n{auth.url}")
    code = receiver.wait(timeout=timeout, cancel=cancel)
    session = new_session()
    on_step("Signing in to Microsoft…")
    tokens = microsoft.exchange_code(auth, code, session)
    return _continue(tokens, session, on_step)


def resume(on_step: StepCallback = _noop) -> SignInResult | None:
    """Sign in again from the stored refresh token. None if nothing is stored."""
    stored = token_store.load_refresh_token()
    if not stored:
        return None
    session = new_session()
    on_step("Refreshing Microsoft session…")
    tokens = microsoft.refresh(stored, session)  # SessionExpired propagates
    return _continue(tokens, session, on_step)


def sign_out() -> None:
    token_store.delete_refresh_token()


def _continue(tokens: microsoft.MicrosoftTokens, session, on_step: StepCallback) -> SignInResult:
    # Store first: the Microsoft refresh token is valid even if Minecraft refuses us.
    stored = token_store.save_refresh_token(tokens.refresh_token)
    on_step("Signing in to Xbox Live…")
    xbl = xbox.authenticate(tokens.access_token, session)
    on_step("Authorizing with Xbox (XSTS)…")
    xsts = xbox.authorize_xsts(xbl, session)
    result = SignInResult(xbox_ok=True, stored_in_keyring=stored)
    on_step("Signing in to Minecraft…")
    try:
        mc = minecraft.login(xsts, session)
    except AppNotApproved as exc:
        result.blocked_reason = str(exc)
        return result
    on_step("Checking game ownership…")
    minecraft.check_ownership(mc, session)
    on_step("Loading profile…")
    result.profile = minecraft.get_profile(mc, session)
    result.minecraft_token = mc
    return result
