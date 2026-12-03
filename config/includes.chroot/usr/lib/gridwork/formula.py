"""Gridwork formula engine: tokenizer, parser and evaluator for Excel formulas.

Values are: float, str, bool, None (empty), XLError, or Array (2D list) for
ranges and array results.
"""
import re

from refs import MAX_COLS, MAX_ROWS, col_index, col_name, quote_sheet


class XLError(str):
    pass


DIV0 = XLError("#DIV/0!")
NA = XLError("#N/A")
VALUE = XLError("#VALUE!")
REF = XLError("#REF!")
NAME = XLError("#NAME?")
NUM = XLError("#NUM!")
NULL = XLError("#NULL!")
CIRC = XLError("#CIRC!")
ERRORS = {e: e for e in (DIV0, NA, VALUE, REF, NAME, NUM, NULL)}


class FormulaError(Exception):
    pass


# ---------------------------------------------------------------- tokens
SHEET = r"(?:'(?:[^']|'')+'|[A-Za-z_][A-Za-z0-9_.]*)!"
CELL = r"\$?[A-Za-z]{1,3}\$?\d+"
TOKEN_RE = re.compile(
    r"(?P<ws>\s+)"
    r"|(?P<string>\"(?:[^\"]|\"\")*\")"
    r"|(?P<error>#DIV/0!|#N/A|#VALUE!|#REF!|#NAME\?|#NUM!|#NULL!)"
    rf"|(?P<range>(?:{SHEET})?{CELL}:{CELL})"
    rf"|(?P<colrange>(?:{SHEET})?\$?[A-Za-z]{{1,3}}:\$?[A-Za-z]{{1,3}}(?![A-Za-z0-9(]))"
    rf"|(?P<rowrange>(?:{SHEET})?\$?\d+:\$?\d+(?![\d.]))"
    rf"|(?P<cell>(?:{SHEET})?{CELL}(?![A-Za-z0-9_(]))"
    r"|(?P<number>(?:\d+\.?\d*|\.\d+)(?:[eE][-+]?\d+)?)"
    r"|(?P<name>[A-Za-z_][A-Za-z0-9_.]*)"
    r"|(?P<op><>|<=|>=|[-+*/^&=<>%])"
    r"|(?P<lparen>\()|(?P<rparen>\))|(?P<comma>[,;])|(?P<lbrace>\{)|(?P<rbrace>\})"
)


def tokenize(text):
    """Returns a list of (kind, text, start, end)."""
    tokens = []
    pos = 0
    while pos < len(text):
        m = TOKEN_RE.match(text, pos)
        if not m:
            raise FormulaError(f"Unexpected character '{text[pos]}'")
        kind = m.lastgroup
        if kind != "ws":
            tokens.append((kind, m.group(0), m.start(), m.end()))
        pos = m.end()
    return tokens


def split_sheet(tok):
    if "!" in tok:
        sheet, ref = tok.rsplit("!", 1)
        if sheet.startswith("'"):
            sheet = sheet[1:-1].replace("''", "'")
        return sheet, ref
    return None, tok


def parse_cellref(ref):
    m = re.match(r"^(\$?)([A-Za-z]{1,3})(\$?)(\d+)$", ref)
    return (int(m.group(4)) - 1, col_index(m.group(2)), bool(m.group(3)), bool(m.group(1)))


