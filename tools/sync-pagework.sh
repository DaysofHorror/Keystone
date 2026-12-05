#!/bin/sh
# Copy Pagework into Keystone, so the ISO and Settings > Updates ship it.
#   tools/sync-pagework.sh /path/to/pagework
set -e
SRC=${1:-../pagework}
cd "$(dirname "$0")/.."
DESTDIR="$PWD/config/includes.chroot" sh "$SRC/install.sh"
cp "$SRC/data/pagework.svg" config/includes.chroot/usr/share/pixmaps/pagework.svg
