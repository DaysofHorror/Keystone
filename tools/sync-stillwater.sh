#!/bin/sh
# Copy Stillwater's PC (Electron) version into Keystone. Electron itself is
# downloaded when the ISO is built and by Settings > Updates (linux/setup.sh).
#   tools/sync-stillwater.sh /path/to/Stillwater
set -e
SRC=${1:-../stillwater}
cd "$(dirname "$0")/.."
DESTDIR="$PWD/config/includes.chroot" sh "$SRC/pc/linux/install.sh"
