#!/bin/sh
# Runs inside the newly installed Keystone (via the installer) before it reboots.
set -e

# Log the new user straight into the desktop if they ticked
# "Log in automatically"; otherwise show a login prompt.
U=$(getent passwd 1000 | cut -d: -f1)
DIR=/etc/systemd/system/getty@tty1.service.d
mkdir -p "$DIR"
if [ -n "$U" ] && id -nG "$U" 2>/dev/null | grep -qw autologin; then
  printf '[Service]\nExecStart=\nExecStart=-/sbin/agetty --autologin %s --noclear %%I $TERM\n' "$U" \
    > "$DIR/autologin.conf"
else
  rm -f "$DIR/autologin.conf"
fi

# The installer isn't needed on an installed system
rm -f /usr/share/applications/keystone-install.desktop

# Make sure the user's home has the Keystone session files
if [ -n "$U" ]; then
  H=$(getent passwd "$U" | cut -d: -f6)
  for f in .bash_profile .xinitrc .config/gtk-3.0/settings.ini; do
    if [ ! -e "$H/$f" ] && [ -e "/etc/skel/$f" ]; then
      mkdir -p "$(dirname "$H/$f")"
      cp "/etc/skel/$f" "$H/$f"
    fi
  done
  chown -R "$U:$U" "$H"
fi
exit 0
