"""Pagework's page: a GtkTextView drawn as a white sheet of paper, with Word-style
formatting stored as text tags.

Character tags:  bold italic underline strike sup sub  font:NAME size:PT fg:#hex bg:#hex
Paragraph tags:  style:NAME align:X list:bullet|number indent:N spacing:X pagebreak
"""
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
gi.require_version("GdkPixbuf", "2.0")
gi.require_version("Pango", "1.0")
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk, Pango  # noqa: E402

from model import (DEFAULT_FONT, DEFAULT_SIZE, INDENT_MM, STYLES, merge_runs,  # noqa: E402
                   new_doc, new_para, new_run, page_mm)

PX_PER_MM = 96 / 25.4
PX_PER_PT = 96 / 72
BOOL_TAGS = ("bold", "italic", "underline", "strike", "sup", "sub")
VALUE_PREFIXES = ("font:", "size:", "fg:", "bg:")
PARA_PREFIXES = ("style:", "align:", "list:", "indent:", "spacing:", "pi:")
PAGEBREAK_TEXT = "Page break"
OBJ = "￼"
GAP = 28          # grey space above the first page


def is_char_tag(name):
    return name in BOOL_TAGS or name.startswith(VALUE_PREFIXES)


def is_para_tag(name):
    return name == "pagebreak" or name.startswith(PARA_PREFIXES)


