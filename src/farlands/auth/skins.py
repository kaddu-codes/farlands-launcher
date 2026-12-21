"""Skins through the official Minecraft Services API only."""

from __future__ import annotations

import struct
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit, urlunsplit

from farlands.auth.errors import MinecraftServicesError
from farlands.auth.minecraft import API, MinecraftToken, Profile
from farlands.services.network import new_session, request

SIZES = {(64, 64): "standard", (64, 32): "legacy"}
MAX_BYTES = 256 * 1024
TEXTURE_HOST = "textures.minecraft.net"
VARIANTS = ("classic", "slim")


class SkinError(Exception):
    """User-readable problem with a skin file or upload."""


@dataclass(frozen=True)
class Skin:
    url: str
    variant: str  # "classic" or "slim"


def check_png(data: bytes) -> tuple[int, int]:
    """(width, height) of a valid skin PNG, or SkinError explaining what is wrong."""
    if len(data) > MAX_BYTES:
        raise SkinError("This file is too large for a skin (over 256 KB).")
    if data[:8] != b"\x89PNG\r\n\x1a\n" or data[12:16] != b"IHDR" or len(data) < 33:
        raise SkinError("This is not a PNG image.")
    width, height = struct.unpack(">II", data[16:24])
    if (width, height) not in SIZES:
        raise SkinError(f"The image is {width}×{height} pixels. Minecraft skins are 64×64 "
                        "(or the older 64×32 format).")
    return width, height


def active_skin(profile: Profile) -> Skin | None:
    for skin in profile.skins:
        if isinstance(skin, dict) and skin.get("state") == "ACTIVE" and isinstance(skin.get("url"), str):
            variant = "slim" if str(skin.get("variant", "")).upper() == "SLIM" else "classic"
            return Skin(skin["url"], variant)
    return None


def texture_url(url: str) -> str:
    """Only Mojang's texture server, always over https."""
    parts = urlsplit(url)
    if parts.hostname != TEXTURE_HOST or parts.scheme not in ("http", "https"):
        raise SkinError("The skin address is not on Mojang's texture server.")
    return urlunsplit(("https", parts.netloc, parts.path, "", ""))


def download(skin: Skin, session: Any = None) -> bytes:
    resp = request(session or new_session(), "GET", texture_url(skin.url))
    if resp.status_code != 200:
        raise MinecraftServicesError(f"Could not download your skin (HTTP {resp.status_code}).")
    data = resp.content
    check_png(data)
    return data


def upload(token: MinecraftToken, data: bytes, variant: str, session: Any = None) -> Profile:
    """Set the account's skin. Returns the updated profile."""
    check_png(data)
    if variant not in VARIANTS:
        raise SkinError(f"Unknown skin model {variant!r}.")
    resp = request(
        session or new_session(), "POST", f"{API}/minecraft/profile/skins",
        headers={"Authorization": f"Bearer {token.access_token}"},
        data={"variant": variant}, files={"file": ("skin.png", data, "image/png")},
    )
    try:
        body = resp.json()
    except ValueError:
        body = {}
    body = body if isinstance(body, dict) else {}
    if resp.status_code == 200 and "id" in body:
        return Profile(body["id"], body.get("name", ""), tuple(body.get("skins", ())))
    if resp.status_code == 401:
        raise SkinError("Your Minecraft sign-in has expired. Sign in again, then retry.")
    if resp.status_code == 429:
        raise SkinError("Too many skin changes in a short time. Wait a minute and try again.")
    if resp.status_code == 400:
        detail = str(body.get("errorMessage") or "").strip()
        raise SkinError("Minecraft did not accept this image" + (f": {detail}" if detail else "."))
    raise MinecraftServicesError(f"Uploading the skin failed (HTTP {resp.status_code}).")
