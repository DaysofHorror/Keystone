"""The Gridwork grid: draws cells, headers, selection and charts; handles the mouse."""
import math

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
from gi.repository import Gdk, GLib, Gtk, Pango, PangoCairo  # noqa: E402

import charts  # noqa: E402
from formula import XLError, references  # noqa: E402
from refs import MAX_COLS, MAX_ROWS, col_name  # noqa: E402

# Keystone dark theme
BG = (0.082, 0.090, 0.118)
GRIDLINE = (1, 1, 1, 0.07)
HEADER_BG = (0.063, 0.071, 0.094)
HEADER_FG = (0.62, 0.64, 0.69)
HEADER_ACTIVE = (0.95, 0.65, 0.26, 0.20)
HEADER_ACTIVE_FG = (0.98, 0.78, 0.50)
TEXT = (0.91, 0.91, 0.90)
ACCENT = (0.949, 0.647, 0.255)
REF_COLOURS = [(0.31, 0.64, 0.88), (0.34, 0.67, 0.35), (0.69, 0.51, 0.94), (0.90, 0.33, 0.29),
               (0.22, 0.77, 0.81), (0.83, 0.65, 0.17)]
BASE_FONT = "Inter"
BASE_SIZE = 10.5


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def luminance(rgb):
    return 0.2126 * rgb[0] + 0.7152 * rgb[1] + 0.0722 * rgb[2]


