#!/bin/bash
# Runs inside an AlmaLinux 9 container: installs what the AppImage build needs, then builds.
#   podman run --rm -v "$PWD:/work:Z" -w /work almalinux:9 packaging/appimage-container.sh
set -euo pipefail
dnf -qy install python3.12 python3.12-devel binutils file findutils fontconfig glib2 dbus-libs \
    mesa-libEGL mesa-libGL libxkbcommon-x11 libX11-xcb xcb-util-cursor xcb-util-wm \
    xcb-util-keysyms xcb-util-image xcb-util-renderutil wayland-devel > /dev/null
PYTHON=python3.12 "$(dirname "$0")/build-appimage.sh"
