"""The launcher's stone, dirt and logo: Farlands' own artwork, or the player's.

Farlands' artwork is CC BY 4.0 (see resources/LICENSE-assets). Images the player chose
are copied to ``<config>/textures/``, so they keep working when the original is moved or deleted.
"""

from __future__ import annotations

import os
from functools import cache
from pathlib import Path

from PySide6.QtCore import QRect, QSaveFile, Qt
from PySide6.QtGui import QImage, QPixmap

from farlands.utils import paths

RESOURCES = Path(__file__).resolve().parent.parent / "resources"
TEXTURES = RESOURCES / "textures"
FILES = {"stone": "stone.png", "dirt": "dirt.png", "logo": "fl_launcher.png"}
TILE = 48  # on-screen size of one block
LOGO_MAX_WIDTH = 330


def custom_path(name: str) -> Path:
    return paths.config_dir() / "textures" / FILES[name]


def default_image(name: str) -> QImage:
    return QImage(str(TEXTURES / FILES[name]))


@cache
def image(name: str) -> QImage:
    """The player's image if there is a readable one, else Farlands' own."""
    custom = custom_path(name)
    if custom.is_file():
        chosen = QImage(str(custom))
        if not chosen.isNull():
            return chosen
    return default_image(name)


def set_custom(name: str, chosen: QImage | None) -> None:
    """Keep a copy of *chosen* for the launcher; None goes back to Farlands' own."""
    target = custom_path(name)
    if chosen is None:
        target.unlink(missing_ok=True)
    else:
        target.parent.mkdir(parents=True, exist_ok=True)
        handle = QSaveFile(str(target))  # the old image stays if writing fails
        if not (handle.open(QSaveFile.OpenModeFlag.WriteOnly) and chosen.save(handle, "PNG") and handle.commit()):
            raise OSError(f"{paths.display(target)} could not be written ({handle.errorString()})")
    reload()


def reload() -> None:
    for cached in (image, tile, darkness, logo):
        cached.cache_clear()


def as_tile(source: QImage) -> QPixmap:
    """One block at its on-screen size: sharp pixels, or smooth when it must shrink."""
    if source.isNull():
        return QPixmap()
    side = min(source.width(), source.height())  # animated textures stack their frames
    frame = source.copy(QRect(0, 0, side, side))
    size = side * max(1, round(TILE / side)) if side <= 64 else 64
    mode = Qt.TransformationMode.FastTransformation if size >= side else Qt.TransformationMode.SmoothTransformation
    return QPixmap.fromImage(frame.scaled(size, size, Qt.AspectRatioMode.IgnoreAspectRatio, mode))


@cache
def tile(name: str) -> QPixmap:
    return as_tile(image(name))


@cache
def darkness(name: str, minimum: int) -> int:
    """How much black (0–255) to lay over a texture so light text stays readable on it."""
    small = image(name).scaled(16, 16, Qt.AspectRatioMode.IgnoreAspectRatio, Qt.TransformationMode.SmoothTransformation)
    if small.isNull():
        return minimum
    light = sum(small.pixelColor(x, y).lightness() for x in range(16) for y in range(16)) / 256
    brightest = 42  # a little above what Farlands' own stone and dirt come out at
    return max(minimum, min(235, round(255 * (1 - brightest / light)))) if light > brightest else minimum


@cache
def logo(height: int, device_pixel_ratio: float = 1.0) -> QPixmap:
    """The logo fitted to *height*, at the screen's real pixel density.

    Farlands' logo is a high-resolution render; small pixel art is enlarged with sharp pixels.
    """
    source = image("logo")
    if source.isNull():
        return QPixmap()
    size = source.size().scaled(round(LOGO_MAX_WIDTH * height / 56 * device_pixel_ratio),
                                round(height * device_pixel_ratio), Qt.AspectRatioMode.KeepAspectRatio)
    grow = size.height() > source.height()
    scaled = QPixmap.fromImage(source.scaled(
        size, Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.FastTransformation if grow else Qt.TransformationMode.SmoothTransformation))
    scaled.setDevicePixelRatio(device_pixel_ratio)
    return scaled


def is_custom(name: str) -> bool:
    return os.path.lexists(custom_path(name))
