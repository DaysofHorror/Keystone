"""Gridwork workbook model: sheets, cells, styles, undo, sort/filter, charts."""
import copy
import itertools

from formula import (Evaluator, adjust_for_insert, rename_sheet_in_formula, shift_formula)
from numfmt import format_value, parse_input
from refs import MAX_COLS, MAX_ROWS

DEFAULT_COL_WIDTH = 92
DEFAULT_ROW_HEIGHT = 24
_ids = itertools.count(1)


class Cell:
    __slots__ = ("formula", "value", "style")

    def __init__(self, formula=None, value=None, style=None):
        self.formula = formula
        self.value = value
        self.style = style

    def copy(self):
        return Cell(self.formula, self.value, dict(self.style) if self.style else None)

    def is_empty(self):
        return self.formula is None and self.value is None and not self.style

    def input_text(self):
        """What the formula bar shows."""
        if self.formula:
            return self.formula
        v = self.value
        if v is None:
            return ""
        if isinstance(v, bool):
            return "TRUE" if v else "FALSE"
        if isinstance(v, float):
            fmt = (self.style or {}).get("fmt")
            from numfmt import is_date_format
            if fmt and is_date_format(fmt):
                return format_value(v, "dd/mm/yyyy hh:mm" if v % 1 else "dd/mm/yyyy")[0]
            if fmt and "%" in fmt:
                return format_value(v * 100, "General")[0] + "%"
            return format_value(v, "General")[0]
        if isinstance(v, str) and (v.startswith("=") or
                                   isinstance(parse_input(v)[0], (float, bool))):
            return "'" + v
        return str(v)


class Sheet:
    def __init__(self, name):
        self.name = name
        self.cells = {}
        self.col_widths = {}
        self.row_heights = {}
        self.freeze = (0, 0)          # rows, cols frozen
        self.hidden_rows = set()
        self.filter = None            # {"range": (r1,c1,r2,c2), "keep": {col: set(texts)}}
        self.charts = []
        self._bounds = None

    def get(self, r, c):
        return self.cells.get((r, c))

    def bounds(self):
        if self._bounds is None:
            if self.cells:
                self._bounds = (max(r for r, _ in self.cells), max(c for _, c in self.cells))
            else:
                self._bounds = (0, 0)
        return self._bounds

    def touch(self):
        self._bounds = None

    def col_width(self, c):
        return self.col_widths.get(c, DEFAULT_COL_WIDTH)

    def row_height(self, r):
        if r in self.hidden_rows:
            return 0
        return self.row_heights.get(r, DEFAULT_ROW_HEIGHT)


