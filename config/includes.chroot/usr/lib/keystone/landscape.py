"""Keystone wallpapers: mountain-and-lake landscapes drawn live with cairo.

Every scene is generated from a seed, so it looks the same each time but
needs no image files. draw_landscape(cr, w, h, style, cairo_module).
"""
import math
import random


def hexrgb(h):
    h = h.lstrip("#")
    return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def mix(a, b, t):
    return tuple(a[i] + (b[i] - a[i]) * t for i in range(3))


STYLES = {
    "Alpine": {
        "peak": 0.7,
        "seed": 7,
        "sky": ["#16324a", "#3f6f8c", "#8fb3c4", "#d6e2e3"],
        "sun": None,
        "moon": None,
        "stars": False,
        "clouds": ("#ffffff", 0.10),
        "layers": ["#9db4c0", "#63808f", "#3a5663", "#18282f"],
        "snow": "#f2f6f7",
        "mist": "#d6e2e3",
        "water": ["#4d7486", "#16252d"],
        "trees": 0.55,
        "accent": "#7fd1e8",
    },
    "Dusk": {
        "peak": 0.66,
        "seed": 11,
        "sky": ["#070a1c", "#1c1a43", "#4a3466", "#9a6a86"],
        "sun": None,
        "moon": (0.80, 0.16, 0.022, "#f4eedc"),
        "stars": True,
        "clouds": ("#c9b6e6", 0.05),
        "layers": ["#4a416f", "#322d55", "#211e3b", "#0c0b18"],
        "snow": "#c7bfe6",
        "mist": "#7b5a85",
        "water": ["#2c2850", "#07060f"],
        "trees": 0.45,
        "accent": "#b49cf0",
    },
    "Ember": {
        "peak": 0.3,
        "seed": 23,
        "sky": ["#1f1030", "#6e2a4a", "#d0583f", "#f7b267"],
        "sun": (0.70, 0.50, 0.030, "#ffd8a0"),
        "moon": None,
        "stars": False,
        "clouds": ("#ffcf9a", 0.07),
        "layers": ["#8f4550", "#63303f", "#3e1d2c", "#160911"],
        "snow": "#ffd1b0",
        "mist": "#f08a5d",
        "water": ["#8a3c42", "#12070c"],
        "trees": 0.45,
        "accent": "#f7a35c",
    },
    "Forest": {
        "peak": 0.64,
        "seed": 31,
        "sky": ["#203a33", "#4f7465", "#9fbcad", "#e3ebe2"],
        "sun": (0.24, 0.30, 0.022, "#fbf6e4"),
        "moon": None,
        "stars": False,
        "clouds": ("#ffffff", 0.08),
        "layers": ["#8ba798", "#5c7c6c", "#365444", "#102018"],
        "snow": None,
        "mist": "#e3ebe2",
        "water": ["#47695b", "#0d1913"],
        "trees": 1.0,
        "accent": "#9be3b5",
    },
}

DEFAULT = "Alpine"
HORIZON = 0.68


def _ridge(rng, n, rough):
    pts = [0.0] * n
    pts[0], pts[-1] = rng.random(), rng.random()
    step, scale = n - 1, 1.0
    while step > 1:
        half = step // 2
        for i in range(half, n, step):
            pts[i] = (pts[i - half] + pts[i + half]) / 2 + (rng.random() - 0.5) * scale
        scale *= rough
        step = half
    lo, hi = min(pts), max(pts)
    return [(p - lo) / (hi - lo or 1) for p in pts]


def _grad(cairo, x0, y0, x1, y1, stops):
    g = cairo.LinearGradient(x0, y0, x1, y1)
    for off, col, a in stops:
        g.add_color_stop_rgba(off, col[0], col[1], col[2], a)
    return g


def _poly(cr, pts):
    cr.new_path()
    cr.move_to(*pts[0])
    for p in pts[1:]:
        cr.line_to(*p)
    cr.close_path()


