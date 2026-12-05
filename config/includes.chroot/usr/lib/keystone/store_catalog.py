"""Keystone Store engine: Flathub's app list and the flatpak commands.

Apps are installed for the current user only (flatpak --user), so no password is
needed and nothing touches the rest of the system.
"""
import gzip
import json
import os
import re
import subprocess
import xml.etree.ElementTree as ET

FLATHUB_URL = "https://dl.flathub.org/repo/flathub.flatpakrepo"
USER_FLATPAK = os.path.expanduser("~/.local/share/flatpak")
APPSTREAM = os.path.join(USER_FLATPAK, "appstream", "flathub")
CACHE = os.path.expanduser("~/.cache/keystone-store")
CATALOG = os.path.join(CACHE, "catalog.json")
XMLNS = "{http://www.w3.org/XML/1998/namespace}lang"

# Hand-picked for Keystone (any that Flathub doesn't have are left out)
PICKS = [
    "org.videolan.VLC", "org.gimp.GIMP", "org.audacityteam.Audacity", "org.kde.kdenlive",
    "org.shotcut.Shotcut", "org.kde.krita", "org.inkscape.Inkscape", "org.blender.Blender",
    "com.valvesoftware.Steam", "net.retroarch.RetroArch", "io.github.dosbox-staging",
    "org.libreoffice.LibreOffice", "org.mozilla.Thunderbird", "org.keepassxc.KeePassXC",
    "org.localsend.localsend_app", "io.mpv.Mpv", "com.spotify.Client", "org.darktable.Darktable",
    "com.obsproject.Studio", "org.kde.kdenlive", "com.github.tchx84.Flatseal",
]

CATEGORIES = [
    ("create", "Create", "applications-graphics-symbolic",
     {"Graphics", "AudioVideo", "Audio", "Video", "Photography"}),
    ("games", "Games", "applications-games-symbolic", {"Game"}),
    ("work", "Work", "x-office-document-symbolic", {"Office"}),
    ("internet", "Internet", "network-workgroup-symbolic", {"Network"}),
    ("learn", "Learn", "accessories-dictionary-symbolic", {"Education", "Science"}),
    ("develop", "Developer tools", "utilities-terminal-symbolic", {"Development"}),
    ("utilities", "Utilities", "applications-utilities-symbolic", {"Utility", "System"}),
]


def run(args, timeout=120):
    try:
        p = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return p.returncode, p.stdout, p.stderr
    except (OSError, subprocess.SubprocessError) as e:
        return 1, "", str(e)


def have_flatpak():
    return run(["flatpak", "--version"], timeout=10)[0] == 0


def ensure_flathub():
    """Add Flathub (for this user) and fetch its app list if needed."""
    rc, out, err = run(["flatpak", "--user", "remote-add", "--if-not-exists", "flathub",
                        FLATHUB_URL], timeout=120)
    if rc != 0:
        return False, err.strip() or out.strip()
    if not appstream_file():
        rc, out, err = run(["flatpak", "--user", "update", "--appstream", "flathub"],
                           timeout=600)
        if rc != 0 and not appstream_file():
            return False, err.strip() or out.strip()
    return True, ""


def refresh_appstream():
    return run(["flatpak", "--user", "update", "--appstream", "flathub"], timeout=600)[0] == 0


def arch():
    rc, out, _ = run(["flatpak", "--default-arch"], timeout=10)
    return out.strip() or "x86_64"


def active_dir():
    return os.path.join(APPSTREAM, arch(), "active")


def appstream_file():
    d = active_dir()
    for name in ("appstream.xml.gz", "appstream.xml"):
        p = os.path.join(d, name)
        if os.path.exists(p):
            return p
    return None


def icon_path(icon):
    if not icon:
        return None
    for size in ("128x128", "64x64"):
        p = os.path.join(active_dir(), "icons", size, icon)
        if os.path.exists(p):
            return p
    return None


def _text(el):
    return "".join(el.itertext()).strip() if el is not None else ""


def _plain(el, tag):
    """First child <tag> with no language (the English one)."""
    for c in el.findall(tag):
        if XMLNS not in c.attrib:
            return _text(c)
    return ""


def _description(el):
    d = None
    for c in el.findall("description"):
        if XMLNS not in c.attrib:
            d = c
            break
    if d is None:
        return ""
    parts = []
    for child in d:
        if child.tag == "p" and XMLNS not in child.attrib:
            parts.append(re.sub(r"\s+", " ", _text(child)))
        elif child.tag in ("ul", "ol"):
            for li in child.findall("li"):
                if XMLNS not in li.attrib:
                    parts.append("•  " + re.sub(r"\s+", " ", _text(li)))
    return "\n\n".join(p for p in parts if p)


