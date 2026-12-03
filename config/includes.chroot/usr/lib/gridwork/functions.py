"""Gridwork worksheet functions (Excel compatible)."""
import calendar
import datetime
import math
import random
import re
import statistics

from formula import (DIV0, NA, NUM, REF, VALUE, Array, RangeRef, XLError, compare,
                     elementwise, to_bool, to_number, to_text)
from refs import from_serial, to_serial

FUNCTIONS = {}


def fn(*names):
    def deco(f):
        for n in names:
            FUNCTIONS[n] = f
        return f
    return deco


# ---------------------------------------------------------------- helpers
def first_error(values):
    for v in values:
        if isinstance(v, XLError):
            return v
    return None


def numbers(args):
    """Numbers from args the way SUM/AVERAGE see them. Returns list or XLError."""
    out = []
    for a in args:
        if isinstance(a, Array):
            for v in a.flat():
                if isinstance(v, XLError):
                    return v
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    out.append(float(v))
        elif a is None:
            continue
        else:
            n = to_number(a)
            if isinstance(n, XLError):
                return n
            out.append(n)
    return out


def values(args):
    for a in args:
        if isinstance(a, Array):
            yield from a.flat()
        else:
            yield a


def scalar(v):
    if isinstance(v, Array):
        return v.first()
    return v


def num_arg(v, default=None):
    v = scalar(v)
    if v is None and default is not None:
        return default
    return to_number(v)


def int_arg(v, default=None):
    n = num_arg(v, default)
    if isinstance(n, XLError):
        return n
    return int(math.floor(n)) if n >= 0 else int(math.ceil(n))


def text_arg(v):
    v = scalar(v)
    if isinstance(v, XLError):
        return v
    return to_text(v)


def as_array(v):
    if isinstance(v, Array):
        return v
    return Array([[v]])


def wildcard_regex(pattern):
    out = ""
    i = 0
    while i < len(pattern):
        ch = pattern[i]
        if ch == "~" and i + 1 < len(pattern):
            out += re.escape(pattern[i + 1])
            i += 2
            continue
        if ch == "*":
            out += ".*"
        elif ch == "?":
            out += "."
        else:
            out += re.escape(ch)
        i += 1
    return re.compile("^" + out + "$", re.I | re.S)


def make_criteria(crit):
    """Turn an *IF criteria ("<5", "apple*", 10) into a test function."""
    crit = scalar(crit)
    if isinstance(crit, (int, float)) and not isinstance(crit, bool):
        return lambda v: isinstance(v, (int, float)) and not isinstance(v, bool) and v == crit
    if isinstance(crit, bool):
        return lambda v: v is crit
    if crit is None:
        return lambda v: v is None or v == ""
    s = str(crit)
    m = re.match(r"^(<=|>=|<>|=|<|>)?(.*)$", s, re.S)
    op, rest = m.group(1) or "=", m.group(2)
    from numfmt import parse_input
    target, _f = parse_input(rest) if rest != "" else (None, None)
    if isinstance(target, float):
        def test(v):
            if isinstance(v, bool) or not isinstance(v, (int, float)):
                n = to_number(v) if isinstance(v, str) else None
                if not isinstance(n, float):
                    return op == "<>"
                v = n
            return {"=": v == target, "<>": v != target, "<": v < target, ">": v > target,
                    "<=": v <= target, ">=": v >= target}[op]
        return test
    if op in ("=", "<>"):
        if rest == "":
            if op == "=":
                return lambda v: v is None or v == ""
            return lambda v: not (v is None or v == "")
        rx = wildcard_regex(rest)

        def test(v):
            ok = isinstance(v, str) and bool(rx.match(v)) or \
                (isinstance(v, bool) and rest.upper() == ("TRUE" if v else "FALSE"))
            return ok if op == "=" else not ok
        return test

    def test(v):
        if not isinstance(v, str):
            return False
        c = compare(v, rest)
        return {"<": c < 0, ">": c > 0, "<=": c <= 0, ">=": c >= 0}[op]
    return test


def ifs_mask(pairs):
    """pairs = [(range, criteria), ...] -> list of booleans over the flattened ranges."""
    mask = None
    size = None
    for rng, crit in pairs:
        arr = as_array(rng)
        flat = list(arr.flat())
        if size is None:
            size = len(flat)
            mask = [True] * size
        elif len(flat) != size:
            return VALUE
        test = make_criteria(crit)
        mask = [m and test(v) for m, v in zip(mask, flat)]
    return mask or []


def date_of(v):
    n = num_arg(v)
    if isinstance(n, XLError):
        return n
    if n < 0:
        return NUM
    return from_serial(n)


# ---------------------------------------------------------------- maths
@fn("SUM")
def f_sum(ev, sh, a):
    ns = numbers(a)
    return ns if isinstance(ns, XLError) else math.fsum(ns)


@fn("PRODUCT")
def f_product(ev, sh, a):
    ns = numbers(a)
    if isinstance(ns, XLError):
        return ns
    return math.prod(ns) if ns else 0.0


@fn("AVERAGE")
def f_average(ev, sh, a):
    ns = numbers(a)
    if isinstance(ns, XLError):
        return ns
    return math.fsum(ns) / len(ns) if ns else DIV0


