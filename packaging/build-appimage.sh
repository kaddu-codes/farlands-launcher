#!/bin/bash
# Builds the AppImage into dist/. Run it on an old distribution (CI uses AlmaLinux 9):
# the result needs at least that system's glibc.
# Usage: PYTHON=python3.12 packaging/build-appimage.sh
set -euo pipefail
cd "$(dirname "$0")/.."
. packaging/common.sh
work=$PWD/build/appimage appdir=$PWD/build/appimage/AppDir
rm -rf "$work"
mkdir -p "$appdir/usr/share" dist
tool=build/sources/appimagetool runtime=build/sources/appimage-runtime
fetch $tool https://github.com/AppImage/appimagetool/releases/download/1.9.1/appimagetool-x86_64.AppImage \
    ed4ce84f0d9caff66f50bcca6ff6f35aae54ce8135408b3fa33abfc3cb384eb0
fetch $runtime https://github.com/AppImage/type2-runtime/releases/download/20251108/runtime-x86_64 \
    2fca8b443c92510f1483a883f60061ad09b46b978b2631c807cd873a47ec260d
chmod +x $tool
"${PYTHON:-python3}" -m venv "$work/venv"
"$work/venv/bin/pip" install -q --disable-pip-version-check -r packaging/requirements-bundle.txt
"$work/venv/bin/pyinstaller" --log-level WARN --noconfirm --distpath "$work/out" --workpath "$work/work" packaging/bundle.spec
cp -r "$work/out/farlands" "$appdir/usr/farlands"
install -Dm644 "packaging/$app_id.metainfo.xml" "$appdir/usr/share/metainfo/$app_id.appdata.xml"
install -Dm644 "packaging/$app_id.desktop" "$appdir/usr/share/applications/$app_id.desktop"
cp "packaging/$app_id.desktop" "$appdir/"
cp packaging/icons/256.png "$appdir/$app_id.png"
ln -s "$app_id.png" "$appdir/.DirIcon"
printf '#!/bin/sh\nexec "${APPDIR:-$(dirname "$(readlink -f "$0")")}/usr/farlands/farlands" "$@"\n' > "$appdir/AppRun"
chmod 0755 "$appdir/AppRun"
ARCH=x86_64 VERSION=$version $tool --appimage-extract-and-run --no-appstream --runtime-file $runtime \
    "$appdir" "dist/Farlands_Launcher-$version-x86_64.AppImage"
