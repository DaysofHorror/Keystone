"""Lay a Pagework document out on real pages: for PDF export, printing and page counts."""
import gi
gi.require_version("Pango", "1.0")
gi.require_version("PangoCairo", "1.0")
gi.require_version("GdkPixbuf", "2.0")
from gi.repository import GdkPixbuf, GLib, Pango, PangoCairo  # noqa: E402

from model import (DEFAULT_FONT, INDENT_MM, STYLES, page_mm, style_font)  # noqa: E402

PT_PER_MM = 72.0 / 25.4
S = Pango.SCALE


def _esc(t):
    return GLib.markup_escape_text(t)


def run_markup(r, base_size):
    attrs = []
    if r.get("font"):
        attrs.append(f'font_family="{_esc(r["font"])}"')
    size = r.get("size") or base_size
    if r.get("sup") or r.get("sub"):
        attrs.append(f'size="{int(size * 0.65 * 1024)}"')
        attrs.append(f'rise="{int((size * 0.35 if r.get("sup") else -size * 0.12) * 1024)}"')
    elif r.get("size"):
        attrs.append(f'size="{int(size * 1024)}"')
    if r.get("b"):
        attrs.append('weight="bold"')
    if r.get("i"):
        attrs.append('style="italic"')
    if r.get("u"):
        attrs.append('underline="single"')
    if r.get("s"):
        attrs.append('strikethrough="true"')
    if r.get("fg"):
        attrs.append(f'foreground="{r["fg"]}"')
    if r.get("bg"):
        attrs.append(f'background="{r["bg"]}"')
    text = _esc(r["text"])
    return f"<span {' '.join(attrs)}>{text}</span>" if attrs else text


