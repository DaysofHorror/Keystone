"""Cell reference helpers: column letters, A1 parsing, Excel date serials."""
import datetime
import re

MAX_ROWS = 1048576
MAX_COLS = 16384

CELL_RE = re.compile(r"^\$?([A-Za-z]{1,3})\$?(\d+)$")


def col_name(c):
    """0 -> A, 25 -> Z, 26 -> AA"""
    s = ""
    c += 1
    while c:
        c, rem = divmod(c - 1, 26)
        s = chr(65 + rem) + s
    return s


def col_index(name):
    n = 0
    for ch in name.upper():
        n = n * 26 + (ord(ch) - 64)
    return n - 1


def cell_name(r, c):
    return f"{col_name(c)}{r + 1}"


def parse_cell(text):
    """'B3' or '$B$3' -> (row, col) 0-based, or None."""
    m = CELL_RE.match(text.strip())
    if not m:
        return None
    r, c = int(m.group(2)) - 1, col_index(m.group(1))
    if r < 0 or r >= MAX_ROWS or c >= MAX_COLS:
        return None
    return r, c


def parse_range(text):
    """'A1:B3' or 'A1' -> (r1, c1, r2, c2) normalised, or None."""
    parts = text.strip().split(":")
    if len(parts) == 1:
        p = parse_cell(parts[0])
        return (p[0], p[1], p[0], p[1]) if p else None
    if len(parts) == 2:
        a, b = parse_cell(parts[0]), parse_cell(parts[1])
        if a and b:
            return (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))
    return None


def range_name(r1, c1, r2, c2):
    if (r1, c1) == (r2, c2):
        return cell_name(r1, c1)
    return f"{cell_name(r1, c1)}:{cell_name(r2, c2)}"


# ------------------------------------------------------------- Excel dates
EPOCH = datetime.datetime(1899, 12, 30)


def to_serial(d):
    if isinstance(d, datetime.datetime):
        delta = d - EPOCH
        return delta.days + delta.seconds / 86400 + delta.microseconds / 86400e6
    if isinstance(d, datetime.date):
        return float((d - EPOCH.date()).days)
    if isinstance(d, datetime.time):
        return (d.hour * 3600 + d.minute * 60 + d.second) / 86400
    return d


def from_serial(n):
    n = float(n)
    return EPOCH + datetime.timedelta(days=n)


def quote_sheet(name):
    if re.match(r"^[A-Za-z_][A-Za-z0-9_.]*$", name) and not CELL_RE.match(name):
        return name
    return "'" + name.replace("'", "''") + "'"
