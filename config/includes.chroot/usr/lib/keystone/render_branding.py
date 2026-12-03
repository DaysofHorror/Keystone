"""Build-time: render the Keystone installer branding (Calamares)."""
import os
import shutil
import sys

import cairo

sys.path.insert(0, "/usr/lib/keystone")
import brand  # noqa: E402
import landscape  # noqa: E402

OUT = sys.argv[1] if len(sys.argv) > 1 else "/etc/calamares/branding/keystone"
os.makedirs(OUT, exist_ok=True)


def text(cr, x, y, s, size, alpha=1.0, bold=False):
    cr.select_font_face("Inter", 0, 1 if bold else 0)
    cr.set_font_size(size)
    ext = cr.text_extents(s)
    cr.move_to(x - ext.width / 2 - ext.x_bearing + 1, y + 2)
    cr.set_source_rgba(0, 0, 0, 0.3 * alpha)
    cr.show_text(s)
    cr.move_to(x - ext.width / 2 - ext.x_bearing, y)
    cr.set_source_rgba(1, 1, 1, alpha)
    cr.show_text(s)


def scene(path, w, h, style, title, sub, arch=True):
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, w, h)
    cr = cairo.Context(surf)
    landscape.draw_landscape(cr, w, h, style, cairo)
    if arch:
        brand.draw_arch(cr, w / 2, h * 0.30, h * 0.13)
    text(cr, w / 2, h * 0.40, title, h * 0.075, bold=True)
    if sub:
        text(cr, w / 2, h * 0.48, sub, h * 0.040, 0.85)
    surf.write_to_png(path)


# logo
surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, 128, 128)
brand.draw_arch(cairo.Context(surf), 64, 100, 56)
surf.write_to_png(os.path.join(OUT, "logo.png"))

scene(os.path.join(OUT, "welcome.png"), 640, 360, "Alpine", "K E Y S T O N E", "")
scene(os.path.join(OUT, "slide1.png"), 800, 440, "Alpine", "Installing Keystone",
      "Your own desktop, built from scratch")
scene(os.path.join(OUT, "slide2.png"), 800, 440, "Ember", "Four live wallpapers",
      "Right-click the desktop, or open Settings")
scene(os.path.join(OUT, "slide3.png"), 800, 440, "Dusk", "Nearly there",
      "Make something today", arch=False)

with open(os.path.join(OUT, "branding.desc"), "w") as f:
    f.write("""---
componentName:   keystone
welcomeStyleCalamares: true
welcomeExpandingLogo: true
windowExpanding: normal
windowSize: 900px,620px
windowPlacement: center
strings:
    productName:         Keystone
    shortProductName:    Keystone
    version:             0.1
    shortVersion:        0.1
    versionedName:       Keystone 0.1
    shortVersionedName:  Keystone 0.1
    bootloaderEntryName: Keystone
    productUrl:          https://github.com/DaysofHorror/keystone
    supportUrl:          https://github.com/DaysofHorror/keystone
    knownIssuesUrl:      https://github.com/DaysofHorror/keystone
    releaseNotesUrl:     https://github.com/DaysofHorror/keystone
    donateUrl:           https://github.com/DaysofHorror/keystone
sidebar: widget
navigation: widget
images:
    productLogo:         "logo.png"
    productIcon:         "logo.png"
    productWelcome:      "welcome.png"
slideshow:               "show.qml"
slideshowAPI: 2
style:
   SidebarBackground:        "#101218"
   SidebarText:              "#ECEBE8"
   SidebarTextCurrent:       "#F2A541"
   SidebarBackgroundCurrent: "#1D2029"
""")

with open(os.path.join(OUT, "show.qml"), "w") as f:
    f.write("""import QtQuick 2.0;
import calamares.slideshow 1.0;

Presentation
{
    id: presentation

    function nextSlide() {
        presentation.goToNextSlide();
    }

    Timer {
        id: advanceTimer
        interval: 8000
        running: presentation.activatedInCalamares
        repeat: true
        onTriggered: nextSlide()
    }

    Slide {
        Image { source: "slide1.png"; anchors.fill: parent; fillMode: Image.PreserveAspectCrop }
    }
    Slide {
        Image { source: "slide2.png"; anchors.fill: parent; fillMode: Image.PreserveAspectCrop }
    }
    Slide {
        Image { source: "slide3.png"; anchors.fill: parent; fillMode: Image.PreserveAspectCrop }
    }

    function onActivate() { presentation.currentSlide = 0; }
    function onLeave() { }
}
""")

# installer settings and module configs
shutil.copy("/usr/share/keystone/calamares/settings.conf", "/etc/calamares/settings.conf")
mods = "/usr/share/keystone/calamares/modules"
os.makedirs("/etc/calamares/modules", exist_ok=True)
for name in os.listdir(mods):
    shutil.copy(os.path.join(mods, name), os.path.join("/etc/calamares/modules", name))
print("Keystone installer branding written to", OUT)