class Layout:
    """Splits a document into pages. Each page is a list of draw operations."""

    def __init__(self, doc, scale_to_points=True):
        self.doc = doc
        w, h = page_mm(doc)
        self.pw, self.ph = w * PT_PER_MM, h * PT_PER_MM
        t, r, b, l = doc["page"]["margins"]
        self.mt, self.mr, self.mb, self.ml = (v * PT_PER_MM for v in (t, r, b, l))
        self.cw = self.pw - self.ml - self.mr
        self.pages = []

    def paginate(self, pango_context):
        self.pages = [[]]
        y = self.mt
        bottom = self.ph - self.mb
        number = 0
        for p in self.doc["paras"]:
            if p.get("pagebreak"):
                self.pages.append([])
                y = self.mt
                continue
            st = STYLES.get(p.get("style"), STYLES["Normal"])
            before = st.get("before", 0) if y > self.mt + 0.5 else 0
            after = st.get("after", 8)
            y += before
            indent = p.get("indent", 0) * INDENT_MM * PT_PER_MM
            if st.get("quote"):
                indent += 10 * PT_PER_MM
            marker = None
            if p.get("list"):
                indent += 7 * PT_PER_MM
                if p["list"] == "number":
                    number += 1
                    marker = f"{number}."
                else:
                    marker = "•" if p.get("indent", 0) % 2 == 0 else "◦"
            else:
                number = 0
            x = self.ml + indent
            width = self.cw - indent
            if p.get("image"):
                img = p["image"]
                iw, ih = img["w"] * 0.75, img["h"] * 0.75   # px at 96dpi -> points
                if iw > width:
                    ih, iw = ih * width / iw, width
                if y + ih > bottom and y > self.mt + 0.5:
                    self.pages.append([])
                    y = self.mt
                if ih > bottom - self.mt:
                    iw, ih = iw * (bottom - self.mt) / ih, bottom - self.mt
                align = p.get("align", "left")
                ix = x + (width - iw) / 2 if align == "center" else \
                    x + width - iw if align == "right" else x
                self.pages[-1].append(("image", img["data"], ix, y, iw, ih))
                y += ih + after
                continue
            font, size = style_font(p)
            layout = Pango.Layout.new(pango_context)
            fd = Pango.FontDescription.from_string(f"{font} {size}")
            if st.get("b"):
                fd.set_weight(Pango.Weight.BOLD)
            if st.get("light"):
                fd.set_weight(Pango.Weight.LIGHT)
            if st.get("i"):
                fd.set_style(Pango.Style.ITALIC)
            layout.set_font_description(fd)
            layout.set_width(int(width * S))
            layout.set_wrap(Pango.WrapMode.WORD_CHAR)
            align = p.get("align", "left")
            layout.set_alignment({"center": Pango.Alignment.CENTER,
                                  "right": Pango.Alignment.RIGHT}.get(align, Pango.Alignment.LEFT))
            layout.set_justify(align == "justify")
            if hasattr(layout, "set_line_spacing"):
                layout.set_line_spacing(float(p.get("spacing", 1.15)) * 1.0)
            fg = st.get("fg")
            markup = "".join(run_markup(r, size) for r in p.get("runs", []))
            if fg:
                markup = f'<span foreground="{fg}">{markup}</span>'
            layout.set_markup(markup or " ", -1)
            it = layout.get_iter()
            shift = 0.0
            first = True
            last_bottom = y
            while True:
                _ink, logical = it.get_line_extents()
                top = y + logical.y / S + shift
                lh = logical.height / S
                if top + lh > bottom and top > self.mt + 0.5:
                    self.pages.append([])
                    shift += self.mt - top
                    top = self.mt
                base = y + it.get_baseline() / S + shift
                self.pages[-1].append(("line", it.get_line_readonly(), x + logical.x / S, base,
                                       layout))
                if first and marker:
                    self.pages[-1].append(("marker", marker, x - 6 * PT_PER_MM, base, fd, fg))
                first = False
                last_bottom = top + lh
                if not it.next_line():
                    break
            y = last_bottom + after
        return self.pages

    def draw_page(self, cr, index, page_numbers=True):
        cr.save()
        cr.set_source_rgb(1, 1, 1)
        cr.rectangle(0, 0, self.pw, self.ph)
        cr.fill()
        cr.set_source_rgb(0, 0, 0)
        for op in self.pages[index]:
            kind = op[0]
            if kind == "line":
                _k, line, x, base, _layout = op
                cr.set_source_rgb(0.07, 0.07, 0.07)
                cr.move_to(x, base)
                PangoCairo.show_layout_line(cr, line)
            elif kind == "marker":
                _k, text, x, base, fd, fg = op
                lay = PangoCairo.create_layout(cr)
                lay.set_font_description(fd)
                lay.set_text(text, -1)
                cr.set_source_rgb(0.07, 0.07, 0.07)
                cr.move_to(x, base - lay.get_baseline() / S)
                PangoCairo.show_layout(cr, lay)
            elif kind == "image":
                _k, data, x, y, w, h = op
                try:
                    loader = GdkPixbuf.PixbufLoader()
                    loader.write(data)
                    loader.close()
                    pb = loader.get_pixbuf()
                    gi.require_version("Gdk", "3.0")
                    from gi.repository import Gdk
                    cr.save()
                    cr.translate(x, y)
                    cr.scale(w / pb.get_width(), h / pb.get_height())
                    Gdk.cairo_set_source_pixbuf(cr, pb, 0, 0)
                    cr.paint()
                    cr.restore()
                except Exception:  # noqa: BLE001 - leave a box if the picture can't be read
                    cr.set_source_rgb(0.85, 0.85, 0.85)
                    cr.rectangle(x, y, w, h)
                    cr.fill()
        if page_numbers and len(self.pages) > 1:
            lay = PangoCairo.create_layout(cr)
            lay.set_font_description(Pango.FontDescription.from_string(f"{DEFAULT_FONT} 9"))
            lay.set_text(str(index + 1), -1)
            tw = lay.get_pixel_size()[0]
            cr.set_source_rgb(0.45, 0.45, 0.45)
            cr.move_to((self.pw - tw) / 2, self.ph - self.mb / 2 - 6)
            PangoCairo.show_layout(cr, lay)
        cr.restore()


def page_count(doc):
    import cairo
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 4, 4)
    cr = cairo.Context(surf)
    lay = Layout(doc)
    return len(lay.paginate(PangoCairo.create_context(cr)))


def export_pdf(doc, path):
    import cairo
    lay = Layout(doc)
    surf = cairo.PDFSurface(path, lay.pw, lay.ph)
    cr = cairo.Context(surf)
    lay.paginate(PangoCairo.create_context(cr))
    for i in range(len(lay.pages)):
        lay.draw_page(cr, i)
        cr.show_page()
    surf.finish()
    return len(lay.pages)
