"""The FARLANDS wordmark, drawn from Farlands' own 5×7 pixel glyphs (no Mojang assets)."""

from __future__ import annotations

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import QSizePolicy, QWidget

GLYPHS: dict[str, tuple[str, ...]] = {
    "F": ("#####", "#....", "#....", "####.", "#....", "#....", "#...."),
    "A": (".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"),
    "R": ("####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"),
    "L": ("#....", "#....", "#....", "#....", "#....", "#....", "#####"),
    "N": ("#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"),
    "D": ("####.", "#...#", "#...#", "#...#", "#...#", "#...#", "####."),
    "S": (".####", "#....", "#....", ".###.", "....#", "....#", "####."),
}

FACE = QColor("#7fb238")
SHADOW = QColor("#22380f")


class Wordmark(QWidget):
    def __init__(self, text: str = "FARLANDS", pixel: int = 4, parent: QWidget | None = None):
        super().__init__(parent)
        self.text = text.upper()
        self.pixel = pixel
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(text)
        self.setToolTip("Farlands Launcher")

    def sizeHint(self) -> QSize:  # noqa: N802
        cols = len(self.text) * 6 - 1
        return QSize((cols + 1) * self.pixel, 8 * self.pixel)

    def paintEvent(self, _event) -> None:  # noqa: N802
        p = QPainter(self)
        p.setPen(Qt.PenStyle.NoPen)
        s = self.pixel
        for colour, offset in ((SHADOW, s), (FACE, 0)):
            p.setBrush(colour)
            for i, ch in enumerate(self.text):
                for y, row in enumerate(GLYPHS.get(ch, ())):
                    for x, bit in enumerate(row):
                        if bit == "#":
                            p.drawRect((i * 6 + x) * s + offset, y * s + offset, s, s)
        p.end()
