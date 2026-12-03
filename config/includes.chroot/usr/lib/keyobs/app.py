"""KeyOBS - record the screen and the computer's sound on Keystone.

  keyobs            open the window
  keyobs --toggle   start recording straight away, or stop if recording (Super+Shift+R)
  keyobs --stop     stop recording
"""
import configparser
import os
import subprocess
import sys

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk  # noqa: E402

import recorder  # noqa: E402

APP_ID = "uk.bedroomcode.keyobs"
VERSION = "1.0"
CONFIG = os.path.expanduser("~/.config/keyobs/settings.ini")
DEFAULTS = {"area": "screen", "x": "0", "y": "0", "w": "0", "h": "0", "computer_sound": "1",
            "mic": "", "small": "0", "fps": "30", "pointer": "1", "countdown": "1"}

CSS = b"""
window.keyobs { background-color: #14161d; }
.keyobs label { color: #e8e6e3; font-family: Inter, DejaVu Sans; }
.keyobs .title { font-size: 17pt; font-weight: 800; letter-spacing: 1px; }
.keyobs .title-accent { color: #f2a541; }
.keyobs .dim { color: #8f949e; }
.keyobs .small { font-size: 9pt; }
.keyobs .heading { color: #f2a541; font-weight: 700; font-size: 9pt; letter-spacing: 1px; }
.keyobs .card { background-color: #1b1e27; border: 1px solid #262a37; border-radius: 14px;
  padding: 14px; }
.keyobs button { background-image: none; background-color: #232733; border: 1px solid #2d3242;
  box-shadow: none; color: #e8e6e3; border-radius: 9px; padding: 6px 12px; text-shadow: none;
  -gtk-icon-shadow: none; }
.keyobs button:hover { background-color: #2c3140; }
.keyobs button.choice:checked, .keyobs radiobutton.choice:checked { background-color: rgba(242,165,65,0.22);
  border-color: #f2a541; }
.keyobs togglebutton.choice { background-image: none; background-color: #232733;
  border: 1px solid #2d3242; border-radius: 9px; padding: 8px 14px; color: #e8e6e3; box-shadow: none; }
.keyobs togglebutton.choice:checked { background-color: rgba(242,165,65,0.22); border-color: #f2a541; }
.keyobs button.record { background-color: #e5484d; border-color: #e5484d; color: #ffffff;
  font-weight: 800; font-size: 13pt; padding: 12px 18px; border-radius: 14px; }
.keyobs button.record:hover { background-color: #f05a5f; }
.keyobs button.record label { color: #ffffff; }
.keyobs switch { background-image: none; background-color: #2b3040; border: none; }
.keyobs switch:checked { background-color: #f2a541; }
.keyobs switch slider { background-image: none; background-color: #ffffff; border: none; min-width: 22px; min-height: 22px; }
.keyobs combobox button { padding: 4px 8px; }
.keyobs list, .keyobs list row { background-color: transparent; }
.keyobs .recent-name { font-weight: 600; }
.countdown { background-color: rgba(10,12,18,0.82); border-radius: 30px; }
.countdown label { color: #ffffff; font-size: 64pt; font-weight: 800; font-family: Inter, DejaVu Sans; }
"""


def load_settings():
    cp = configparser.ConfigParser()
    cp.read(CONFIG)
    data = dict(DEFAULTS)
    if cp.has_section("keyobs"):
        data.update(cp["keyobs"])
    return data


def save_settings(data):
    os.makedirs(os.path.dirname(CONFIG), exist_ok=True)
    cp = configparser.ConfigParser()
    cp["keyobs"] = {k: str(v) for k, v in data.items()}
    with open(CONFIG, "w") as f:
        cp.write(f)


def screen_size():
    disp = Gdk.Display.get_default()
    mon = disp.get_primary_monitor() or disp.get_monitor(0)
    g = mon.get_geometry()
    scale = mon.get_scale_factor()
    return g.x * scale, g.y * scale, g.width * scale, g.height * scale