def draw_landscape(cr, w, h, style_name, cairo):
    st = STYLES.get(style_name, STYLES[DEFAULT])
    rng = random.Random(st["seed"])
    hz = h * HORIZON
    sky = [hexrgb(c) for c in st["sky"]]

    # ---- sky
    cr.set_source(_grad(cairo, 0, 0, 0, hz, [
        (0.0, sky[0], 1), (0.45, sky[1], 1), (0.8, sky[2], 1), (1.0, sky[3], 1)]))
    cr.rectangle(0, 0, w, hz + 1)
    cr.fill()

    # ---- stars
    if st["stars"]:
        srng = random.Random(st["seed"] * 7)
        for _ in range(int(w * h / 4200)):
            x, y = srng.random() * w, (srng.random() ** 1.6) * hz * 0.75
            r = srng.choice((0.5, 0.6, 0.8, 1.0, 1.3))
            cr.set_source_rgba(1, 1, 1, 0.25 + srng.random() * 0.6)
            cr.new_path()
            cr.arc(x, y, r, 0, 2 * math.pi)
            cr.fill()

    # ---- sun / moon with glow
    for key in ("sun", "moon"):
        body = st[key]
        if not body:
            continue
        fx, fy, fr, col = body
        cx, cy, r = w * fx, h * fy, min(w, h) * fr * 2.2
        c = hexrgb(col)
        g = cairo.RadialGradient(cx, cy, 0, cx, cy, r * 9)
        g.add_color_stop_rgba(0, c[0], c[1], c[2], 0.45 if key == "sun" else 0.22)
        g.add_color_stop_rgba(0.25, c[0], c[1], c[2], 0.12 if key == "sun" else 0.06)
        g.add_color_stop_rgba(1, c[0], c[1], c[2], 0)
        cr.set_source(g)
        cr.rectangle(0, 0, w, hz)
        cr.fill()
        cr.set_source_rgba(c[0], c[1], c[2], 0.95)
        cr.new_path()
        cr.arc(cx, cy, r, 0, 2 * math.pi)
        cr.fill()

    # ---- soft clouds
    ccol, calpha = st["clouds"]
    cc = hexrgb(ccol)
    crng = random.Random(st["seed"] * 3)
    for _ in range(5):
        bx, by = crng.random() * w, hz * (0.12 + crng.random() * 0.45)
        length = w * (0.12 + crng.random() * 0.2)
        for i in range(22):
            t = i / 21
            x = bx - length / 2 + t * length
            y = by + math.sin(t * math.pi * 2 + bx) * h * 0.006
            rad = h * (0.008 + 0.016 * math.sin(t * math.pi) * (0.6 + crng.random() * 0.6))
            g = cairo.RadialGradient(x, y, 0, x, y, rad * 2.2)
            g.add_color_stop_rgba(0, cc[0], cc[1], cc[2], calpha)
            g.add_color_stop_rgba(1, cc[0], cc[1], cc[2], 0)
            cr.set_source(g)
            cr.rectangle(x - rad * 2.2, y - rad * 2.2, rad * 4.4, rad * 4.4)
            cr.fill()

    # ---- mountain layers (back to front)
    n = 257
    specs = [  # (amplitude, rise above horizon, roughness)
        (0.34, 0.03, 0.56),
        (0.20, 0.015, 0.52),
        (0.09, 0.0, 0.50),
        (0.035, -0.004, 0.62),
    ]
    layer_cols = [hexrgb(c) for c in st["layers"]]
    mist = hexrgb(st["mist"])
    ridges = []
    for li, (amp, rise, rough) in enumerate(specs):
        prof = _ridge(rng, n, rough)
        if li == 0:  # make the far range feel like real peaks, lower at the edges
            c = st.get("peak", 0.5)
            shaped = []
            for i, p in enumerate(prof):
                t = i / (n - 1)
                window = 0.25 + 0.75 * math.exp(-((t - c) / 0.2) ** 2)
                summit = math.exp(-((t - c) / 0.075) ** 2) * (0.75 + 0.25 * p)
                shaped.append(0.6 * (p ** 1.8) * window + 0.55 * summit)
            top_v = max(shaped)
            prof = [v / top_v for v in shaped]
        pts = [(i / (n - 1) * w, hz - rise * h - p * amp * h) for i, p in enumerate(prof)]
        ridges.append((pts, layer_cols[li], li))

    def draw_ridge(pts, col, li, reflect=False):
        top = min(p[1] for p in pts)
        if reflect:
            rp = [(x, hz + (hz - y) * 0.92) for x, y in pts]
            poly = [(0, hz)] + rp + [(w, hz)]
            dark = mix(col, (0, 0, 0), 0.25)
            cr.set_source(_grad(cairo, 0, hz, 0, hz + (hz - top), [
                (0, dark, 0.9), (1, dark, 0.55)]))
        else:
            poly = [(0, hz + 1)] + pts + [(w, hz + 1)]
            light = mix(col, mist, 0.18)
            cr.set_source(_grad(cairo, 0, top, 0, hz, [(0, light, 1), (1, col, 1)]))
        _poly(cr, poly)
        cr.fill()

        if li <= 1:
            # light from the left: the right-hand faces fall into shade
            dx, dy = w * (0.010 if li == 0 else 0.007), h * 0.018
            shade = mix(col, (0, 0, 0), 0.28 if li == 0 else 0.2)
            shifted = [(x + dx, y + dy) for x, y in pts]
            if reflect:
                shifted = [(x, hz + (hz - y) * 0.92) for x, y in shifted]
            spoly = [(0, hz), (0, shifted[0][1])] + shifted + [(w + dx, hz)]
            cr.save()
            _poly(cr, poly)
            cr.clip()
            cr.set_source(_grad(cairo, 0, top, 0, hz, [
                (0, shade, 0.55 if reflect else 0.85), (1, col, 0.4 if reflect else 0.6)]))
            _poly(cr, spoly)
            cr.fill()
            cr.restore()

        snow = st["snow"]
        if snow and li == 0:
            sc = hexrgb(snow)
            peak = min(p[1] for p in pts)
            line = peak + (hz - peak) * 0.30
            srng = random.Random(st["seed"] + li)
            seg = []
            for x, y in pts + [(w + 1, hz)]:
                depth = line - y
                if depth > 0:
                    bottom = y + depth * (0.45 + srng.random() * 0.5)
                    seg.append((x, y, bottom))
                elif seg:
                    poly = [(sx, sy) for sx, sy, _ in seg] + \
                           [(sx, sb) for sx, _, sb in reversed(seg)]
                    if reflect:
                        poly = [(x2, hz + (hz - y2) * 0.92) for x2, y2 in poly]
                    if len(poly) > 2:
                        cr.set_source_rgba(sc[0], sc[1], sc[2], 0.45 if reflect else 0.92)
                        _poly(cr, poly)
                        cr.fill()
                    seg = []

        if not reflect and li < 3:
            # mist at the foot of each range
            band = h * (0.05 + li * 0.01)
            cr.set_source(_grad(cairo, 0, hz - band, 0, hz, [
                (0, mist, 0), (1, mist, 0.35 - li * 0.08)]))
            cr.rectangle(0, hz - band, w, band)
            cr.fill()

    for pts, col, li in ridges:
        draw_ridge(pts, col, li)

    # pine trees along the near shore
    trng = random.Random(st["seed"] * 5)
    tree_col = mix(layer_cols[3], (0, 0, 0), 0.25)

    def pine(x, base, height, alpha=1.0, reflect=False):
        tw = height * 0.32
        tiers = 4
        for t in range(tiers):
            ty0 = base - height * (t / tiers) * 0.9
            ty1 = base - height * ((t + 1) / tiers) - height * 0.12
            half = tw * (1 - t / (tiers + 0.5)) / 2
            pts = [(x - half, ty0), (x, ty1), (x + half, ty0)]
            if reflect:
                pts = [(px, hz + (hz - py) * 0.92) for px, py in pts]
            cr.set_source_rgba(tree_col[0], tree_col[1], tree_col[2], alpha)
            _poly(cr, pts)
            cr.fill()

    trees = []
    density = st["trees"]
    for i in range(int(w / 9 * density)):
        x = trng.random() * w
        # cluster trees towards the sides, keep the centre open
        if abs(x - w / 2) < w * 0.18 and trng.random() < 0.85:
            continue
        hgt = h * (0.012 + trng.random() * 0.03) * (1.6 if abs(x - w / 2) > w * 0.35 else 1)
        trees.append((x, hz + 1, hgt))

    # ---- water
    wc = [hexrgb(c) for c in st["water"]]
    cr.set_source(_grad(cairo, 0, hz, 0, h, [(0, mix(sky[3], wc[0], 0.55), 1),
                                             (0.35, wc[0], 1), (1, wc[1], 1)]))
    cr.rectangle(0, hz, w, h - hz)
    cr.fill()
    for pts, col, li in ridges:
        draw_ridge(pts, col, li, reflect=True)
    for x, base, hgt in trees:
        pine(x, base, hgt, alpha=0.7, reflect=True)

    # fade the reflection into the depths
    cr.set_source(_grad(cairo, 0, hz, 0, h, [(0, wc[1], 0.0), (0.55, wc[1], 0.35),
                                             (1, wc[1], 0.85)]))
    cr.rectangle(0, hz, w, h - hz)
    cr.fill()

    # light path from the sun / moon
    body = st["sun"] or st["moon"]
    if body:
        c = hexrgb(body[3])
        prng = random.Random(st["seed"] * 9)
        bx = w * body[0]
        for i in range(70):
            t = i / 70
            y = hz + 3 + t * (h - hz) * 0.9
            spread = w * (0.01 + t * 0.05)
            x = bx + (prng.random() - 0.5) * spread * 2
            cr.set_source_rgba(c[0], c[1], c[2], 0.35 * (1 - t) + 0.03)
            cr.rectangle(x - spread * 0.3, y, spread * (0.2 + prng.random() * 0.5),
                         1 + t * 1.5)
            cr.fill()

    # ripples
    rrng = random.Random(st["seed"] * 13)
    for _ in range(int(w / 6)):
        t = rrng.random() ** 1.5
        y = hz + 2 + t * (h - hz)
        length = w * (0.01 + rrng.random() * 0.06) * (0.4 + t)
        x = rrng.random() * w
        cr.set_source_rgba(1, 1, 1, 0.025 + rrng.random() * 0.04)
        cr.rectangle(x, y, length, 1)
        cr.fill()

    # shimmering line where water meets land
    cr.set_source(_grad(cairo, 0, 0, w, 0, [(0, sky[3], 0.0), (0.5, sky[3], 0.45),
                                            (1, sky[3], 0.0)]))
    cr.rectangle(0, hz, w, 1.5)
    cr.fill()

    for x, base, hgt in trees:
        pine(x, base, hgt)

    # dark foreground banks at the bottom corners
    fg = mix(layer_cols[3], (0, 0, 0), 0.45)
    for side in (0, 1):
        pts = []
        for i in range(41):
            t = i / 40
            x = (t * w * 0.32) if side == 0 else (w - t * w * 0.32)
            y = h - h * 0.075 * (1 - t) ** 1.4 - h * 0.012 * math.sin(t * 9 + side)
            pts.append((x, y))
        poly = [(0 if side == 0 else w, h)] + pts + [(pts[-1][0], h)]
        cr.set_source_rgba(fg[0], fg[1], fg[2], 1)
        _poly(cr, poly)
        cr.fill()

    # gentle vignette
    g = cairo.RadialGradient(w / 2, h * 0.45, min(w, h) * 0.35, w / 2, h * 0.45,
                             max(w, h) * 0.8)
    g.add_color_stop_rgba(0, 0, 0, 0, 0)
    g.add_color_stop_rgba(1, 0, 0, 0, 0.35)
    cr.set_source(g)
    cr.rectangle(0, 0, w, h)
    cr.fill()


def draw_clock(cr, w, h, text, time_str, date_str, greeting, quote):
    """Big clock, date, greeting and quote of the day over the sky.

    text(cr, x, y_top, string, size, weight, rgba, align, italic, spacing)
    """
    cx = w / 2
    y = h * 0.085
    big = h * 0.15
    text(cr, cx, y, time_str, big, 200, (1, 1, 1, 0.96), "center", False, 2)
    y += big * 1.12
    text(cr, cx, y, date_str.upper(), h * 0.022, 500, (1, 1, 1, 0.85), "center", False, 5)
    y += h * 0.05
    text(cr, cx, y, greeting, h * 0.026, 300, (1, 1, 1, 0.9), "center", False, 0)
    if quote:
        y += h * 0.045
        text(cr, cx, y, quote, h * 0.018, 300, (1, 1, 1, 0.72), "center", True, 0)
