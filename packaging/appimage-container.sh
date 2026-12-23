#!/bin/bash
# Runs inside an AlmaLinux 9 container: installs what the AppImage build needs, then builds.
#   podman run --rm -v "$PWD:/work:Z" -w /work almalinux:9 packaging/appimage-container.sh
set -euo pipefail
# A mirror that is too slow is dropped for the next one.
dnf -y --setopt=timeout=15 --setopt=minrate=100k --setopt=retries=5 install python3.12 python3.12-devel binutils file findutils fontconfig glib2 dbus-libs \
    mesa-libEGL mesa-libGL libxkbcommon-x11 libX11-xcb xcb-util-cursor xcb-util-wm \
    xcb-util-keysyms xcb-util-image xcb-util-renderutil wayland-devel | tail -n 3
PYTHON=python3.12 "$(dirname "$0")/build-appimage.sh"