def parse_appstream(path):
    opener = gzip.open if path.endswith(".gz") else open
    apps = {}
    with opener(path, "rb") as f:
        for _event, el in ET.iterparse(f, events=("end",)):
            if el.tag != "component":
                continue
            if el.get("type") not in ("desktop-application", "desktop", "console-application"):
                el.clear()
                continue
            bundle = el.find("bundle")
            if bundle is None or not (bundle.text or "").startswith("app/"):
                el.clear()
                continue
            app_id = (bundle.text or "").split("/")[1]
            icon = None
            for ic in el.findall("icon"):
                if ic.get("type") == "cached":
                    icon = (ic.text or "").strip()
                    if ic.get("height") == "128":
                        break
            shots = []
            ss = el.find("screenshots")
            if ss is not None:
                for s in ss.findall("screenshot"):
                    best = None
                    for img in s.findall("image"):
                        w = int(img.get("width") or 0)
                        if img.get("type") == "thumbnail" and 500 <= w <= 1300:
                            if best is None or abs(w - 752) < abs(best[0] - 752):
                                best = (w, (img.text or "").strip())
                        elif img.get("type") == "source" and best is None:
                            best = (9999, (img.text or "").strip())
                    if best and best[1]:
                        shots.append(best[1])
            dev = el.find("developer")
            developer = _plain(dev, "name") if dev is not None else ""
            developer = developer or _plain(el, "developer_name")
            homepage = ""
            for u in el.findall("url"):
                if u.get("type") == "homepage":
                    homepage = (u.text or "").strip()
            cats = [(c.text or "").strip() for c in el.findall("categories/category")]
            apps[app_id] = {
                "id": app_id,
                "name": _plain(el, "name") or app_id,
                "summary": _plain(el, "summary"),
                "description": _description(el),
                "icon": icon,
                "categories": cats,
                "screenshots": shots[:4],
                "developer": developer,
                "license": _text(el.find("project_license")),
                "homepage": homepage,
                "verified": any(
                    (v.get("key") == "flathub::verification::verified" and
                     (v.text or "").strip() == "true")
                    for v in el.findall("custom/value") + el.findall("metadata/value")),
            }
            el.clear()
    return apps


def load_catalog():
    """-> {id: app}. Uses a cached copy until Flathub's list changes."""
    src = appstream_file()
    if not src:
        return {}
    stamp = os.path.getmtime(src)
    try:
        with open(CATALOG) as f:
            data = json.load(f)
        if data.get("stamp") == stamp:
            return data["apps"]
    except (OSError, ValueError, KeyError):
        pass
    apps = parse_appstream(src)
    os.makedirs(CACHE, exist_ok=True)
    tmp = CATALOG + ".tmp"
    with open(tmp, "w") as f:
        json.dump({"stamp": stamp, "apps": apps}, f)
    os.replace(tmp, CATALOG)
    return apps


def installed():
    """-> {id: {"version":..., "scope": "user"/"system"}}"""
    out = {}
    for scope in ("user", "system"):
        rc, text, _ = run(["flatpak", f"--{scope}", "list", "--app",
                           "--columns=application,version"], timeout=30)
        if rc != 0:
            continue
        for line in text.splitlines():
            parts = line.split("\t")
            if parts and parts[0] and "." in parts[0]:
                out[parts[0]] = {"version": parts[1] if len(parts) > 1 else "", "scope": scope}
    return out


def updates():
    rc, text, _ = run(["flatpak", "--user", "remote-ls", "--updates", "--app",
                       "--columns=application"], timeout=120)
    if rc != 0:
        return []
    return [ln.strip() for ln in text.splitlines() if "." in ln]


def search(apps, query):
    q = query.lower().strip()
    if not q:
        return []
    words = q.split()
    scored = []
    for a in apps.values():
        name = a["name"].lower()
        hay = " ".join((name, a["summary"].lower(), a["id"].lower(),
                        " ".join(a["categories"]).lower(), a["developer"].lower()))
        if not all(w in hay for w in words):
            continue
        score = 0
        if name == q:
            score += 100
        elif name.startswith(q):
            score += 50
        elif q in name:
            score += 25
        if a["id"] in PICKS:
            score += 15
        if a.get("verified"):
            score += 5
        scored.append((-score, a["name"].lower(), a))
    scored.sort(key=lambda t: (t[0], t[1]))
    return [t[2] for t in scored[:120]]


def in_category(apps, cats):
    res = [a for a in apps.values() if cats & set(a["categories"])]
    res.sort(key=lambda a: (a["id"] not in PICKS, not a.get("verified"), a["name"].lower()))
    return res


def picks(apps):
    seen, out = set(), []
    for i in PICKS:
        if i in apps and i not in seen:
            seen.add(i)
            out.append(apps[i])
    return out


def action_command(action, app_id):
    base = ["flatpak", "--user", "-y", "--noninteractive"]
    if action == "install":
        return base[:2] + ["install"] + base[2:] + ["flathub", app_id]
    if action == "remove":
        return base[:2] + ["uninstall"] + base[2:] + [app_id]
    if action == "update":
        return base[:2] + ["update"] + base[2:] + ([app_id] if app_id else [])
    raise ValueError(action)


def screenshot_cache(url):
    os.makedirs(os.path.join(CACHE, "shots"), exist_ok=True)
    name = re.sub(r"[^A-Za-z0-9._-]+", "_", url)[-120:]
    return os.path.join(CACHE, "shots", name)
