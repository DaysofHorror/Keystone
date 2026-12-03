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

lb build

mv live-image-amd64.hybrid.iso "$ROOT/keystone-${VERSION}-amd64.iso"
echo "Built keystone-${VERSION}-amd64.iso"