# ---------------------------------------------------------------- parser
class Parser:
    def __init__(self, text):
        self.tokens = tokenize(text)
        self.i = 0

    def peek(self, kind=None, value=None):
        if self.i >= len(self.tokens):
            return None
        t = self.tokens[self.i]
        if kind and t[0] != kind:
            return None
        if value is not None and t[1] != value:
            return None
        return t

    def take(self):
        t = self.tokens[self.i]
        self.i += 1
        return t

    def expect(self, kind):
        t = self.peek(kind)
        if not t:
            raise FormulaError(f"Expected {kind}")
        return self.take()

    def parse(self):
        node = self.comparison()
        if self.i != len(self.tokens):
            raise FormulaError(f"Unexpected '{self.tokens[self.i][1]}'")
        return node

    def comparison(self):
        node = self.concat()
        while self.peek("op") and self.peek()[1] in ("=", "<>", "<", ">", "<=", ">="):
            op = self.take()[1]
            node = ("bin", op, node, self.concat())
        return node

    def concat(self):
        node = self.additive()
        while self.peek("op", "&"):
            self.take()
            node = ("bin", "&", node, self.additive())
        return node

    def additive(self):
        node = self.multiplicative()
        while self.peek("op") and self.peek()[1] in ("+", "-"):
            op = self.take()[1]
            node = ("bin", op, node, self.multiplicative())
        return node

    def multiplicative(self):
        node = self.power()
        while self.peek("op") and self.peek()[1] in ("*", "/"):
            op = self.take()[1]
            node = ("bin", op, node, self.power())
        return node

    def power(self):
        node = self.unary()
        while self.peek("op", "^"):
            self.take()
            node = ("bin", "^", node, self.unary())
        return node

    def unary(self):
        if self.peek("op") and self.peek()[1] in ("-", "+"):
            op = self.take()[1]
            node = self.unary()
            return ("neg", node) if op == "-" else node
        return self.postfix()

    def postfix(self):
        node = self.primary()
        while self.peek("op", "%"):
            self.take()
            node = ("pct", node)
        return node

    def primary(self):
        t = self.peek()
        if t is None:
            raise FormulaError("Formula ends too soon")
        kind, text = t[0], t[1]
        if kind == "number":
            self.take()
            return ("num", float(text))
        if kind == "string":
            self.take()
            return ("str", text[1:-1].replace('""', '"'))
        if kind == "error":
            self.take()
            return ("err", XLError(text))
        if kind == "cell":
            self.take()
            sheet, ref = split_sheet(text)
            r, c, ar, ac = parse_cellref(ref)
            return ("ref", sheet, r, c)
        if kind == "range":
            self.take()
            sheet, ref = split_sheet(text)
            a, b = ref.split(":")
            r1, c1, _, _ = parse_cellref(a)
            r2, c2, _, _ = parse_cellref(b)
            return ("range", sheet, min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2))
        if kind == "colrange":
            self.take()
            sheet, ref = split_sheet(text)
            a, b = ref.replace("$", "").split(":")
            c1, c2 = sorted((col_index(a), col_index(b)))
            return ("range", sheet, 0, c1, MAX_ROWS - 1, c2)
        if kind == "rowrange":
            self.take()
            sheet, ref = split_sheet(text)
            a, b = ref.replace("$", "").split(":")
            r1, r2 = sorted((int(a) - 1, int(b) - 1))
            return ("range", sheet, r1, 0, r2, MAX_COLS - 1)
        if kind == "name":
            self.take()
            up = text.upper()
            if self.peek("lparen"):
                self.take()
                args = []
                if not self.peek("rparen"):
                    while True:
                        if self.peek("comma") or self.peek("rparen"):
                            args.append(("empty",))
                        else:
                            args.append(self.comparison())
                        if self.peek("comma"):
                            self.take()
                            continue
                        break
                self.expect("rparen")
                return ("func", up.replace("_XLFN.", ""), args)
            if up in ("TRUE", "FALSE"):
                return ("bool", up == "TRUE")
            return ("name", text)
        if kind == "lparen":
            self.take()
            node = self.comparison()
            self.expect("rparen")
            return node
        if kind == "lbrace":
            self.take()
            rows, row = [], []
            while True:
                node = self.unary()
                row.append(node)
                t = self.peek("comma")
                if t:
                    self.take()
                    if t[1] == ";":
                        rows.append(row)
                        row = []
                    continue
                break
            rows.append(row)
            self.expect("rbrace")
            return ("array", rows)
        raise FormulaError(f"Unexpected '{text}'")


_cache = {}


def parse(text):
    """Parse formula text (without the leading '=')."""
    node = _cache.get(text)
    if node is None:
        node = Parser(text).parse()
        if len(_cache) > 5000:
            _cache.clear()
        _cache[text] = node
    return node


# -------------------------------------------------- reference rewriting
def _shift_ref(ref, dr, dc):
    m = re.match(r"^(\$?)([A-Za-z]{1,3})(\$?)(\d+)$", ref)
    ac, col, ar, row = m.group(1), m.group(2), m.group(3), int(m.group(4)) - 1
    c = col_index(col)
    if not ac:
        c += dc
    if not ar:
        row += dr
    if c < 0 or row < 0 or c >= MAX_COLS or row >= MAX_ROWS:
        return None
    return f"{ac}{col_name(c)}{ar}{row + 1}"