def open_path(path):
    try:
        subprocess.Popen(["xdg-open", path], start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def notify(summary, body, icon="media-record-symbolic"):
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        bus.call_sync("org.freedesktop.Notifications", "/org/freedesktop/Notifications",
                      "org.freedesktop.Notifications", "Notify",
                      GLib.Variant("(susssasa{sv}i)", ("KeyOBS", 0, icon, summary, body, [],
                                                       {}, 5000)),
                      None, Gio.DBusCallFlags.NONE, 2000, None)
    except GLib.Error:
        pass


def size_text(n):
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit in ("bytes", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return ""


class AreaPicker(Gtk.Window):
    """Full-screen picture of the screen; drag a box over the part to record."""

    def __init__(self, done):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.done = done
        x, y, w, h = screen_size()
        root = Gdk.get_default_root_window()
        self.shot = Gdk.pixbuf_get_from_window(root, x, y, w, h)
        self.origin = (x, y)
        self.start = self.end = None
        self.move(0, 0)
        self.set_default_size(w, h)
        self.set_app_paintable(True)
        da = Gtk.DrawingArea()
        da.set_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                      Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.KEY_PRESS_MASK)
        da.set_can_focus(True)
        da.connect("draw", self.on_draw)
        da.connect("button-press-event", self.on_press)
        da.connect("motion-notify-event", self.on_motion)
        da.connect("button-release-event", self.on_release)
        da.connect("key-press-event", self.on_key)
        self.da = da
        self.add(da)
        self.show_all()
        da.grab_focus()
        GLib.idle_add(self.grab_input)

    def grab_input(self):
        seat = Gdk.Display.get_default().get_default_seat()
        seat.grab(self.get_window(), Gdk.SeatCapabilities.ALL, True,
                  Gdk.Cursor.new_from_name(self.get_display(), "crosshair"), None, None)
        return False

    def rect(self):
        if not self.start or not self.end:
            return None
        x1, y1 = self.start
        x2, y2 = self.end
        return min(x1, x2), min(y1, y2), abs(x2 - x1), abs(y2 - y1)

    def on_draw(self, w, cr):
        if self.shot:
            Gdk.cairo_set_source_pixbuf(cr, self.shot, 0, 0)
            cr.paint()
        cr.set_source_rgba(0.03, 0.04, 0.07, 0.6)
        cr.paint()
        r = self.rect()
        if r and r[2] > 0 and r[3] > 0:
            x, y, rw, rh = r
            cr.save()
            cr.rectangle(x, y, rw, rh)
            cr.clip()
            if self.shot:
                Gdk.cairo_set_source_pixbuf(cr, self.shot, 0, 0)
                cr.paint()
            cr.restore()
            cr.set_source_rgb(0.95, 0.65, 0.25)
            cr.set_line_width(2)
            cr.rectangle(x + 1, y + 1, rw - 2, rh - 2)
            cr.stroke()
            label = f"{recorder.even(rw)} × {recorder.even(rh)}"
            cr.select_font_face("Inter")
            cr.set_font_size(14)
            ext = cr.text_extents(label)
            ty = y - 10 if y > 30 else y + rh + 22
            cr.set_source_rgba(0.08, 0.09, 0.12, 0.9)
            cr.rectangle(x, ty - 17, ext.width + 16, 24)
            cr.fill()
            cr.set_source_rgb(1, 1, 1)
            cr.move_to(x + 8, ty)
            cr.show_text(label)
        else:
            msg = "Drag a box around what you want to record  ·  Esc to cancel"
            cr.select_font_face("Inter")
            cr.set_font_size(18)
            ext = cr.text_extents(msg)
            W = self.get_allocated_width()
            H = self.get_allocated_height()
            cr.set_source_rgba(0.08, 0.09, 0.12, 0.9)
            cr.rectangle((W - ext.width) / 2 - 20, H / 2 - 30, ext.width + 40, 48)
            cr.fill()
            cr.set_source_rgb(1, 1, 1)
            cr.move_to((W - ext.width) / 2, H / 2)
            cr.show_text(msg)

    def on_press(self, w, ev):
        self.start = self.end = (int(ev.x), int(ev.y))
        self.da.queue_draw()

    def on_motion(self, w, ev):
        if self.start and ev.state & Gdk.ModifierType.BUTTON1_MASK:
            self.end = (int(ev.x), int(ev.y))
            self.da.queue_draw()

    def on_release(self, w, ev):
        self.end = (int(ev.x), int(ev.y))
        r = self.rect()
        if r and r[2] >= 32 and r[3] >= 32:
            self.finish((r[0] + self.origin[0], r[1] + self.origin[1], r[2], r[3]))
        else:
            self.start = self.end = None
            self.da.queue_draw()

    def on_key(self, w, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self.finish(None)
        return True

    def finish(self, rect):
        Gdk.Display.get_default().get_default_seat().ungrab()
        self.destroy()
        GLib.timeout_add(150, lambda: (self.done(rect), False)[1])


class Countdown(Gtk.Window):
    def __init__(self, seconds, done):
        super().__init__(type=Gtk.WindowType.POPUP)
        self.left = seconds
        self.done = done
        box = Gtk.Box()
        box.get_style_context().add_class("countdown")
        box.set_size_request(180, 180)
        self.label = Gtk.Label(label=str(seconds))
        box.pack_start(self.label, True, True, 0)
        self.add(box)
        screen = self.get_screen()
        if screen.get_rgba_visual() and screen.is_composited():
            self.set_visual(screen.get_rgba_visual())
            self.set_app_paintable(True)
        x, y, w, h = screen_size()
        self.move(x + (w - 180) // 2, y + (h - 180) // 2)
        self.show_all()
        GLib.timeout_add(1000, self.tick)

    def tick(self):
        self.left -= 1
        if self.left <= 0:
            self.destroy()
            GLib.timeout_add(250, lambda: (self.done(), False)[1])
            return False
        self.label.set_text(str(self.left))
        return True


class Window(Gtk.ApplicationWindow):
    def __init__(self, app):
        super().__init__(application=app, title="KeyOBS")
        self.get_style_context().add_class("keyobs")
        self.set_icon_name("keyobs")
        self.set_default_size(560, -1)
        self.set_resizable(False)
        self.settings = load_settings()
        self.rec = None
        self.timer = None
        self.loading = True

        outer = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
        for side in ("top", "bottom", "start", "end"):
            getattr(outer, f"set_margin_{side}")(20)
        self.add(outer)

        head = Gtk.Box(spacing=12)
        logo = Gtk.Image.new_from_icon_name("keyobs", Gtk.IconSize.DIALOG)
        logo.set_pixel_size(48)
        local = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "data",
                             "keyobs.svg")
        if not Gtk.IconTheme.get_default().has_icon("keyobs") and os.path.exists(local):
            logo.set_from_pixbuf(GdkPixbuf.Pixbuf.new_from_file_at_size(local, 48, 48))
        head.pack_start(logo, False, False, 0)
        tbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        title = Gtk.Label(xalign=0)
        title.set_markup("Key<span foreground='#f2a541'>OBS</span>")
        title.get_style_context().add_class("title")
        sub = Gtk.Label(label="Record your screen and your computer's sound", xalign=0)
        sub.get_style_context().add_class("dim")
        tbox.pack_start(title, False, False, 0)
        tbox.pack_start(sub, False, False, 0)
        head.pack_start(tbox, True, True, 0)
        outer.pack_start(head, False, False, 0)

        # --- what to record
        what = self.card("WHAT TO RECORD")
        row = Gtk.Box(spacing=8, homogeneous=True)
        self.whole_btn = Gtk.ToggleButton(label="  Whole screen")
        self.area_btn = Gtk.ToggleButton(label="  Part of the screen")
        for b, icon in ((self.whole_btn, "video-display-symbolic"),
                        (self.area_btn, "edit-select-all-symbolic")):
            b.get_style_context().add_class("choice")
            b.set_image(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.BUTTON))
            b.set_always_show_image(True)
            row.pack_start(b, True, True, 0)
        self.whole_btn.connect("toggled", self.on_whole)
        self.area_btn.connect("clicked", self.on_area)
        what.pack_start(row, False, False, 0)
        self.area_label = Gtk.Label(xalign=0)
        self.area_label.get_style_context().add_class("dim")
        self.area_label.get_style_context().add_class("small")
        what.pack_start(self.area_label, False, False, 0)
        outer.pack_start(what.frame, False, False, 0)

        # --- sound
        sound = self.card("SOUND")
        self.computer_sw = self.switch_row(sound, "Computer sound",
                                           "Webpages, videos, music - anything you can hear")
        mic_row = Gtk.Box(spacing=10)
        mtext = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        mtext.pack_start(Gtk.Label(label="Microphone", xalign=0), False, False, 0)
        mdesc = Gtk.Label(label="Off if you're filming yourself with another camera", xalign=0)
        mdesc.get_style_context().add_class("dim")
        mdesc.get_style_context().add_class("small")
        mtext.pack_start(mdesc, False, False, 0)
        mic_row.pack_start(mtext, True, True, 0)
        self.mic_combo = Gtk.ComboBoxText()
        self.mic_combo.append("", "Off")
        for name, desc in recorder.microphones():
            self.mic_combo.append(name, desc[:34])
        mic_row.pack_end(self.mic_combo, False, False, 0)
        sound.pack_start(mic_row, False, False, 0)
        outer.pack_start(sound.frame, False, False, 0)

        # --- options
        opts = self.card("OPTIONS")
        self.pointer_sw = self.switch_row(opts, "Show the mouse pointer", "")
        self.countdown_sw = self.switch_row(opts, "3-second countdown",
                                            "Time to get ready before it starts")
        self.small_sw = self.switch_row(opts, "Smaller files (720p)",
                                        "Only matters on screens bigger than 720 lines")
        fps_row = Gtk.Box(spacing=10)
        fps_row.pack_start(Gtk.Label(label="Frames per second", xalign=0), True, True, 0)
        self.fps_combo = Gtk.ComboBoxText()
        self.fps_combo.append("30", "30 - smooth")
        self.fps_combo.append("60", "60 - very smooth, harder work")
        self.fps_combo.append("24", "24 - film look, lighter")
        fps_row.pack_end(self.fps_combo, False, False, 0)
        opts.pack_start(fps_row, False, False, 0)
        outer.pack_start(opts.frame, False, False, 0)

        # --- record
        self.record_btn = Gtk.Button()
        self.record_label = Gtk.Label()
        self.record_btn.add(self.record_label)
        self.record_btn.get_style_context().add_class("record")
        self.record_btn.connect("clicked", lambda *_: self.toggle())
        outer.pack_start(self.record_btn, False, False, 0)
        hint = Gtk.Label(label="Super + Shift + R starts and stops recording from anywhere. "
                         "While recording, click the red timer on the top bar to stop.")
        hint.set_line_wrap(True)
        hint.set_max_width_chars(60)
        hint.get_style_context().add_class("dim")
        hint.get_style_context().add_class("small")
        outer.pack_start(hint, False, False, 0)

        # --- recent
        recent = self.card("RECENT RECORDINGS")
        self.recent_list = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        recent.pack_start(self.recent_list, False, False, 0)
        foot = Gtk.Box(spacing=8)
        self.space_label = Gtk.Label(xalign=0)
        self.space_label.get_style_context().add_class("dim")
        self.space_label.get_style_context().add_class("small")
        foot.pack_start(self.space_label, True, True, 0)
        folder_btn = Gtk.Button(label="Open folder")
        folder_btn.connect("clicked", lambda *_: self.open_folder())
        foot.pack_end(folder_btn, False, False, 0)
        recent.pack_start(foot, False, False, 0)
        outer.pack_start(recent.frame, False, False, 0)

        self.load_controls()
        self.loading = False
        for w in (self.computer_sw, self.pointer_sw, self.countdown_sw, self.small_sw):
            w.connect("notify::active", lambda *_: self.store())
        self.mic_combo.connect("changed", lambda *_: self.store())
        self.fps_combo.connect("changed", lambda *_: self.store())
        self.connect("delete-event", self.on_close)
        self.update_record_button()
        self.refresh_recent()

    # ---------------------------------------------------------------- layout
    def card(self, heading):
        frame = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        frame.get_style_context().add_class("card")
        h = Gtk.Label(label=heading, xalign=0)
        h.get_style_context().add_class("heading")
        frame.pack_start(h, False, False, 0)
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=10)
        frame.pack_start(inner, False, False, 0)
        inner.frame = frame  # keep it alive until it's added to the window
        return inner

    def switch_row(self, parent, title, desc):
        row = Gtk.Box(spacing=10)
        text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        text.pack_start(Gtk.Label(label=title, xalign=0), False, False, 0)
        if desc:
            d = Gtk.Label(label=desc, xalign=0)
            d.get_style_context().add_class("dim")
            d.get_style_context().add_class("small")
            text.pack_start(d, False, False, 0)
        row.pack_start(text, True, True, 0)
        sw = Gtk.Switch()
        sw.set_valign(Gtk.Align.CENTER)
        row.pack_end(sw, False, False, 0)
        parent.pack_start(row, False, False, 0)
        return sw

    # -------------------------------------------------------------- settings
    def load_controls(self):
        s = self.settings
        self.whole_btn.set_active(s["area"] != "area")
        self.area_btn.set_active(s["area"] == "area")
        self.computer_sw.set_active(s["computer_sound"] == "1")
        if not self.mic_combo.set_active_id(s.get("mic", "")):
            self.mic_combo.set_active_id("")
        self.pointer_sw.set_active(s["pointer"] == "1")
        self.countdown_sw.set_active(s["countdown"] == "1")
        self.small_sw.set_active(s["small"] == "1")
        if not self.fps_combo.set_active_id(s.get("fps", "30")):
            self.fps_combo.set_active_id("30")
        self.update_area_label()

    def store(self):
        if self.loading:
            return
        s = self.settings
        s["computer_sound"] = "1" if self.computer_sw.get_active() else "0"
        s["mic"] = self.mic_combo.get_active_id() or ""
        s["pointer"] = "1" if self.pointer_sw.get_active() else "0"
        s["countdown"] = "1" if self.countdown_sw.get_active() else "0"
        s["small"] = "1" if self.small_sw.get_active() else "0"
        s["fps"] = self.fps_combo.get_active_id() or "30"
        save_settings(s)

    def update_area_label(self):
        s = self.settings
        if s["area"] == "area" and int(s["w"]) > 0:
            self.area_label.set_text(f"Recording a {recorder.even(s['w'])} × "
                                     f"{recorder.even(s['h'])} area. Click “Part of the screen” "
                                     "again to choose a different one.")
        else:
            _x, _y, w, h = screen_size()
            self.area_label.set_text(f"Your screen is {w} × {h}.")

    def on_whole(self, btn):
        if self.loading:
            return
        if btn.get_active():
            self.settings["area"] = "screen"
            self.loading = True
            self.area_btn.set_active(False)
            self.loading = False
            save_settings(self.settings)
            self.update_area_label()
        elif self.settings["area"] == "screen":
            self.loading = True
            btn.set_active(True)
            self.loading = False

    def on_area(self, btn):
        if self.loading:
            return
        self.loading = True
        btn.set_active(self.settings["area"] == "area")
        self.loading = False
        self.hide()

        def picked(rect):
            if rect:
                x, y, w, h = rect
                self.settings.update(area="area", x=str(x), y=str(y), w=str(w), h=str(h))
                save_settings(self.settings)
                self.loading = True
                self.area_btn.set_active(True)
                self.whole_btn.set_active(False)
                self.loading = False
                self.update_area_label()
            self.present()
        GLib.timeout_add(250, lambda: (AreaPicker(picked), False)[1])

    # ------------------------------------------------------------- recording
    def options(self):
        s = self.settings
        if s["area"] == "area" and int(s["w"]) > 0:
            x, y, w, h = (int(s[k]) for k in ("x", "y", "w", "h"))
        else:
            x, y, w, h = screen_size()
        return {"x": x, "y": y, "w": w, "h": h, "fps": int(s["fps"]),
                "pointer": s["pointer"] == "1", "computer_sound": s["computer_sound"] == "1",
                "mic": s["mic"] or None, "small": s["small"] == "1",
                "display": os.environ.get("DISPLAY", ":0"),
                "audio_test": bool(os.environ.get("KEYOBS_TEST_AUDIO"))}

    def toggle(self):
        if self.rec and self.rec.running:
            self.stop()
        elif not getattr(self, "counting", False):
            self.begin()

    def begin(self):
        if recorder.free_space() < 500 * 1024 * 1024:
            self.message("Nearly out of space",
                         "There's less than 500 MB free, so recording could stop early. "
                         "Delete some old recordings first.")
            return
        self.hide()
        if self.settings["countdown"] == "1":
            self.counting = True

            def go():
                self.counting = False
                self.start_recording()
            GLib.timeout_add(250, lambda: (Countdown(3, go), False)[1])
        else:
            GLib.timeout_add(350, lambda: (self.start_recording(), False)[1])

    def start_recording(self):
        self.rec = recorder.Recorder(self.options())
        try:
            self.rec.start()
        except OSError as e:
            self.rec = None
            self.present()
            self.message("Couldn't start recording", str(e))
            return
        self.timer = GLib.timeout_add(1000, self.watch)
        self.update_record_button()

    def watch(self):
        if self.rec and self.rec.failed_early():
            self.timer = None
            self.stop(failed=True)
            return False
        self.update_record_button()
        return True

    def stop(self, failed=False):
        if self.timer:
            GLib.source_remove(self.timer)
            self.timer = None
        rec, self.rec = self.rec, None
        if rec is None:
            return
        length = rec.elapsed()
        self.record_label.set_text("Saving…")
        while Gtk.events_pending():
            Gtk.main_iteration_do(False)
        path, err = rec.stop()
        self.update_record_button()
        self.refresh_recent()
        self.present()
        if path and not failed:
            notify("Recording saved", f"{os.path.basename(path)}  ·  "
                   f"{recorder.duration_text(length)}")
        elif path:
            self.message("Recording stopped early",
                         f"Something went wrong, but what was recorded was saved.\n\n{err}")
        else:
            self.message("The recording didn't work",
                         "KeyOBS couldn't record. Details:\n\n" + (err or "No details."))

    def update_record_button(self):
        ctx = self.record_btn.get_style_context()
        if self.rec and self.rec.running:
            self.record_label.set_text("■   Stop recording   " +
                                       recorder.duration_text(self.rec.elapsed()))
            ctx.add_class("stop")
        else:
            self.record_label.set_text("●   Start recording")
            ctx.remove_class("stop")

    # ---------------------------------------------------------------- recent
    def refresh_recent(self):
        for child in self.recent_list.get_children():
            self.recent_list.remove(child)
        files = recorder.recent_recordings(n=4)
        if not files:
            empty = Gtk.Label(label="Nothing yet. Your recordings will appear here.", xalign=0)
            empty.get_style_context().add_class("dim")
            self.recent_list.pack_start(empty, False, False, 0)
        for path in files:
            row = Gtk.Box(spacing=10)
            icon = Gtk.Image.new_from_icon_name("video-x-generic", Gtk.IconSize.DND)
            row.pack_start(icon, False, False, 0)
            text = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
            name = Gtk.Label(label=os.path.splitext(os.path.basename(path))[0], xalign=0)
            name.get_style_context().add_class("recent-name")
            text.pack_start(name, False, False, 0)
            info = Gtk.Label(label=size_text(os.path.getsize(path)), xalign=0)
            info.get_style_context().add_class("dim")
            info.get_style_context().add_class("small")
            text.pack_start(info, False, False, 0)
            row.pack_start(text, True, True, 0)
            play = Gtk.Button()
            play.set_image(Gtk.Image.new_from_icon_name("media-playback-start-symbolic",
                                                        Gtk.IconSize.BUTTON))
            play.set_tooltip_text("Play")
            play.connect("clicked", lambda _b, p=path: open_path(p))
            row.pack_end(play, False, False, 0)
            self.recent_list.pack_start(row, False, False, 0)
        self.recent_list.show_all()
        self.space_label.set_text(f"Saved in Videos › KeyOBS  ·  "
                                  f"{size_text(recorder.free_space())} free")

    def open_folder(self):
        folder = recorder.videos_folder()
        os.makedirs(folder, exist_ok=True)
        open_path(folder)

    # ---------------------------------------------------------------- misc
    def message(self, title, text):
        if os.environ.get("KEYOBS_TEST_AUDIO"):  # automatic tests: no one to click OK
            print("MESSAGE:", title, "|", text, flush=True)
            return
        dlg = Gtk.MessageDialog(transient_for=self if self.get_visible() else None, modal=True,
                                message_type=Gtk.MessageType.INFO, buttons=Gtk.ButtonsType.OK,
                                text=title)
        dlg.format_secondary_text(text)
        dlg.run()
        dlg.destroy()

    def on_close(self, *_):
        if self.rec and self.rec.running:
            self.stop()
        return False


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID,
                         flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.win = None

    def do_startup(self):
        Gtk.Application.do_startup(self)
        Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def window(self):
        if self.win is None:
            self.win = Window(self)
            self.win.connect("destroy", lambda *_: setattr(self, "win", None))
        return self.win

    def do_command_line(self, cmdline):
        args = cmdline.get_arguments()[1:]
        win = self.window()
        recording = bool(win.rec and win.rec.running)
        if "--stop" in args:
            if recording:
                win.stop()
            elif not win.get_visible():
                win.destroy()
        elif "--toggle" in args:
            win.toggle()
        else:
            win.show_all()
            win.present()
        return 0


def main():
    import signal
    # Started from a hotkey, we may inherit "ignore finished children" from the window
    # manager, which would hide when ffmpeg stops. Put it back to normal.
    signal.signal(signal.SIGCHLD, signal.SIG_DFL)
    sys.exit(App().run(sys.argv))


if __name__ == "__main__":
    main()
