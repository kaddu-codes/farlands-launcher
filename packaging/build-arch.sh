#!/bin/bash
# Builds the Arch package from the last commit into dist/; not as root (makepkg refuses).
# Needs: pacman -S --needed base-devel git and the packages in PKGBUILD's depends.
set -euo pipefail
cd "$(dirname "$0")/.."
. packaging/common.sh
work=$PWD/build/arch
rm -rf "$work"
mkdir -p "$work" dist
fetch_mll build/sources
cp "build/sources/$mll" packaging/PKGBUILD "$work/"
git archive --prefix=farlands-launcher/ -o "$work/farlands-launcher.tar.gz" HEAD
dist=$PWD/dist
cd "$work"
FARLANDS_VERSION=${version/.dev/dev} PKGDEST=$dist PKGEXT=.pkg.tar.zst makepkg --force "$@"