def shift_formula(formula, dr, dc):
    """Adjust relative references when a formula is copied by (dr, dc)."""
    if not formula.startswith("="):
        return formula
    body = formula[1:]
    try:
        tokens = tokenize(body)
    except FormulaError:
        return formula
    out, last = [], 0
    for kind, text, start, end in tokens:
        if kind in ("cell", "range"):
            sheet = text.rsplit("!", 1)[0] + "!" if "!" in text else ""
            ref = text.rsplit("!", 1)[-1]
            parts = []
            for part in ref.split(":"):
                s = _shift_ref(part, dr, dc)
                if s is None:
                    parts = None
                    break
                parts.append(s)
            new = sheet + ":".join(parts) if parts else "#REF!"
            out.append(body[last:start] + new)
            last = end
    out.append(body[last:])
    return "=" + "".join(out)


def adjust_for_insert(formula, sheet_of_formula, target_sheet, axis, at, count):
    """Rows/cols inserted (count>0) or deleted (count<0) at index `at` in target_sheet."""
    if not formula.startswith("="):
        return formula
    body = formula[1:]
    try:
        tokens = tokenize(body)
    except FormulaError:
        return formula
    out, last = [], 0

    def move(idx):
        if count > 0:
            return idx + count if idx >= at else idx
        gone_end = at - count  # count negative
        if at <= idx < gone_end:
            return None
        return idx + count if idx >= gone_end else idx

    for kind, text, start, end in tokens:
        if kind not in ("cell", "range"):
            continue
        sheet, ref = split_sheet(text)
        if (sheet or sheet_of_formula) != target_sheet:
            continue
        prefix = text.rsplit("!", 1)[0] + "!" if "!" in text else ""
        parts = [parse_cellref(p) for p in ref.split(":")]
        new_parts = []
        broken = False
        if len(parts) == 2:
            (r1, c1, ar1, ac1), (r2, c2, ar2, ac2) = parts
            if axis == "row":
                n1, n2 = move(r1), move(r2)
                if n1 is None and n2 is None:
                    broken = True
                else:
                    if n1 is None:
                        n1 = at if count < 0 else r1
                    if n2 is None:
                        n2 = at - 1
                    parts = [(n1, c1, ar1, ac1), (n2, c2, ar2, ac2)]
            else:
                n1, n2 = move(c1), move(c2)
                if n1 is None and n2 is None:
                    broken = True
                else:
                    if n1 is None:
                        n1 = at
                    if n2 is None:
                        n2 = at - 1
                    parts = [(r1, n1, ar1, ac1), (r2, n2, ar2, ac2)]
        else:
            r, c, ar, ac = parts[0]
            if axis == "row":
                n = move(r)
                broken = n is None
                parts = [(n, c, ar, ac)]
            else:
                n = move(c)
                broken = n is None
                parts = [(r, n, ar, ac)]
        if broken:
            new = "#REF!"
        else:
            for r, c, ar, ac in parts:
                new_parts.append(f"{'$' if ac else ''}{col_name(c)}{'$' if ar else ''}{r + 1}")
            new = prefix + ":".join(new_parts)
        out.append(body[last:start] + new)
        last = end
    out.append(body[last:])
    return "=" + "".join(out)


def rename_sheet_in_formula(formula, old, new):
    if not formula.startswith("="):
        return formula
    body = formula[1:]
    try:
        tokens = tokenize(body)
    except FormulaError:
        return formula
    out, last = [], 0
    for kind, text, start, end in tokens:
        if kind in ("cell", "range", "colrange", "rowrange") and "!" in text:
            sheet, ref = split_sheet(text)
            if sheet == old:
                out.append(body[last:start] + quote_sheet(new) + "!" + ref)
                last = end
    out.append(body[last:])
    return "=" + "".join(out)


def references(formula):
    """List of (sheet_or_None, r1, c1, r2, c2) used by a formula (for highlighting)."""
    try:
        tokens = tokenize(formula[1:] if formula.startswith("=") else formula)
    except FormulaError:
        return []
    refs = []
    for kind, text, _s, _e in tokens:
        if kind == "cell":
            sheet, ref = split_sheet(text)
            r, c, _, _ = parse_cellref(ref)
            refs.append((sheet, r, c, r, c))
        elif kind == "range":
            sheet, ref = split_sheet(text)
            a, b = ref.split(":")
            r1, c1, _, _ = parse_cellref(a)
            r2, c2, _, _ = parse_cellref(b)
            refs.append((sheet, min(r1, r2), min(c1, c2), max(r1, r2), max(c1, c2)))
    return refs


