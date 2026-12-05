"""Keystone settings store: ~/.config/keystone/settings.ini

Every Keystone program reads its settings from here. load() is cheap to call
often: it only re-reads the file when it has changed.
"""
import configparser
import os

DIR = os.path.expanduser("~/.config/keystone")
PATH = os.path.join(DIR, "settings.ini")
PICOM_USER = os.path.join(DIR, "picom.conf")
PICOM_SYSTEM = "/etc/xdg/picom.conf"

DEFAULT_DOCK_APPS = [
    "firefox-esr.desktop",
    "stillwater.desktop",
    "keystone-store.desktop",
    "pcmanfm.desktop",
    "keystone-terminal.desktop",
    "org.xfce.mousepad.desktop",
    "gridwork.desktop",
    "pagework.desktop",
    "keyobs.desktop",
    "keystone-settings.desktop",
    "keystone-about.desktop",
]

DEFAULTS = {
    "wallpaper": "Alpine",
    "clock": True,
    "quote": True,
    "clock24": True,
    "dock_size": 44,
    "dock_autohide": True,
    "dock_apps": ",".join(DEFAULT_DOCK_APPS),
    "effects": True,
    "shadows": True,
    "corners": True,
    "fades": True,
    "animations": True,
    "system_sounds": True,
    "keyboard": "gb",
    "display_mode": "",
    "lock_idle": 10,
    "github_token_set": False,
}

_cache = {"mtime": None, "data": None}


def mtime():
    try:
        return os.path.getmtime(PATH)
    except OSError:
        return 0


def _convert(key, raw):
    default = DEFAULTS[key]
    if isinstance(default, bool):
        return str(raw).strip().lower() in ("1", "yes", "true", "on")
    if isinstance(default, int):
        try:
            return int(raw)
        except ValueError:
            return default
    return str(raw)


def load():
    m = mtime()
    if _cache["data"] is not None and _cache["mtime"] == m:
        return dict(_cache["data"])
    data = dict(DEFAULTS)
    cp = configparser.ConfigParser()
    cp.read(PATH)
    if cp.has_section("keystone"):
        for key in DEFAULTS:
            if cp.has_option("keystone", key):
                data[key] = _convert(key, cp.get("keystone", key))
    _cache["mtime"], _cache["data"] = m, data
    return dict(data)


def save(**changes):
    data = load()
    data.update({k: v for k, v in changes.items() if k in DEFAULTS})
    os.makedirs(DIR, exist_ok=True)
    cp = configparser.ConfigParser()
    cp["keystone"] = {}
    for key, value in data.items():
        if isinstance(value, bool):
            value = "yes" if value else "no"
        cp["keystone"][key] = str(value)
    tmp = PATH + ".tmp"
    with open(tmp, "w") as f:
        cp.write(f)
    os.replace(tmp, PATH)
    _cache["mtime"], _cache["data"] = None, None
    return load()


def dock_apps(data=None):
    data = data or load()
    return [a for a in data["dock_apps"].split(",") if a.strip()]


def write_picom_config(data=None):
    """Write the user's effects config from the system one plus their switches."""
    data = data or load()
    try:
        with open(PICOM_SYSTEM) as f:
            text = f.read()
    except OSError:
        text = ""
    lines = []
    skipping = False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("shadow =") and not data["shadows"]:
            line = "shadow = false;"
        elif s.startswith("fading =") and not data["fades"]:
            line = "fading = false;"
        elif s.startswith("corner-radius =") and not data["corners"]:
            line = "corner-radius = 0;"
        if s.startswith("animations =") and not data.get("animations", True):
            skipping = True
        if skipping:
            if s == ");":
                skipping = False
            continue
        lines.append(line)
    os.makedirs(DIR, exist_ok=True)
    with open(PICOM_USER, "w") as f:
        f.write("\n".join(lines) + "\n")
    return PICOM_USER


def picom_config():
    """Always rebuild from the system file, so updates (like new animations) reach
    everyone, with their own switches applied on top."""
    try:
        return write_picom_config()
    except OSError:
        return PICOM_SYSTEM
