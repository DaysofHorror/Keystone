"""Chart drawing for Gridwork (cairo). Column, bar, line, area, pie and scatter."""
import math

PALETTE = ["#f2a541", "#4fa3e0", "#57ab5a", "#e5534b", "#b083f0", "#39c5cf", "#f47067",
           "#c9d1d9", "#d4a72c", "#6cb6ff"]
KINDS = [("column", "Column"), ("bar", "Bar"), ("line", "Line"), ("area", "Area"),
         ("pie", "Pie"), ("scatter", "Scatter")]


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def nice_scale(lo, hi, ticks=5):
    if lo == hi:
        hi = lo + 1
    span = hi - lo
    raw = span / ticks
    mag = 10 ** math.floor(math.log10(raw))
    step = min((s * mag for s in (1, 2, 2.5, 5, 10) if s * mag >= raw), default=raw)
    start = math.floor(lo / step) * step
    end = math.ceil(hi / step) * step
    return start, end, step


def short_num(v):
    a = abs(v)
    if a >= 1e9:
        return f"{v / 1e9:.1f}bn".replace(".0bn", "bn")
    if a >= 1e6:
        return f"{v / 1e6:.1f}m".replace(".0m", "m")
    if a >= 1e4:
        return f"{v / 1e3:.0f}k"
    if v == int(v):
        return str(int(v))
    return f"{v:.2f}".rstrip("0").rstrip(".")


def draw_chart(cr, w, h, kind, title, cats, series, text, measure, legend=True,
               dark=True):
    """text(cr, x, y, s, size, rgba, align, bold); measure(cr, s, size) -> width."""
    fg = (0.92, 0.92, 0.92, 1) if dark else (0.15, 0.15, 0.15, 1)
    dim = (0.62, 0.64, 0.68, 1) if dark else (0.4, 0.4, 0.4, 1)
    grid = (1, 1, 1, 0.08) if dark else (0, 0, 0, 0.08)

    # card background
    r = 12
    cr.new_path()
    cr.arc(w - r, r, r, -math.pi / 2, 0)
    cr.arc(w - r, h - r, r, 0, math.pi / 2)
    cr.arc(r, h - r, r, math.pi / 2, math.pi)
    cr.arc(r, r, r, math.pi, 1.5 * math.pi)
    cr.close_path()
    if dark:
        cr.set_source_rgba(0.09, 0.10, 0.13, 0.97)
    else:
        cr.set_source_rgba(1, 1, 1, 1)
    cr.fill_preserve()
    cr.set_source_rgba(1, 1, 1, 0.10) if dark else cr.set_source_rgba(0, 0, 0, 0.12)
    cr.set_line_width(1)
    cr.stroke()

    top = 14
    if title:
        text(cr, w / 2, top, title, 15, fg, "center", True)
        top += 28
    if not series or not cats:
        text(cr, w / 2, h / 2 - 8, "Select some numbers to chart", 12, dim, "center", False)
        return

    # legend
    bottom = h - 14
    if legend and (len(series) > 1 or kind == "pie"):
        names = cats if kind == "pie" else [s[0] for s in series]
        items = [(n, PALETTE[i % len(PALETTE)]) for i, n in enumerate(names)]
        widths = [measure(cr, n, 11) + 22 for n, _ in items]
        total = sum(widths)
        x = max(12, (w - total) / 2)
        y = h - 24
        for (name, col), wd in zip(items, widths):
            cr.set_source_rgb(*hexrgb(col))
            cr.rectangle(x, y + 3, 10, 10)
            cr.fill()
            text(cr, x + 15, y, name, 11, dim, "left", False)
            x += wd
        bottom = h - 34

    if kind == "pie":
        _pie(cr, w, top, bottom, cats, series, text, fg)
        return

    allv = [v for _n, vals in series for v in vals]
    if kind == "scatter":
        _scatter(cr, w, top, bottom, cats, series, text, measure, dim, grid)
        return
    lo, hi = min(allv + [0.0]), max(allv + [0.0])
    lo, hi, step = nice_scale(lo, hi)
    labels = []
    v = lo
    while v <= hi + step / 2:
        labels.append(v)
        v += step
    label_w = max(measure(cr, short_num(x), 10) for x in labels) + 10
    horizontal = kind == "bar"

    left = 14 + (max(measure(cr, str(c), 10) for c in cats) + 10 if horizontal else label_w)
    right = w - (26 if horizontal else 16)
    plot_top = top + 6
    plot_bottom = bottom - (8 if horizontal else 22)
    pw, ph = right - left, plot_bottom - plot_top
    if pw < 20 or ph < 20:
        return

    def vpos(val):
        frac = (val - lo) / (hi - lo)
        return left + frac * pw if horizontal else plot_bottom - frac * ph

    # gridlines and value labels
    for val in labels:
        p = vpos(val)
        cr.set_source_rgba(*grid)
        cr.set_line_width(1)
        if horizontal:
            cr.move_to(p + 0.5, plot_top)
            cr.line_to(p + 0.5, plot_bottom)
            cr.stroke()
            text(cr, p, plot_bottom + 4, short_num(val), 10, dim, "center", False)
        else:
            cr.move_to(left, p + 0.5)
            cr.line_to(right, p + 0.5)
            cr.stroke()
            text(cr, left - 6, p - 7, short_num(val), 10, dim, "right", False)

    n = len(cats)
    band = (ph if horizontal else pw) / n
    zero = vpos(0.0)
    if kind in ("column", "bar"):
        groups = len(series)
        bar = band * 0.72 / groups
        for i, cat in enumerate(cats):
            base = (plot_top if horizontal else left) + i * band + band * 0.14
            for j, (_name, vals) in enumerate(series):
                val = vals[i]
                p = vpos(val)
                cr.set_source_rgb(*hexrgb(PALETTE[j % len(PALETTE)]))
                if horizontal:
                    y0 = base + j * bar
                    x0, x1 = sorted((zero, p))
                    _round_rect(cr, x0, y0, max(1, x1 - x0), bar - 2, 3)
                else:
                    x0 = base + j * bar
                    y0, y1 = sorted((p, zero))
                    _round_rect(cr, x0, y0, bar - 2, max(1, y1 - y0), 3)
                cr.fill()
            if horizontal:
                text(cr, left - 8, base + band * 0.36 - 7, str(cat), 10, dim, "right", False)
            else:
                _cat_label(cr, base + band * 0.36, plot_bottom + 5, str(cat), band, text,
                           measure, dim)
    else:
        for j, (_name, vals) in enumerate(series):
            col = hexrgb(PALETTE[j % len(PALETTE)])
            pts = [(left + (i + 0.5) * band, vpos(val)) for i, val in enumerate(vals)]
            if kind == "area":
                cr.move_to(pts[0][0], zero)
                for x, y in pts:
                    cr.line_to(x, y)
                cr.line_to(pts[-1][0], zero)
                cr.close_path()
                cr.set_source_rgba(col[0], col[1], col[2], 0.35)
                cr.fill()
            cr.set_source_rgb(*col)
            cr.set_line_width(2.5)
            for k, (x, y) in enumerate(pts):
                (cr.line_to if k else cr.move_to)(x, y)
            cr.stroke()
            for x, y in pts:
                cr.arc(x, y, 3.2, 0, 2 * math.pi)
                cr.fill()
        for i, cat in enumerate(cats):
            _cat_label(cr, left + (i + 0.5) * band, plot_bottom + 5, str(cat), band, text,
                       measure, dim)
    # axis line
    cr.set_source_rgba(*dim[:3], 0.5)
    cr.set_line_width(1)
    if horizontal:
        cr.move_to(zero + 0.5, plot_top)
        cr.line_to(zero + 0.5, plot_bottom)
    else:
        cr.move_to(left, zero + 0.5)
        cr.line_to(right, zero + 0.5)
    cr.stroke()