@fn("MIN")
def f_min(ev, sh, a):
    ns = numbers(a)
    return ns if isinstance(ns, XLError) else (min(ns) if ns else 0.0)


@fn("MAX")
def f_max(ev, sh, a):
    ns = numbers(a)
    return ns if isinstance(ns, XLError) else (max(ns) if ns else 0.0)


@fn("COUNT")
def f_count(ev, sh, a):
    n = 0
    for arg in a:
        if isinstance(arg, Array):
            n += sum(1 for v in arg.flat()
                     if isinstance(v, (int, float)) and not isinstance(v, bool))
        elif isinstance(to_number(arg), float) and arg is not None:
            n += 1
    return float(n)


@fn("COUNTA")
def f_counta(ev, sh, a):
    return float(sum(1 for v in values(a) if v is not None and v != ""))


@fn("COUNTBLANK")
def f_countblank(ev, sh, a):
    return float(sum(1 for v in values(a) if v is None or v == ""))


@fn("SUMIF")
def f_sumif(ev, sh, a):
    rng, crit = as_array(a[0]), a[1]
    sumr = as_array(a[2]) if len(a) > 2 else rng
    test = make_criteria(crit)
    total = 0.0
    for r in range(rng.height):
        for c in range(rng.width):
            if test(rng.rows[r][c]):
                v = sumr.rows[r][c] if r < sumr.height and c < sumr.width else None
                if isinstance(v, XLError):
                    return v
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    total += v
    return total


@fn("SUMIFS")
def f_sumifs(ev, sh, a):
    sumr = list(as_array(a[0]).flat())
    mask = ifs_mask(list(zip(a[1::2], a[2::2])))
    if isinstance(mask, XLError) or len(mask) != len(sumr):
        return VALUE
    return math.fsum(v for v, m in zip(sumr, mask)
                     if m and isinstance(v, (int, float)) and not isinstance(v, bool))


@fn("COUNTIF")
def f_countif(ev, sh, a):
    test = make_criteria(a[1])
    return float(sum(1 for v in as_array(a[0]).flat() if test(v)))


@fn("COUNTIFS")
def f_countifs(ev, sh, a):
    mask = ifs_mask(list(zip(a[0::2], a[1::2])))
    return mask if isinstance(mask, XLError) else float(sum(mask))


@fn("AVERAGEIF")
def f_averageif(ev, sh, a):
    rng = as_array(a[0])
    avg = as_array(a[2]) if len(a) > 2 else rng
    test = make_criteria(a[1])
    picked = []
    for r in range(rng.height):
        for c in range(rng.width):
            if test(rng.rows[r][c]) and r < avg.height and c < avg.width:
                v = avg.rows[r][c]
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    picked.append(v)
    return math.fsum(picked) / len(picked) if picked else DIV0


@fn("AVERAGEIFS")
def f_averageifs(ev, sh, a):
    vals = list(as_array(a[0]).flat())
    mask = ifs_mask(list(zip(a[1::2], a[2::2])))
    if isinstance(mask, XLError) or len(mask) != len(vals):
        return VALUE
    picked = [v for v, m in zip(vals, mask)
              if m and isinstance(v, (int, float)) and not isinstance(v, bool)]
    return math.fsum(picked) / len(picked) if picked else DIV0


def _minmaxifs(which):
    def f(ev, sh, a):
        vals = list(as_array(a[0]).flat())
        mask = ifs_mask(list(zip(a[1::2], a[2::2])))
        if isinstance(mask, XLError) or len(mask) != len(vals):
            return VALUE
        picked = [v for v, m in zip(vals, mask)
                  if m and isinstance(v, (int, float)) and not isinstance(v, bool)]
        return which(picked) if picked else 0.0
    return f


FUNCTIONS["MAXIFS"] = _minmaxifs(max)
FUNCTIONS["MINIFS"] = _minmaxifs(min)


@fn("SUMPRODUCT")
def f_sumproduct(ev, sh, a):
    arrays = [as_array(x) for x in a]
    if not arrays:
        return VALUE
    h, w = arrays[0].height, arrays[0].width
    if any(x.height != h or x.width != w for x in arrays):
        return VALUE
    total = 0.0
    for r in range(h):
        for c in range(w):
            p = 1.0
            for x in arrays:
                v = x.rows[r][c]
                if isinstance(v, XLError):
                    return v
                if isinstance(v, bool):
                    v = 1.0 if v else 0.0
                p *= v if isinstance(v, (int, float)) else 0.0
            total += p
    return total


def _round(x, digits, mode):
    n = num_arg(x)
    d = int_arg(digits, 0)
    for v in (n, d):
        if isinstance(v, XLError):
            return v
    factor = 10 ** d
    y = n * factor
    if mode == "half":
        r = math.floor(abs(y) + 0.5 + 1e-9) * (1 if y >= 0 else -1)
    elif mode == "up":
        r = math.ceil(abs(y) - 1e-9) * (1 if y >= 0 else -1)
    else:
        r = math.floor(abs(y) + 1e-9) * (1 if y >= 0 else -1)
    return r / factor