class Grid(Gtk.DrawingArea):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.set_can_focus(True)
        self.add_events(Gdk.EventMask.BUTTON_PRESS_MASK | Gdk.EventMask.BUTTON_RELEASE_MASK |
                        Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.SCROLL_MASK |
                        Gdk.EventMask.SMOOTH_SCROLL_MASK | Gdk.EventMask.KEY_PRESS_MASK)
        self.connect("draw", self.on_draw)
        self.connect("button-press-event", self.on_press)
        self.connect("button-release-event", self.on_release)
        self.connect("motion-notify-event", self.on_motion)
        self.connect("scroll-event", self.on_scroll)
        self.zoom = 1.0
        self.top = 0
        self.left = 0
        self.anchor = (0, 0)
        self.cursor = (0, 0)
        self.drag = None
        self.cols = []
        self.rows = []
        self.show_gridlines = True
        self.copy_range = None
        self.selected_chart = None
        self.smooth = 0.0
        self.font_cache = {}

    # ----------------------------------------------------------- geometry
    @property
    def sheet(self):
        return self.app.sheet

    @property
    def book(self):
        return self.app.book

    def hw(self):
        return int(48 * self.zoom)

    def hh(self):
        return int(24 * self.zoom)

    def cw(self, c):
        return int(self.sheet.col_width(c) * self.zoom)

    def rh(self, r):
        return int(self.sheet.row_height(r) * self.zoom)

    def layout_lines(self):
        """Work out which columns and rows are visible and where."""
        w, h = self.get_allocated_width(), self.get_allocated_height()
        fr, fc = self.sheet.freeze
        cols, x = [], self.hw()
        for c in range(fc):
            cols.append((c, x, self.cw(c)))
            x += self.cw(c)
        c = max(self.left, fc)
        while x < w and c < MAX_COLS:
            cols.append((c, x, self.cw(c)))
            x += self.cw(c)
            c += 1
        rows, y = [], self.hh()
        for r in range(fr):
            rows.append((r, y, self.rh(r)))
            y += self.rh(r)
        r = max(self.top, fr)
        while y < h and r < MAX_ROWS:
            hgt = self.rh(r)
            rows.append((r, y, hgt))
            y += hgt
            r += 1
        self.cols, self.rows = cols, rows
        self.frozen_x = self.hw() + sum(self.cw(c) for c in range(fc))
        self.frozen_y = self.hh() + sum(self.rh(r) for r in range(fr))

    def col_at(self, x):
        for c, cx, w in self.cols:
            if cx <= x < cx + w:
                return c
        if self.cols and x >= self.cols[-1][1]:
            return self.cols[-1][0]
        return self.cols[0][0] if self.cols else 0

    def row_at(self, y):
        for r, ry, h in self.rows:
            if h and ry <= y < ry + h:
                return r
        if self.rows and y >= self.rows[-1][1]:
            return self.rows[-1][0]
        return self.rows[0][0] if self.rows else 0

    def col_x(self, c):
        for cc, x, w in self.cols:
            if cc == c:
                return x, w
        return None

    def row_y(self, r):
        for rr, y, h in self.rows:
            if rr == r:
                return y, h
        return None

    def cell_rect(self, r, c):
        cx, ry = self.col_x(c), self.row_y(r)
        if cx is None or ry is None:
            return None
        return cx[0], ry[0], cx[1], ry[1]

    def sheet_offset(self):
        """Pixel position (unzoomed) of the visible top-left, for charts."""
        fr, fc = self.sheet.freeze
        x = sum(self.sheet.col_width(c) for c in range(fc, max(self.left, fc)))
        y = sum(self.sheet.row_height(r) for r in range(fr, max(self.top, fr)))
        return x, y

    def selection(self):
        (ar, ac), (cr, cc) = self.anchor, self.cursor
        return min(ar, cr), min(ac, cc), max(ar, cr), max(ac, cc)

    def visible_rows(self):
        return max(1, len(self.rows) - 1 - self.sheet.freeze[0])

    def visible_cols(self):
        return max(1, len(self.cols) - 1 - self.sheet.freeze[1])

    def ensure_visible(self, r, c):
        fr, fc = self.sheet.freeze
        self.layout_lines()
        if r >= fr:
            if r < self.top:
                self.top = r
            else:
                last = self.rows[-2][0] if len(self.rows) > 1 else self.top
                if r > last:
                    self.top += r - last
        if c >= fc:
            if c < self.left:
                self.left = c
            else:
                last = self.cols[-2][0] if len(self.cols) > 1 else self.left
                if c > last:
                    self.left += c - last
        self.top = max(self.top, 0)
        self.left = max(self.left, 0)
        self.app.sync_scrollbars()

    # ------------------------------------------------------------ fonts
    def font_for(self, style):
        st = style or {}
        key = (st.get("font", BASE_FONT), st.get("size", 11), st.get("bold"), st.get("italic"),
               self.zoom)
        fd = self.font_cache.get(key)
        if fd is None:
            fd = Pango.FontDescription.from_string(f"{key[0]}, DejaVu Sans")
            fd.set_absolute_size(key[1] * 1.3 * self.zoom * Pango.SCALE)
            if key[2]:
                fd.set_weight(Pango.Weight.BOLD)
            if key[3]:
                fd.set_style(Pango.Style.ITALIC)
            self.font_cache[key] = fd
        return fd

    def text_layout(self, cr, text, style):
        layout = PangoCairo.create_layout(cr)
        layout.set_font_description(self.font_for(style))
        st = style or {}
        if st.get("underline") or st.get("strike"):
            attrs = Pango.AttrList()
            if st.get("underline"):
                attrs.insert(Pango.attr_underline_new(Pango.Underline.SINGLE))
            if st.get("strike"):
                attrs.insert(Pango.attr_strikethrough_new(True))
            layout.set_attributes(attrs)
        layout.set_text(text, -1)
        return layout

    def measure(self, text, style):
        surf = getattr(self, "_measure_cr", None)
        if surf is None:
            import cairo
            self._measure_surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, 4, 4)
            self._measure_cr = cairo.Context(self._measure_surface)
        lay = self.text_layout(self._measure_cr, text, style)
        return lay.get_pixel_size()

    # ------------------------------------------------------------ drawing
    def on_draw(self, widget, cr):
        self.layout_lines()
        w, h = widget.get_allocated_width(), widget.get_allocated_height()
        cr.set_source_rgb(*BG)
        cr.paint()
        sheet, book, name = self.sheet, self.book, self.app.sheet.name
        cells = sheet.cells

        # fills
        for r, y, rh in self.rows:
            if not rh:
                continue
            for c, x, cw in self.cols:
                cell = cells.get((r, c))
                if cell and cell.style and cell.style.get("fill"):
                    cr.set_source_rgb(*hexrgb(cell.style["fill"]))
                    cr.rectangle(x, y, cw, rh)
                    cr.fill()

        # gridlines
        if self.show_gridlines:
            cr.set_source_rgba(*GRIDLINE)
            cr.set_line_width(1)
            for c, x, cw in self.cols:
                cr.move_to(x + cw - 0.5, self.hh())
                cr.line_to(x + cw - 0.5, h)
            for r, y, rh in self.rows:
                if rh:
                    cr.move_to(self.hw(), y + rh - 0.5)
                    cr.line_to(w, y + rh - 0.5)
            cr.stroke()

        # text
        col_index = {c: i for i, (c, _x, _w) in enumerate(self.cols)}
        for r, y, rh in self.rows:
            if not rh:
                continue
            for i, (c, x, cw) in enumerate(self.cols):
                cell = cells.get((r, c))
                if cell is None or (cell.formula is None and cell.value is None):
                    continue
                text, colour = book.display(name, r, c)
                if not text:
                    continue
                v = book.value(name, r, c)
                st = cell.style or {}
                is_num = isinstance(v, (int, float)) and not isinstance(v, bool)
                align = st.get("align") or ("right" if is_num else
                                            "center" if isinstance(v, (bool, XLError)) else "left")
                layout = self.text_layout(cr, text, st)
                if st.get("wrap"):
                    layout.set_width(int((cw - 8) * Pango.SCALE))
                    layout.set_wrap(Pango.WrapMode.WORD_CHAR)
                    layout.set_alignment({"left": Pango.Alignment.LEFT,
                                          "center": Pango.Alignment.CENTER,
                                          "right": Pango.Alignment.RIGHT}[align])
                tw, th = layout.get_pixel_size()
                # clip: numbers stay in their cell; text may spill into empty neighbours
                clip_x, clip_w = x, cw
                if not is_num and not st.get("wrap") and tw > cw - 8:
                    if align == "left":
                        j = i + 1
                        while j < len(self.cols) and clip_x + clip_w < x + tw + 8:
                            nc = self.cols[j][0]
                            ncell = cells.get((r, nc))
                            if ncell and (ncell.formula or ncell.value is not None):
                                break
                            clip_w += self.cols[j][2]
                            j += 1
                    elif align == "right":
                        j = i - 1
                        while j >= 0 and tw + 8 > clip_w:
                            nc = self.cols[j][0]
                            ncell = cells.get((r, nc))
                            if ncell and (ncell.formula or ncell.value is not None):
                                break
                            clip_x -= self.cols[j][2]
                            clip_w += self.cols[j][2]
                            j -= 1
                if is_num and tw > cw - 6 and not st.get("wrap"):
                    layout = self.text_layout(cr, "#" * max(1, int(cw / (7 * self.zoom))), st)
                    tw, th = layout.get_pixel_size()
                if align == "left" or st.get("wrap"):
                    tx = x + 5
                elif align == "center":
                    tx = x + (cw - tw) / 2
                else:
                    tx = x + cw - tw - 5
                valign = st.get("valign", "center")
                if valign == "top":
                    ty = y + 2
                elif valign == "center":
                    ty = y + (rh - th) / 2
                else:
                    ty = y + rh - th - 2
                if colour:
                    fg = hexrgb(colour)
                elif st.get("color"):
                    fg = hexrgb(st["color"])
                elif st.get("fill"):
                    fg = (0.08, 0.08, 0.1) if luminance(hexrgb(st["fill"])) > 0.55 else TEXT
                elif isinstance(v, XLError):
                    fg = (0.95, 0.45, 0.42)
                else:
                    fg = TEXT
                cr.save()
                cr.rectangle(clip_x, y, clip_w, rh)
                cr.clip()
                cr.set_source_rgb(*fg)
                cr.move_to(tx, ty)
                PangoCairo.show_layout(cr, layout)
                cr.restore()

        # borders
        for r, y, rh in self.rows:
            for c, x, cw in self.cols:
                cell = cells.get((r, c))
                if not cell or not cell.style or not cell.style.get("border"):
                    continue
                cr.set_source_rgb(*TEXT)
                for side, kind in cell.style["border"].items():
                    cr.set_line_width(2.4 if kind == "thick" else 1)
                    off = 0.5 if kind != "thick" else 1
                    if side == "top":
                        cr.move_to(x, y + off)
                        cr.line_to(x + cw, y + off)
                    elif side == "bottom":
                        cr.move_to(x, y + rh - off)
                        cr.line_to(x + cw, y + rh - off)
                    elif side == "left":
                        cr.move_to(x + off, y)
                        cr.line_to(x + off, y + rh)
                    else:
                        cr.move_to(x + cw - off, y)
                        cr.line_to(x + cw - off, y + rh)
                    cr.stroke()

        # filter buttons
        flt = sheet.filter
        if flt:
            fr1, fc1, _fr2, fc2 = flt["range"]
            ry = self.row_y(fr1)
            if ry:
                for c in range(fc1, fc2 + 1):
                    cx = self.col_x(c)
                    if not cx:
                        continue
                    bx, by, bs = cx[0] + cx[1] - 18 * self.zoom, ry[0] + 3, 15 * self.zoom
                    active = flt["keep"].get(c) is not None
                    cr.set_source_rgba(*(ACCENT if active else (0.3, 0.33, 0.4)), 0.95)
                    cr.rectangle(bx, by, bs, bs)
                    cr.fill()
                    cr.set_source_rgb(0.08, 0.08, 0.1)
                    cr.move_to(bx + bs * 0.25, by + bs * 0.38)
                    cr.line_to(bx + bs * 0.75, by + bs * 0.38)
                    cr.line_to(bx + bs * 0.5, by + bs * 0.68)
                    cr.close_path()
                    cr.fill()

        # formula reference colours while editing
        if self.app.editing and self.app.edit_text().startswith("="):
            for k, (rsheet, r1, c1, r2, c2) in enumerate(references(self.app.edit_text())):
                if rsheet and rsheet != name:
                    continue
                self.outline(cr, r1, c1, r2, c2, REF_COLOURS[k % len(REF_COLOURS)], 2, fill=0.10)

        # copy marquee
        if self.copy_range and self.copy_range[0] == name:
            cr.set_dash([5, 3])
            self.outline(cr, *self.copy_range[1:], ACCENT, 2)
            cr.set_dash([])

        # selection
        r1, c1, r2, c2 = self.selection()
        if not self.selected_chart:
            self.outline(cr, r1, c1, r2, c2, ACCENT, 2, fill=0.10 if (r1, c1) != (r2, c2) else 0,
                         handle=True, active=self.cursor)

        # charts
        self.draw_charts(cr)

        # headers
        self.draw_headers(cr, w, h, r1, c1, r2, c2)

        # freeze lines
        fr, fc = sheet.freeze
        cr.set_source_rgba(*ACCENT, 0.6)
        cr.set_line_width(1.5)
        if fr:
            cr.move_to(0, self.frozen_y)
            cr.line_to(w, self.frozen_y)
            cr.stroke()
        if fc:
            cr.move_to(self.frozen_x, 0)
            cr.line_to(self.frozen_x, h)
            cr.stroke()

        # fill drag preview
        if self.drag and self.drag["mode"] == "fill" and self.drag.get("dest"):
            cr.set_dash([4, 3])
            self.outline(cr, *self.drag["dest"], (0.8, 0.8, 0.8), 1.5)
            cr.set_dash([])

    def span_rect(self, r1, c1, r2, c2):
        xs = [(x, w) for c, x, w in self.cols if c1 <= c <= c2]
        ys = [(y, h) for r, y, h in self.rows if r1 <= r <= r2 and h]
        if not xs or not ys:
            return None
        x0, y0 = xs[0][0], ys[0][0]
        x1 = xs[-1][0] + xs[-1][1]
        y1 = ys[-1][0] + ys[-1][1]
        return x0, y0, x1 - x0, y1 - y0

    def outline(self, cr, r1, c1, r2, c2, colour, width, fill=0.0, handle=False, active=None):
        rect = self.span_rect(r1, c1, min(r2, r1 + 2000), min(c2, c1 + 500))
        if not rect:
            return
        x, y, w, h = rect
        if fill:
            cr.set_source_rgba(*colour[:3], fill)
            cr.rectangle(x, y, w, h)
            cr.fill()
            if active:
                ar = self.cell_rect(*active)
                if ar:
                    cr.set_source_rgb(*BG)
                    cr.rectangle(*ar)
                    cr.fill()
                    # redraw the active cell's text over the cleared box
                    self.redraw_cell(cr, *active, ar)
        cr.set_source_rgba(*colour[:3], 1)
        cr.set_line_width(width)
        cr.rectangle(x + 0.5, y + 0.5, w - 1, h - 1)
        cr.stroke()
        if handle:
            s = 7
            cr.set_source_rgb(*colour[:3])
            cr.rectangle(x + w - s / 2 - 1, y + h - s / 2 - 1, s, s)
            cr.fill()
            cr.set_source_rgb(*BG)
            cr.set_line_width(1)
            cr.rectangle(x + w - s / 2 - 1, y + h - s / 2 - 1, s, s)
            cr.stroke()

    def redraw_cell(self, cr, r, c, rect):
        cell = self.sheet.cells.get((r, c))
        x, y, w, h = rect
        if cell and cell.style and cell.style.get("fill"):
            cr.set_source_rgb(*hexrgb(cell.style["fill"]))
            cr.rectangle(x, y, w, h)
            cr.fill()
        if not cell:
            return
        text, colour = self.book.display(self.sheet.name, r, c)
        if not text:
            return
        st = cell.style or {}
        v = self.book.value(self.sheet.name, r, c)
        is_num = isinstance(v, (int, float)) and not isinstance(v, bool)
        layout = self.text_layout(cr, text, st)
        tw, th = layout.get_pixel_size()
        align = st.get("align") or ("right" if is_num else "left")
        tx = x + 5 if align == "left" else (x + (w - tw) / 2 if align == "center"
                                            else x + w - tw - 5)
        cr.save()
        cr.rectangle(x, y, w, h)
        cr.clip()
        fg = hexrgb(colour) if colour else (hexrgb(st["color"]) if st.get("color") else
                                            ((0.08, 0.08, 0.1) if st.get("fill") and
                                             luminance(hexrgb(st["fill"])) > 0.55 else TEXT))
        cr.set_source_rgb(*fg)
        cr.move_to(tx, y + (h - th) / 2)
        PangoCairo.show_layout(cr, layout)
        cr.restore()

    def draw_headers(self, cr, w, h, r1, c1, r2, c2):
        hw, hh = self.hw(), self.hh()
        cr.set_source_rgb(*HEADER_BG)
        cr.rectangle(0, 0, w, hh)
        cr.rectangle(0, 0, hw, h)
        cr.fill()
        small = Pango.FontDescription.from_string(f"{BASE_FONT}, DejaVu Sans")
        small.set_absolute_size(11 * self.zoom * Pango.SCALE)
        for c, x, cw in self.cols:
            active = c1 <= c <= c2
            if active:
                cr.set_source_rgba(*HEADER_ACTIVE)
                cr.rectangle(x, 0, cw, hh)
                cr.fill()
                cr.set_source_rgb(*ACCENT)
                cr.rectangle(x, hh - 2, cw, 2)
                cr.fill()
            layout = PangoCairo.create_layout(cr)
            layout.set_font_description(small)
            layout.set_text(col_name(c), -1)
            tw, th = layout.get_pixel_size()
            cr.set_source_rgb(*(HEADER_ACTIVE_FG if active else HEADER_FG))
            cr.move_to(x + (cw - tw) / 2, (hh - th) / 2)
            PangoCairo.show_layout(cr, layout)
            cr.set_source_rgba(1, 1, 1, 0.07)
            cr.rectangle(x + cw - 1, 4, 1, hh - 8)
            cr.fill()
        for r, y, rh in self.rows:
            if not rh:
                continue
            active = r1 <= r <= r2
            if active:
                cr.set_source_rgba(*HEADER_ACTIVE)
                cr.rectangle(0, y, hw, rh)
                cr.fill()
                cr.set_source_rgb(*ACCENT)
                cr.rectangle(hw - 2, y, 2, rh)
                cr.fill()
            layout = PangoCairo.create_layout(cr)
            layout.set_font_description(small)
            layout.set_text(str(r + 1), -1)
            tw, th = layout.get_pixel_size()
            cr.set_source_rgb(*(HEADER_ACTIVE_FG if active else HEADER_FG))
            cr.move_to(hw - tw - 8, y + (rh - th) / 2)
            PangoCairo.show_layout(cr, layout)
            cr.set_source_rgba(1, 1, 1, 0.05)
            cr.rectangle(4, y + rh - 1, hw - 8, 1)
            cr.fill()
        # corner (select all)
        cr.set_source_rgb(*HEADER_BG)
        cr.rectangle(0, 0, hw, hh)
        cr.fill()
        cr.set_source_rgba(*HEADER_FG, 0.6)
        cr.move_to(hw - 6, hh - 6)
        cr.line_to(hw - 6, 6)
        cr.line_to(hw - 16, hh - 6)
        cr.close_path()
        cr.fill()

    # ------------------------------------------------------------ charts
    def chart_rect(self, ch):
        ox, oy = self.sheet_offset()
        x = self.hw() + (ch["x"] - ox) * self.zoom
        y = self.hh() + (ch["y"] - oy) * self.zoom
        return x, y, ch["w"] * self.zoom, ch["h"] * self.zoom

    def draw_charts(self, cr):
        def text(c, x, y, s, size, rgba, align, bold):
            lay = PangoCairo.create_layout(c)
            fd = Pango.FontDescription.from_string(f"{BASE_FONT}, DejaVu Sans")
            fd.set_absolute_size(size * Pango.SCALE)
            if bold:
                fd.set_weight(Pango.Weight.SEMIBOLD)
            lay.set_font_description(fd)
            lay.set_text(s, -1)
            tw, _th = lay.get_pixel_size()
            x0 = x - tw / 2 if align == "center" else (x - tw if align == "right" else x)
            c.set_source_rgba(*rgba)
            c.move_to(x0, y)
            PangoCairo.show_layout(c, lay)

        def measure(c, s, size):
            lay = PangoCairo.create_layout(c)
            fd = Pango.FontDescription.from_string(f"{BASE_FONT}, DejaVu Sans")
            fd.set_absolute_size(size * Pango.SCALE)
            lay.set_font_description(fd)
            lay.set_text(s, -1)
            return lay.get_pixel_size()[0]

        for ch in self.sheet.charts:
            x, y, w, h = self.chart_rect(ch)
            cats, series = self.book.chart_data(self.sheet.name, ch)
            cr.save()
            # soft shadow
            cr.set_source_rgba(0, 0, 0, 0.35)
            cr.rectangle(x + 4, y + 6, w, h)
            cr.fill()
            cr.translate(x, y)
            cr.scale(self.zoom, self.zoom)
            charts.draw_chart(cr, ch["w"], ch["h"], ch["type"], ch.get("title", ""), cats,
                              series, text, measure, legend=ch.get("legend", True))
            cr.restore()
            if self.selected_chart is ch:
                cr.set_source_rgb(*ACCENT)
                cr.set_line_width(2)
                cr.rectangle(x - 1, y - 1, w + 2, h + 2)
                cr.stroke()
                for hx, hy in ((x, y), (x + w, y), (x, y + h), (x + w, y + h)):
                    cr.rectangle(hx - 5, hy - 5, 10, 10)
                    cr.fill()

    def chart_at(self, x, y):
        for ch in reversed(self.sheet.charts):
            cx, cy, cw, chh = self.chart_rect(ch)
            if cx - 6 <= x <= cx + cw + 6 and cy - 6 <= y <= cy + chh + 6:
                corner = abs(x - (cx + cw)) < 12 and abs(y - (cy + chh)) < 12
                return ch, corner
        return None, False

    # ------------------------------------------------------------ mouse
    def header_border(self, x, y):
        """Is the pointer on a column/row border in the headers? -> ('col', c) / ('row', r)."""
        if y < self.hh() and x > self.hw():
            for c, cx, cw in self.cols:
                if abs(x - (cx + cw)) <= 4:
                    return ("col", c)
        if x < self.hw() and y > self.hh():
            for r, ry, rh in self.rows:
                if rh and abs(y - (ry + rh)) <= 3:
                    return ("row", r)
        return None

    def on_fill_handle(self, x, y):
        rect = self.span_rect(*self.selection())
        if not rect:
            return False
        rx, ry, rw, rh = rect
        return abs(x - (rx + rw)) <= 6 and abs(y - (ry + rh)) <= 6

    def on_press(self, widget, ev):
        self.grab_focus()
        x, y = ev.x, ev.y
        shift = bool(ev.state & Gdk.ModifierType.SHIFT_MASK)
        double = ev.type == Gdk.EventType._2BUTTON_PRESS
        if ev.button == 3:
            ch, _ = self.chart_at(x, y)
            if ch:
                self.selected_chart = ch
                self.queue_draw()
                self.app.chart_menu(ev, ch)
                return True
            if x > self.hw() and y > self.hh():
                r, c = self.row_at(y), self.col_at(x)
                r1, c1, r2, c2 = self.selection()
                if not (r1 <= r <= r2 and c1 <= c <= c2):
                    self.anchor = self.cursor = (r, c)
                    self.app.selection_changed()
            self.app.context_menu(ev)
            return True
        if ev.button != 1:
            return False

        # charts first
        ch, corner = self.chart_at(x, y)
        if ch and not (self.app.editing and self.app.point_mode()):
            self.app.commit_edit()
            self.selected_chart = ch
            if double:
                self.app.chart_settings(ch)
                return True
            self.drag = {"mode": "chart-resize" if corner else "chart-move", "chart": ch,
                         "sx": x, "sy": y, "orig": (ch["x"], ch["y"], ch["w"], ch["h"])}
            self.queue_draw()
            return True
        if self.selected_chart:
            self.selected_chart = None
            self.queue_draw()

        # header borders: resize / autofit
        border = self.header_border(x, y)
        if border:
            kind, idx = border
            if double:
                self.app.autofit(kind, idx)
                return True
            size = self.sheet.col_width(idx) if kind == "col" else self.sheet.row_height(idx)
            self.drag = {"mode": "resize-" + kind, "idx": idx, "start": x if kind == "col" else y,
                         "size": size}
            return True

        # corner: select all
        if x < self.hw() and y < self.hh():
            self.app.commit_edit()
            br, bc = self.sheet.bounds()
            self.anchor, self.cursor = (0, 0), (max(br, 0), max(bc, 0))
            self.app.selection_changed()
            return True

        # column / row headers
        if y < self.hh():
            self.app.commit_edit()
            c = self.col_at(x)
            if shift:
                self.anchor = (0, self.anchor[1])
            else:
                self.anchor = (0, c)
            self.cursor = (MAX_ROWS - 1, c)
            self.drag = {"mode": "select-cols"}
            self.app.selection_changed(keep_cursor_cell=(self.top, c))
            return True
        if x < self.hw():
            self.app.commit_edit()
            r = self.row_at(y)
            if shift:
                self.anchor = (self.anchor[0], 0)
            else:
                self.anchor = (r, 0)
            self.cursor = (r, MAX_COLS - 1)
            self.drag = {"mode": "select-rows"}
            self.app.selection_changed(keep_cursor_cell=(r, self.left))
            return True

        r, c = self.row_at(y), self.col_at(x)

        # filter dropdown
        flt = self.sheet.filter
        if flt and r == flt["range"][0] and flt["range"][1] <= c <= flt["range"][3]:
            cx = self.col_x(c)
            if cx and x >= cx[0] + cx[1] - 20 * self.zoom:
                self.app.filter_popup(c, cx[0], self.row_y(r)[0])
                return True

        # pointing at cells while typing a formula
        if self.app.editing and self.app.point_mode():
            self.app.insert_reference(r, c, r, c)
            self.drag = {"mode": "point", "start": (r, c)}
            return True

        if self.on_fill_handle(x, y) and not double:
            self.app.commit_edit()
            self.drag = {"mode": "fill", "src": self.selection(), "dest": None}
            return True

        self.app.commit_edit()
        if double:
            self.anchor = self.cursor = (r, c)
            self.app.selection_changed()
            self.app.start_edit(mode="edit")
            return True
        if shift:
            self.cursor = (r, c)
        else:
            self.anchor = self.cursor = (r, c)
        self.drag = {"mode": "select"}
        self.app.selection_changed()
        return True

    def on_motion(self, widget, ev):
        x, y = ev.x, ev.y
        win = self.get_window()
        d = self.drag
        if d is None:
            cursor = None
            if self.header_border(x, y):
                kind = self.header_border(x, y)[0]
                cursor = "col-resize" if kind == "col" else "row-resize"
            elif self.on_fill_handle(x, y):
                cursor = "crosshair"
            else:
                ch, corner = self.chart_at(x, y)
                if ch:
                    cursor = "se-resize" if corner else "move"
            win.set_cursor(Gdk.Cursor.new_from_name(self.get_display(), cursor)
                           if cursor else None)
            return False
        mode = d["mode"]
        if mode in ("select", "select-cols", "select-rows", "point", "fill"):
            self.autoscroll(x, y)
        if mode == "select":
            self.cursor = (self.row_at(y), self.col_at(x))
            self.app.selection_changed()
        elif mode == "select-cols":
            self.cursor = (MAX_ROWS - 1, self.col_at(x))
            self.app.selection_changed()
        elif mode == "select-rows":
            self.cursor = (self.row_at(y), MAX_COLS - 1)
            self.app.selection_changed()
        elif mode == "point":
            r0, c0 = d["start"]
            r, c = self.row_at(y), self.col_at(x)
            self.app.insert_reference(min(r0, r), min(c0, c), max(r0, r), max(c0, c))
        elif mode == "fill":
            r1, c1, r2, c2 = d["src"]
            r, c = self.row_at(y), self.col_at(x)
            dr = max(r - r2, r1 - r, 0)
            dc = max(c - c2, c1 - c, 0)
            if dr == 0 and dc == 0:
                d["dest"] = None
            elif dr >= dc:
                d["dest"] = (min(r1, r), c1, max(r2, r), c2)
            else:
                d["dest"] = (r1, min(c1, c), r2, max(c2, c))
            self.queue_draw()
        elif mode == "resize-col":
            new = max(12, int(d["size"] + (x - d["start"]) / self.zoom))
            self.sheet.col_widths[d["idx"]] = new
            self.queue_draw()
        elif mode == "resize-row":
            new = max(8, int(d["size"] + (y - d["start"]) / self.zoom))
            self.sheet.row_heights[d["idx"]] = new
            self.queue_draw()
        elif mode == "chart-move":
            ch = d["chart"]
            ch["x"] = max(0, d["orig"][0] + (x - d["sx"]) / self.zoom)
            ch["y"] = max(0, d["orig"][1] + (y - d["sy"]) / self.zoom)
            self.queue_draw()
        elif mode == "chart-resize":
            ch = d["chart"]
            ch["w"] = max(220, d["orig"][2] + (x - d["sx"]) / self.zoom)
            ch["h"] = max(160, d["orig"][3] + (y - d["sy"]) / self.zoom)
            self.queue_draw()
        return True

    def autoscroll(self, x, y):
        w, h = self.get_allocated_width(), self.get_allocated_height()
        moved = False
        if y > h - 8:
            self.top += 1
            moved = True
        elif y < self.frozen_y + 4 and self.top > self.sheet.freeze[0]:
            self.top -= 1
            moved = True
        if x > w - 8:
            self.left += 1
            moved = True
        elif x < self.frozen_x + 4 and self.left > self.sheet.freeze[1]:
            self.left -= 1
            moved = True
        if moved:
            self.app.sync_scrollbars()

    def on_release(self, widget, ev):
        d, self.drag = self.drag, None
        if not d:
            return False
        mode = d["mode"]
        if mode == "fill" and d.get("dest"):
            self.app.do_fill(d["src"], d["dest"])
        elif mode in ("resize-col", "resize-row", "chart-move", "chart-resize"):
            self.book.dirty = True
            self.app.update_title()
        self.queue_draw()
        return True

    def on_scroll(self, widget, ev):
        ctrl = bool(ev.state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(ev.state & Gdk.ModifierType.SHIFT_MASK)
        dy = 0.0
        dx = 0.0
        if ev.direction == Gdk.ScrollDirection.UP:
            dy = -1
        elif ev.direction == Gdk.ScrollDirection.DOWN:
            dy = 1
        elif ev.direction == Gdk.ScrollDirection.LEFT:
            dx = -1
        elif ev.direction == Gdk.ScrollDirection.RIGHT:
            dx = 1
        elif ev.direction == Gdk.ScrollDirection.SMOOTH:
            ok, sdx, sdy = ev.get_scroll_deltas()
            dx, dy = sdx, sdy
        if ctrl:
            if dy:
                self.app.set_zoom(self.zoom * (0.9 if dy > 0 else 1.1))
            return True
        if shift and dy and not dx:
            dx, dy = dy, 0
        self.smooth += dy * 3
        steps = int(self.smooth)
        self.smooth -= steps
        self.top = max(self.sheet.freeze[0], self.top + steps)
        if dx:
            self.left = max(self.sheet.freeze[1], self.left + (1 if dx > 0 else -1))
        self.app.sync_scrollbars()
        return True
