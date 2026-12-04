#!/bin/sh
# Start picom with Keystone's config on a virtual screen, open and close a window,
# and film it, to check the compositor and its animations work.
set -u
OUT=${1:-effects}
mkdir -p "$OUT"
Xvfb :99 -screen 0 1366x768x24 >/dev/null 2>&1 &
sleep 1
export DISPLAY=:99
xsetroot -solid "#2a3a55"
picom --config config/includes.chroot/etc/xdg/picom.conf >"$OUT/picom.log" 2>&1 &
PICOM=$!
sleep 2
if kill -0 $PICOM 2>/dev/null; then echo "PICOM RUNNING"; else echo "PICOM DIED"; cat "$OUT/picom.log"; exit 1; fi
ffmpeg -loglevel error -f x11grab -framerate 30 -video_size 1366x768 -i :99 -t 3 "$OUT/film.mp4" &
FF=$!
sleep 0.5
python3 - <<'PY' &
import gi
gi.require_version("Gtk", "3.0")
from gi.repository import Gtk, GLib
w = Gtk.Window(title="Test")
w.set_default_size(700, 420)
w.move(330, 170)
box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
lbl = Gtk.Label()
lbl.set_markup("<span size='30000' weight='bold'>Keystone</span>\nThe quick brown fox jumps over the lazy dog 0123456789")
box.pack_start(lbl, True, True, 0)
w.add(box)
w.show_all()
GLib.timeout_add(1200, lambda: (w.hide(), False)[1])
GLib.timeout_add(1800, Gtk.main_quit)
Gtk.main()
PY
wait $FF
kill -0 $PICOM 2>/dev/null && echo "PICOM STILL RUNNING" || echo "PICOM DIED LATER"
cp "$OUT/picom.log" "$OUT/picom-log.txt"
# every 2nd frame from the first 2 seconds, as one contact sheet
ffmpeg -loglevel error -i "$OUT/film.mp4" -vf "select='lt(n,60)*not(mod(n,2))',scale=455:-1,tile=5x6" -frames:v 1 "$OUT/frames.png"
ls -la "$OUT"