FUNCTIONS["ROUND"] = lambda ev, sh, a: _round(a[0], a[1] if len(a) > 1 else 0, "half")
FUNCTIONS["ROUNDUP"] = lambda ev, sh, a: _round(a[0], a[1] if len(a) > 1 else 0, "up")
FUNCTIONS["ROUNDDOWN"] = lambda ev, sh, a: _round(a[0], a[1] if len(a) > 1 else 0, "down")
FUNCTIONS["TRUNC"] = lambda ev, sh, a: _round(a[0], a[1] if len(a) > 1 else 0, "down")


def unary_math(func):
    return lambda ev, sh, a: elementwise(func, [a[0]])


FUNCTIONS["INT"] = unary_math(lambda x: float(math.floor(x)))
FUNCTIONS["ABS"] = unary_math(abs)
FUNCTIONS["SIGN"] = unary_math(lambda x: float((x > 0) - (x < 0)))
FUNCTIONS["SQRT"] = unary_math(lambda x: math.sqrt(x) if x >= 0 else NUM)
FUNCTIONS["EXP"] = unary_math(math.exp)
FUNCTIONS["LN"] = unary_math(lambda x: math.log(x) if x > 0 else NUM)
FUNCTIONS["LOG10"] = unary_math(lambda x: math.log10(x) if x > 0 else NUM)
FUNCTIONS["FACT"] = unary_math(lambda x: float(math.factorial(int(x))) if x >= 0 else NUM)
FUNCTIONS["EVEN"] = unary_math(lambda x: float(math.ceil(abs(x) / 2) * 2 * (1 if x >= 0 else -1)))
FUNCTIONS["ODD"] = unary_math(
    lambda x: float((math.ceil((abs(x) + 1) / 2) * 2 - 1) * (1 if x >= 0 else -1)))
FUNCTIONS["SIN"] = unary_math(math.sin)
FUNCTIONS["COS"] = unary_math(math.cos)
FUNCTIONS["TAN"] = unary_math(math.tan)
FUNCTIONS["RADIANS"] = unary_math(math.radians)
FUNCTIONS["DEGREES"] = unary_math(math.degrees)


@fn("LOG")
def f_log(ev, sh, a):
    x = num_arg(a[0])
    base = num_arg(a[1], 10.0) if len(a) > 1 else 10.0
    if isinstance(x, XLError):
        return x
    if x <= 0 or base <= 0 or base == 1:
        return NUM
    return math.log(x, base)


@fn("MOD")
def f_mod(ev, sh, a):
    return elementwise(lambda x, y: DIV0 if y == 0 else x - y * math.floor(x / y), a[:2])


@fn("POWER")
def f_power(ev, sh, a):
    from formula import binop
    return binop("^", a[0], a[1])


@fn("QUOTIENT")
def f_quotient(ev, sh, a):
    return elementwise(lambda x, y: DIV0 if y == 0 else float(int(x / y)), a[:2])


@fn("PI")
def f_pi(ev, sh, a):
    return math.pi


@fn("RAND")
def f_rand(ev, sh, a):
    return random.random()


@fn("RANDBETWEEN")
def f_randbetween(ev, sh, a):
    lo, hi = num_arg(a[0]), num_arg(a[1])
    if isinstance(lo, XLError) or isinstance(hi, XLError):
        return VALUE
    return float(random.randint(math.ceil(lo), math.floor(hi)))


def _ceil_floor(up):
    def f(ev, sh, a):
        x = num_arg(a[0])
        sig = num_arg(a[1], 1.0) if len(a) > 1 else 1.0
        if isinstance(x, XLError) or isinstance(sig, XLError):
            return VALUE
        if sig == 0:
            return 0.0
        q = x / sig
        return (math.ceil(q - 1e-12) if up else math.floor(q + 1e-12)) * sig
    return f


FUNCTIONS["CEILING"] = FUNCTIONS["CEILING.MATH"] = _ceil_floor(True)
FUNCTIONS["FLOOR"] = FUNCTIONS["FLOOR.MATH"] = _ceil_floor(False)


@fn("MROUND")
def f_mround(ev, sh, a):
    x, m = num_arg(a[0]), num_arg(a[1])
    if isinstance(x, XLError) or isinstance(m, XLError):
        return VALUE
    if m == 0:
        return 0.0
    return math.floor(x / m + 0.5) * m


@fn("GCD")
def f_gcd(ev, sh, a):
    ns = numbers(a)
    return ns if isinstance(ns, XLError) else float(math.gcd(*[int(n) for n in ns]))


@fn("LCM")
def f_lcm(ev, sh, a):
    ns = numbers(a)
    return ns if isinstance(ns, XLError) else float(math.lcm(*[int(n) for n in ns]))


@fn("MEDIAN")
def f_median(ev, sh, a):
    ns = numbers(a)
    return ns if isinstance(ns, XLError) else (statistics.median(ns) if ns else NUM)


@fn("MODE", "MODE.SNGL")
def f_mode(ev, sh, a):
    ns = numbers(a)
    if isinstance(ns, XLError):
        return ns
    counts = {}
    for n in ns:
        counts[n] = counts.get(n, 0) + 1
    best = max(counts.values(), default=0)
    if best < 2:
        return NA
    return next(n for n in ns if counts[n] == best)


