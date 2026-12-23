# PyInstaller recipe for the self-contained builds (Windows and AppImage).
import sys
from pathlib import Path

from PyInstaller.utils.hooks import collect_data_files, collect_submodules, copy_metadata

root = Path(SPECPATH).parent
src = root / "src"
sys.path.insert(0, str(src))
licences = [(str(root / "LICENSE"), "licences")]
for package in ("minecraft-launcher-lib", "keyring", "psutil", "requests", "PySide6-Essentials"):
    licences += copy_metadata(package)

a = Analysis(
    [str(root / "main.py")],
    pathex=[str(src)],
    datas=[(str(src / "farlands" / "resources"), "farlands/resources"),
           *collect_data_files("minecraft_launcher_lib"), *licences],
    hiddenimports=[*collect_submodules("farlands"), *collect_submodules("keyring.backends")],
    excludes=["tkinter", "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtNetwork"],
)
if sys.platform == "linux":
    # Every desktop has these, and its graphics drivers and font settings need its own copies.
    system = ("libstdc++.so", "libgcc_s.so", "libgbm.so", "libfontconfig.so", "libfreetype.so",
              "libharfbuzz.so", "libgraphite2.so", "libexpat.so", "libxml2.so", "libicu", "libpng16.so",
              "libbrotli", "libz.so", "libbz2.so", "libglib-2.0.so", "libgio-2.0.so", "libgobject-2.0.so",
              "libgmodule-2.0.so", "libgthread-2.0.so", "libpcre", "libmount.so", "libblkid.so",
              "libselinux.so", "libuuid.so")
    # Qt back ends for devices without a desktop.
    unused = ("eglfs", "linuxfb", "vkkhrdisplay", "vnc", "EglFS", "EglFs", "minimalegl")
    a.binaries = [entry for entry in a.binaries
                  if not Path(entry[0]).name.startswith(system) and not any(u in entry[0] for u in unused)]
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="farlands", console=False, upx=False,
          icon=str(root / "packaging" / "farlands.ico"))
COLLECT(exe, a.binaries, a.datas, name="farlands", upx=False)
