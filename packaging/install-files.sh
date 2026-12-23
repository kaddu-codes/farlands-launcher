#!/bin/bash
# install-files.sh DESTDIR LIBRARY: the files of every Linux package (RPM, DEB, Arch).
# LIBRARY is the unpacked minecraft-launcher-lib source, which the distributions lack.
set -euo pipefail
dest=$1 library=$2 id=io.farlands.Launcher
cd "$(dirname "$0")/.."
app=$dest/usr/share/farlands
install -d "$app"
cp -r src/farlands "$library/minecraft_launcher_lib" "$app/"
find "$app" -name __pycache__ -prune -exec rm -rf {} +
install -Dpm 0755 packaging/farlands.sh "$dest/usr/bin/farlands"
install -Dpm 0644 "packaging/$id.desktop" "$dest/usr/share/applications/$id.desktop"
install -Dpm 0644 "packaging/$id.metainfo.xml" "$dest/usr/share/metainfo/$id.metainfo.xml"
for icon in packaging/icons/*.png; do
    size=$(basename "$icon" .png)
    install -Dpm 0644 "$icon" "$dest/usr/share/icons/hicolor/${size}x$size/apps/$id.png"
done
