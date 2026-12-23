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
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, exclude_binaries=True, name="farlands", console=False, upx=False,
          icon=str(root / "packaging" / "farlands.ico"))
COLLECT(exe, a.binaries, a.datas, name="farlands", upx=False)
