"""Textured surfaces shared by the main window and every dialog."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QDialog, QWidget

from farlands.ui import textures


def paint_texture(widget: QWidget, texture: str, darken: int) -> None:
    """Tile one of Farlands' textures, darkened (0–255) so text on it stays readable."""
    tile = textures.tile(texture)
    p = QPainter(widget)
    if tile.isNull():
        p.fillRect(widget.rect(), QColor("#2b2b2b"))
    else:
        p.drawTiledPixmap(widget.rect(), tile)
    if darken:
        p.fillRect(widget.rect(), QColor(0, 0, 0, darken))
    p.end()


class TexturedPanel(QWidget):
    def __init__(self, texture: str, darken: int = 0, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._texture, self._darken = texture, darken
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, _event) -> None:  # noqa: N802
        paint_texture(self, self._texture, self._darken)


class ClassicDialog(QDialog):
    """A dialog on the notice board's stone, styled by the main window's stylesheet."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        if parent is None:  # otherwise inherited from the main window
            from farlands.ui.style import STYLESHEET

            self.setStyleSheet(STYLESHEET)

    def paintEvent(self, _event) -> None:  # noqa: N802
        paint_texture(self, "stone", 130)
