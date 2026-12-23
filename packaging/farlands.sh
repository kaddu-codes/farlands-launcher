#!/bin/sh
# The program and its bundled library live in one private folder. The variable also
# reaches the helper process that installs Minecraft versions.
export PYTHONPATH=/usr/share/farlands
exec /usr/bin/python3 -s -m farlands "$@"
