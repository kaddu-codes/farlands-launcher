"""Xbox Live user authentication and XSTS authorization for Minecraft Services."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from farlands.auth.errors import XboxError
from farlands.services.network import new_session, request
from farlands.utils.logging import register_secret

XBL_URL = "https://user.auth.xboxlive.com/user/authenticate"
XSTS_URL = "https://xsts.auth.xboxlive.com/xsts/authorize"
MINECRAFT_RELYING_PARTY = "rp://api.minecraftservices.com/"

XERR_MESSAGES = {
    2148916233: "This Microsoft account has no Xbox profile. Sign in once at xbox.com to "
    "create one, then try again.",
    2148916235: "Xbox Live is not available in your country or region.",
    2148916236: "This account needs adult verification on xbox.com before it can sign in.",
    2148916237: "This account needs adult verification on xbox.com before it can sign in.",
    2148916238: "This is a child account. An adult must add it to a Microsoft family group "
    "before it can sign in.",
}

_HEADERS = {"Accept": "application/json", "x-xbl-contract-version": "1"}


@dataclass(frozen=True)
class XboxToken:
    token: str
    user_hash: str

    def __repr__(self) -> str:
        return "XboxToken(...)"


def _parse(resp: Any, step: str) -> XboxToken:
    try:
        body = resp.json()
    except ValueError:
        body = {}
    if resp.status_code == 200 and "Token" in body:
        try:
            uhs = body["DisplayClaims"]["xui"][0]["uhs"]
        except (KeyError, IndexError, TypeError):
            raise XboxError(f"{step} returned an unexpected response.") from None
        register_secret(body["Token"])
        return XboxToken(body["Token"], uhs)
    xerr = body.get("XErr")
    if isinstance(xerr, int) and xerr in XERR_MESSAGES:
        raise XboxError(XERR_MESSAGES[xerr], xerr)
    detail = f"XErr {xerr}" if xerr else f"HTTP {resp.status_code}"
    raise XboxError(f"{step} failed ({detail}).", xerr if isinstance(xerr, int) else None)


def authenticate(ms_access_token: str, session: Any = None) -> XboxToken:
    resp = request(
        session or new_session(),
        "POST",
        XBL_URL,
        headers=_HEADERS,
        json={
            "Properties": {
                "AuthMethod": "RPS",
                "SiteName": "user.auth.xboxlive.com",
                "RpsTicket": f"d={ms_access_token}",
            },
            "RelyingParty": "http://auth.xboxlive.com",
            "TokenType": "JWT",
        },
    )
    return _parse(resp, "Xbox Live sign-in")


def authorize_xsts(xbl: XboxToken, session: Any = None) -> XboxToken:
    resp = request(
        session or new_session(),
        "POST",
        XSTS_URL,
        headers=_HEADERS,
        json={
            "Properties": {"SandboxId": "RETAIL", "UserTokens": [xbl.token]},
            "RelyingParty": MINECRAFT_RELYING_PARTY,
            "TokenType": "JWT",
        },
    )
    return _parse(resp, "Xbox authorization (XSTS)")
