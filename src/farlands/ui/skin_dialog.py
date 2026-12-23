"""A small skin dialog: current skin, choose a PNG, preview, upload."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QImage, QPainter, QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QDialogButtonBox,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from farlands.auth import skins
from farlands.services.workers import Worker, submit
from farlands.ui.classic import ClassicDialog

# Front faces in the skin texture: (x, y, w, h) of base layer and overlay layer.
_HEAD = ((8, 8, 8, 8), (40, 8, 8, 8))
_BODY = ((20, 20, 8, 12), (20, 36, 8, 12))
_RLEG = ((4, 20, 4, 12), (4, 36, 4, 12))
_LLEG = ((20, 52, 4, 12), (4, 52, 4, 12))


def _arms(slim: bool) -> tuple[tuple, tuple]:
    w = 3 if slim else 4
    return ((44, 20, w, 12), (44, 36, w, 12)), ((36, 52, w, 12), (52, 52, w, 12))


def is_slim(image: QImage) -> bool:
    """Guess the model: slim skins leave the outer arm column transparent."""
    if image.height() != 64:
        return False
    return image.pixelColor(54, 20).alpha() == 0 and image.pixelColor(54, 31).alpha() == 0


def render_front(image: QImage, slim: bool) -> QImage:
    """A flat 16×32 front view (the player faces you: their right arm is on the left)."""
    legacy = image.height() == 32
    out = QImage(16, 32, QImage.Format.Format_ARGB32)
    out.fill(Qt.GlobalColor.transparent)
    painter = QPainter(out)
    rarm, larm = _arms(slim)
    w = rarm[0][2]

    def part(faces, x, y, mirror_of=None):
        base, overlay = faces
        layers = [base] if legacy else [base, overlay]
        for sx, sy, sw, sh in layers:
            if legacy and mirror_of is not None:
                sx, sy, sw, sh = mirror_of[0]
                piece = image.copy(sx, sy, sw, sh).flipped(Qt.Orientation.Horizontal)
            else:
                piece = image.copy(sx, sy, sw, sh)
            painter.drawImage(QPoint(x, y), piece)
        if legacy and faces is _HEAD:  # the hat layer exists in legacy skins too
            painter.drawImage(QPoint(x, y), image.copy(*_HEAD[1]))

    part(_HEAD, 4, 0)
    part(_BODY, 4, 8)
    part(rarm, 4 - w, 8)
    part(larm, 12, 8, mirror_of=rarm)
    part(_RLEG, 4, 20)
    part(_LLEG, 8, 20, mirror_of=_RLEG)
    painter.end()
    return out


def preview_pixmap(data: bytes, slim: bool, scale: int = 8) -> QPixmap:
    image = QImage.fromData(data, "PNG").convertToFormat(QImage.Format.Format_ARGB32)
    front = render_front(image, slim)
    return QPixmap.fromImage(front.scaled(16 * scale, 32 * scale, Qt.AspectRatioMode.KeepAspectRatio,
                                          Qt.TransformationMode.FastTransformation))


class SkinDialog(ClassicDialog):
    def __init__(self, profile, token, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Skin")
        self.profile, self.token = profile, token
        self.current: bytes | None = None
        self.chosen: bytes | None = None
        layout = QVBoxLayout(self)

        previews = QHBoxLayout()
        self.current_view, self.current_caption = self._preview_box(previews, "Current skin")
        self.new_view, self.new_caption = self._preview_box(previews, "New skin")
        layout.addLayout(previews)

        model_row = QHBoxLayout()
        model_row.addWidget(QLabel("Model:"))
        self.classic = QRadioButton("Classic (Steve)")
        self.slim = QRadioButton("Slim (Alex)")
        self.classic.setChecked(True)
        group = QButtonGroup(self)
        group.addButton(self.classic)
        group.addButton(self.slim)
        model_row.addWidget(self.classic)
        model_row.addWidget(self.slim)
        model_row.addStretch(1)
        layout.addLayout(model_row)
        self.slim.toggled.connect(lambda _c: self._refresh_new())

        buttons = QHBoxLayout()
        self.choose_button = QPushButton("Choose PNG…")
        self.choose_button.clicked.connect(self.choose_file)
        self.save_button = QPushButton("Save current skin…")
        self.save_button.setEnabled(False)
        self.save_button.clicked.connect(self.save_current)
        self.upload_button = QPushButton("Upload")
        self.upload_button.setEnabled(False)
        self.upload_button.clicked.connect(self.upload)
        for b in (self.choose_button, self.save_button):
            buttons.addWidget(b)
        buttons.addStretch(1)
        buttons.addWidget(self.upload_button)
        layout.addLayout(buttons)

        self.message = QLabel("")
        self.message.setWordWrap(True)
        layout.addWidget(self.message)
        note = QLabel("A running Minecraft session may keep showing the old skin until you "
                      "rejoin a world or restart the game.")
        note.setWordWrap(True)
        note.setEnabled(False)
        layout.addWidget(note)
        close = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close.rejected.connect(self.reject)
        layout.addWidget(close)
        self.load_current()

    def _preview_box(self, row, title):
        col = QVBoxLayout()
        view = QLabel()
        view.setFixedSize(16 * 8 + 16, 32 * 8 + 16)
        view.setAlignment(Qt.AlignmentFlag.AlignCenter)
        view.setStyleSheet("background: rgba(0, 0, 0, 110); border: 2px solid #111;")
        caption = QLabel(title)
        caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
        col.addWidget(view)
        col.addWidget(caption)
        row.addLayout(col)
        return view, caption

    # --- current skin ---------------------------------------------------------------------

    def load_current(self) -> None:
        skin = skins.active_skin(self.profile)
        if skin is None:
            self.current_caption.setText("Current skin: Minecraft's default")
            return
        self.current_caption.setText("Current skin (loading…)")
        self._current_variant = skin.variant
        if self.chosen is None:
            (self.slim if skin.variant == "slim" else self.classic).setChecked(True)
        worker = Worker(lambda progress: skins.download(skin), "skin-download")
        worker.signals.finished.connect(self._current_loaded)
        worker.signals.failed.connect(lambda exc: self.current_caption.setText(
            f"Current skin could not be loaded: {exc}"))
        self._worker = submit(worker)

    def _current_loaded(self, data: bytes) -> None:
        self.current = data
        self.current_view.setPixmap(preview_pixmap(data, self._current_variant == "slim"))
        self.current_caption.setText(f"Current skin ({self._current_variant})")
        self.save_button.setEnabled(True)

    def save_current(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Save skin", str(Path.home() / f"{self.profile.name}.png"),
                                              "PNG images (*.png)")
        if path and self.current:
            Path(path).write_bytes(self.current)
            self.message.setText(f"Saved to {path}.")

    # --- new skin ------------------------------------------------------------------------

    def choose_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Choose a skin", str(Path.home()), "PNG images (*.png)")
        if path:
            self.set_file(Path(path))

    def set_file(self, path: Path) -> None:
        try:
            data = path.read_bytes()
            skins.check_png(data)
        except (OSError, skins.SkinError) as exc:
            self.message.setText(str(exc))
            self.chosen = None
            self.upload_button.setEnabled(False)
            self.new_view.clear()
            return
        image = QImage.fromData(data, "PNG")
        if image.isNull():
            self.message.setText("This PNG could not be read.")
            return
        self.chosen = data
        (self.slim if is_slim(image) else self.classic).setChecked(True)
        self.new_caption.setText(f"New skin: {path.name}")
        self.message.setText("Check the preview and the model, then press Upload.")
        self.upload_button.setEnabled(True)
        self._refresh_new()

    def _refresh_new(self) -> None:
        if self.chosen:
            self.new_view.setPixmap(preview_pixmap(self.chosen, self.slim.isChecked()))

    def upload(self) -> None:
        if not self.chosen:
            return
        data, variant, token = self.chosen, "slim" if self.slim.isChecked() else "classic", self.token
        self.upload_button.setEnabled(False)
        self.message.setText("Uploading…")
        worker = Worker(lambda progress: skins.upload(token, data, variant), "skin-upload")
        worker.signals.finished.connect(self._uploaded)
        worker.signals.failed.connect(self._upload_failed)
        self._worker = submit(worker)

    def _uploaded(self, profile) -> None:
        self.profile = profile
        self.message.setText("Your skin was changed.")
        self.chosen = None
        self.new_view.clear()
        self.new_caption.setText("New skin")
        self.load_current()

    def _upload_failed(self, exc: BaseException) -> None:
        self.upload_button.setEnabled(True)
        text = str(exc) if isinstance(exc, (skins.SkinError,)) else f"Upload failed: {exc}"
        self.message.setText(text)
