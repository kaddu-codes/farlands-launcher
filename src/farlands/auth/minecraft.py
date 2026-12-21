"""Minecraft Services: token, ownership and profile.

Needs a client ID approved by Mojang; until then ``login`` raises AppNotApproved.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from farlands.auth.errors import AppNotApproved, GameNotOwned, MinecraftServicesError, NoProfile
from farlands.auth.xbox import XboxToken
from farlands.services.network import new_session, request
from farlands.utils.logging import register_secret

API = "https://api.minecraftservices.com"
OWNERSHIP_ITEMS = {"game_minecraft", "product_minecraft"}


@dataclass(frozen=True)
class MinecraftToken:
    access_token: str
    expires_in: int

    def __repr__(self) -> str:
        return f"MinecraftToken(expires_in={self.expires_in})"


@dataclass(frozen=True)
class Profile:
    uuid: str
    name: str
    skins: tuple[dict[str, Any], ...] = ()


def _json(resp: Any) -> dict[str, Any]:
    try:
        body = resp.json()
    except ValueError:
        return {}
    return body if isinstance(body, dict) else {}


def login(xsts: XboxToken, session: Any = None) -> MinecraftToken:
    resp = request(
        session or new_session(),
        "POST",
        f"{API}/authentication/login_with_xbox",
        json={"identityToken": f"XBL3.0 x={xsts.user_hash};{xsts.token}"},
    )
    body = _json(resp)
    if resp.status_code == 200 and "access_token" in body:
        register_secret(body["access_token"])
        return MinecraftToken(body["access_token"], int(body.get("expires_in", 0)))
    message = str(body.get("errorMessage") or body.get("error") or "")
    if resp.status_code == 403 and "invalid app registration" in message.lower():
        raise AppNotApproved()
    raise MinecraftServicesError(
        f"Minecraft sign-in failed (HTTP {resp.status_code}). {message}".strip()
    )


def _auth_get(token: MinecraftToken, path: str, session: Any) -> Any:
    return request(
        session or new_session(),
        "GET",
        f"{API}{path}",
        headers={"Authorization": f"Bearer {token.access_token}"},
    )


def check_ownership(token: MinecraftToken, session: Any = None) -> None:
    resp = _auth_get(token, "/entitlements/mcstore", session)
    if resp.status_code != 200:
        raise MinecraftServicesError(f"Could not check game ownership (HTTP {resp.status_code}).")
    names = {item.get("name") for item in _json(resp).get("items", []) if isinstance(item, dict)}
    if not names & OWNERSHIP_ITEMS:
        raise GameNotOwned()


def get_profile(token: MinecraftToken, session: Any = None) -> Profile:
    resp = _auth_get(token, "/minecraft/profile", session)
    if resp.status_code == 404:
        raise NoProfile()
    body = _json(resp)
    if resp.status_code != 200 or "id" not in body:
        raise MinecraftServicesError(f"Could not load your profile (HTTP {resp.status_code}).")
    return Profile(body["id"], body["name"], tuple(body.get("skins", ())))