def _cat_label(cr, x, y, s, band, text, measure, colour):
    if measure(cr, s, 10) > band - 4:
        while s and measure(cr, s + "…", 10) > band - 4:
            s = s[:-1]
        s = s + "…" if s else ""
    text(cr, x, y, s, 10, colour, "center", False)


def _round_rect(cr, x, y, w, h, r):
    r = min(r, w / 2, h / 2)
    cr.new_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 1.5 * math.pi)
    cr.close_path()


def _pie(cr, w, top, bottom, cats, series, text, fg):
    vals = [max(0.0, v) for v in series[0][1]]
    total = sum(vals)
    if total <= 0:
        return
    cx, cy = w / 2, (top + bottom) / 2
    rad = max(10, min(w - 40, bottom - top - 10) / 2)
    angle = -math.pi / 2
    for i, v in enumerate(vals):
        sweep = 2 * math.pi * v / total
        cr.move_to(cx, cy)
        cr.arc(cx, cy, rad, angle, angle + sweep)
        cr.close_path()
        cr.set_source_rgb(*hexrgb(PALETTE[i % len(PALETTE)]))
        cr.fill_preserve()
        cr.set_source_rgba(0.09, 0.10, 0.13, 1)
        cr.set_line_width(2)
        cr.stroke()
        if v / total >= 0.06:
            mid = angle + sweep / 2
            tx, ty = cx + math.cos(mid) * rad * 0.62, cy + math.sin(mid) * rad * 0.62
            text(cr, tx, ty - 7, f"{v / total:.0%}", 11, (0.08, 0.08, 0.1, 1), "center", True)
        angle += sweep
    # doughnut hole for a modern look
    cr.arc(cx, cy, rad * 0.38, 0, 2 * math.pi)
    cr.set_source_rgba(0.09, 0.10, 0.13, 1)
    cr.fill()


def _scatter(cr, w, top, bottom, cats, series, text, measure, dim, grid):
    try:
        xs = [float(c) for c in cats]
    except ValueError:
        xs = list(range(1, len(cats) + 1))
    allx = xs
    ally = [v for _n, vals in series for v in vals]
    xlo, xhi, xstep = nice_scale(min(allx), max(allx))
    ylo, yhi, ystep = nice_scale(min(ally + [0.0]), max(ally))
    left, right = 50, w - 16
    pt, pb = top + 6, bottom - 22
    pw, ph = right - left, pb - pt

    def X(v):
        return left + (v - xlo) / (xhi - xlo) * pw

    def Y(v):
        return pb - (v - ylo) / (yhi - ylo) * ph
    v = ylo
    while v <= yhi + ystep / 2:
        cr.set_source_rgba(*grid)
        cr.move_to(left, Y(v) + 0.5)
        cr.line_to(right, Y(v) + 0.5)
        cr.stroke()
        text(cr, left - 6, Y(v) - 7, short_num(v), 10, dim, "right", False)
        v += ystep
    v = xlo
    while v <= xhi + xstep / 2:
        text(cr, X(v), pb + 5, short_num(v), 10, dim, "center", False)
        v += xstep
    for j, (_n, vals) in enumerate(series):
        cr.set_source_rgb(*hexrgb(PALETTE[j % len(PALETTE)]))
        for x, y in zip(xs, vals):
            cr.arc(X(x), Y(y), 4, 0, 2 * math.pi)
            cr.fill()
