"""Farlands' own artwork (CC BY 4.0, see resources/LICENSE-assets), loaded once."""

from __future__ import annotations

from functools import cache
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap

RESOURCES = Path(__file__).resolve().parent.parent / "resources"
TEXTURES = RESOURCES / "textures"


@cache
def tile(name: str, scale: int = 3) -> QPixmap:
    """A pixel-art texture scaled with sharp pixels. Null pixmap if missing."""
    pixmap = QPixmap(str(TEXTURES / f"{name}.png"))
    if pixmap.isNull():
        return pixmap
    return pixmap.scaled(
        pixmap.width() * scale,
        pixmap.height() * scale,
        Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.FastTransformation,
    )


@cache
def logo(height: int, device_pixel_ratio: float = 1.0) -> QPixmap:
    """The Blockbench logo, downscaled smoothly (it is a high-resolution render).

    Rendered at the screen's real pixel density so it stays sharp on HiDPI displays.
    """
    pixmap = QPixmap(str(TEXTURES / "fl_launcher.png"))
    if pixmap.isNull():
        return pixmap
    scaled = pixmap.scaledToHeight(
        round(height * device_pixel_ratio), Qt.TransformationMode.SmoothTransformation
    )
    scaled.setDevicePixelRatio(device_pixel_ratio)
    return scaled