def _stat(func, minimum):
    def f(ev, sh, a):
        ns = numbers(a)
        if isinstance(ns, XLError):
            return ns
        if len(ns) < minimum:
            return DIV0
        return func(ns)
    return f


FUNCTIONS["STDEV"] = FUNCTIONS["STDEV.S"] = _stat(statistics.stdev, 2)
FUNCTIONS["STDEVP"] = FUNCTIONS["STDEV.P"] = _stat(statistics.pstdev, 1)
FUNCTIONS["VAR"] = FUNCTIONS["VAR.S"] = _stat(statistics.variance, 2)
FUNCTIONS["VARP"] = FUNCTIONS["VAR.P"] = _stat(statistics.pvariance, 1)


def _kth(largest):
    def f(ev, sh, a):
        ns = numbers([a[0]])
        k = int_arg(a[1])
        if isinstance(ns, XLError) or isinstance(k, XLError):
            return VALUE
        if k < 1 or k > len(ns):
            return NUM
        return sorted(ns, reverse=largest)[k - 1]
    return f


FUNCTIONS["LARGE"] = _kth(True)
FUNCTIONS["SMALL"] = _kth(False)


@fn("RANK", "RANK.EQ")
def f_rank(ev, sh, a):
    x = num_arg(a[0])
    ns = numbers([a[1]])
    order = num_arg(a[2], 0.0) if len(a) > 2 else 0.0
    if isinstance(x, XLError) or isinstance(ns, XLError):
        return NA
    if x not in ns:
        return NA
    ordered = sorted(ns, reverse=(order == 0))
    return float(ordered.index(x) + 1)


@fn("PERCENTILE", "PERCENTILE.INC")
def f_percentile(ev, sh, a):
    ns = numbers([a[0]])
    k = num_arg(a[1])
    if isinstance(ns, XLError) or isinstance(k, XLError) or not ns:
        return NUM
    if k < 0 or k > 1:
        return NUM
    ns.sort()
    pos = k * (len(ns) - 1)
    lo = int(math.floor(pos))
    hi = min(lo + 1, len(ns) - 1)
    return ns[lo] + (ns[hi] - ns[lo]) * (pos - lo)


@fn("SUBTOTAL")
def f_subtotal(ev, sh, a):
    code = int_arg(a[0])
    if isinstance(code, XLError):
        return VALUE
    names = {1: "AVERAGE", 2: "COUNT", 3: "COUNTA", 4: "MAX", 5: "MIN", 6: "PRODUCT",
             7: "STDEV", 8: "STDEVP", 9: "SUM", 10: "VAR", 11: "VARP"}
    name = names.get(code % 100)
    if not name:
        return VALUE
    return FUNCTIONS[name](ev, sh, a[1:])


# ---------------------------------------------------------------- logic
@fn("IF")
def f_if(ev, sh, a):
    cond = to_bool(a[0])
    if isinstance(cond, XLError):
        return cond
    if cond:
        return a[1] if len(a) > 1 else True
    return a[2] if len(a) > 2 else False


@fn("IFS")
def f_ifs(ev, sh, a):
    for cond, val in zip(a[0::2], a[1::2]):
        b = to_bool(cond)
        if isinstance(b, XLError):
            return b
        if b:
            return val
    return NA


@fn("IFERROR")
def f_iferror(ev, sh, a):
    return a[1] if isinstance(scalar(a[0]), XLError) else a[0]


@fn("IFNA")
def f_ifna(ev, sh, a):
    return a[1] if scalar(a[0]) == NA else a[0]


@fn("AND")
def f_and(ev, sh, a):
    vals = [v for v in values(a) if v is not None and not isinstance(v, str)]
    err = first_error(vals)
    if err:
        return err
    return all(to_bool(v) for v in vals) if vals else VALUE


@fn("OR")
def f_or(ev, sh, a):
    vals = [v for v in values(a) if v is not None and not isinstance(v, str)]
    err = first_error(vals)
    if err:
        return err
    return any(to_bool(v) for v in vals) if vals else VALUE


@fn("XOR")
def f_xor(ev, sh, a):
    vals = [to_bool(v) for v in values(a) if v is not None and not isinstance(v, str)]
    return sum(1 for v in vals if v is True) % 2 == 1


@fn("NOT")
def f_not(ev, sh, a):
    b = to_bool(a[0])
    return b if isinstance(b, XLError) else not b


@fn("TRUE")
def f_true(ev, sh, a):
    return True


@fn("FALSE")
def f_false(ev, sh, a):
    return False


@fn("SWITCH")
def f_switch(ev, sh, a):
    target = scalar(a[0])
    rest = a[1:]
    pairs = len(rest) // 2
    for i in range(pairs):
        if compare(target, scalar(rest[2 * i])) == 0:
            return rest[2 * i + 1]
    return rest[-1] if len(rest) % 2 == 1 else NA


