"""Options → Appearance: pick image files for the background, bottom bar, logo and icon."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImage, QPixmap
from PySide6.QtWidgets import QFileDialog, QGridLayout, QGroupBox, QLabel, QPushButton, QVBoxLayout, QWidget

from farlands.ui import textures
from farlands.utils.system import WINDOWS

PARTS = {"stone": "Background", "dirt": "Bottom bar", "logo": "Logo", "icon": "Program icon"}


class AppearanceTab(QWidget):
    """Shows choices as previews; nothing changes until ``apply()``."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.pending: dict[str, QImage | None] = {}  # None: back to Farlands' own
        column = QVBoxLayout(self)
        box = QGroupBox("Launcher images")
        grid = QGridLayout(box)
        grid.setColumnStretch(1, 1)
        self.previews: dict[str, QLabel] = {}
        self.reset_buttons: dict[str, QPushButton] = {}
        for line, (name, label) in enumerate(PARTS.items()):
            preview = QLabel()
            preview.setFixedHeight(56)
            choose = QPushButton("Choose file…")
            choose.clicked.connect(lambda _=False, n=name: self._choose(n))
            reset = QPushButton("Reset")
            reset.clicked.connect(lambda _=False, n=name: self.set_image(n, None))
            for col, widget in enumerate((QLabel(f"{label}:"), preview, choose, reset)):
                grid.addWidget(widget, line, col)
            self.previews[name], self.reset_buttons[name] = preview, reset
            self._refresh(name)
        column.addWidget(box)
        self.message = QLabel("For example stone.png and dirt.png from a texture pack. Bright images are "
                              "darkened so that text stays readable.")
        self.message.setWordWrap(True)
        column.addWidget(self.message)
        column.addStretch(1)

    def _choose(self, name: str) -> None:
        path, _ = QFileDialog.getOpenFileName(self, f"Choose an image: {PARTS[name]}", str(Path.home()),
                                              "Images (*.png *.svg *.ico *.jpg *.jpeg *.webp *.bmp)")
        if not path:
            return
        image = textures.read_file(path)
        if image.isNull():
            self.message.setText("Farlands cannot read this image. Try a PNG, SVG or ICO file.")
        else:
            self.set_image(name, image)
            self.message.setText("Press OK to use this image." if name != "icon" or WINDOWS else
                                 "Press OK to use this icon. The app menu may show it only after you "
                                 "log in again.")

    def set_image(self, name: str, image: QImage | None) -> None:
        self.pending[name] = image
        self._refresh(name)

    def _refresh(self, name: str) -> None:
        if name in self.pending:
            custom = self.pending[name] is not None
            image = self.pending[name] if custom else textures.default_image(name)
        else:
            custom, image = textures.is_custom(name), textures.image(name)
        if name == "logo" and custom:
            image = textures.trimmed(image)
        pixmap = QPixmap.fromImage(image) if name in ("logo", "icon") else textures.as_tile(image)
        self.previews[name].setPixmap(pixmap.scaled(180, 48, Qt.AspectRatioMode.KeepAspectRatio,
                                                    Qt.TransformationMode.SmoothTransformation))
        self.reset_buttons[name].setEnabled(custom)

    def apply(self) -> bool:
        """Save the choices. True if the launcher has to be redrawn."""
        for name, image in self.pending.items():
            textures.set_custom(name, image)
        return bool(self.pending)
