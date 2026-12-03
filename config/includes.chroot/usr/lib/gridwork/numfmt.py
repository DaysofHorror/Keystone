"""Excel-style number formats, and turning typed text into values (UK style)."""
import datetime
import math
import re

from refs import from_serial, to_serial

PRESETS = [
    ("General", "General"),
    ("Number", "#,##0.00"),
    ("Whole number", "#,##0"),
    ("Currency (£)", "£#,##0.00"),
    ("Currency, red negatives", "£#,##0.00;[Red]-£#,##0.00"),
    ("Percentage", "0%"),
    ("Percentage (2 dp)", "0.00%"),
    ("Short date", "dd/mm/yyyy"),
    ("Long date", "dddd d mmmm yyyy"),
    ("Date and time", "dd/mm/yyyy hh:mm"),
    ("Time", "hh:mm"),
    ("Scientific", "0.00E+00"),
    ("Text", "@"),
]

MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
DAYS = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
COLOURS = {"red": "#e5534b", "blue": "#539bf5", "green": "#57ab5a", "yellow": "#f2c94c",
           "magenta": "#d16dd8", "cyan": "#39c5cf", "black": None, "white": "#ffffff"}


def general(v):
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, (int, float)):
        if isinstance(v, float) and (math.isnan(v) or math.isinf(v)):
            return "#NUM!"
        if v == int(v) and abs(v) < 1e15:
            return str(int(v))
        a = abs(v)
        if a >= 1e11 or a < 1e-9:
            s = f"{v:.5E}"
            mant, exp = s.split("E")
            mant = mant.rstrip("0").rstrip(".")
            return f"{mant}E{exp[0]}{exp[1:].lstrip('0').zfill(2)}"
        s = f"{v:.10g}"
        if "e" in s:
            s = f"{v:.10f}".rstrip("0").rstrip(".")
        return s
    return str(v)


def _split_sections(fmt):
    sections, cur, q = [], "", False
    i = 0
    while i < len(fmt):
        ch = fmt[i]
        if ch == '"':
            q = not q
        if ch == "\\" and i + 1 < len(fmt):
            cur += fmt[i:i + 2]
            i += 2
            continue
        if ch == ";" and not q:
            sections.append(cur)
            cur = ""
        else:
            cur += ch
        i += 1
    sections.append(cur)
    return sections


def _strip_colour(sec):
    colour = None
    m = re.match(r"^\s*\[([A-Za-z]+)\]", sec)
    if m and m.group(1).lower() in COLOURS:
        colour = COLOURS[m.group(1).lower()]
        sec = sec[m.end():]
    # drop locale/condition brackets like [$-809] or [>100]
    sec = re.sub(r"\[\$[^\]]*\]|\[[<>=][^\]]*\]", "", sec)
    return sec, colour


def _literal(text):
    """Turn quoted strings and escapes into plain text."""
    out, i, q = "", 0, False
    while i < len(text):
        ch = text[i]
        if ch == '"':
            q = not q
        elif ch == "\\" and i + 1 < len(text):
            out += text[i + 1]
            i += 1
        elif ch in "_" and i + 1 < len(text):
            out += " "
            i += 1
        elif ch == "*" and not q:
            i += 1
        else:
            out += ch
        i += 1
    return out


def _is_date_format(sec):
    plain = re.sub(r'"[^"]*"|\\.', "", sec).lower()
    return bool(re.search(r"[dyhs]|am/pm|a/p", plain)) or bool(
        re.search(r"(?<![0#?])m(?![0#?])", plain) and not re.search(r"[0#]", plain))