# ---------------------------------------------------------------- lookup
def _match_pos(lookup, items, mode):
    """mode: 0 exact (wildcards for text), 1 largest <= (sorted asc), -1 smallest >= ."""
    lookup = scalar(lookup)
    if mode == 0:
        if isinstance(lookup, str) and any(ch in lookup for ch in "*?~"):
            rx = wildcard_regex(lookup)
            for i, v in enumerate(items):
                if isinstance(v, str) and rx.match(v):
                    return i
            return None
        for i, v in enumerate(items):
            if v is not None and compare(v, lookup) == 0:
                return i
        return None
    best = None
    for i, v in enumerate(items):
        if v is None:
            continue
        if isinstance(v, str) != isinstance(lookup, str):
            continue
        c = compare(v, lookup)
        if mode == 1:
            if c <= 0:
                best = i
            else:
                break
        else:
            if c >= 0:
                best = i
            else:
                break
    return best


@fn("VLOOKUP")
def f_vlookup(ev, sh, a):
    table = as_array(a[1])
    col = int_arg(a[2])
    approx = to_bool(a[3]) if len(a) > 3 and a[3] is not None else True
    if isinstance(col, XLError):
        return col
    if col < 1 or col > table.width:
        return REF
    first = [row[0] for row in table.rows]
    pos = _match_pos(a[0], first, 1 if approx is True else 0)
    if pos is None:
        return NA
    return table.rows[pos][col - 1]


@fn("HLOOKUP")
def f_hlookup(ev, sh, a):
    table = as_array(a[1])
    row = int_arg(a[2])
    approx = to_bool(a[3]) if len(a) > 3 and a[3] is not None else True
    if isinstance(row, XLError):
        return row
    if row < 1 or row > table.height:
        return REF
    pos = _match_pos(a[0], table.rows[0], 1 if approx is True else 0)
    if pos is None:
        return NA
    return table.rows[row - 1][pos]


@fn("MATCH")
def f_match(ev, sh, a):
    arr = as_array(a[1])
    items = list(arr.flat())
    mode = int_arg(a[2], 1) if len(a) > 2 else 1
    pos = _match_pos(a[0], items, mode)
    return NA if pos is None else float(pos + 1)


@fn("XMATCH")
def f_xmatch(ev, sh, a):
    items = list(as_array(a[1]).flat())
    pos = _match_pos(a[0], items, 0)
    return NA if pos is None else float(pos + 1)


@fn("XLOOKUP")
def f_xlookup(ev, sh, a):
    look = as_array(a[1])
    ret = as_array(a[2])
    not_found = a[3] if len(a) > 3 and a[3] is not None else NA
    mode = int_arg(a[4], 0) if len(a) > 4 and a[4] is not None else 0
    items = list(look.flat())
    if mode == 0 or mode == 2:
        pos = _match_pos(a[0], items, 0)
    else:
        # -1 exact or next smaller, 1 exact or next larger (unsorted allowed)
        target = scalar(a[0])
        pos = _match_pos(target, items, 0)
        if pos is None:
            best = None
            for i, v in enumerate(items):
                if v is None or isinstance(v, str) != isinstance(target, str):
                    continue
                c = compare(v, target)
                if mode == -1 and c < 0 and (best is None or compare(v, items[best]) > 0):
                    best = i
                if mode == 1 and c > 0 and (best is None or compare(v, items[best]) < 0):
                    best = i
            pos = best
    if pos is None:
        return not_found
    if look.width == 1:
        if ret.width == 1:
            return ret.rows[pos][0]
        return Array([ret.rows[pos]])
    if ret.height == 1:
        return ret.rows[0][pos]
    return Array([[row[pos]] for row in ret.rows])


@fn("INDEX")
def f_index(ev, sh, a):
    arr = as_array(a[0])
    r = int_arg(a[1], 0) if len(a) > 1 else 0
    c = int_arg(a[2], 0) if len(a) > 2 else 0
    if isinstance(r, XLError) or isinstance(c, XLError):
        return VALUE
    if arr.height == 1 and len(a) == 2:
        r, c = 1, r
    if r < 0 or c < 0 or r > arr.height or c > arr.width:
        return REF
    if r == 0 and c == 0:
        return arr
    if r == 0:
        return Array([[row[c - 1]] for row in arr.rows])
    if c == 0:
        if arr.width == 1:
            return arr.rows[r - 1][0]
        return Array([arr.rows[r - 1]])
    return arr.rows[r - 1][c - 1]


@fn("CHOOSE")
def f_choose(ev, sh, a):
    i = int_arg(a[0])
    if isinstance(i, XLError):
        return i
    if i < 1 or i >= len(a):
        return VALUE
    return a[i]


@fn("ROW")
def f_row(ev, sh, a):
    if a and isinstance(a[0], RangeRef):
        return float(a[0].r1 + 1)
    if a:
        return VALUE
    return float(ev.current[1] + 1) if ev.current else VALUE


@fn("COLUMN")
def f_column(ev, sh, a):
    if a and isinstance(a[0], RangeRef):
        return float(a[0].c1 + 1)
    if a:
        return VALUE
    return float(ev.current[2] + 1) if ev.current else VALUE


@fn("ROWS")
def f_rows(ev, sh, a):
    return float(as_array(a[0]).height) if not isinstance(a[0], RangeRef) else \
        float(a[0].r2 - a[0].r1 + 1)


@fn("COLUMNS")
def f_columns(ev, sh, a):
    return float(as_array(a[0]).width) if not isinstance(a[0], RangeRef) else \
        float(a[0].c2 - a[0].c1 + 1)


