"""Send a desktop notification (shown by keystone-notify). No GTK needed."""
from gi.repository import Gio, GLib


def notify(summary, body="", icon="dialog-information-symbolic", replaces_id=0,
           value=None, app="Keystone", timeout=-1, urgency=1):
    hints = {"urgency": GLib.Variant("y", urgency)}
    if value is not None:
        hints["value"] = GLib.Variant("i", int(value))
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        res = bus.call_sync(
            "org.freedesktop.Notifications", "/org/freedesktop/Notifications",
            "org.freedesktop.Notifications", "Notify",
            GLib.Variant("(susssasa{sv}i)", (app, int(replaces_id), icon, summary, body,
                                             [], hints, int(timeout))),
            GLib.VariantType.new("(u)"), Gio.DBusCallFlags.NONE, 2000, None)
        return res.unpack()[0]
    except GLib.Error:
        return 0