class Workbook:
    def __init__(self):
        self.sheets = [Sheet("Sheet1")]
        self.ev = Evaluator(self)
        self.path = None
        self.dirty = False
        self.undo_stack = []
        self.redo_stack = []

    # ------------------------------------------------ evaluator interface
    def sheet_names(self):
        return [s.name for s in self.sheets]

    def sheet(self, name):
        for s in self.sheets:
            if s.name == name:
                return s
        return None

    def cell_formula(self, sheet, r, c):
        s = self.sheet(sheet)
        cell = s.cells.get((r, c)) if s else None
        return cell.formula if cell else None

    def cell_value(self, sheet, r, c):
        s = self.sheet(sheet)
        cell = s.cells.get((r, c)) if s else None
        return cell.value if cell else None

    def used_bounds(self, sheet):
        s = self.sheet(sheet)
        return s.bounds() if s else (0, 0)

    # ------------------------------------------------ reading
    def recalc(self):
        self.ev.reset()

    def value(self, sheet, r, c):
        return self.ev.value(sheet, r, c)

    def display(self, sheet, r, c):
        """(text, colour) as shown in the grid."""
        s = self.sheet(sheet)
        cell = s.cells.get((r, c))
        if cell is None:
            return "", None
        v = self.value(sheet, r, c)
        fmt = (cell.style or {}).get("fmt", "General")
        return format_value(v, fmt)

    # ------------------------------------------------ editing with undo
    def _snapshot(self, sheet, cells):
        s = self.sheet(sheet)
        return {rc: (s.cells[rc].copy() if rc in s.cells else None) for rc in cells}

    def _restore(self, sheet, snap):
        s = self.sheet(sheet)
        for rc, cell in snap.items():
            if cell is None or cell.is_empty():
                s.cells.pop(rc, None)
            else:
                s.cells[rc] = cell.copy()
        s.touch()

    def begin(self, sheet, cells, label=""):
        """Record cells before a change. Returns a token for commit()."""
        return ("cells", sheet, self._snapshot(sheet, cells), label)

    def commit(self, token):
        kind, sheet, before, label = token
        after = self._snapshot(sheet, before.keys())
        self.undo_stack.append(("cells", sheet, before, after, label))
        if len(self.undo_stack) > 300:
            self.undo_stack.pop(0)
        self.redo_stack.clear()
        self.dirty = True
        self.recalc()

    def snapshot_book(self, label):
        """For structural changes: keep a full copy for undo."""
        return ("book", copy.deepcopy(self.sheets), label)

    def commit_book(self, token):
        _kind, before, label = token
        self.undo_stack.append(("book", before, copy.deepcopy(self.sheets), label))
        self.redo_stack.clear()
        self.dirty = True
        self.recalc()

    def undo(self):
        if not self.undo_stack:
            return None
        item = self.undo_stack.pop()
        self.redo_stack.append(item)
        if item[0] == "cells":
            self._restore(item[1], item[2])
        else:
            self.sheets = copy.deepcopy(item[1])
        self.dirty = True
        self.recalc()
        return item

    def redo(self):
        if not self.redo_stack:
            return None
        item = self.redo_stack.pop()
        self.undo_stack.append(item)
        if item[0] == "cells":
            self._restore(item[1], item[3])
        else:
            self.sheets = copy.deepcopy(item[2])
        self.dirty = True
        self.recalc()
        return item

    def set_input(self, sheet, r, c, text):
        """Typing into a cell. Keeps style; may add a number format."""
        s = self.sheet(sheet)
        cell = s.cells.get((r, c))
        style = dict(cell.style) if cell and cell.style else None
        if text is None or text == "":
            if style:
                s.cells[(r, c)] = Cell(None, None, style)
            else:
                s.cells.pop((r, c), None)
            s.touch()
            return
        if text.startswith("=") and len(text) > 1:
            s.cells[(r, c)] = Cell(normalise_formula(text), None, style)
        else:
            value, fmt = parse_input(text)
            if fmt and not (style or {}).get("fmt"):
                style = dict(style or {})
                style["fmt"] = fmt
            s.cells[(r, c)] = Cell(None, value, style)
        s.touch()

    def set_style(self, sheet, cells, **changes):
        s = self.sheet(sheet)
        for rc in cells:
            cell = s.cells.get(rc)
            if cell is None:
                cell = Cell()
                s.cells[rc] = cell
            st = dict(cell.style or {})
            for k, v in changes.items():
                if v is None:
                    st.pop(k, None)
                else:
                    st[k] = v
            cell.style = st or None
            if cell.is_empty():
                s.cells.pop(rc, None)
        s.touch()

    def clear(self, sheet, cells, contents=True, formats=False):
        s = self.sheet(sheet)
        for rc in cells:
            cell = s.cells.get(rc)
            if not cell:
                continue
            if contents:
                cell.formula, cell.value = None, None
            if formats:
                cell.style = None
            if cell.is_empty():
                s.cells.pop(rc, None)
        s.touch()

    # ------------------------------------------------ copy / paste / fill
    def copy_block(self, sheet, r1, c1, r2, c2):
        s = self.sheet(sheet)
        rows = []
        for r in range(r1, r2 + 1):
            rows.append([(s.cells[(r, c)].copy() if (r, c) in s.cells else None)
                         for c in range(c1, c2 + 1)])
        return {"sheet": sheet, "origin": (r1, c1), "rows": rows}

    def paste_block(self, sheet, r, c, block, values_only=False):
        s = self.sheet(sheet)
        r0, c0 = block["origin"]
        for i, row in enumerate(block["rows"]):
            for j, cell in enumerate(row):
                rr, cc = r + i, c + j
                if rr >= MAX_ROWS or cc >= MAX_COLS:
                    continue
                if cell is None:
                    s.cells.pop((rr, cc), None)
                    continue
                new = cell.copy()
                if new.formula:
                    if values_only:
                        new.value = self.value(block["sheet"], r0 + i, c0 + j)
                        new.formula = None
                    else:
                        new.formula = shift_formula(new.formula, rr - (r0 + i), cc - (c0 + j))
                s.cells[(rr, cc)] = new
        s.touch()

    def fill(self, sheet, src, dest):
        """Drag-fill from src block (r1,c1,r2,c2) to cover dest block."""
        s = self.sheet(sheet)
        sr1, sc1, sr2, sc2 = src
        dr1, dc1, dr2, dc2 = dest
        down = dr2 > sr2 or dr1 < sr1
        if down:
            for c in range(sc1, sc2 + 1):
                seq = [s.cells.get((r, c)) for r in range(sr1, sr2 + 1)]
                self._fill_line(s, seq, [(r, c) for r in range(dr1, dr2 + 1)
                                         if not sr1 <= r <= sr2], axis=0, origin=sr1)
        else:
            for r in range(sr1, sr2 + 1):
                seq = [s.cells.get((r, c)) for c in range(sc1, sc2 + 1)]
                self._fill_line(s, seq, [(r, c) for c in range(dc1, dc2 + 1)
                                         if not sc1 <= c <= sc2], axis=1, origin=sc1)
        s.touch()

    def _fill_line(self, s, seq, targets, axis, origin):
        n = len(seq)
        nums = [cell.value for cell in seq if cell and cell.formula is None and
                isinstance(cell.value, float)]
        series = len(nums) == n and n >= 2
        step = (nums[-1] - nums[0]) / (n - 1) if series else 0
        single_num = n == 1 and seq[0] and seq[0].formula is None and \
            isinstance(seq[0].value, float) and (seq[0].style or {}).get("fmt", "") and \
            "d" in (seq[0].style or {}).get("fmt", "")
        for (r, c) in targets:
            idx = (r if axis == 0 else c) - origin
            k = idx % n
            src = seq[k]
            if src is None:
                s.cells.pop((r, c), None)
                continue
            new = src.copy()
            offset = idx - k
            if new.formula:
                dr, dc = (offset, 0) if axis == 0 else (0, offset)
                new.formula = shift_formula(new.formula, dr, dc)
            elif series:
                new.value = nums[0] + step * idx
            elif single_num:
                new.value = seq[0].value + idx  # dates step by a day
            elif isinstance(new.value, str):
                new.value = _bump_text(src.value, idx // n if n else 0, offset)
            s.cells[(r, c)] = new

    # ------------------------------------------------ rows and columns
    def insert(self, sheet, axis, at, count=1):
        """Insert (count>0) or delete (count<0) rows/cols, fixing formulas everywhere."""
        s = self.sheet(sheet)
        moved = {}
        for (r, c), cell in s.cells.items():
            idx = r if axis == "row" else c
            if count < 0 and at <= idx < at - count:
                continue
            if idx >= at:
                idx2 = idx + count
                rc = (idx2, c) if axis == "row" else (r, idx2)
            else:
                rc = (r, c)
            moved[rc] = cell
        s.cells = moved
        sizes = s.row_heights if axis == "row" else s.col_widths
        new_sizes = {}
        for k, v in sizes.items():
            if count < 0 and at <= k < at - count:
                continue
            new_sizes[k + count if k >= at else k] = v
        sizes.clear()
        sizes.update(new_sizes)
        for other in self.sheets:
            for cell in other.cells.values():
                if cell.formula:
                    cell.formula = adjust_for_insert(cell.formula, other.name, sheet, axis,
                                                     at, count)
        s.touch()

    # ------------------------------------------------ sheets
    def add_sheet(self, name=None, index=None):
        if not name:
            n = len(self.sheets) + 1
            while self.sheet(f"Sheet{n}"):
                n += 1
            name = f"Sheet{n}"
        sh = Sheet(name)
        if index is None:
            self.sheets.append(sh)
        else:
            self.sheets.insert(index, sh)
        self.dirty = True
        return sh

    def rename_sheet(self, old, new):
        if not new or self.sheet(new) or "!" in new or "'" in new:
            return False
        s = self.sheet(old)
        s.name = new
        for other in self.sheets:
            for cell in other.cells.values():
                if cell.formula:
                    cell.formula = rename_sheet_in_formula(cell.formula, old, new)
        self.dirty = True
        self.recalc()
        return True

    def delete_sheet(self, name):
        if len(self.sheets) <= 1:
            return False
        self.sheets = [s for s in self.sheets if s.name != name]
        self.dirty = True
        self.recalc()
        return True

    # ------------------------------------------------ sort and filter
    def sort(self, sheet, r1, c1, r2, c2, key_col, descending=False, header=False):
        s = self.sheet(sheet)
        start = r1 + (1 if header else 0)
        rows = []
        for r in range(start, r2 + 1):
            rows.append((r, [s.cells.get((r, c)) for c in range(c1, c2 + 1)]))

        def key(item):
            v = self.value(sheet, item[0], key_col)
            if v is None:
                return (3, 0)
            if isinstance(v, bool):
                return (2, v)
            if isinstance(v, (int, float)):
                return (0, v)
            return (1, str(v).lower())
        blanks = [x for x in rows if self.value(sheet, x[0], key_col) is None]
        filled = [x for x in rows if self.value(sheet, x[0], key_col) is not None]
        filled.sort(key=key, reverse=descending)
        ordered = filled + blanks
        for new_r, (old_r, cells) in zip(range(start, r2 + 1), ordered):
            for j, cell in enumerate(cells):
                c = c1 + j
                if cell is None:
                    s.cells.pop((new_r, c), None)
                else:
                    cell = cell.copy()
                    if cell.formula:
                        cell.formula = shift_formula(cell.formula, new_r - old_r, 0)
                    s.cells[(new_r, c)] = cell
        s.touch()

    def apply_filter(self, sheet):
        s = self.sheet(sheet)
        s.hidden_rows = set()
        if not s.filter:
            return
        r1, c1, r2, c2 = s.filter["range"]
        maxr = max(r2, s.bounds()[0])
        for r in range(r1 + 1, maxr + 1):
            for col, keep in s.filter["keep"].items():
                if keep is None:
                    continue
                text = self.display(sheet, r, col)[0]
                if text not in keep:
                    s.hidden_rows.add(r)
                    break

    # ------------------------------------------------ charts
    def add_chart(self, sheet, kind, rng, title=""):
        chart = {"id": next(_ids), "type": kind, "range": tuple(rng), "title": title,
                 "x": 0, "y": 0, "w": 520, "h": 320, "legend": True}
        self.sheet(sheet).charts.append(chart)
        self.dirty = True
        return chart

    def chart_data(self, sheet, chart):
        """-> (categories, [(series_name, [values])]) from the chart's range."""
        r1, c1, r2, c2 = chart["range"]
        grid = [[self.value(sheet, r, c) for c in range(c1, c2 + 1)] for r in range(r1, r2 + 1)]
        if not grid or not grid[0]:
            return [], []

        def is_num(v):
            return isinstance(v, (int, float)) and not isinstance(v, bool)
        header = all(not is_num(v) for v in grid[0]) and len(grid) > 1
        cat_col = len(grid[0]) > 1 and all(not is_num(row[0]) for row in grid[1 if header else 0:])
        body = grid[1:] if header else grid
        first = 1 if cat_col else 0
        cats = [self._label(row[0]) for row in body] if cat_col else \
            [str(i + 1) for i in range(len(body))]
        series = []
        for j in range(first, len(grid[0])):
            name = self._label(grid[0][j]) if header else f"Series {j - first + 1}"
            vals = [row[j] if is_num(row[j]) else 0.0 for row in body]
            series.append((name, vals))
        return cats, series

    @staticmethod
    def _label(v):
        if v is None:
            return ""
        return format_value(v, "General")[0]


def normalise_formula(text):
    """Upper-case function names and references, keep strings as typed."""
    from formula import FormulaError, tokenize
    body = text[1:]
    try:
        tokens = tokenize(body)
    except FormulaError:
        return text
    out, last = [], 0
    for kind, tok, start, end in tokens:
        if kind in ("name", "cell", "range", "colrange", "rowrange"):
            if "!" in tok:
                sheet, ref = tok.rsplit("!", 1)
                new = sheet + "!" + ref.upper()
            else:
                new = tok.upper()
            out.append(body[last:start] + new)
            last = end
    out.append(body[last:])
    return "=" + "".join(out)


def _bump_text(text, cycle, offset):
    """Fill series for text: 'Item 1' -> 'Item 2'; month and day names continue."""
    import re
    from numfmt import DAYS, MONTHS
    for names in (MONTHS, [m[:3] for m in MONTHS], DAYS, [d[:3] for d in DAYS]):
        lower = [n.lower() for n in names]
        if text.lower() in lower:
            i = (lower.index(text.lower()) + offset) % len(names)
            out = names[i]
            return out.upper() if text.isupper() else out
    m = re.match(r"^(.*?)(\d+)$", text)
    if m and offset:
        return f"{m.group(1)}{int(m.group(2)) + offset}"
    return text