def _format_date(v, sec):
    try:
        dt = from_serial(v)
    except (OverflowError, ValueError):
        return "#" * 8
    tokens = re.findall(r'"[^"]*"|\\.|yyyy|yy|mmmmm|mmmm|mmm|mm|m|dddd|ddd|dd|d|hh|h|ss|s|'
                        r'am/pm|AM/PM|a/p|A/P|\.0+|.', sec)
    has_ampm = any(t.lower() in ("am/pm", "a/p") for t in tokens)
    out = []
    for i, t in enumerate(tokens):
        low = t.lower()
        prev = next((x.lower() for x in reversed(tokens[:i]) if x.lower()[0] in "dhmsy"), "")
        nxt = next((x.lower() for x in tokens[i + 1:] if x.lower()[0] in "dhmsy"), "")
        if t.startswith('"'):
            out.append(t[1:-1])
        elif t.startswith("\\"):
            out.append(t[1:])
        elif low == "yyyy":
            out.append(f"{dt.year:04d}")
        elif low == "yy":
            out.append(f"{dt.year % 100:02d}")
        elif low in ("m", "mm") and (prev.startswith("h") or nxt.startswith("s")):
            out.append(f"{dt.minute:02d}" if low == "mm" else str(dt.minute))
        elif low == "mmmmm":
            out.append(MONTHS[dt.month - 1][0])
        elif low == "mmmm":
            out.append(MONTHS[dt.month - 1])
        elif low == "mmm":
            out.append(MONTHS[dt.month - 1][:3])
        elif low == "mm":
            out.append(f"{dt.month:02d}")
        elif low == "m":
            out.append(str(dt.month))
        elif low == "dddd":
            out.append(DAYS[dt.weekday()])
        elif low == "ddd":
            out.append(DAYS[dt.weekday()][:3])
        elif low == "dd":
            out.append(f"{dt.day:02d}")
        elif low == "d":
            out.append(str(dt.day))
        elif low in ("hh", "h"):
            h = dt.hour
            if has_ampm:
                h = h % 12 or 12
            out.append(f"{h:02d}" if low == "hh" else str(h))
        elif low == "ss":
            out.append(f"{dt.second:02d}")
        elif low == "s":
            out.append(str(dt.second))
        elif low == "am/pm":
            out.append("AM" if dt.hour < 12 else "PM")
        elif low == "a/p":
            out.append("A" if dt.hour < 12 else "P")
        elif low.startswith(".0"):
            out.append(("%.*f" % (len(low) - 1, dt.microsecond / 1e6))[1:])
        else:
            out.append(t)
    return "".join(out)


def _format_number(v, sec, signed=True):
    sec_plain = sec
    if re.search(r"[0#?]", re.sub(r'"[^"]*"|\\.', "", sec_plain)) is None:
        return _literal(sec_plain)
    # find the numeric core
    m = re.search(r"[0#?,.%]*[0#?][0#?,.]*(?:[eE][+-][0#]+)?", sec_plain)
    core = m.group(0)
    prefix = _literal(sec_plain[:m.start()])
    suffix = _literal(sec_plain[m.end():])
    pct = (prefix + suffix).count("%") + core.count("%")
    core = core.replace("%", "")
    val = v * (100 ** pct)
    neg = val < 0
    val = abs(val)

    sci = re.search(r"[eE]([+-])([0#]+)$", core)
    if sci:
        mant_fmt = core[:sci.start()]
        dec = len(mant_fmt.split(".")[1]) if "." in mant_fmt else 0
        if val == 0:
            exp = 0
        else:
            exp = int(math.floor(math.log10(val)))
        mant = val / (10 ** exp) if val else 0
        if round(mant, dec) >= 10:
            mant /= 10
            exp += 1
        body = f"{mant:.{dec}f}"
        sign = "+" if exp >= 0 else "-"
        if sci.group(1) == "-" and exp >= 0:
            sign = ""
        body += "E" + sign + str(abs(exp)).zfill(len(sci.group(2)))
    else:
        int_part, _, dec_part = core.partition(".")
        group = "," in int_part
        min_int = int_part.replace(",", "").count("0")
        req_dec = dec_part.count("0")
        opt_dec = dec_part.count("#") + dec_part.count("?")
        total_dec = req_dec + opt_dec
        rounded = round(val + 1e-12 if val else val, total_dec)
        s = f"{rounded:.{total_dec}f}"
        ip, _, dp = s.partition(".")
        if opt_dec:
            keep = dp[:req_dec]
            extra = dp[req_dec:].rstrip("0")
            dp = keep + extra
        ip = ip.lstrip("0")
        if len(ip) < min_int:
            ip = ip.zfill(min_int)
        if group and ip:
            ip = f"{int(ip):,}"
        body = ip + ("." + dp if dp else ("." if dec_part and not opt_dec and req_dec else ""))
        if body.endswith(".") and not req_dec:
            body = body[:-1]
        if body == "":
            body = "0" if min_int == 0 and not dp else body
    sign = "-" if neg and signed and float(re.sub(r"[^0-9.]", "", body.split("E")[0]) or 0) else ""
    return sign + prefix.replace("%", "") + body + suffix.replace("%", "") + "%" * pct


