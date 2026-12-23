"""Textured surfaces shared by the main window and every dialog."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QLinearGradient, QPainter
from PySide6.QtWidgets import QDialog, QWidget

from farlands.ui import textures


def paint_texture(widget: QWidget, texture: str, darken: int) -> None:
    """Tile the stone or dirt, darkened by at least *darken* (0–255) for readable text."""
    tile = textures.tile(texture)
    p = QPainter(widget)
    p.fillRect(widget.rect(), QColor("#2b2b2b"))  # shows through transparent images
    if not tile.isNull():
        p.drawTiledPixmap(widget.rect(), tile)
    if darken := textures.darkness(texture, darken):
        p.fillRect(widget.rect(), QColor(0, 0, 0, darken))
    p.end()


def paint_raised_edge(widget: QWidget) -> None:
    """The old launcher's bar shading: a black seam, a lit top edge, darker towards the bottom."""
    width, height = widget.width(), widget.height()
    p = QPainter(widget)
    fade = QLinearGradient(0, 0, 0, height)
    fade.setColorAt(0, QColor(0, 0, 0, 0))
    fade.setColorAt(1, QColor(0, 0, 0, 96))
    p.fillRect(widget.rect(), fade)
    p.fillRect(0, 0, width, 2, QColor("#000000"))
    p.fillRect(0, 2, width, 2, QColor(255, 255, 255, 32))
    p.end()


class TexturedPanel(QWidget):
    def __init__(self, texture: str, darken: int = 0, raised: bool = False, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._texture, self._darken, self._raised = texture, darken, raised
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)

    def paintEvent(self, _event) -> None:  # noqa: N802
        paint_texture(self, self._texture, self._darken)
        if self._raised:
            paint_raised_edge(self)


class ClassicDialog(QDialog):
    """A dialog on the notice board's stone, styled by the main window's stylesheet."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        if parent is None:  # otherwise inherited from the main window
            from farlands.ui.style import STYLESHEET

            self.setStyleSheet(STYLESHEET)

    def paintEvent(self, _event) -> None:  # noqa: N802
        paint_texture(self, "stone", 130)
