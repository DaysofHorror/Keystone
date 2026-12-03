#!/bin/sh
# Copy Gridwork (from its own repo) into Keystone, so the ISO and the updater ship it.
#   tools/sync-gridwork.sh /path/to/gridwork
set -e
SRC=${1:-../gridwork}
cd "$(dirname "$0")/.."
DESTDIR="$PWD/config/includes.chroot" sh "$SRC/install.sh"
cp "$SRC/data/gridwork.svg" config/includes.chroot/usr/share/pixmaps/gridwork.svg
