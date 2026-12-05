"""Shared X11 helpers for the Keystone top bar and dock.

Reads what the Keystone WM publishes (open windows, active window) and sends
it requests (activate, minimise, close). Also reserves screen space (struts).
"""
import array

from gi.repository import GdkPixbuf, GLib
from Xlib import X, Xatom, Xutil, display, error
from Xlib.protocol import event as xevent


class XState:
    def __init__(self):
        self.d = display.Display()
        self.root = self.d.screen().root
        names = ["_NET_CLIENT_LIST", "_NET_CLIENT_LIST_STACKING", "_NET_ACTIVE_WINDOW",
                 "_NET_WM_NAME", "UTF8_STRING", "_NET_WM_STATE",
                 "_NET_WM_STATE_SKIP_TASKBAR", "_NET_WM_STATE_HIDDEN", "WM_STATE",
                 "WM_CHANGE_STATE", "_NET_CLOSE_WINDOW", "_NET_WM_ICON",
                 "_NET_WM_STRUT", "_NET_WM_STRUT_PARTIAL", "_NET_WM_STATE_FULLSCREEN",
                 "_NET_WM_STATE_MAXIMIZED_VERT"]
        self.A = {n: self.d.intern_atom(n) for n in names}
        self.icon_cache = {}

    # ------------------------------------------------------------- reading
    def prop(self, win, name, ptype):
        try:
            p = win.get_full_property(self.A[name], ptype)
            return p.value if p else None
        except error.XError:
            return None

    def active_state(self):
        """(maximised, fullscreen) for the window in use."""
        wid = self.active_id()
        if not wid:
            return False, False
        try:
            w = self.d.create_resource_object("window", wid)
            p = w.get_full_property(self.A["_NET_WM_STATE"], Xatom.ATOM)
            v = list(p.value) if p else []
            return (self.A["_NET_WM_STATE_MAXIMIZED_VERT"] in v,
                    self.A["_NET_WM_STATE_FULLSCREEN"] in v)
        except error.XError:
            return False, False

    def active_fullscreen(self):
        """True if the window in use is full screen (e.g. a video)."""
        wid = self.active_id()
        if not wid:
            return False
        try:
            w = self.d.create_resource_object("window", wid)
            p = w.get_full_property(self.A["_NET_WM_STATE"], Xatom.ATOM)
            return bool(p) and self.A["_NET_WM_STATE_FULLSCREEN"] in p.value
        except error.XError:
            return False

    def active_id(self):
        v = self.prop(self.root, "_NET_ACTIVE_WINDOW", Xatom.WINDOW)
        return v[0] if v else 0

    def windows(self):
        """Open app windows, oldest first: dicts with id, title, cls, active, hidden."""
        ids = self.prop(self.root, "_NET_CLIENT_LIST", Xatom.WINDOW) or []
        active = self.active_id()
        out = []
        for wid in ids:
            w = self.d.create_resource_object("window", wid)
            states = list(self.prop(w, "_NET_WM_STATE", Xatom.ATOM) or [])
            if self.A["_NET_WM_STATE_SKIP_TASKBAR"] in states:
                continue
            hidden = self.A["_NET_WM_STATE_HIDDEN"] in states
            wm_state = self.prop(w, "WM_STATE", self.A["WM_STATE"])
            if wm_state and wm_state[0] == Xutil.IconicState:
                hidden = True
            out.append({"id": wid, "title": self.title(w), "cls": self.wm_class(w),
                        "active": wid == active, "hidden": hidden})
        return out

    def title(self, w):
        v = self.prop(w, "_NET_WM_NAME", self.A["UTF8_STRING"])
        if v:
            return v.decode("utf-8", "replace") if isinstance(v, bytes) else str(v)
        try:
            n = w.get_wm_name()
            if isinstance(n, bytes):
                n = n.decode("latin-1", "replace")
            return n or "Untitled"
        except error.XError:
            return "Untitled"

    def wm_class(self, w):
        try:
            c = w.get_wm_class()
            if c:
                return tuple(x.lower() for x in c if x)
        except error.XError:
            pass
        return ()

    def icon(self, wid, size=24):
        key = (wid, size)
        if key in self.icon_cache:
            return self.icon_cache[key]
        pix = None
        w = self.d.create_resource_object("window", wid)
        data = self.prop(w, "_NET_WM_ICON", Xatom.CARDINAL)
        if data:
            data = list(data)
            sizes, i = [], 0
            while i + 2 <= len(data):
                iw, ih = data[i], data[i + 1]
                n = iw * ih
                if iw <= 0 or ih <= 0 or i + 2 + n > len(data):
                    break
                sizes.append((iw, ih, i + 2))
                i += 2 + n
            big = [s for s in sizes if s[0] >= size]
            best = min(big, key=lambda s: s[0]) if big else \
                (max(sizes, key=lambda s: s[0]) if sizes else None)
            if best:
                iw, ih, start = best
                raw = array.array("I", [v & 0xFFFFFFFF for v in data[start:start + iw * ih]])
                b = raw.tobytes()  # little-endian ARGB -> B, G, R, A
                rgba = bytearray(len(b))
                rgba[0::4], rgba[1::4] = b[2::4], b[1::4]
                rgba[2::4], rgba[3::4] = b[0::4], b[3::4]
                try:
                    pix = GdkPixbuf.Pixbuf.new_from_bytes(
                        GLib.Bytes.new(bytes(rgba)), GdkPixbuf.Colorspace.RGB,
                        True, 8, iw, ih, iw * 4)
                    pix = pix.scale_simple(size, size, GdkPixbuf.InterpType.BILINEAR)
                except Exception:
                    pix = None
        self.icon_cache[key] = pix
        return pix

    def forget_icons(self, live_ids):
        for key in list(self.icon_cache):
            if key[0] not in live_ids:
                del self.icon_cache[key]

    # ------------------------------------------------------------- requests
    def send_root(self, wid, atom, data):
        w = self.d.create_resource_object("window", wid)
        ev = xevent.ClientMessage(window=w, client_type=atom,
                                  data=(32, (list(data) + [0] * 5)[:5]))
        self.root.send_event(ev, event_mask=X.SubstructureRedirectMask
                             | X.SubstructureNotifyMask)
        self.d.flush()

    def activate(self, wid):
        self.send_root(wid, self.d.intern_atom("_NET_ACTIVE_WINDOW"), [2, X.CurrentTime])

    def minimise(self, wid):
        self.send_root(wid, self.A["WM_CHANGE_STATE"], [Xutil.IconicState])

    def close(self, wid):
        self.send_root(wid, self.A["_NET_CLOSE_WINDOW"], [X.CurrentTime, 2])

    def set_strut(self, xid, top=0, bottom=0, x0=0, x1=0):
        """Reserve space at the top or bottom of the screen between x0..x1."""
        w = self.d.create_resource_object("window", xid)
        w.change_property(self.A["_NET_WM_STRUT"], Xatom.CARDINAL, 32,
                          [0, 0, top, bottom])
        partial = [0, 0, top, bottom, 0, 0, 0, 0,
                   x0 if top else 0, x1 if top else 0,
                   x0 if bottom else 0, x1 if bottom else 0]
        w.change_property(self.A["_NET_WM_STRUT_PARTIAL"], Xatom.CARDINAL, 32, partial)
        self.d.flush()