@fn("TRANSPOSE")
def f_transpose(ev, sh, a):
    arr = as_array(a[0])
    return Array([list(col) for col in zip(*arr.rows)])


# ---------------------------------------------------------------- text
@fn("CONCAT", "CONCATENATE")
def f_concat(ev, sh, a):
    vals = list(values(a))
    err = first_error(vals)
    return err if err else "".join(to_text(v) for v in vals)


@fn("TEXTJOIN")
def f_textjoin(ev, sh, a):
    sep = text_arg(a[0])
    skip = to_bool(a[1])
    vals = list(values(a[2:]))
    err = first_error(vals)
    if err:
        return err
    parts = [to_text(v) for v in vals if not (skip and (v is None or v == ""))]
    return sep.join(parts)


@fn("LEFT")
def f_left(ev, sh, a):
    s, n = text_arg(a[0]), int_arg(a[1], 1) if len(a) > 1 else 1
    if isinstance(s, XLError) or isinstance(n, XLError):
        return VALUE
    return s[:max(0, n)]


@fn("RIGHT")
def f_right(ev, sh, a):
    s, n = text_arg(a[0]), int_arg(a[1], 1) if len(a) > 1 else 1
    if isinstance(s, XLError) or isinstance(n, XLError):
        return VALUE
    return s[-n:] if n > 0 else ""


@fn("MID")
def f_mid(ev, sh, a):
    s, start, n = text_arg(a[0]), int_arg(a[1]), int_arg(a[2])
    if any(isinstance(x, XLError) for x in (s, start, n)) or start < 1 or n < 0:
        return VALUE
    return s[start - 1:start - 1 + n]


@fn("LEN")
def f_len(ev, sh, a):
    s = text_arg(a[0])
    return s if isinstance(s, XLError) else float(len(s))


FUNCTIONS["UPPER"] = lambda ev, sh, a: (lambda s: s if isinstance(s, XLError) else s.upper())(
    text_arg(a[0]))
FUNCTIONS["LOWER"] = lambda ev, sh, a: (lambda s: s if isinstance(s, XLError) else s.lower())(
    text_arg(a[0]))
FUNCTIONS["PROPER"] = lambda ev, sh, a: (lambda s: s if isinstance(s, XLError) else
                                         re.sub(r"[A-Za-z]+", lambda m: m.group(0).capitalize(),
                                                s))(text_arg(a[0]))


@fn("TRIM")
def f_trim(ev, sh, a):
    s = text_arg(a[0])
    return s if isinstance(s, XLError) else re.sub(" +", " ", s.strip(" "))


@fn("SUBSTITUTE")
def f_substitute(ev, sh, a):
    s, old, new = text_arg(a[0]), text_arg(a[1]), text_arg(a[2])
    if any(isinstance(x, XLError) for x in (s, old, new)):
        return VALUE
    if old == "":
        return s
    if len(a) > 3:
        n = int_arg(a[3])
        idx = -1
        for _ in range(n):
            idx = s.find(old, idx + 1)
            if idx < 0:
                return s
        return s[:idx] + new + s[idx + len(old):]
    return s.replace(old, new)


@fn("REPLACE")
def f_replace(ev, sh, a):
    s, start, n, new = text_arg(a[0]), int_arg(a[1]), int_arg(a[2]), text_arg(a[3])
    if any(isinstance(x, XLError) for x in (s, start, n, new)):
        return VALUE
    return s[:start - 1] + new + s[start - 1 + n:]


def _find(case):
    def f(ev, sh, a):
        needle, hay = text_arg(a[0]), text_arg(a[1])
        start = int_arg(a[2], 1) if len(a) > 2 else 1
        if any(isinstance(x, XLError) for x in (needle, hay, start)):
            return VALUE
        if case:
            i = hay.find(needle, start - 1)
        else:
            if any(ch in needle for ch in "*?"):
                rx = re.compile(wildcard_regex(needle).pattern[1:-1], re.I | re.S)
                m = rx.search(hay, start - 1)
                i = m.start() if m else -1
            else:
                i = hay.lower().find(needle.lower(), start - 1)
        return VALUE if i < 0 else float(i + 1)
    return f


FUNCTIONS["FIND"] = _find(True)
FUNCTIONS["SEARCH"] = _find(False)


@fn("TEXT")
def f_text(ev, sh, a):
    from numfmt import format_value
    v = scalar(a[0])
    fmt = text_arg(a[1])
    if isinstance(v, XLError):
        return v
    n = to_number(v) if isinstance(v, str) else v
    if isinstance(n, XLError):
        return to_text(v)
    return format_value(n, fmt)[0]


@fn("VALUE", "NUMBERVALUE")
def f_value(ev, sh, a):
    v = scalar(a[0])
    if isinstance(v, (int, float)) and not isinstance(v, bool):
        return float(v)
    return to_number(to_text(v))


@fn("REPT")
def f_rept(ev, sh, a):
    s, n = text_arg(a[0]), int_arg(a[1])
    if isinstance(s, XLError) or isinstance(n, XLError) or n < 0:
        return VALUE
    return s * n


