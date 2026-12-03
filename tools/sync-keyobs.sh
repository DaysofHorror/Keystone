#!/bin/sh
# Copy KeyOBS (from its own repo) into Keystone, so the ISO and the updater ship it.
#   tools/sync-keyobs.sh /path/to/keyobs
set -e
SRC=${1:-../keyobs}
cd "$(dirname "$0")/.."
DESTDIR="$PWD/config/includes.chroot" sh "$SRC/install.sh"
cp "$SRC/data/keyobs.svg" config/includes.chroot/usr/share/pixmaps/keyobs.svg
