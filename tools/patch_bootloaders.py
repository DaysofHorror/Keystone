"""Brand live-build's boot menu templates as Keystone (run from build/)."""
import base64
import os
import re
import sys

import cairo

sys.path.insert(0, "config/includes.chroot/usr/lib/keystone")
import brand  # noqa: E402
import landscape  # noqa: E402

BL = "config/bootloaders"
ENTRIES = """menuentry "Start Keystone" --hotkey=k {
	linux	@KERNEL_LIVE@ @APPEND_LIVE@
	initrd	@INITRD_LIVE@
}
menuentry "Start Keystone (safe graphics, no effects)" --hotkey=s {
	linux	@KERNEL_LIVE@ @APPEND_LIVE@ nomodeset noeffects
	initrd	@INITRD_LIVE@
}
"""

# GRUB (UEFI and BIOS-GRUB): our own entries instead of "Live system (amd64)"
p = os.path.join(BL, "grub-pc", "grub.cfg")
s = open(p).read()
s = re.sub(r"^.*@LINUX_LIVE@.*$", ENTRIES.replace("\\", "\\\\"), s, count=1, flags=re.M)
open(p, "w").write(s)

# no start-up beep
p = os.path.join(BL, "grub-pc", "config.cfg")
s = open(p).read()
s = "\n".join(line for line in s.splitlines() if not re.match(r"\s*(insmod play|play )", line))
open(p, "w").write(s + "\n")

# isolinux (BIOS) menu labels
for name in os.listdir(os.path.join(BL, "syslinux_common")):
    p = os.path.join(BL, "syslinux_common", name)
    if not os.path.isfile(p):
        continue
    b = open(p, "rb").read()
    b2 = b.replace(b"Live system", b"Start Keystone").replace(b"Debian GNU/Linux", b"Keystone")
    if b2 != b:
        open(p, "wb").write(b2)

# isolinux splash: our landscape, embedded in the SVG live-build converts
surf = cairo.ImageSurface(cairo.FORMAT_RGB24, 640, 480)
cr = cairo.Context(surf)
landscape.draw_landscape(cr, 640, 480, "Dusk", cairo)
brand.draw_arch(cr, 320, 150, 52)
surf.write_to_png("/tmp/isolinux-splash.png")
data = base64.b64encode(open("/tmp/isolinux-splash.png", "rb").read()).decode()
open(os.path.join(BL, "splash.svg"), "w").write(
    '<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" '
    'width="640" height="480"><image width="640" height="480" '
    f'xlink:href="data:image/png;base64,{data}"/></svg>\n')
print("Boot menus branded")