@fn("EXACT")
def f_exact(ev, sh, a):
    return text_arg(a[0]) == text_arg(a[1])


@fn("CHAR")
def f_char(ev, sh, a):
    n = int_arg(a[0])
    return VALUE if isinstance(n, XLError) or not 1 <= n <= 255 else bytes([n]).decode("latin-1")


@fn("CODE")
def f_code(ev, sh, a):
    s = text_arg(a[0])
    return VALUE if isinstance(s, XLError) or not s else float(ord(s[0]))


@fn("T")
def f_t(ev, sh, a):
    v = scalar(a[0])
    return v if isinstance(v, str) else ""


@fn("N")
def f_n(ev, sh, a):
    v = scalar(a[0])
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    return float(v) if isinstance(v, (int, float)) else 0.0


# ---------------------------------------------------------------- dates
def _serial(d):
    return to_serial(d)


@fn("TODAY")
def f_today(ev, sh, a):
    return _serial(datetime.date.today())


@fn("NOW")
def f_now(ev, sh, a):
    return _serial(datetime.datetime.now())


@fn("DATE")
def f_date(ev, sh, a):
    y, m, d = int_arg(a[0]), int_arg(a[1]), int_arg(a[2])
    if any(isinstance(x, XLError) for x in (y, m, d)):
        return VALUE
    if y < 1900:
        y += 1900
    y += (m - 1) // 12
    m = (m - 1) % 12 + 1
    try:
        base = datetime.date(y, m, 1)
    except ValueError:
        return NUM
    return _serial(base) + d - 1


@fn("TIME")
def f_time(ev, sh, a):
    h, m, s = num_arg(a[0]), num_arg(a[1]), num_arg(a[2])
    if any(isinstance(x, XLError) for x in (h, m, s)):
        return VALUE
    return ((h * 3600 + m * 60 + s) / 86400) % 1


def _part(getter):
    def f(ev, sh, a):
        d = date_of(a[0])
        return d if isinstance(d, XLError) else float(getter(d))
    return f


FUNCTIONS["YEAR"] = _part(lambda d: d.year)
FUNCTIONS["MONTH"] = _part(lambda d: d.month)
FUNCTIONS["DAY"] = _part(lambda d: d.day)
FUNCTIONS["HOUR"] = _part(lambda d: d.hour)
FUNCTIONS["MINUTE"] = _part(lambda d: d.minute)
FUNCTIONS["SECOND"] = _part(lambda d: round(d.second + d.microsecond / 1e6))


@fn("WEEKDAY")
def f_weekday(ev, sh, a):
    d = date_of(a[0])
    kind = int_arg(a[1], 1) if len(a) > 1 else 1
    if isinstance(d, XLError):
        return d
    wd = d.weekday()  # Mon=0
    if kind == 2:
        return float(wd + 1)
    if kind == 3:
        return float(wd)
    return float((wd + 1) % 7 + 1)


@fn("WEEKNUM", "ISOWEEKNUM")
def f_weeknum(ev, sh, a):
    d = date_of(a[0])
    return d if isinstance(d, XLError) else float(d.isocalendar()[1])


@fn("EDATE")
def f_edate(ev, sh, a):
    d = date_of(a[0])
    months = int_arg(a[1])
    if isinstance(d, XLError) or isinstance(months, XLError):
        return VALUE
    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    day = min(d.day, calendar.monthrange(y, m)[1])
    return _serial(datetime.date(y, m, day))


@fn("EOMONTH")
def f_eomonth(ev, sh, a):
    d = date_of(a[0])
    months = int_arg(a[1])
    if isinstance(d, XLError) or isinstance(months, XLError):
        return VALUE
    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    return _serial(datetime.date(y, m, calendar.monthrange(y, m)[1]))


@fn("DAYS")
def f_days(ev, sh, a):
    e, s = num_arg(a[0]), num_arg(a[1])
    if isinstance(e, XLError) or isinstance(s, XLError):
        return VALUE
    return float(math.floor(e) - math.floor(s))