# --------------------------------------------------------------- evaluator
class Array:
    """A 2D block of values (from a range or an array calculation)."""
    __slots__ = ("rows",)

    def __init__(self, rows):
        self.rows = rows

    @property
    def height(self):
        return len(self.rows)

    @property
    def width(self):
        return len(self.rows[0]) if self.rows else 0

    def flat(self):
        for row in self.rows:
            for v in row:
                yield v

    def first(self):
        return self.rows[0][0] if self.rows and self.rows[0] else None


class Evaluator:
    """Evaluates formulas against a workbook.

    The workbook must provide: sheet_names(), cell_formula(sheet, r, c) -> formula
    text (with '=') or None, cell_value(sheet, r, c) -> literal value, and
    used_bounds(sheet) -> (max_row, max_col).
    """

    def __init__(self, book):
        self.book = book
        self.cache = {}
        self.stack = set()
        self.current = None

    def reset(self):
        self.cache = {}
        self.stack = set()

    def value(self, sheet, r, c):
        key = (sheet, r, c)
        if key in self.cache:
            return self.cache[key]
        raw = self.book.cell_formula(sheet, r, c)
        if raw:
            if key in self.stack:
                return CIRC
            self.stack.add(key)
            saved, self.current = self.current, key
            try:
                v = self.eval_formula(raw[1:], sheet)
            finally:
                self.stack.discard(key)
                self.current = saved
            if isinstance(v, Array):
                v = v.first()
                if v is None:
                    v = 0.0
            elif v is None:
                v = 0.0
        else:
            v = self.book.cell_value(sheet, r, c)
        self.cache[key] = v
        return v

    def eval_formula(self, text, sheet):
        try:
            node = parse(text)
        except FormulaError:
            return NAME
        try:
            return self.ev(node, sheet)
        except RecursionError:
            return CIRC
        except ZeroDivisionError:
            return DIV0
        except (OverflowError, ValueError):
            return NUM

    def resolve_sheet(self, sheet, current):
        if sheet is None:
            return current
        for name in self.book.sheet_names():
            if name.lower() == sheet.lower():
                return name
        return None

    def range_array(self, sheet, r1, c1, r2, c2):
        maxr, maxc = self.book.used_bounds(sheet)
        r2 = min(r2, maxr)
        c2 = min(c2, maxc)
        if r2 < r1 or c2 < c1:
            return Array([[None]])
        return Array([[self.value(sheet, r, c) for c in range(c1, c2 + 1)]
                      for r in range(r1, r2 + 1)])

    def ev(self, node, sheet):
        kind = node[0]
        if kind == "num" or kind == "str" or kind == "bool":
            return node[1]
        if kind == "err":
            return node[1]
        if kind == "empty":
            return None
        if kind == "ref":
            s = self.resolve_sheet(node[1], sheet)
            if s is None:
                return REF
            return RangeRef(Array([[self.value(s, node[2], node[3])]]), s,
                            node[2], node[3], node[2], node[3])
        if kind == "range":
            s = self.resolve_sheet(node[1], sheet)
            if s is None:
                return REF
            arr = self.range_array(s, *node[2:])
            return RangeRef(arr, s, node[2], node[3], node[4], node[5])
        if kind == "name":
            return NAME
        if kind == "array":
            return Array([[self.ev(x, sheet) for x in row] for row in node[1]])
        if kind == "neg":
            return elementwise(lambda a: -a, [self.ev(node[1], sheet)])
        if kind == "pct":
            return elementwise(lambda a: a / 100, [self.ev(node[1], sheet)])
        if kind == "bin":
            op = node[1]
            a = self.ev(node[2], sheet)
            b = self.ev(node[3], sheet)
            return binop(op, a, b)
        if kind == "func":
            from functions import FUNCTIONS
            fn = FUNCTIONS.get(node[1])
            if fn is None:
                return NAME
            args = [self.ev(a, sheet) for a in node[2]]
            return fn(self, sheet, args)
        return VALUE


class RangeRef(Array):
    """An Array that remembers where it came from (for ROW(), INDEX, lookups)."""
    __slots__ = ("sheet", "r1", "c1", "r2", "c2")

    def __init__(self, arr, sheet, r1, c1, r2, c2):
        super().__init__(arr.rows)
        self.sheet, self.r1, self.c1, self.r2, self.c2 = sheet, r1, c1, r2, c2


