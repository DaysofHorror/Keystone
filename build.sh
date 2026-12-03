#!/bin/bash
# Builds the Keystone live ISO with Debian live-build.
# Run as root on Debian trixie (GitHub Actions does this for you).
set -euo pipefail

cd "$(dirname "$0")"
ROOT="$PWD"
VERSION="$(cat VERSION)"

rm -rf build
mkdir build
cp -r config build/
cd build

lb config \
  --distribution trixie \
  --architectures amd64 \
  --archive-areas "main contrib non-free non-free-firmware" \
  --mirror-bootstrap "http://deb.debian.org/debian/" \
  --mirror-binary "http://deb.debian.org/debian/" \
  --debian-installer none \
  --binary-images iso-hybrid \
  --bootloaders "syslinux,grub-efi" \
  --apt-recommends false \
  --firmware-chroot false \
  --firmware-binary false \
  --iso-application "Keystone" \
  --iso-publisher "Bedroom Code Studios" \
  --iso-volume "KEYSTONE" \
  --bootappend-live "boot=live components live-media-timeout=20 quiet splash live-config.username=keystone live-config.user-fullname=Chris live-config.hostname=keystone live-config.locales=en_GB.UTF-8 live-config.keyboard-layouts=gb live-config.timezone=Europe/London"

# Keystone boot menus (USB stick): copy live-build's templates and brand them
BL=/usr/share/live/build/bootloaders
mkdir -p config/bootloaders
cp -r "$BL/grub-pc" "$BL/isolinux" "$BL/syslinux_common" config/bootloaders/
python3 config/includes.chroot/usr/lib/keystone/render_boot.py config/bootloaders/grub-pc/live-theme --live
cp "$ROOT/tools/grub-theme.cfg" config/bootloaders/grub-pc/theme.cfg
python3 "$ROOT/tools/patch_bootloaders.py"

# Record which version this is (shown in Settings > Updates)
mkdir -p config/includes.chroot/usr/share/keystone
{
  echo "version=$VERSION"
  echo "commit=${GITHUB_SHA:-$(git -C "$ROOT" rev-parse HEAD 2>/dev/null || echo unknown)}"
  echo "date=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
} > config/includes.chroot/usr/share/keystone/build-info

lb build

mv live-image-amd64.hybrid.iso "$ROOT/keystone-${VERSION}-amd64.iso"
echo "Built keystone-${VERSION}-amd64.iso"
