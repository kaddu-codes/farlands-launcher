#!/bin/bash
# Builds the Fedora package from the last commit into dist/.
# Needs: sudo dnf install rpm-build python3-devel desktop-file-utils appstream
set -euo pipefail
cd "$(dirname "$0")/.."
mll=minecraft_launcher_lib-8.0.tar.gz
mll_sha256=4ce173f2e1885c0d5bdf5ecebaa2f1ffc63140663c77699696689f3807b6bdb0
top=$PWD/build/rpm
mkdir -p "$top/SOURCES" dist
if ! echo "$mll_sha256  $top/SOURCES/$mll" | sha256sum --check --status 2>/dev/null; then
    curl -fL --proto '=https' -o "$top/SOURCES/$mll" "https://files.pythonhosted.org/packages/source/m/minecraft-launcher-lib/$mll"
    echo "$mll_sha256  $top/SOURCES/$mll" | sha256sum --check
fi
git archive --prefix=farlands-launcher/ -o "$top/SOURCES/farlands-launcher.tar.gz" HEAD
# 0.1.0.dev0 → 0.1.0~dev0, which RPM sorts before 0.1.0
version=$(git show HEAD:src/farlands/__init__.py | sed -n 's/^__version__ = "\(.*\)"/\1/p' | sed 's/\.dev/~dev/')
rpmbuild -bb --define "_topdir $top" --define "farlands_version $version" packaging/farlands-launcher.spec
cp "$top"/RPMS/noarch/farlands-launcher-"$version"-*.rpm dist/
ls dist/*.rpm
