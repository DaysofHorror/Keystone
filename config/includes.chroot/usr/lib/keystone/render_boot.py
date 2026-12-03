"""Render the Keystone GRUB boot menu theme.

  python3 render_boot.py OUTDIR [--live]

Writes background.png (or splash.png with --live), theme.txt, the menu
highlight pieces and GRUB fonts into OUTDIR. Used when building the ISO
(USB boot menu) and on installed systems (/usr/share/grub/themes/keystone).
"""
import os
import shutil
import subprocess
import sys

import cairo

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import brand  # noqa: E402
import landscape  # noqa: E402

W, H = 1920, 1080
FONT_CANDIDATES = ["/usr/share/fonts/opentype/inter/Inter-Regular.otf",
                   "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
FONT_BOLD = ["/usr/share/fonts/opentype/inter/Inter-SemiBold.otf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]


def first_existing(paths):
    for p in paths:
        if os.path.exists(p):
            return p
    return None


def text(cr, x, y, s, size, rgba=(1, 1, 1, 1), bold=False, spacing=0):
    cr.select_font_face("Inter", 0, 1 if bold else 0)
    cr.set_font_size(size)
    widths = [cr.text_extents(ch).x_advance for ch in s]
    total = sum(widths) + spacing * (len(s) - 1)
    cx = x - total / 2
    for ch, adv in zip(s, widths):
        cr.move_to(cx + 1, y + 2)
        cr.set_source_rgba(0, 0, 0, 0.3 * rgba[3])
        cr.show_text(ch)
        cr.move_to(cx, y)
        cr.set_source_rgba(*rgba)
        cr.show_text(ch)
        cx += adv + spacing


def rounded(cr, x, y, w, h, r):
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -1.5708, 0)
    cr.arc(x + w - r, y + h - r, r, 0, 1.5708)
    cr.arc(x + r, y + h - r, r, 1.5708, 3.1416)
    cr.arc(x + r, y + r, r, 3.1416, 4.7124)
    cr.close_path()


def background(path):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W, H)
    cr = cairo.Context(surf)
    landscape.draw_landscape(cr, W, H, "Dusk", cairo)
    # logo and name
    brand.draw_arch(cr, W / 2, H * 0.30, H * 0.10)
    text(cr, W / 2, H * 0.37, "KEYSTONE", H * 0.034, (1, 1, 1, 0.95), bold=True, spacing=H * 0.012)
    # glass panel behind the menu
    rounded(cr, W * 0.32, H * 0.45, W * 0.36, H * 0.34, 22)
    cr.set_source_rgba(0.06, 0.07, 0.10, 0.62)
    cr.fill_preserve()
    cr.set_source_rgba(1, 1, 1, 0.10)
    cr.set_line_width(1.5)
    cr.stroke()
    surf.write_to_png(path)


def highlight_pieces(outdir):
    """9-slice highlight for the selected menu item (amber glass)."""
    for part in ("nw", "n", "ne", "w", "c", "e", "sw", "s", "se"):
        surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 8, 8)
        cr = cairo.Context(surf)
        cr.set_source_rgba(0.95, 0.65, 0.26, 0.30)
        cr.paint()
        surf.write_to_png(os.path.join(outdir, f"select_{part}.png"))


def fonts(outdir):
    regular = first_existing(FONT_CANDIDATES)
    bold = first_existing(FONT_BOLD) or regular
    mkfont = shutil.which("grub-mkfont")
    if not mkfont or not regular:
        print("render_boot: grub-mkfont or fonts missing, using GRUB's default font")
        return False
    for name, src, size in (("Keystone Regular", regular, 16), ("Keystone Regular", regular, 20),
                            ("Keystone Bold", bold, 22), ("Keystone Regular", regular, 14)):
        out = os.path.join(outdir, f"{name.split()[1].lower()}_{size}.pf2")
        subprocess.run([mkfont, "-n", name, "-s", str(size), "-o", out, src], check=True)
    return True


THEME = """# Keystone boot menu
title-text: ""
desktop-image: "{bg}"
desktop-image-scale-method: "stretch"
desktop-color: "#0b0c18"
terminal-font: "{small}"
terminal-box: "select_*.png"

+ boot_menu {{
  left = 34%
  top = 47%
  width = 32%
  height = 26%
  item_font = "{item}"
  selected_item_font = "{item_bold}"
  item_color = "#c9ccd6"
  selected_item_color = "#ffffff"
  item_height = 44
  item_padding = 16
  item_spacing = 8
  icon_width = 0
  icon_height = 0
  item_icon_space = 0
  selected_item_pixmap_style = "select_*.png"
  scrollbar = false
}}

+ progress_bar {{
  id = "__timeout__"
  left = 38%
  top = 75%
  width = 24%
  height = 4
  show_text = false
  fg_color = "#f2a541"
  bg_color = "#2b3040"
  border_color = "#2b3040"
}}

+ label {{
  left = 0
  top = 92%
  width = 100%
  align = "center"
  color = "#8f949e"
  font = "{small}"
  text = "Up and Down to choose  -  Enter to start  -  E to edit"
}}
"""


def main():
    outdir = sys.argv[1]
    live = "--live" in sys.argv
    os.makedirs(outdir, exist_ok=True)
    bg = "splash.png" if live else "background.png"
    # for the USB menu, live-build looks for splash.png one level up from the theme
    bg_path = os.path.join(os.path.dirname(outdir.rstrip("/")), "splash.png") if live \
        else os.path.join(outdir, bg)
    background(bg_path)
    if live:
        shutil.copy(bg_path, os.path.join(outdir, "splash.png"))
    highlight_pieces(outdir)
    have_fonts = fonts(outdir)
    if have_fonts:
        names = dict(item="Keystone Regular 20", item_bold="Keystone Bold 22",
                     small="Keystone Regular 14")
    else:
        names = dict(item="Unifont Regular 16", item_bold="Unifont Regular 16",
                     small="Unifont Regular 16")
    with open(os.path.join(outdir, "theme.txt"), "w") as f:
        f.write(THEME.format(bg="splash.png" if live else bg, **names))
    print("Keystone boot theme written to", outdir)


if __name__ == "__main__":
    main()