class Editor(Gtk.TextView):
    def __init__(self, on_change=None, on_cursor=None):
        super().__init__()
        self.buf = self.get_buffer()
        self.table = self.buf.get_tag_table()
        self.on_change = on_change or (lambda: None)
        self.on_cursor = on_cursor or (lambda: None)
        self.doc_page = new_doc()["page"]
        self.zoom = 1.0
        self.typing = set()          # character tags for the next typed text
        self.images = {}             # id(pixbuf) -> {"data", "w", "h"}
        self.undo_stack, self.redo_stack = [], []
        self.last_snap = 0.0
        self.restoring = False
        self.pending_para = None
        self.numbers = {}            # line -> number for numbered lists
        self.show_pagebreaks = True
        self.clip = None

        self.set_wrap_mode(Gtk.WrapMode.WORD_CHAR)
        self.set_pixels_below_lines(0)
        self.get_style_context().add_class("page")

        self.zoom_tag = None
        self.base_left = 0
        # styles first (lowest priority), so direct formatting wins
        for name, st in STYLES.items():
            self.table.add(self.make_style_tag(name, st))
        for a in ("left", "center", "right", "justify"):
            self.tag("align:" + a)
        self.tag("pagebreak")
        zt = Gtk.TextTag(name="zoom")
        self.table.add(zt)
        self.zoom_tag = zt

        self.buf.connect("insert-text", self.before_insert)
        self.buf.connect_after("insert-text", self.after_insert)
        self.buf.connect("delete-range", self.before_delete)
        self.buf.connect_after("delete-range", self.after_delete)
        self.buf.connect("mark-set", self.on_mark_set)
        self.buf.connect("begin-user-action", self.on_user_action)
        self.buf.connect("changed", lambda *_: self.changed())
        self.connect("key-press-event", self.on_key)
        self.connect("size-allocate", lambda *_: self.update_margins())
        self.connect("copy-clipboard", self.on_copy)
        self.connect("cut-clipboard", self.on_cut)
        self.connect("paste-clipboard", self.on_paste)
        self.update_margins()

    # ------------------------------------------------------------------ tags
    def make_style_tag(self, name, st):
        t = Gtk.TextTag(name="style:" + name)
        t.set_property("size-points", st.get("size", DEFAULT_SIZE))
        if st.get("font"):
            t.set_property("family", st["font"])
        if st.get("b"):
            t.set_property("weight", Pango.Weight.BOLD)
        if st.get("light"):
            t.set_property("weight", Pango.Weight.LIGHT)
        if st.get("i"):
            t.set_property("style", Pango.Style.ITALIC)
        if st.get("fg"):
            t.set_property("foreground", st["fg"])
        return t

    def tag(self, name):
        """Find or create a tag by name."""
        t = self.table.lookup(name)
        if t is not None:
            return t
        t = Gtk.TextTag(name=name)
        z = self.zoom
        if name == "bold":
            t.set_property("weight", Pango.Weight.BOLD)
        elif name == "italic":
            t.set_property("style", Pango.Style.ITALIC)
        elif name == "underline":
            t.set_property("underline", Pango.Underline.SINGLE)
        elif name == "strike":
            t.set_property("strikethrough", True)
        elif name == "sup":
            t.set_property("rise", int(4 * Pango.SCALE * z))
            t.set_property("scale", 0.7)
        elif name == "sub":
            t.set_property("rise", int(-2 * Pango.SCALE * z))
            t.set_property("scale", 0.7)
        elif name.startswith("font:"):
            t.set_property("family", name[5:])
        elif name.startswith("size:"):
            t.set_property("size-points", float(name[5:]))
        elif name.startswith("fg:"):
            t.set_property("foreground", name[3:])
        elif name.startswith("bg:"):
            t.set_property("background", name[3:])
        elif name.startswith("align:"):
            t.set_property("justification", {
                "left": Gtk.Justification.LEFT, "center": Gtk.Justification.CENTER,
                "right": Gtk.Justification.RIGHT, "justify": Gtk.Justification.FILL}[name[6:]])
        elif name == "pagebreak":
            t.set_property("foreground", "#9aa3b2")
            t.set_property("justification", Gtk.Justification.CENTER)
            t.set_property("size-points", 8)
            t.set_property("pixels-above-lines", 6)
            t.set_property("pixels-below-lines", 6)
        self.table.add(t)
        self.apply_geometry(t)
        if self.zoom_tag is not None:
            self.zoom_tag.set_priority(self.table.get_size() - 1)
        return t

    def apply_geometry(self, t):
        """Pixel sizes (indents, spacing) that follow the zoom level."""
        name = t.get_property("name") or ""
        z = self.zoom
        if name.startswith("pi:"):     # combined paragraph-geometry tag: pi:STYLE|LIST|INDENT|SP
            style, lst, indent, sp = name[3:].split("|")
            st = STYLES.get(style, STYLES["Normal"])
            indent = int(indent)
            left = indent * INDENT_MM * PX_PER_MM
            if st.get("quote"):
                left += 10 * PX_PER_MM
            if lst:
                left += 7 * PX_PER_MM
            size = st.get("size", DEFAULT_SIZE)
            extra = (float(sp) - 1.0) * size * PX_PER_PT
            t.set_property("left-margin", int(self.base_left + left * z))
            t.set_property("pixels-above-lines", int(st.get("before", 0) * PX_PER_PT * z))
            t.set_property("pixels-below-lines", int((st.get("after", 8) * PX_PER_PT + extra) * z))
            t.set_property("pixels-inside-wrap", int(extra * z))

    def set_zoom(self, z):
        self.zoom = max(0.5, min(3.0, z))
        self.zoom_tag.set_property("scale", self.zoom)
        self.table.foreach(lambda t: self.apply_geometry(t))
        for name in ("sup", "sub"):
            t = self.table.lookup(name)
            if t is not None:
                t.set_property("rise", int((4 if name == "sup" else -2) * Pango.SCALE * self.zoom))
        self.buf.apply_tag(self.zoom_tag, *self.buf.get_bounds())
        self.update_margins()
        self.queue_draw()

    # --------------------------------------------------------------- geometry
    def page_px(self):
        w, h = page_mm({"page": self.doc_page})
        return w * PX_PER_MM * self.zoom, h * PX_PER_MM * self.zoom

    def margins_px(self):
        t, r, b, l = self.doc_page["margins"]
        return tuple(v * PX_PER_MM * self.zoom for v in (t, r, b, l))

    def page_x(self):
        pw, _ph = self.page_px()
        return max(16, (self.get_allocated_width() - pw) / 2)

    def update_margins(self):
        pw, _ph = self.page_px()
        t, r, b, l = self.margins_px()
        x = self.page_x()
        base = int(x + l)
        self.set_left_margin(base)
        if base != self.base_left:
            self.base_left = base
            self.table.foreach(lambda t: self.apply_geometry(t))
        right = int(self.get_allocated_width() - x - pw + r)
        self.set_right_margin(max(int(r), right))
        self.set_top_margin(int(GAP + t))
        self.set_bottom_margin(int(b + 60))

    def do_draw_layer(self, layer, cr):
        if layer != Gtk.TextViewLayer.BELOW_TEXT:
            return
        # GTK starts y at the top margin here; move it so everything below is in
        # buffer coordinates
        cr.translate(0, -self.get_top_margin())
        x1, y1, x2, y2 = cr.clip_extents()
        off = 0
        pw, ph = self.page_px()
        t, r, b, l = self.margins_px()
        px = self.page_x()
        # grey desk
        cr.set_source_rgb(0.10, 0.11, 0.14)
        cr.rectangle(x1, y1, x2 - x1, y2 - y1)
        cr.fill()
        # how tall the text is, in pages
        end = self.buf.get_end_iter()
        ly, lh = self.get_line_yrange(end)
        tm = self.get_top_margin()
        text_bottom = ly + lh + tm   # line positions here don't include the top margin
        content_h = ph - t - b
        first_top = GAP + t
        pages = max(1, int((text_bottom - first_top + content_h - 1) // content_h)) \
            if content_h > 0 else 1
        self.page_count = pages
        sheet_h = first_top + pages * content_h + b - GAP
        cr.set_source_rgba(0, 0, 0, 0.35)
        cr.rectangle(px + 2, GAP + 3 - off, pw, sheet_h)
        cr.fill()
        cr.set_source_rgb(1, 1, 1)
        cr.rectangle(px, GAP - off, pw, sheet_h)
        cr.fill()
        # where each new page starts (the text keeps flowing, like Word's web view)
        cr.set_line_width(1)
        for n in range(1, pages):
            y = first_top + n * content_h - off
            if y < y1 - 20 or y > y2 + 20:
                continue
            cr.set_source_rgb(0.80, 0.82, 0.86)
            cr.set_dash([4, 4])
            cr.move_to(px, y + 0.5)
            cr.line_to(px + pw, y + 0.5)
            cr.stroke()
            cr.set_dash([])
            cr.set_source_rgb(0.6, 0.63, 0.68)
            cr.select_font_face("Inter")
            cr.set_font_size(10)
            cr.move_to(px + pw + 8, y + 4)
            cr.show_text(f"Page {n + 1}")
        # list bullets and numbers
        self.draw_markers(cr, off - tm, y1, y2)

    def draw_markers(self, cr, off, y1, y2):
        from gi.repository import PangoCairo
        it = self.buf.get_start_iter()
        number = {}
        count = 0
        while True:
            names = [t.get_property("name") for t in it.get_tags()]
            lst = next((n[5:] for n in names if n and n.startswith("list:")), None)
            if lst == "number":
                count += 1
                number[it.get_line()] = count
            elif lst is None:
                count = 0
            if lst:
                rect = self.get_iter_location(it)
                if y1 - 60 <= rect.y - off <= y2 + 60:
                    indent = next((int(n[7:]) for n in names if n and n.startswith("indent:")), 0)
                    text = f"{count}." if lst == "number" else ("•" if indent % 2 == 0 else "◦")
                    layout = self.create_pango_layout(text)
                    layout.set_font_description(self.font_at(it))
                    tw, lh = layout.get_pixel_size()
                    gap = 7 * PX_PER_MM * self.zoom
                    x = rect.x - gap if lst == "bullet" else rect.x - min(gap, tw + 6)
                    if lst == "bullet":
                        x += (gap - tw) / 2 - 2
                    cr.set_source_rgb(0.1, 0.1, 0.1)
                    cr.move_to(x, rect.y - off + max(0, rect.height - lh))
                    PangoCairo.show_layout(cr, layout)
            if not it.forward_line():
                break
        self.numbers = number

    def font_at(self, it):
        """The (plain) font at a position, for drawing bullets and numbers."""
        family, size = DEFAULT_FONT, DEFAULT_SIZE
        style = None
        for t in it.get_tags():
            n = t.get_property("name") or ""
            if n.startswith("style:"):
                style = STYLES.get(n[6:])
            elif n.startswith("font:"):
                family = n[5:]
            elif n.startswith("size:"):
                size = float(n[5:])
        if style and not any((t.get_property("name") or "").startswith("size:")
                             for t in it.get_tags()):
            size = style.get("size", size)
        fd = Pango.FontDescription.from_string(family)
        fd.set_size(int(size * self.zoom * Pango.SCALE))
        return fd

    # ------------------------------------------------------------ formatting
    def char_tags_at(self, it):
        """Character formatting at the cursor: what typing will continue with."""
        probe = it.copy()
        if not probe.starts_line():
            probe.backward_char()
        return {t.get_property("name") for t in probe.get_tags()
                if t.get_property("name") and is_char_tag(t.get_property("name"))}

    def para_tags_at(self, it):
        start = it.copy()
        start.set_line_offset(0)
        names = {t.get_property("name") for t in start.get_tags()
                 if t.get_property("name") and is_para_tag(t.get_property("name"))}
        if not names:
            names = set(self.pending_para or ())
        return names

    def selection_or_word(self):
        b = self.buf
        if b.get_has_selection():
            return b.get_selection_bounds()
        return None

    def set_char(self, group, value):
        """group: a bool tag name (value True/False) or a prefix like 'font:' (value or None)."""
        self.checkpoint()
        rng = self.selection_or_word()

        def names_for(names):
            names = set(names)
            if group in BOOL_TAGS:
                names.discard(group)
                if value:
                    names.add(group)
                    if group == "sup":
                        names.discard("sub")
                    if group == "sub":
                        names.discard("sup")
            else:
                names = {n for n in names if not n.startswith(group)}
                if value is not None:
                    names.add(group + str(value))
            return names
        if rng:
            s, e = rng
            if group in BOOL_TAGS:
                self.buf.remove_tag(self.tag(group), s, e)
                if group in ("sup", "sub"):
                    self.buf.remove_tag(self.tag("sub" if group == "sup" else "sup"), s, e)
                if value:
                    self.buf.apply_tag(self.tag(group), s, e)
            else:
                self.remove_prefixed(group, s, e)
                if value is not None:
                    self.buf.apply_tag(self.tag(group + str(value)), s, e)
            self.changed()
        self.typing = names_for(self.typing)
        self.on_cursor()

    def toggle(self, name):
        cur = self.current_char()
        self.set_char(name, name not in cur)

    def remove_prefixed(self, prefix, s, e):
        doomed = []

        def visit(t):
            n = t.get_property("name")
            if n and n.startswith(prefix):
                doomed.append(t)
        self.table.foreach(visit)
        for t in doomed:
            self.buf.remove_tag(t, s, e)

    def clear_formatting(self):
        self.checkpoint()
        rng = self.selection_or_word()
        if rng:
            s, e = rng
            for n in list(BOOL_TAGS):
                self.buf.remove_tag(self.tag(n), s, e)
            for p in VALUE_PREFIXES:
                self.remove_prefixed(p, s, e)
        self.typing = set()
        self.changed()
        self.on_cursor()

    def current_char(self):
        if self.buf.get_has_selection():
            s, _e = self.buf.get_selection_bounds()
            probe = s.copy()
            return {t.get_property("name") for t in probe.get_tags()
                    if t.get_property("name") and is_char_tag(t.get_property("name"))}
        return set(self.typing)

    def current_para(self):
        return self.para_tags_at(self.buf.get_iter_at_mark(self.buf.get_insert()))

    def para_lines(self):
        b = self.buf
        if b.get_has_selection():
            s, e = b.get_selection_bounds()
        else:
            s = e = b.get_iter_at_mark(b.get_insert())
        first, last = s.get_line(), e.get_line()
        if b.get_has_selection() and e.starts_line() and last > first:
            last -= 1
        return range(first, last + 1)

    def para_props(self, line):
        it = self.buf.get_iter_at_line(line)
        names = self.para_tags_at(it)
        props = {"style": "Normal", "align": "left", "list": None, "indent": 0,
                 "spacing": 1.15, "pagebreak": "pagebreak" in names}
        for n in names:
            for key in ("style", "align", "list", "indent", "spacing"):
                if n.startswith(key + ":"):
                    v = n[len(key) + 1:]
                    props[key] = int(v) if key == "indent" else float(v) if key == "spacing" else v
        return props

    def set_para(self, line, props):
        """Apply paragraph properties to one line (whole line incl. its newline)."""
        s = self.buf.get_iter_at_line(line)
        e = s.copy()
        if not e.ends_line():
            e.forward_to_line_end()
        if not e.is_end():
            e.forward_char()
        for prefix in PARA_PREFIXES:
            self.remove_prefixed(prefix, s, e)
        self.buf.remove_tag(self.tag("pagebreak"), s, e)
        names = self.para_names(props)
        for n in names:
            self.buf.apply_tag(self.tag(n), s, e)
        if s.equal(e) or (line == self.buf.get_line_count() - 1 and s.ends_line()):
            self.pending_para = names

    def para_names(self, props):
        names = {"style:" + props.get("style", "Normal"), "align:" + props.get("align", "left"),
                 "indent:" + str(props.get("indent", 0)),
                 "spacing:" + str(props.get("spacing", 1.15))}
        if props.get("list"):
            names.add("list:" + props["list"])
        if props.get("pagebreak"):
            names.add("pagebreak")
        names.add("pi:{}|{}|{}|{}".format(props.get("style", "Normal"), props.get("list") or "",
                                          props.get("indent", 0), props.get("spacing", 1.15)))
        return names

    def change_paras(self, **kw):
        self.checkpoint()
        for line in self.para_lines():
            p = self.para_props(line)
            if p["pagebreak"]:
                continue
            for k, v in kw.items():
                if callable(v):
                    p[k] = v(p)
                else:
                    p[k] = v
            self.set_para(line, p)
        self.changed()
        self.on_cursor()

    def set_style(self, style):
        self.change_paras(style=style, list=None)

    def set_align(self, align):
        self.change_paras(align=align)

    def set_spacing(self, sp):
        self.change_paras(spacing=sp)

    def toggle_list(self, kind):
        cur = self.para_props(self.para_lines()[0])["list"]
        self.change_paras(list=None if cur == kind else kind,
                          style=lambda p: "Normal" if p["style"].startswith("Heading") or
                          p["style"] in ("Title", "Subtitle") else p["style"])

    def indent(self, delta):
        self.change_paras(indent=lambda p: max(0, min(8, p["indent"] + delta)))

    # ------------------------------------------------------------- insertion
    def insert_image(self, data, w=None, h=None):
        loader = GdkPixbuf.PixbufLoader()
        loader.write(data)
        loader.close()
        pb = loader.get_pixbuf()
        if pb is None:
            raise ValueError("That picture couldn't be read.")
        if w is None:
            pw, _ph = page_mm({"page": self.doc_page})
            t, r, b, l = self.doc_page["margins"]
            maxw = (pw - l - r) * PX_PER_MM
            w, h = pb.get_width(), pb.get_height()
            if w > maxw:
                h, w = int(h * maxw / w), int(maxw)
        self.checkpoint()
        it = self.buf.get_iter_at_mark(self.buf.get_insert())
        if not it.starts_line():
            self.buf.insert(it, "\n")
            it = self.buf.get_iter_at_mark(self.buf.get_insert())
        self.insert_image_at(it, {"data": data, "w": int(w), "h": int(h)}, pb)
        it = self.buf.get_iter_at_mark(self.buf.get_insert())
        if not it.ends_line() or it.is_end():
            self.buf.insert(it, "\n")
        self.changed()

    def insert_image_at(self, it, img, pb=None):
        if pb is None:
            loader = GdkPixbuf.PixbufLoader()
            loader.write(img["data"])
            loader.close()
            pb = loader.get_pixbuf()
        shown = pb.scale_simple(max(1, int(img["w"] * self.zoom)),
                                max(1, int(img["h"] * self.zoom)),
                                GdkPixbuf.InterpType.BILINEAR)
        self.images[id(shown)] = dict(img)
        self.images[id(shown)]["pb"] = shown   # keep the python wrapper alive
        self.buf.insert_pixbuf(it, shown)

    def insert_page_break(self):
        self.checkpoint()
        it = self.buf.get_iter_at_mark(self.buf.get_insert())
        if not it.starts_line():
            self.buf.insert(it, "\n")
            it = self.buf.get_iter_at_mark(self.buf.get_insert())
        line = it.get_line()
        self.restoring = True
        self.buf.insert(it, PAGEBREAK_TEXT + "\n")
        self.restoring = False
        self.set_para(line, {"pagebreak": True, "align": "center"})
        nxt = self.buf.get_iter_at_line(line + 1)
        self.set_para(line + 1, {})
        self.buf.place_cursor(nxt)
        self.changed()

    def insert_text(self, text):
        self.buf.insert_interactive_at_cursor(text, -1, True)

    # -------------------------------------------------------- typing handlers
    def before_insert(self, buf, it, text, length):
        if self.restoring:
            return
        self.insert_start = it.get_offset()
        self.insert_para = self.para_tags_at(it)

    def after_insert(self, buf, it, text, length):
        if self.restoring:
            return
        start = buf.get_iter_at_offset(self.insert_start)
        end = it.copy()
        for n in list(self.char_names_in(start, end)):
            buf.remove_tag(self.tag(n), start, end)
        for n in self.typing:
            buf.apply_tag(self.tag(n), start, end)
        if self.zoom != 1.0:
            buf.apply_tag(self.zoom_tag, start, end)
        # paragraph formatting covers every line the new text touches
        para = self.insert_para or self.para_names({})
        first, last = start.get_line(), end.get_line()
        for line in range(first, last + 1):
            ls = buf.get_iter_at_line(line)
            le = ls.copy()
            if not le.ends_line():
                le.forward_to_line_end()
            if not le.is_end():
                le.forward_char()
            have = {t.get_property("name") for t in ls.get_tags()
                    if t.get_property("name") and is_para_tag(t.get_property("name"))}
            if have != para:
                for n in have - para:
                    buf.remove_tag(self.tag(n), ls, le)
                for n in para:
                    buf.apply_tag(self.tag(n), ls, le)
        # a new line after a page break is a normal paragraph
        if "pagebreak" in para and "\n" in text:
            self.set_para(last, {})
        self.pending_para = None
        if text == " ":
            GLib.idle_add(self.autoformat_list)

    def char_names_in(self, s, e):
        names = set()
        it = s.copy()
        while it.compare(e) < 0:
            for t in it.get_tags():
                n = t.get_property("name")
                if n and is_char_tag(n):
                    names.add(n)
            if not it.forward_to_tag_toggle(None) or it.compare(e) >= 0:
                break
        return names

    def autoformat_list(self):
        """'- ' or '* ' starts a bullet list, '1. ' a numbered one (like Word)."""
        it = self.buf.get_iter_at_mark(self.buf.get_insert())
        ls = it.copy()
        ls.set_line_offset(0)
        before = self.buf.get_text(ls, it, True)
        kind = "bullet" if before in ("- ", "* ") else "number" if before in ("1. ", "1) ") \
            else None
        if kind and not self.para_props(it.get_line())["list"]:
            self.buf.begin_user_action()
            self.buf.delete(ls, it)
            self.buf.end_user_action()
            self.change_paras(list=kind)
        return False

    def before_delete(self, buf, s, e):
        if self.restoring:
            return
        self.delete_line = min(s.get_line(), e.get_line())
        # keep the first paragraph's formatting when two paragraphs join
        self.delete_para = self.para_tags_at(s if s.compare(e) < 0 else e)

    def after_delete(self, buf, s, e):
        if self.restoring:
            return
        line = s.get_line()
        ls = buf.get_iter_at_line(line)
        le = ls.copy()
        if not le.ends_line():
            le.forward_to_line_end()
        if not le.is_end():
            le.forward_char()
        para = getattr(self, "delete_para", None) or self.para_names({})
        if "pagebreak" in para:
            para = self.para_names({})
        have = set()
        it = ls.copy()
        while it.compare(le) < 0:
            for t in it.get_tags():
                n = t.get_property("name")
                if n and is_para_tag(n):
                    have.add(n)
            if not it.forward_to_tag_toggle(None):
                break
        for n in have - para:
            buf.remove_tag(self.tag(n), ls, le)
        for n in para:
            buf.apply_tag(self.tag(n), ls, le)

    def on_mark_set(self, buf, it, mark):
        if mark is buf.get_insert():
            self.typing = self.char_tags_at(it)
            self.on_cursor()

    def on_user_action(self, buf):
        if self.restoring:
            return
        now = time.monotonic()
        if now - self.last_snap > 1.0:
            self.checkpoint()

    def on_key(self, view, ev):
        k = ev.keyval
        state = ev.state & Gtk.accelerator_get_default_mod_mask()
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
        b = self.buf
        it = b.get_iter_at_mark(b.get_insert())
        props = self.para_props(it.get_line())
        if k in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab) and not ctrl and props["list"]:
            self.indent(-1 if (shift or k == Gdk.KEY_ISO_Left_Tab) else 1)
            return True
        if k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter) and not ctrl:
            ls = it.copy()
            ls.set_line_offset(0)
            le = it.copy()
            if not le.ends_line():
                le.forward_to_line_end()
            if props["list"] and b.get_text(ls, le, True).strip() == "" and \
                    not b.get_has_selection():
                # Enter on an empty list item ends the list, like Word
                if props["indent"] > 0:
                    self.indent(-1)
                else:
                    self.change_paras(list=None)
                return True
            if props["style"].startswith("Heading") or props["style"] in ("Title", "Subtitle"):
                if it.ends_line():
                    b.begin_user_action()
                    b.insert_at_cursor("\n")
                    b.end_user_action()
                    self.set_para(b.get_iter_at_mark(b.get_insert()).get_line(),
                                  {"align": props["align"]})
                    self.typing = set()
                    self.changed()
                    return True
        if k == Gdk.KEY_BackSpace and not b.get_has_selection():
            if it.starts_line() and props["list"]:
                self.change_paras(list=None)
                return True
            prev_line = it.get_line() - 1
            if it.starts_line() and prev_line >= 0 and self.para_props(prev_line)["pagebreak"]:
                self.delete_line_at(prev_line)
                return True
        if k == Gdk.KEY_Delete and not b.get_has_selection() and it.ends_line():
            nxt = it.get_line() + 1
            if nxt < b.get_line_count() and self.para_props(nxt)["pagebreak"]:
                self.delete_line_at(nxt)
                return True
        if props["pagebreak"] and not ctrl and Gdk.keyval_to_unicode(k):
            nxt = it.copy()
            nxt.forward_line()
            b.place_cursor(nxt)
        return False

    def delete_line_at(self, line):
        self.checkpoint()
        s = self.buf.get_iter_at_line(line)
        e = s.copy()
        e.forward_line()
        self.buf.delete(s, e)
        self.changed()

    # --------------------------------------------------------------- clipboard
    def on_copy(self, view):
        if self.buf.get_has_selection():
            s, e = self.buf.get_selection_bounds()
            self.clip = (self.buf.get_text(s, e, True).replace(OBJ, ""), self.to_model(s, e))

    def on_cut(self, view):
        self.on_copy(view)
        self.checkpoint()

    def on_paste(self, view):
        cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        text = cb.wait_for_text()
        if self.clip and text is not None and text == self.clip[0]:
            self.checkpoint()
            view.stop_emission_by_name("paste-clipboard")
            if self.buf.get_has_selection():
                self.buf.delete_selection(True, True)
            self.insert_model(self.clip[1])
            self.changed()
            return
        if text is None:
            img = cb.wait_for_image()
            if img is not None:
                view.stop_emission_by_name("paste-clipboard")
                ok, data = img.save_to_bufferv("png", [], [])
                if ok:
                    self.insert_image(bytes(data))
                return
        self.checkpoint()

    # -------------------------------------------------------------- undo/redo
    def checkpoint(self):
        if self.restoring:
            return
        self.last_snap = time.monotonic()
        snap = (self.to_model(), self.buf.get_iter_at_mark(self.buf.get_insert()).get_offset())
        if self.undo_stack and self.undo_stack[-1][0] == snap[0]:
            return
        self.undo_stack.append(snap)
        del self.undo_stack[:-150]
        self.redo_stack.clear()

    def undo(self):
        if not self.undo_stack:
            return False
        cur = (self.to_model(), self.buf.get_iter_at_mark(self.buf.get_insert()).get_offset())
        model, pos = self.undo_stack.pop()
        if model == cur[0] and self.undo_stack:
            model, pos = self.undo_stack.pop()
        self.redo_stack.append(cur)
        self.restore(model, pos)
        return True

    def redo(self):
        if not self.redo_stack:
            return False
        cur = (self.to_model(), self.buf.get_iter_at_mark(self.buf.get_insert()).get_offset())
        self.undo_stack.append(cur)
        model, pos = self.redo_stack.pop()
        self.restore(model, pos)
        return True

    def restore(self, model, pos):
        self.load_model({"page": self.doc_page, "paras": model["paras"]}, keep_history=True)
        it = self.buf.get_iter_at_offset(min(pos, self.buf.get_char_count()))
        self.buf.place_cursor(it)
        self.scroll_to_mark(self.buf.get_insert(), 0.1, False, 0, 0)
        self.changed()

    # ------------------------------------------------------ model conversion
    def to_model(self, start=None, end=None):
        b = self.buf
        if start is None:
            start, end = b.get_bounds()
        paras = []
        first, last = start.get_line(), end.get_line()
        for line in range(first, last + 1):
            ls = b.get_iter_at_line(line)
            le = ls.copy()
            if not le.ends_line():
                le.forward_to_line_end()
            s = start if line == first else ls
            e = end if line == last else le
            props = self.para_props(line)
            if props["pagebreak"]:
                paras.append(new_para(pagebreak=True))
                continue
            p = new_para(style=props["style"], align=props["align"], list=props["list"],
                         indent=props["indent"], spacing=props["spacing"])
            runs = []
            it = s.copy()
            while it.compare(e) < 0:
                nxt = it.copy()
                if not nxt.forward_to_tag_toggle(None) or nxt.compare(e) > 0:
                    nxt = e.copy()
                piece = b.get_slice(it, nxt, True)
                pos = 0
                while True:
                    k = piece.find(OBJ, pos)
                    at = it.copy()
                    at.forward_chars(k if k >= 0 else len(piece))
                    text = piece[pos:k if k >= 0 else len(piece)]
                    if text:
                        start_it = it.copy()
                        start_it.forward_chars(pos)
                        runs.append(self.run_from_tags(start_it, text))
                    if k < 0:
                        break
                    pb = at.get_pixbuf()
                    if pb is not None:
                        if runs:
                            p["runs"] = merge_runs(runs)
                            paras.append(p)
                            p = new_para(style=props["style"], align=props["align"])
                            runs = []
                        img = self.images.get(id(pb))
                        if img is None:
                            ok, data = pb.save_to_bufferv("png", [], [])
                            img = {"data": bytes(data), "w": pb.get_width(),
                                   "h": pb.get_height()}
                        paras.append(new_para(image={"data": img["data"], "w": img["w"],
                                                     "h": img["h"]}, align=props["align"]))
                    pos = k + 1
                it = nxt
            p["runs"] = merge_runs(runs)
            if p["runs"] or not (paras and paras[-1].get("image") and not runs and
                                 b.get_text(ls, le, True).strip(OBJ) == ""):
                paras.append(p)
        return {"page": dict(self.doc_page), "paras": paras or [new_para()]}

    def run_from_tags(self, it, text):
        r = new_run(text)
        for t in it.get_tags():
            n = t.get_property("name") or ""
            if n == "bold":
                r["b"] = True
            elif n == "italic":
                r["i"] = True
            elif n == "underline":
                r["u"] = True
            elif n == "strike":
                r["s"] = True
            elif n == "sup":
                r["sup"] = True
            elif n == "sub":
                r["sub"] = True
            elif n.startswith("font:"):
                r["font"] = n[5:]
            elif n.startswith("size:"):
                r["size"] = float(n[5:])
            elif n.startswith("fg:"):
                r["fg"] = n[3:]
            elif n.startswith("bg:"):
                r["bg"] = n[3:]
        return r

    @staticmethod
    def run_names(r):
        names = set()
        for key, tag in (("b", "bold"), ("i", "italic"), ("u", "underline"), ("s", "strike"),
                         ("sup", "sup"), ("sub", "sub")):
            if r.get(key):
                names.add(tag)
        for key, prefix in (("font", "font:"), ("size", "size:"), ("fg", "fg:"), ("bg", "bg:")):
            if r.get(key):
                v = r[key]
                if key == "size":
                    v = float(v)
                    v = int(v) if v.is_integer() else v
                names.add(prefix + str(v))
        return names

    def insert_model(self, model):
        """Insert copied paragraphs at the cursor, keeping their formatting."""
        b = self.buf
        paras = model["paras"]
        self.restoring = True
        try:
            for i, p in enumerate(paras):
                it = b.get_iter_at_mark(b.get_insert())
                line = it.get_line()
                if p.get("image"):
                    self.insert_image_at(it, p["image"])
                elif p.get("pagebreak"):
                    b.insert(it, PAGEBREAK_TEXT)
                else:
                    for r in p["runs"]:
                        it = b.get_iter_at_mark(b.get_insert())
                        start_off = it.get_offset()
                        b.insert(it, r["text"])
                        s = b.get_iter_at_offset(start_off)
                        e = b.get_iter_at_mark(b.get_insert())
                        for n in self.run_names(r):
                            b.apply_tag(self.tag(n), s, e)
                if i < len(paras) - 1:
                    b.insert_at_cursor("\n")
                if len(paras) > 1:
                    self.set_para(line, p)
        finally:
            self.restoring = False
        b.apply_tag(self.zoom_tag, *b.get_bounds())

    def load_model(self, doc, keep_history=False):
        b = self.buf
        self.restoring = True
        try:
            self.doc_page = dict(doc.get("page") or new_doc()["page"])
            b.set_text("")
            self.images.clear()
            paras = doc.get("paras") or [new_para()]
            for i, p in enumerate(paras):
                end = b.get_end_iter()
                line = end.get_line()
                if p.get("pagebreak"):
                    b.insert(end, PAGEBREAK_TEXT)
                elif p.get("image"):
                    try:
                        self.insert_image_at(end, p["image"])
                    except Exception:  # noqa: BLE001
                        b.insert(end, "[picture]")
                else:
                    for r in p.get("runs", []):
                        end = b.get_end_iter()
                        off = end.get_offset()
                        b.insert(end, r["text"])
                        s = b.get_iter_at_offset(off)
                        for n in self.run_names(r):
                            b.apply_tag(self.tag(n), s, b.get_end_iter())
                if i < len(paras) - 1:
                    b.insert(b.get_end_iter(), "\n")
                self.set_para(line, p)
            b.apply_tag(self.zoom_tag, *b.get_bounds())
        finally:
            self.restoring = False
        self.pending_para = None
        b.place_cursor(b.get_start_iter())
        self.typing = self.char_tags_at(b.get_start_iter())
        if not keep_history:
            self.undo_stack.clear()
            self.redo_stack.clear()
        self.update_margins()
        self.queue_draw()

    # ------------------------------------------------------------------ misc
    def changed(self):
        self.queue_draw()
        self.on_change()

    def plain_text(self):
        return self.buf.get_text(*self.buf.get_bounds(), True).replace(OBJ, "")

    def find(self, needle, forward=True, match_case=False):
        if not needle:
            return False
        flags = Gtk.TextSearchFlags.TEXT_ONLY | Gtk.TextSearchFlags.VISIBLE_ONLY
        if not match_case:
            flags |= Gtk.TextSearchFlags.CASE_INSENSITIVE
        b = self.buf
        if b.get_has_selection():
            s, e = b.get_selection_bounds()
            start = e if forward else s
        else:
            start = b.get_iter_at_mark(b.get_insert())
        res = start.forward_search(needle, flags, None) if forward else \
            start.backward_search(needle, flags, None)
        if not res:
            res = (b.get_start_iter().forward_search(needle, flags, None) if forward else
                   b.get_end_iter().backward_search(needle, flags, None))
        if res:
            ms, me = res
            b.select_range(ms, me)
            self.scroll_to_iter(ms, 0.2, False, 0, 0)
            return True
        return False

    def replace_all(self, needle, repl, match_case=False):
        if not needle:
            return 0
        self.checkpoint()
        flags = Gtk.TextSearchFlags.TEXT_ONLY
        if not match_case:
            flags |= Gtk.TextSearchFlags.CASE_INSENSITIVE
        b = self.buf
        count = 0
        it = b.get_start_iter()
        b.begin_user_action()
        while True:
            res = it.forward_search(needle, flags, None)
            if not res:
                break
            ms, me = res
            self.typing = self.char_tags_at(me)
            off = ms.get_offset()
            b.delete(ms, me)
            it = b.get_iter_at_offset(off)
            b.insert(it, repl)
            it = b.get_iter_at_offset(off + len(repl))
            count += 1
        b.end_user_action()
        self.changed()
        return count
