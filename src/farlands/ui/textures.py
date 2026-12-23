"""The launcher's stone, dirt, logo and icon: Farlands' own artwork, or the player's.

Farlands' artwork is CC BY 4.0 (see resources/LICENSE-assets). Images the player chose
are copied to ``<config>/textures/``, so they keep working when the original is moved or deleted.
"""

from __future__ import annotations

import os
from functools import cache
from pathlib import Path

from PySide6.QtCore import QRect, QSaveFile, QSize, Qt
from PySide6.QtGui import QIcon, QImage, QImageReader, QPainter, QPixmap, QTransform

from farlands import APP_ID
from farlands.utils import paths
from farlands.utils.system import WINDOWS

RESOURCES = Path(__file__).resolve().parent.parent / "resources"
TEXTURES = RESOURCES / "textures"
FILES = {"stone": "stone.png", "dirt": "dirt.png", "logo": "fl_launcher.png", "icon": "icon.png"}
ICON_SIZES = (16, 24, 32, 48, 64, 96, 128, 256, 512)  # as installed by the package
TILE = 48  # on-screen size of one block
LOGO_ROOM = QSize(330, 56)
CUSTOM_LOGO_ROOM = QSize(400, 84)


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
    if name == "icon" and not WINDOWS:  # Windows menus use the program's own icon
        _set_menu_icon(chosen)
    reload()


def _set_menu_icon(chosen: QImage | None) -> None:
    """The app menu reads icon files, not our window: override them for this user only.

    Every installed size is needed, because an exact size wins over the user's folder.
    """
    for size in ICON_SIZES:
        target = paths.user_icons_dir() / f"{size}x{size}" / "apps" / f"{APP_ID}.png"
        if chosen is None:
            target.unlink(missing_ok=True)
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        if not square(chosen, size).save(str(target), "PNG"):
            raise OSError(f"{paths.display(target)} could not be written")


def square(source: QImage, size: int) -> QImage:
    """*source* centred on a transparent square; small pixel art keeps its sharp pixels."""
    grow = max(source.width(), source.height()) < size
    fitted = source.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                           Qt.TransformationMode.FastTransformation if grow else Qt.TransformationMode.SmoothTransformation)
    out = QImage(size, size, QImage.Format.Format_ARGB32_Premultiplied)
    out.fill(Qt.GlobalColor.transparent)
    painter = QPainter(out)
    painter.drawImage((size - fitted.width()) // 2, (size - fitted.height()) // 2, fitted)
    painter.end()
    return out


def window_icon() -> QIcon:
    return QIcon(QPixmap.fromImage(square(image("icon"), 256)))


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


def read_file(path: str) -> QImage:
    """An image file at its best size; a null image if it cannot be read."""
    reader = QImageReader(path)
    reader.setDecideFormatFromContent(True)
    if bytes(reader.format()) in (b"svg", b"svgz"):  # no fixed size: draw it large
        size = reader.size()
        if size.isEmpty():
            size = QSize(1, 1)
        reader.setScaledSize(size.scaled(1024, 1024, Qt.AspectRatioMode.KeepAspectRatio))
        return reader.read()
    best = reader.read()
    if bytes(reader.format()) == b"ico":  # several sizes in one file: take the largest
        for number in range(1, reader.imageCount()):
            if reader.jumpToImage(number):
                other = reader.read()
                if other.width() > best.width():
                    best = other
    return best


def trimmed(source: QImage) -> QImage:
    """*source* without empty borders; texture packs leave a lot of them around logos."""
    def used(image: QImage) -> tuple[int, int] | None:
        data, stride, width = bytes(image.constBits()), image.bytesPerLine(), image.width()
        rows = [y for y in range(image.height()) if max(data[y * stride:y * stride + width]) > 8]
        return (rows[0], rows[-1]) if rows else None

    if source.isNull() or not source.hasAlphaChannel():
        return source
    alpha = source.convertToFormat(QImage.Format.Format_Alpha8)
    rows = used(alpha)
    columns = used(alpha.transformed(QTransform(0, 1, 1, 0, 0, 0)))  # rows and columns swapped
    if rows is None or columns is None:
        return source
    return source.copy(QRect(columns[0], rows[0], columns[1] - columns[0] + 1, rows[1] - rows[0] + 1))


@cache
def logo(device_pixel_ratio: float = 1.0) -> QPixmap:
    """The logo at its on-screen size and the screen's real pixel density.

    The player's own logo may use all the room in the bar, whatever its shape. Small pixel
    art is enlarged with sharp pixels.
    """
    source, room = image("logo"), LOGO_ROOM
    if is_custom("logo"):
        source, room = trimmed(source), CUSTOM_LOGO_ROOM
    if source.isNull():
        return QPixmap()
    size = source.size().scaled(room * device_pixel_ratio, Qt.AspectRatioMode.KeepAspectRatio)
    grow = size.height() > source.height()
    scaled = QPixmap.fromImage(source.scaled(
        size, Qt.AspectRatioMode.IgnoreAspectRatio,
        Qt.TransformationMode.FastTransformation if grow else Qt.TransformationMode.SmoothTransformation))
    scaled.setDevicePixelRatio(device_pixel_ratio)
    return scaled


def is_custom(name: str) -> bool:
    return os.path.lexists(custom_path(name))
