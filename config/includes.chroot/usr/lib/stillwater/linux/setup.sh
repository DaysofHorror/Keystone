#!/bin/sh
# Install Stillwater's runtime (Electron and the extension libraries) for Linux.
# Run as root after the app files are in place; does nothing if already done
# for this version.   setup.sh [/usr/lib/stillwater]
set -e
D=${1:-/usr/lib/stillwater}
cd "$D"
STAMP="node_modules/.linux-setup-$(sha256sum package.json | cut -c1-12)"
if [ -e "$STAMP" ] && [ -x node_modules/electron/dist/electron ]; then
  echo "Stillwater is already set up."
  exit 0
fi
command -v npm >/dev/null || { echo "npm is needed to set up Stillwater."; exit 1; }
echo "Setting up Stillwater (downloads Electron, about 100 MB)..."
export npm_config_update_notifier=false npm_config_fund=false npm_config_audit=false
npm install --omit=dev --no-package-lock
ELECTRON=$(node -p "require('./package.json').devDependencies.electron")
npm install --no-save --no-package-lock "electron@$ELECTRON"
# Chromium's sandbox helper must be owned by root and setuid
if [ -f node_modules/electron/dist/chrome-sandbox ] && [ "$(id -u)" = 0 ]; then
  chown root:root node_modules/electron/dist/chrome-sandbox
  chmod 4755 node_modules/electron/dist/chrome-sandbox
fi
rm -f node_modules/.linux-setup-*
touch "$STAMP"
echo "Stillwater is ready."
