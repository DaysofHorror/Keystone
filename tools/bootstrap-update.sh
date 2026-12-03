#!/bin/sh
# One-time step for Keystone installs made before the Updater existed.
# Downloads the latest Keystone from GitHub and installs it, which adds
# Settings > Updates for all future updates.
#
#   sudo apt install curl
#   curl -fsSL https://raw.githubusercontent.com/DaysofHorror/keystone/main/tools/bootstrap-update.sh | sudo sh
#
# For a private repository, put a read-only token in GITHUB_TOKEN:
#   curl -fsSL -H "Authorization: Bearer TOKEN" <raw url> | sudo GITHUB_TOKEN=TOKEN sh
set -e
REPO=DaysofHorror/keystone
echo "== Getting ready"
apt-get update -qq
DEBIAN_FRONTEND=noninteractive apt-get install -y -qq --no-install-recommends ca-certificates curl python3 >/dev/null
TMP=$(mktemp -d)
AUTH=""
[ -n "$GITHUB_TOKEN" ] && AUTH="Authorization: Bearer $GITHUB_TOKEN"
echo "== Downloading the latest Keystone"
SHA=$(curl -fsSL ${AUTH:+-H "$AUTH"} "https://api.github.com/repos/$REPO/commits/main" \
      | python3 -c 'import json,sys; print(json.load(sys.stdin)["sha"])')
curl -fsSL ${AUTH:+-H "$AUTH"} -o "$TMP/keystone.tar.gz" "https://api.github.com/repos/$REPO/tarball/$SHA"
mkdir "$TMP/src"
tar xzf "$TMP/keystone.tar.gz" -C "$TMP/src"
echo "== Installing"
python3 "$TMP"/src/*/config/includes.chroot/usr/bin/keystone-update --apply "$TMP/keystone.tar.gz" --commit "$SHA"
rm -rf "$TMP"
echo "== All done. Restart the computer to see the new login screen and boot menu."