@fn("DATEDIF")
def f_datedif(ev, sh, a):
    s, e = date_of(a[0]), date_of(a[1])
    unit = text_arg(a[2]).upper()
    if isinstance(s, XLError) or isinstance(e, XLError):
        return VALUE
    if e < s:
        return NUM
    months = (e.year - s.year) * 12 + e.month - s.month - (1 if e.day < s.day else 0)
    if unit == "D":
        return float((e.date() - s.date()).days)
    if unit == "M":
        return float(months)
    if unit == "Y":
        return float(months // 12)
    if unit == "YM":
        return float(months % 12)
    if unit == "MD":
        return float((e.day - s.day) % calendar.monthrange(s.year, s.month)[1])
    if unit == "YD":
        try:
            anniv = s.replace(year=e.year)
        except ValueError:
            anniv = s.replace(year=e.year, day=28)
        if anniv > e:
            anniv = anniv.replace(year=e.year - 1)
        return float((e.date() - anniv.date()).days)
    return NUM


def _holidays(arg):
    if arg is None:
        return set()
    return {math.floor(v) for v in as_array(arg).flat() if isinstance(v, (int, float))}


@fn("NETWORKDAYS")
def f_networkdays(ev, sh, a):
    s, e = num_arg(a[0]), num_arg(a[1])
    if isinstance(s, XLError) or isinstance(e, XLError):
        return VALUE
    hol = _holidays(a[2] if len(a) > 2 else None)
    s, e = math.floor(s), math.floor(e)
    sign = 1
    if e < s:
        s, e, sign = e, s, -1
    n = 0
    for day in range(int(s), int(e) + 1):
        if from_serial(day).weekday() < 5 and day not in hol:
            n += 1
    return float(n * sign)


@fn("WORKDAY")
def f_workday(ev, sh, a):
    s, days = num_arg(a[0]), int_arg(a[1])
    if isinstance(s, XLError) or isinstance(days, XLError):
        return VALUE
    hol = _holidays(a[2] if len(a) > 2 else None)
    d = math.floor(s)
    step = 1 if days >= 0 else -1
    left = abs(days)
    while left:
        d += step
        if from_serial(d).weekday() < 5 and d not in hol:
            left -= 1
    return float(d)


@fn("DATEVALUE")
def f_datevalue(ev, sh, a):
    from numfmt import parse_input
    v, _ = parse_input(text_arg(a[0]))
    return math.floor(v) if isinstance(v, float) else VALUE


# ---------------------------------------------------------------- information
def _is(test):
    return lambda ev, sh, a: test(scalar(a[0]))


FUNCTIONS["ISBLANK"] = _is(lambda v: v is None)
FUNCTIONS["ISNUMBER"] = _is(lambda v: isinstance(v, (int, float)) and not isinstance(v, bool))
FUNCTIONS["ISTEXT"] = _is(lambda v: isinstance(v, str) and not isinstance(v, XLError))
FUNCTIONS["ISNONTEXT"] = _is(lambda v: not (isinstance(v, str) and not isinstance(v, XLError)))
FUNCTIONS["ISERROR"] = _is(lambda v: isinstance(v, XLError))
FUNCTIONS["ISERR"] = _is(lambda v: isinstance(v, XLError) and v != NA)
FUNCTIONS["ISNA"] = _is(lambda v: v == NA)
FUNCTIONS["ISLOGICAL"] = _is(lambda v: isinstance(v, bool))
FUNCTIONS["ISEVEN"] = lambda ev, sh, a: elementwise(lambda x: int(x) % 2 == 0, [a[0]])
FUNCTIONS["ISODD"] = lambda ev, sh, a: elementwise(lambda x: int(x) % 2 == 1, [a[0]])
FUNCTIONS["NA"] = lambda ev, sh, a: NA


# ---------------------------------------------------------------- finance
def _fin_args(a, names):
    out = []
    for i, default in enumerate(names):
        v = num_arg(a[i], default) if i < len(a) and a[i] is not None else default
        if v is None or isinstance(v, XLError):
            return VALUE
        out.append(v)
    return out


@fn("PMT")
def f_pmt(ev, sh, a):
    args = _fin_args(a, [None, None, None, 0.0, 0.0])
    if isinstance(args, XLError):
        return args
    rate, n, pv, fv, typ = args
    if n == 0:
        return NUM
    if rate == 0:
        return -(pv + fv) / n
    f = (1 + rate) ** n
    return -(rate * (pv * f + fv)) / ((1 + rate * typ) * (f - 1))


@fn("FV")
def f_fv(ev, sh, a):
    args = _fin_args(a, [None, None, None, 0.0, 0.0])
    if isinstance(args, XLError):
        return args
    rate, n, pmt, pv, typ = args
    if rate == 0:
        return -(pv + pmt * n)
    f = (1 + rate) ** n
    return -(pv * f + pmt * (1 + rate * typ) * (f - 1) / rate)


@fn("PV")
def f_pv(ev, sh, a):
    args = _fin_args(a, [None, None, None, 0.0, 0.0])
    if isinstance(args, XLError):
        return args
    rate, n, pmt, fv, typ = args
    if rate == 0:
        return -(fv + pmt * n)
    f = (1 + rate) ** n
    return -(fv + pmt * (1 + rate * typ) * (f - 1) / rate) / f


@fn("NPV")
def f_npv(ev, sh, a):
    rate = num_arg(a[0])
    ns = numbers(a[1:])
    if isinstance(rate, XLError) or isinstance(ns, XLError):
        return VALUE
    return math.fsum(v / (1 + rate) ** (i + 1) for i, v in enumerate(ns))


def _ipmt(principal):
    def f(ev, sh, a):
        args = _fin_args(a, [None, None, None, None, 0.0, 0.0])
        if isinstance(args, XLError):
            return args
        rate, per, n, pv, fv, typ = args
        pmt = f_pmt(ev, sh, [rate, n, pv, fv, typ])
        if isinstance(pmt, XLError):
            return pmt
        if per == 1 and typ == 1:
            interest = 0.0
        else:
            bal = f_fv(ev, sh, [rate, per - 1, pmt, pv, typ])
            interest = bal * rate
            if typ == 1:
                interest /= (1 + rate)
        return pmt - interest if principal else interest
    return f


FUNCTIONS["IPMT"] = _ipmt(False)
FUNCTIONS["PPMT"] = _ipmt(True)


def function_names():
    return sorted(FUNCTIONS)
