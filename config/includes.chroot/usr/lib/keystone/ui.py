"""Bits shared by Keystone's GTK programs."""
import subprocess

from gi.repository import Gdk, Gtk


def spawn(cmd):
    try:
        subprocess.Popen(cmd, start_new_session=True,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


def use_css(css):
    provider = Gtk.CssProvider()
    provider.load_from_data(css)
    Gtk.StyleContext.add_provider_for_screen(
        Gdk.Screen.get_default(), provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def make_translucent(window):
    """Give a window an alpha channel when the effects engine (picom) is running."""
    screen = window.get_screen()
    visual = screen.get_rgba_visual()
    if visual is not None and screen.is_composited():
        window.set_visual(visual)
        window.set_app_paintable(True)
        return True
    return False


def monitor_geometry():
    disp = Gdk.Display.get_default()
    mon = disp.get_primary_monitor() or disp.get_monitor(0)
    return mon.get_geometry()


POWER_ACTIONS = (
    ("Lock", ["keystone-lock"]),
    ("Sleep", ["systemctl", "suspend"]),
    ("Log out", ["pkill", "-f", "/usr/bin/keystone-wm"]),
    ("Restart", ["systemctl", "reboot"]),
    ("Shut down", ["systemctl", "poweroff"]),
)
