"""Keystone brand: colours and the arch logo, drawn with cairo.

Used by the desktop, the About window and (at build time) the boot splash.
"""
import math

# Palette (r, g, b in 0..1)
BG_TOP = (0.078, 0.086, 0.110)      # #14161c
BG_BOTTOM = (0.035, 0.039, 0.055)
STONE = (0.290, 0.318, 0.380)       # slate
STONE_LIGHT = (0.380, 0.412, 0.478)
AMBER = (0.949, 0.647, 0.255)       # #f2a541  - the keystone
TEXT = (0.910, 0.902, 0.890)
TEXT_DIM = (0.560, 0.580, 0.620)

STONES = 9  # odd, so the middle stone is the keystone


def _stone_path(cr, cx, cy, r1, r2, a0, a1, lift=0.0):
    """Trapezoid-ish arch stone between two angles (radians, 0 = right)."""
    mid = (a0 + a1) / 2
    dx, dy = math.cos(mid) * lift, -math.sin(mid) * lift
    pts = [
        (cx + math.cos(a0) * r1, cy - math.sin(a0) * r1),
        (cx + math.cos(a0) * r2, cy - math.sin(a0) * r2),
        (cx + math.cos(a1) * r2, cy - math.sin(a1) * r2),
        (cx + math.cos(a1) * r1, cy - math.sin(a1) * r1),
    ]
    cr.new_path()
    cr.move_to(pts[0][0] + dx, pts[0][1] + dy)
    for x, y in pts[1:]:
        cr.line_to(x + dx, y + dy)
    cr.close_path()


def draw_arch(cr, cx, cy, size, stones=True, keystone=True, alpha=1.0,
              keystone_glow=1.0, key_colour=None):
    """Draw the Keystone arch. (cx, cy) is the centre of the arch's base;
    size is the outer radius."""
    r2 = size
    r1 = size * 0.62
    gap = 0.035
    step = math.pi / STONES
    middle = STONES // 2
    for i in range(STONES):
        a0 = math.pi - i * step - gap / 2
        a1 = math.pi - (i + 1) * step + gap / 2
        is_key = i == middle
        if is_key and not keystone:
            continue
        if not is_key and not stones:
            continue
        if is_key:
            _stone_path(cr, cx, cy, r1 * 0.96, r2 * 1.06, a0, a1, lift=size * 0.04)
            r, g, b = key_colour or AMBER
            cr.set_source_rgba(r, g, b, alpha * keystone_glow)
        else:
            _stone_path(cr, cx, cy, r1, r2, a0, a1)
            shade = STONE_LIGHT if i % 2 else STONE
            cr.set_source_rgba(shade[0], shade[1], shade[2], alpha)
        cr.fill()


def render_png(path, width, height, stones=True, keystone=True):
    """Render the arch to a PNG (used for the boot splash)."""
    import cairo
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, width, height)
    cr = cairo.Context(surf)
    size = min(width / 2.2, height / 1.15)
    draw_arch(cr, width / 2, height * 0.95, size, stones=stones, keystone=keystone)
    surf.write_to_png(path)


if __name__ == "__main__":
    import sys
    out = sys.argv[1] if len(sys.argv) > 1 else "."
    render_png(f"{out}/arch.png", 260, 150, stones=True, keystone=False)
    render_png(f"{out}/keystone.png", 260, 150, stones=False, keystone=True)
