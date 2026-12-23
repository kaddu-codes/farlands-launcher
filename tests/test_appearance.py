"""The player's own background, bottom bar and logo."""

from PySide6.QtGui import QColor, QImage

from farlands import config
from farlands.ui import textures
from farlands.ui.appearance import AppearanceTab


def picture(colour, width=16, height=None):
    image = QImage(width, height or width, QImage.Format.Format_ARGB32)
    image.fill(QColor(colour))
    return image


def test_tiles_of_any_resolution(qapp):
    assert textures.as_tile(picture("red", 16)).width() == 48
    assert textures.as_tile(picture("red", 512)).width() == 64
    animated = textures.as_tile(picture("red", 16, 160))  # frames below each other
    assert (animated.width(), animated.height()) == (48, 48)


def test_choices_are_saved_only_when_applied_and_can_be_reset(qapp, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    chosen = tmp_path / "stone.png"
    monkeypatch.setattr(QFileDialog, "getOpenFileName", lambda *a: (str(chosen), ""))
    assert textures.darkness("stone", 110) == 110  # Farlands' own stone looks as before
    tab = AppearanceTab()
    assert not tab.apply()  # nothing chosen, nothing written
    chosen.write_text("not an image")
    tab._choose("stone")
    assert not tab.pending and "cannot read" in tab.message.text()
    picture("#ffffff").save(str(chosen))
    tab._choose("stone")
    assert not textures.is_custom("stone")  # only a preview until OK
    assert tab.apply()
    chosen.unlink()  # Farlands kept its own copy
    textures.reload()
    assert textures.image("stone").pixelColor(0, 0).name() == "#ffffff"
    assert textures.darkness("stone", 110) > 200  # white: darkened for the text
    tab.set_image("stone", None)
    assert not tab.reset_buttons["stone"].isEnabled()
    tab.apply()
    assert not textures.is_custom("stone")


def test_unreadable_saved_image_falls_back(qapp):
    path = textures.custom_path("logo")
    path.parent.mkdir(parents=True)
    path.write_bytes(b"broken")
    textures.reload()
    assert textures.image("logo").size() == textures.default_image("logo").size()


def test_main_window_uses_new_images_at_once(qapp):
    from farlands.ui.main_window import MainWindow

    w = MainWindow(config.Settings())
    w.show()
    tab = AppearanceTab()
    tab.set_image("logo", picture("#00ff00", 4000, 100))  # very wide: must not stretch the window
    tab.set_image("dirt", picture("#0000ff"))
    minimum = w.centralWidget().minimumSizeHint().width()
    w._apply_appearance(tab)
    qapp.processEvents()
    assert w.logo.sizeHint().width() <= textures.CUSTOM_LOGO_ROOM.width()
    assert w.centralWidget().minimumSizeHint().width() <= max(minimum, w.minimumWidth())
    bar = w.logo.parentWidget()
    colour = bar.grab().toImage().pixelColor(2, 2)
    assert colour.blue() > colour.red() + 20
    w.close()


def test_program_icon_changes_window_and_menu_and_resets(qapp):
    from pathlib import Path

    from farlands.ui.main_window import MainWindow
    from farlands.utils import paths
    from farlands.utils.system import WINDOWS

    # The user's copies must cover every size the package installs, or the menu keeps the old icon.
    shipped = {int(p.stem) for p in (Path(__file__).parent.parent / "packaging/icons").glob("*.png")}
    assert shipped == set(textures.ICON_SIZES)
    w = MainWindow(config.Settings())
    tab = AppearanceTab()
    tab.set_image("icon", picture("#ff0000", 40, 20))
    w._apply_appearance(tab)
    shown = w.windowIcon().pixmap(64, 64).toImage()
    middle = shown.pixelColor(shown.width() // 2, shown.height() // 2)
    assert middle.name() == "#ff0000" and shown.pixelColor(1, 1).alpha() == 0  # not stretched
    files = list(paths.user_icons_dir().rglob("io.farlands.Launcher.png"))
    # Windows menus use the program file's own icon.
    assert {QImage(str(f)).width() for f in files} == (set() if WINDOWS else shipped)
    tab.set_image("icon", None)
    w._apply_appearance(tab)
    assert not list(paths.user_icons_dir().rglob("*.png"))
    w.close()


def test_custom_logo_fills_the_room_without_its_empty_borders(qapp):
    logo = picture(QColor(0, 0, 0, 0), 1024, 256)
    for x in range(100, 900):
        for y in range(20, 120):
            logo.setPixelColor(x, y, QColor("red"))
    assert (textures.trimmed(logo).width(), textures.trimmed(logo).height()) == (800, 100)
    textures.set_custom("logo", logo)
    assert (textures.logo().width(), textures.logo().height()) == (400, 50)
    textures.set_custom("logo", picture("red", 100))  # square
    assert textures.logo().height() == 84
    empty = picture(QColor(0, 0, 0, 0))
    assert textures.trimmed(empty).size() == empty.size()


def test_svg_and_ico_files(qapp, tmp_path):
    import struct

    from PySide6.QtCore import QBuffer, QIODevice

    svg = tmp_path / "icon.svg"
    svg.write_text('<svg xmlns="http://www.w3.org/2000/svg" width="16" height="8" viewBox="0 0 16 8">'
                   '<rect width="16" height="8" fill="#ff0000"/></svg>')
    image = textures.read_file(str(svg))
    assert (image.width(), image.height()) == (1024, 512)  # drawn large, not enlarged
    assert image.pixelColor(500, 250).name() == "#ff0000"

    def png(size, colour):
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        picture(colour, size).save(buffer, "PNG")
        return bytes(buffer.data())

    parts = [(16, png(16, "#00ff00")), (64, png(64, "#0000ff")), (32, png(32, "#00ff00"))]
    head, body, offset = struct.pack("<HHH", 0, 1, len(parts)), b"", 6 + 16 * len(parts)
    for size, data in parts:
        head += struct.pack("<BBBBHHII", size, size, 0, 0, 1, 32, len(data), offset + len(body))
        body += data
    ico = tmp_path / "icon.ico"
    ico.write_bytes(head + body)
    image = textures.read_file(str(ico))
    assert image.width() == 64 and image.pixelColor(5, 5).name() == "#0000ff"
    broken = tmp_path / "broken.svg"
    broken.write_text("not an image")
    assert textures.read_file(str(broken)).isNull()
