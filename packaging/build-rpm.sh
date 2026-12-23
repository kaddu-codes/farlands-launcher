#!/bin/bash
# Builds the Fedora package from the last commit into dist/.
# Needs: sudo dnf install git rpm-build python3-devel python3-requests desktop-file-utils appstream
set -euo pipefail
cd "$(dirname "$0")/.."
. packaging/common.sh
top=$PWD/build/rpm
mkdir -p "$top/SOURCES" dist
fetch_mll "$top/SOURCES"
git archive --prefix=farlands-launcher/ -o "$top/SOURCES/farlands-launcher.tar.gz" HEAD
version=${version/.dev/\~dev} # 0.1.0~dev0, which RPM sorts before 0.1.0
rpmbuild -bb --define "_topdir $top" --define "farlands_version $version" packaging/farlands-launcher.spec
cp "$top"/RPMS/noarch/farlands-launcher-"$version"-*.rpm dist/
