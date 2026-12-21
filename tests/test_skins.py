import pytest
from conftest import FakeResponse, FakeSession, wait_until
from PySide6.QtCore import QBuffer, QByteArray, QIODevice, Qt
from PySide6.QtGui import QColor, QImage

from farlands.auth import minecraft, skins
from farlands.auth.errors import MinecraftServicesError

RED, BLUE, GREEN = QColor(255, 0, 0), QColor(0, 0, 255), QColor(0, 255, 0)


def png(width=64, height=64, slim=False):
    img = QImage(width, height, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    for x in range(8, 16):  # head front
        for y in range(8, 16):
            img.setPixelColor(x, y, RED)
    arm_w = 3 if slim else 4
    for x in range(40, 40 + 2 * (4 + arm_w)):  # right arm: outer, front, inner, back faces
        for y in range(20, 32):
            img.setPixelColor(x, y, BLUE)
    for x in range(4, 8):  # right leg front
        for y in range(20, 32):
            img.setPixelColor(x, y, GREEN)
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    return bytes(buf.data())


def test_check_png(qapp):
    assert skins.check_png(png()) == (64, 64)
    assert skins.check_png(png(64, 32)) == (64, 32)
    with pytest.raises(skins.SkinError, match="128×128"):
        skins.check_png(png(128, 128))
    with pytest.raises(skins.SkinError, match="not a PNG"):
        skins.check_png(b"GIF89a....")
    with pytest.raises(skins.SkinError, match="too large"):
        skins.check_png(b"\x89PNG" + b"0" * 300_000)


def test_texture_url_only_mojang_and_https():
    assert skins.texture_url("http://textures.minecraft.net/texture/abc") == "https://textures.minecraft.net/texture/abc"
    for bad in ("https://evil.example/texture/abc", "https://textures.minecraft.net.evil.example/x", "file:///etc/passwd"):
        with pytest.raises(skins.SkinError):
            skins.texture_url(bad)


def test_active_skin():
    p = minecraft.Profile("id", "Tester", ({"state": "INACTIVE", "url": "u1"},
                                            {"state": "ACTIVE", "url": "http://textures.minecraft.net/t/x", "variant": "SLIM"}))
    assert skins.active_skin(p) == skins.Skin("http://textures.minecraft.net/t/x", "slim")
    assert skins.active_skin(minecraft.Profile("id", "T")) is None


def test_upload_request_and_errors(qapp):
    token = minecraft.MinecraftToken("a" * 40, 3600)
    ok = {"id": "id", "name": "Tester", "skins": [{"state": "ACTIVE", "url": "u", "variant": "CLASSIC"}]}
    s = FakeSession({"/minecraft/profile/skins": FakeResponse(200, ok)})
    profile = skins.upload(token, png(), "slim", s)
    method, url, kw = s.calls[0]
    assert method == "POST" and url == "https://api.minecraftservices.com/minecraft/profile/skins"
    assert kw["data"] == {"variant": "slim"} and kw["files"]["file"][2] == "image/png"
    assert kw["headers"]["Authorization"] == "Bearer " + "a" * 40
    assert profile.name == "Tester"
    for status, match in ((401, "expired"), (429, "Too many"), (400, "did not accept")):
        with pytest.raises(skins.SkinError, match=match):
            skins.upload(token, png(), "classic", FakeSession({"skins": FakeResponse(status, {})}))
    with pytest.raises(MinecraftServicesError):
        skins.upload(token, png(), "classic", FakeSession({"skins": FakeResponse(500, {})}))
    with pytest.raises(skins.SkinError):
        skins.upload(token, png(), "huge", FakeSession({}))


def test_preview_front_view(qapp):
    from farlands.ui.skin_dialog import is_slim, render_front

    classic = QImage.fromData(png(), "PNG")
    slim = QImage.fromData(png(slim=True), "PNG")
    legacy = QImage.fromData(png(64, 32), "PNG")
    assert not is_slim(classic) and is_slim(slim) and not is_slim(legacy)
    front = render_front(classic, slim=False)
    assert (front.width(), front.height()) == (16, 32)
    assert front.pixelColor(4, 0) == RED and front.pixelColor(11, 7) == RED  # head
    assert front.pixelColor(0, 8) == BLUE  # arm, 4 wide at the left
    assert front.pixelColor(4, 20) == GREEN  # right leg
    assert front.pixelColor(12, 8).alpha() == 0  # left arm is empty in a 64×64 skin
    s = render_front(slim, slim=True)
    assert s.pixelColor(0, 8).alpha() == 0 and s.pixelColor(1, 8) == BLUE  # 3 wide
    lg = render_front(legacy, slim=False)
    assert lg.pixelColor(12, 8) == BLUE and lg.pixelColor(8, 20) == GREEN  # mirrored limbs


def test_dialog_flow(qapp, tmp_path, monkeypatch):
    from farlands.ui.skin_dialog import SkinDialog

    current = png()
    monkeypatch.setattr(skins, "download", lambda skin, session=None: current)
    uploads = []
    new_profile = minecraft.Profile("id", "Tester", ({"state": "ACTIVE", "url": "http://textures.minecraft.net/t/new", "variant": "SLIM"},))
    monkeypatch.setattr(skins, "upload", lambda token, data, variant, session=None: uploads.append(variant) or new_profile)
    profile = minecraft.Profile("id", "Tester", ({"state": "ACTIVE", "url": "http://textures.minecraft.net/t/x", "variant": "CLASSIC"},))
    d = SkinDialog(profile, minecraft.MinecraftToken("t" * 30, 3600))
    assert wait_until(lambda: d.save_button.isEnabled())
    assert d.current_view.pixmap() is not None and not d.current_view.pixmap().isNull()
    (tmp_path / "big.png").write_bytes(png(128, 128))
    d.set_file(tmp_path / "big.png")
    assert "128×128" in d.message.text() and not d.upload_button.isEnabled()
    (tmp_path / "alex.png").write_bytes(png(slim=True))
    d.set_file(tmp_path / "alex.png")
    assert d.slim.isChecked() and d.upload_button.isEnabled()  # model detected
    d.upload()
    assert wait_until(lambda: d.message.text() == "Your skin was changed.")
    assert uploads == ["slim"] and d.profile is new_profile