def format_value(v, fmt="General"):
    """Returns (text, colour_or_None)."""
    if v is None:
        return "", None
    if isinstance(v, bool):
        return ("TRUE" if v else "FALSE"), None
    if isinstance(v, str):
        if v.startswith("#") and v.endswith(("!", "?", "A")) and v.isupper():
            return v, None
        if fmt and fmt != "General" and "@" in fmt:
            sections = _split_sections(fmt)
            sec = sections[3] if len(sections) > 3 else sections[0]
            sec, colour = _strip_colour(sec)
            return _literal(sec).replace("@", v), colour
        return v, None
    if isinstance(v, (datetime.date, datetime.datetime, datetime.time)):
        v = to_serial(v)
    if not fmt or fmt == "General" or fmt == "@":
        return general(v), None
    sections = _split_sections(fmt)
    if v < 0 and len(sections) >= 2 and sections[1].strip():
        sec, signed = sections[1], False
    elif v == 0 and len(sections) >= 3 and sections[2].strip():
        sec, signed = sections[2], False
    else:
        sec, signed = sections[0], True
    sec, colour = _strip_colour(sec)
    if sec.strip().lower() == "general":
        return general(abs(v) if not signed else v), colour
    try:
        if _is_date_format(sec):
            return _format_date(v, sec), colour
        return _format_number(v if signed else abs(v), sec, signed), colour
    except (ValueError, OverflowError, ZeroDivisionError):
        return general(v), colour


def is_date_format(fmt):
    if not fmt or fmt == "General":
        return False
    sec, _ = _strip_colour(_split_sections(fmt)[0])
    return _is_date_format(sec)


# -------------------------------------------------------- typed input
DATE_RES = [
    (re.compile(r"^(\d{1,2})/(\d{1,2})/(\d{2}|\d{4})$"), "dmy", "dd/mm/yyyy"),
    (re.compile(r"^(\d{1,2})-(\d{1,2})-(\d{2}|\d{4})$"), "dmy", "dd/mm/yyyy"),
    (re.compile(r"^(\d{4})-(\d{1,2})-(\d{1,2})$"), "ymd", "dd/mm/yyyy"),
    (re.compile(r"^(\d{1,2})\s+([A-Za-z]{3,9})\s+(\d{2}|\d{4})$"), "dMy", "d mmmm yyyy"),
    (re.compile(r"^(\d{1,2})/(\d{1,2})$"), "dm", "dd/mm/yyyy"),
]
TIME_RE = re.compile(r"^(\d{1,2}):(\d{2})(?::(\d{2}))?\s*([AaPp][Mm])?$")


def _year(y):
    y = int(y)
    if y < 100:
        y += 2000 if y < 30 else 1900
    return y


def parse_input(text):
    """Typed text -> (value, number_format or None). Formulas are handled elsewhere."""
    if text is None:
        return None, None
    t = text.strip()
    if t == "":
        return None, None
    if text.startswith("'"):
        return text[1:], "@"
    up = t.upper()
    if up in ("TRUE", "FALSE"):
        return up == "TRUE", None
    # numbers, currency, percentages
    m = re.match(r"^([-+]?)\s*(£|\$|€)?\s*([-+]?)(\d[\d,]*\.?\d*|\.\d+)(?:[eE]([-+]?\d+))?\s*(%?)$", t)
    if m:
        sign = -1 if "-" in (m.group(1) + m.group(3)) else 1
        digits = m.group(4)
        if "," in digits and not re.match(r"^\d{1,3}(,\d{3})*(\.\d*)?$", digits):
            return text, None
        num = float(digits.replace(",", "")) * sign
        if m.group(5):
            num *= 10 ** int(m.group(5))
        fmt = None
        if m.group(6):
            num /= 100
            fmt = "0%" if "." not in digits else "0.00%"
        elif m.group(2):
            fmt = {"£": "£#,##0.00", "$": "$#,##0.00", "€": "€#,##0.00"}[m.group(2)]
        elif "," in digits:
            fmt = "#,##0" if "." not in digits else "#,##0.00"
        return num, fmt
    # dates (UK: day first)
    for rx, order, fmt in DATE_RES:
        m = rx.match(t)
        if not m:
            continue
        try:
            if order == "dmy":
                d = datetime.date(_year(m.group(3)), int(m.group(2)), int(m.group(1)))
            elif order == "ymd":
                d = datetime.date(int(m.group(1)), int(m.group(2)), int(m.group(3)))
            elif order == "dm":
                d = datetime.date(datetime.date.today().year, int(m.group(2)), int(m.group(1)))
            else:
                mon = next(i for i, n in enumerate(MONTHS)
                           if n.lower().startswith(m.group(2).lower()[:3])) + 1
                d = datetime.date(_year(m.group(3)), mon, int(m.group(1)))
            return to_serial(d), fmt
        except (ValueError, StopIteration):
            pass
    m = TIME_RE.match(t)
    if m:
        h, mi, s = int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)
        if m.group(4):
            h = h % 12 + (12 if m.group(4).lower() == "pm" else 0)
        if h < 24 and mi < 60 and s < 60:
            return (h * 3600 + mi * 60 + s) / 86400, "hh:mm" if not m.group(3) else "hh:mm:ss"
    return text, None
