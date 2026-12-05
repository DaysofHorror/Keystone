#!/bin/sh
# Install Stillwater on Linux:   sudo ./linux/install.sh      (DESTDIR=/root to stage only)
set -e
HERE=$(cd "$(dirname "$0")/.." && pwd)
D="${DESTDIR:-}"
install -d "$D/usr/lib/stillwater" "$D/usr/bin" "$D/usr/share/applications" \
           "$D/usr/share/icons/hicolor/scalable/apps" "$D/usr/share/icons/hicolor/256x256/apps"
for f in main.js package.json; do cp "$HERE/$f" "$D/usr/lib/stillwater/"; done
for d in src ui pages assets linux; do
  rm -rf "$D/usr/lib/stillwater/$d"
  cp -r "$HERE/$d" "$D/usr/lib/stillwater/$d"
done
install -m 755 "$HERE/linux/stillwater" "$D/usr/bin/stillwater"
install -m 644 "$HERE/linux/stillwater.desktop" "$D/usr/share/applications/stillwater.desktop"
install -m 644 "$HERE/assets/icon.svg" "$D/usr/share/icons/hicolor/scalable/apps/stillwater.svg"
install -m 644 "$HERE/assets/icon.png" "$D/usr/share/icons/hicolor/256x256/apps/stillwater.png"
if [ -z "$D" ]; then
  sh /usr/lib/stillwater/linux/setup.sh /usr/lib/stillwater
  update-desktop-database -q /usr/share/applications 2>/dev/null || true
  gtk-update-icon-cache -q -f /usr/share/icons/hicolor 2>/dev/null || true
fi
echo "Stillwater installed."
