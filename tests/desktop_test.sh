#!/bin/sh
# Run Keystone's window manager and Store on a virtual screen: test window
# snapping and take Store screenshots. Run inside dbus-run-session.
set -u
OUT=$(realpath "${1:-desktop}")
mkdir -p "$OUT"
cp -r config/includes.chroot/usr/. /usr/
chmod +x /usr/bin/keystone-*
Xvfb :99 -screen 0 1366x768x24 >/dev/null 2>&1 &
export DISPLAY=:99
sleep 1
xsetroot -solid "#2a3a55"
shot() { ffmpeg -loglevel error -y -f x11grab -video_size 1366x768 -i :99 -frames:v 1 "$OUT/$1.png"; }

python3 /usr/bin/keystone-wm >"$OUT/wm.log" 2>&1 &
sleep 2
python3 - <<'PY' &
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk
w = Gtk.Window(title="Snap test")
w.set_default_size(600, 380)
w.add(Gtk.Label(label="Drag me to an edge"))
w.connect("destroy", Gtk.main_quit)
w.show_all()
Gtk.main()
PY
sleep 3
WID=$(xdotool search --name "Snap test" | head -1)
echo "test window: $WID"
geom() { xwininfo -id "$WID" | awk '/Absolute upper-left X/{x=$4}/Absolute upper-left Y/{y=$4}/Width/{w=$2}/Height/{h=$2}END{print x, y, w, h}'; }
echo "start: $(geom)"
set -- $(geom)
X=$1; Y=$2
# grab the title bar and drag to the left edge
xdotool mousemove $((X + 200)) $((Y - 12)); sleep 0.3
xdotool mousedown 1; sleep 0.2
xdotool mousemove 400 300; sleep 0.2
xdotool mousemove 200 300; sleep 0.2
xdotool mousemove 0 300; sleep 0.6
shot 1-snap-preview
xdotool mouseup 1; sleep 0.8
echo "after drag left: $(geom)"
shot 2-snapped-left
xdotool key super+Right; sleep 0.8
echo "after Super+Right: $(geom)"
xdotool key super+Right; sleep 0.8
echo "after Super+Right again (restore): $(geom)"
xdotool key super+Up; sleep 0.8
echo "after Super+Up (maximise): $(geom)"
shot 3-maximised

# --- the Store
keystone-store >"$OUT/store.log" 2>&1 &
for i in $(seq 1 120); do
  [ -f "$HOME/.cache/keystone-store/catalog.json" ] && break
  sleep 5
done
ls -la "$HOME/.cache/keystone-store/" 2>&1 | head
sleep 10
shot 4-store-discover
keystone-store --app org.gimp.GIMP >>"$OUT/store.log" 2>&1
sleep 12
shot 5-store-app
xdotool key ctrl+f 2>/dev/null
keystone-store --app org.videolan.VLC >>"$OUT/store.log" 2>&1
sleep 8
shot 6-store-vlc
tail -20 "$OUT/store.log"
grep -i "error\|traceback" "$OUT/wm.log" | head