# ------------------------------------------------------------- coercions
def to_number(v):
    if isinstance(v, XLError):
        return v
    if isinstance(v, bool):
        return 1.0 if v else 0.0
    if isinstance(v, (int, float)):
        return float(v)
    if v is None:
        return 0.0
    if isinstance(v, Array):
        return to_number(v.first())
    if isinstance(v, str):
        from numfmt import parse_input
        val, _fmt = parse_input(v)
        if isinstance(val, float):
            return val
        return VALUE
    return VALUE


def to_text(v):
    if isinstance(v, Array):
        v = v.first()
    if v is None:
        return ""
    if isinstance(v, bool):
        return "TRUE" if v else "FALSE"
    if isinstance(v, float):
        from numfmt import general
        return general(v)
    return str(v)


def to_bool(v):
    if isinstance(v, Array):
        v = v.first()
    if isinstance(v, XLError):
        return v
    if isinstance(v, bool):
        return v
    if v is None:
        return False
    if isinstance(v, (int, float)):
        return v != 0
    if isinstance(v, str):
        if v.upper() == "TRUE":
            return True
        if v.upper() == "FALSE":
            return False
    return VALUE


def compare(a, b):
    """Excel ordering: numbers < text < booleans; text case-insensitive. Returns -1/0/1."""
    def rank(x):
        if x is None:
            return 0
        if isinstance(x, bool):
            return 3
        if isinstance(x, (int, float)):
            return 1
        return 2
    if a is None:
        a = "" if isinstance(b, str) else (False if isinstance(b, bool) else 0.0)
    if b is None:
        b = "" if isinstance(a, str) else (False if isinstance(a, bool) else 0.0)
    ra, rb = rank(a), rank(b)
    if ra != rb:
        return -1 if ra < rb else 1
    if isinstance(a, str):
        a, b = a.lower(), b.lower()
    return (a > b) - (a < b)


def _scalar_binop(op, a, b):
    if isinstance(a, XLError):
        return a
    if isinstance(b, XLError):
        return b
    if op == "&":
        return to_text(a) + to_text(b)
    if op in ("=", "<>", "<", ">", "<=", ">="):
        c = compare(a, b)
        return {"=": c == 0, "<>": c != 0, "<": c < 0, ">": c > 0, "<=": c <= 0, ">=": c >= 0}[op]
    x, y = to_number(a), to_number(b)
    if isinstance(x, XLError):
        return x
    if isinstance(y, XLError):
        return y
    if op == "+":
        return x + y
    if op == "-":
        return x - y
    if op == "*":
        return x * y
    if op == "/":
        if y == 0:
            return DIV0
        return x / y
    if op == "^":
        if x == 0 and y < 0:
            return DIV0
        try:
            r = x ** y
        except (OverflowError, ZeroDivisionError):
            return NUM
        if isinstance(r, complex):
            return NUM
        return r
    return VALUE


def broadcast(values):
    """Shape for element-wise ops over arrays (Excel-style)."""
    h = max((v.height for v in values if isinstance(v, Array)), default=1)
    w = max((v.width for v in values if isinstance(v, Array)), default=1)
    return h, w


def pick(v, r, c):
    if not isinstance(v, Array):
        return v
    rr = 0 if v.height == 1 else r
    cc = 0 if v.width == 1 else c
    if rr >= v.height or cc >= v.width:
        return NA
    return v.rows[rr][cc]


def binop(op, a, b):
    if isinstance(a, Array) or isinstance(b, Array):
        h, w = broadcast([a, b])
        return Array([[_scalar_binop(op, pick(a, r, c), pick(b, r, c)) for c in range(w)]
                      for r in range(h)])
    return _scalar_binop(op, a, b)


def elementwise(fn, values):
    def one(*xs):
        for x in xs:
            if isinstance(x, XLError):
                return x
        nums = [to_number(x) for x in xs]
        for n in nums:
            if isinstance(n, XLError):
                return n
        return fn(*nums)
    if any(isinstance(v, Array) for v in values):
        h, w = broadcast(values)
        return Array([[one(*[pick(v, r, c) for v in values]) for c in range(w)]
                      for r in range(h)])
    return one(*values)
