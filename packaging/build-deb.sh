#!/bin/bash
# Builds the Debian package into dist/. Needs: apt install curl dpkg-dev desktop-file-utils
set -euo pipefail
cd "$(dirname "$0")/.."
. packaging/common.sh
work=$PWD/build/deb root=$PWD/build/deb/root
version=${version/.dev/\~dev}
rm -rf "$work"
mkdir -p "$root/DEBIAN" dist
fetch_mll build/sources
tar -xzf "build/sources/$mll" -C "$work"
bash packaging/install-files.sh "$root" "$work/minecraft_launcher_lib-$mll_version"
doc=$root/usr/share/doc/farlands-launcher
install -d "$doc"
{
    echo "Farlands Launcher, https://github.com/kaddu-codes/farlands-launcher"
    echo "Copyright 2026 Kaddu. License: GPL-3.0-or-later, see /usr/share/common-licenses/GPL-3"
    printf '\nArtwork:\n\n'; cat src/farlands/resources/LICENSE-assets
    printf '\nminecraft-launcher-lib:\n\n'; cat "$work/minecraft_launcher_lib-$mll_version/LICENSE"
} > "$doc/copyright"
cat > "$root/DEBIAN/control" <<EOF
Package: farlands-launcher
Version: $version-1
Architecture: all
Maintainer: Kaddu <contactfarlandslauncher@proton.me>
Section: utils
Priority: optional
Homepage: https://github.com/kaddu-codes/farlands-launcher
Installed-Size: $(du -sk "$root/usr" | cut -f1)
Depends: python3 (>= 3.10), python3-pyside6.qtcore (>= 6.8), python3-pyside6.qtgui, python3-pyside6.qtnetwork, python3-pyside6.qtwidgets, python3-keyring (>= 25), python3-secretstorage, python3-psutil (>= 5.9), python3-requests (>= 2.31), qt6-svg-plugins, hicolor-icon-theme
Recommends: qt6-wayland
Description: launcher for Minecraft: Java Edition with separate mods per version
 Farlands Launcher keeps mods, config, options and the server list apart for
 every installation, in one normal .minecraft folder. It installs every
 official version, and the mod loaders Fabric, Quilt, Forge and NeoForge.
 .
 NOT AN OFFICIAL MINECRAFT PRODUCT. NOT APPROVED BY OR ASSOCIATED WITH MOJANG
 OR MICROSOFT.
EOF
# Compile on installation, for whichever Python the system has; clean up on removal.
printf '#!/bin/sh\nset -e\n[ "$1" != configure ] || python3 -m compileall -q /usr/share/farlands || true\n' > "$root/DEBIAN/postinst"
printf '#!/bin/sh\nset -e\nfind /usr/share/farlands -name __pycache__ -prune -exec rm -rf {} + || true\n' > "$root/DEBIAN/prerm"
chmod 0755 "$root/DEBIAN/postinst" "$root/DEBIAN/prerm"
desktop-file-validate "$root/usr/share/applications/$app_id.desktop"
find "$root" -type d -exec chmod 0755 {} +
dpkg-deb --root-owner-group --build "$root" "dist/farlands-launcher_$version-1_all.deb"
