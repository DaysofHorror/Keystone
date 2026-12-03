"""Open and save .xlsx (Excel) and .csv files."""
import csv
import datetime
import json
import os

from model import Cell, Sheet, Workbook, normalise_formula
from numfmt import parse_input
from refs import col_index, col_name, parse_cell, to_serial

META_SHEET = "_gridwork"
PX_PER_CHAR = 7.0


# ------------------------------------------------------------------ colours
def _rgb(colour):
    """openpyxl Color -> '#rrggbb' or None."""
    if colour is None:
        return None
    try:
        if colour.type == "rgb" and isinstance(colour.rgb, str) and len(colour.rgb) >= 6:
            rgb = colour.rgb[-6:]
            if colour.rgb.upper() in ("00000000",):
                return None
            return "#" + rgb.lower()
        if colour.type == "theme":
            theme = {0: "#ffffff", 1: "#000000", 2: "#e7e6e6", 3: "#44546a", 4: "#4472c4",
                     5: "#ed7d31", 6: "#a5a5a5", 7: "#ffc000", 8: "#5b9bd5", 9: "#70ad47"}
            return theme.get(colour.theme)
    except AttributeError:
        pass
    return None


def _argb(hexcol):
    return "FF" + hexcol.lstrip("#").upper()


# ------------------------------------------------------------------ open
def load(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        return load_csv(path)
    return load_xlsx(path)


def load_csv(path):
    wb = Workbook()
    sheet = wb.sheets[0]
    sheet.name = os.path.splitext(os.path.basename(path))[0][:31] or "Sheet1"
    with open(path, newline="", encoding="utf-8-sig", errors="replace") as f:
        sample = f.read(4096)
        f.seek(0)
        try:
            dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
        except csv.Error:
            dialect = csv.excel
        for r, row in enumerate(csv.reader(f, dialect)):
            for c, text in enumerate(row):
                if text != "":
                    wb.set_input(sheet.name, r, c, text)
    wb.path = path
    wb.dirty = False
    wb.recalc()
    return wb


def load_xlsx(path):
    import openpyxl
    src = openpyxl.load_workbook(path, data_only=False)
    wb = Workbook()
    wb.sheets = []
    meta = {}
    if META_SHEET in src.sheetnames:
        try:
            meta = json.loads(src[META_SHEET]["A1"].value or "{}")
        except (ValueError, TypeError):
            meta = {}
    for ws in src.worksheets:
        if ws.title == META_SHEET:
            continue
        sh = Sheet(ws.title)
        wb.sheets.append(sh)
        for row in ws.iter_rows():
            for cell in row:
                v = cell.value
                style = _read_style(cell)
                if v is None and not style:
                    continue
                r, c = cell.row - 1, cell.column - 1
                if isinstance(v, str) and v.startswith("=") and len(v) > 1:
                    sh.cells[(r, c)] = Cell(normalise_formula(v), None, style)
                    continue
                if hasattr(v, "text") and not isinstance(v, str):  # ArrayFormula etc.
                    text = getattr(v, "text", None)
                    if isinstance(text, str) and text.startswith("="):
                        sh.cells[(r, c)] = Cell(normalise_formula(text), None, style)
                        continue
                if isinstance(v, (datetime.datetime, datetime.date, datetime.time)):
                    v = to_serial(v)
                    if not (style or {}).get("fmt"):
                        style = dict(style or {})
                        style["fmt"] = "dd/mm/yyyy"
                elif isinstance(v, bool):
                    pass
                elif isinstance(v, (int, float)):
                    v = float(v)
                elif v is not None:
                    v = str(v)
                sh.cells[(r, c)] = Cell(None, v, style)
        for letter, dim in ws.column_dimensions.items():
            if dim.width:
                try:
                    sh.col_widths[col_index(letter)] = round(dim.width * PX_PER_CHAR + 5)
                except ValueError:
                    pass
        for idx, dim in ws.row_dimensions.items():
            if dim.height:
                sh.row_heights[idx - 1] = round(dim.height * 4 / 3)
        if ws.freeze_panes:
            p = parse_cell(ws.freeze_panes)
            if p:
                sh.freeze = p
        sh.charts = meta.get("charts", {}).get(ws.title, [])
        for ch in sh.charts:
            ch["range"] = tuple(ch["range"])
        sh.touch()
    if not wb.sheets:
        wb.sheets = [Sheet("Sheet1")]
    wb.path = path
    wb.dirty = False
    wb.recalc()
    return wb


def _read_style(cell):
    st = {}
    f = cell.font
    if f is not None:
        if f.b:
            st["bold"] = True
        if f.i:
            st["italic"] = True
        if f.u and f.u != "none":
            st["underline"] = True
        if f.strike:
            st["strike"] = True
        if f.sz and float(f.sz) != 11:
            st["size"] = float(f.sz)
        if f.name and f.name not in ("Calibri", "Aptos Narrow"):
            st["font"] = f.name
        col = _rgb(f.color)
        if col and col not in ("#000000",):
            st["color"] = col
    fill = cell.fill
    if fill is not None and fill.fill_type == "solid":
        col = _rgb(fill.fgColor)
        if col:
            st["fill"] = col
    al = cell.alignment
    if al is not None:
        if al.horizontal in ("left", "center", "right"):
            st["align"] = al.horizontal
        if al.vertical in ("top", "center"):
            st["valign"] = al.vertical
        if al.wrap_text:
            st["wrap"] = True
    b = cell.border
    if b is not None:
        sides = {}
        for side in ("top", "bottom", "left", "right"):
            s = getattr(b, side)
            if s is not None and s.style:
                sides[side] = "thick" if s.style in ("thick", "medium", "double") else "thin"
        if sides:
            st["border"] = sides
    if cell.number_format and cell.number_format != "General":
        st["fmt"] = cell.number_format.replace("\\", "") if cell.number_format.startswith(
            "[$") else cell.number_format
    return st or None


# ------------------------------------------------------------------ save
def save(wb, path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        save_csv(wb, path)
    else:
        save_xlsx(wb, path)
    wb.path = path
    wb.dirty = False


def save_csv(wb, path, sheet=None):
    sh = wb.sheet(sheet) if sheet else wb.sheets[0]
    maxr, maxc = sh.bounds()
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        for r in range(maxr + 1):
            row = []
            for c in range(maxc + 1):
                cell = sh.cells.get((r, c))
                if cell is None:
                    row.append("")
                    continue
                v = wb.value(sh.name, r, c)
                fmt = (cell.style or {}).get("fmt", "General")
                from numfmt import format_value, is_date_format
                if isinstance(v, float) and (is_date_format(fmt) or "%" in fmt):
                    row.append(format_value(v, fmt)[0])
                elif isinstance(v, float):
                    row.append(format_value(v, "General")[0])
                elif v is None:
                    row.append("")
                else:
                    row.append(format_value(v, "General")[0])
            w.writerow(row)


def save_xlsx(wb, path):
    import openpyxl
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    out = openpyxl.Workbook()
    out.remove(out.active)
    meta = {"charts": {}, "app": "Gridwork"}
    for sh in wb.sheets:
        ws = out.create_sheet(sh.name)
        for (r, c), cell in sorted(sh.cells.items()):
            target = ws.cell(row=r + 1, column=c + 1)
            if cell.formula:
                target.value = cell.formula
            elif cell.value is not None:
                target.value = cell.value
            st = cell.style or {}
            if not st:
                continue
            if any(k in st for k in ("bold", "italic", "underline", "strike", "size", "font",
                                     "color")):
                target.font = Font(name=st.get("font", "Calibri"), size=st.get("size", 11),
                                   bold=st.get("bold", False), italic=st.get("italic", False),
                                   underline="single" if st.get("underline") else None,
                                   strike=st.get("strike", False),
                                   color=_argb(st["color"]) if st.get("color") else None)
            if st.get("fill"):
                target.fill = PatternFill("solid", fgColor=_argb(st["fill"]))
            if any(k in st for k in ("align", "valign", "wrap")):
                target.alignment = Alignment(horizontal=st.get("align"),
                                             vertical=st.get("valign"),
                                             wrap_text=st.get("wrap", False))
            if st.get("border"):
                kw = {side: Side(style="medium" if kind == "thick" else "thin")
                      for side, kind in st["border"].items()}
                target.border = Border(**kw)
            if st.get("fmt"):
                target.number_format = st["fmt"]
        for c, px in sh.col_widths.items():
            ws.column_dimensions[col_name(c)].width = max(1.0, (px - 5) / PX_PER_CHAR)
        for r, px in sh.row_heights.items():
            ws.row_dimensions[r + 1].height = px * 3 / 4
        if sh.freeze != (0, 0):
            ws.freeze_panes = ws.cell(row=sh.freeze[0] + 1, column=sh.freeze[1] + 1)
        if sh.charts:
            meta["charts"][sh.name] = [dict(ch, range=list(ch["range"])) for ch in sh.charts]
            for ch in sh.charts:
                _write_chart(ws, sh, ch)
    if any(meta["charts"].values()):
        m = out.create_sheet(META_SHEET)
        m["A1"] = json.dumps(meta)
        m.sheet_state = "hidden"
    out.save(path)


def _write_chart(ws, sh, ch):
    """Real Excel chart objects so the charts show up in Excel too."""
    from openpyxl.chart import (AreaChart, BarChart, LineChart, PieChart, Reference,
                                ScatterChart, Series)
    r1, c1, r2, c2 = ch["range"]
    kind = ch["type"]
    try:
        if kind in ("column", "bar"):
            chart = BarChart()
            chart.type = "col" if kind == "column" else "bar"
        elif kind == "line":
            chart = LineChart()
        elif kind == "area":
            chart = AreaChart()
        elif kind == "pie":
            chart = PieChart()
        else:
            chart = ScatterChart()
        chart.title = ch.get("title") or None
        def lit(r, c):
            cell = sh.cells.get((r, c))
            return cell.value if cell else None
        header = all(not isinstance(lit(r1, c), float) for c in range(c1, c2 + 1))
        first_col_labels = c2 > c1
        data_c1 = c1 + 1 if first_col_labels else c1
        if kind == "scatter":
            xref = Reference(ws, min_col=c1, min_row=r1 + (1 if header else 0), max_row=r2)
            for c in range(c1 + 1, c2 + 1):
                yref = Reference(ws, min_col=c, min_row=r1 + (1 if header else 0), max_row=r2)
                s = Series(yref, xref, title_from_data=False)
                chart.series.append(s)
        else:
            data = Reference(ws, min_col=data_c1 + 1, max_col=c2 + 1, min_row=r1 + 1,
                             max_row=r2 + 1)
            chart.add_data(data, titles_from_data=header)
            if first_col_labels:
                cats = Reference(ws, min_col=c1 + 1, min_row=r1 + (2 if header else 1),
                                 max_row=r2 + 1)
                chart.set_categories(cats)
        chart.width = ch.get("w", 520) / 37.8
        chart.height = ch.get("h", 320) / 37.8
        # anchor near where it sits in Gridwork
        col = 0
        x = ch.get("x", 0)
        while x > sh.col_width(col) and col < 200:
            x -= sh.col_width(col)
            col += 1
        row = 0
        y = ch.get("y", 0)
        while y > sh.row_height(row) and row < 5000:
            y -= sh.row_height(row)
            row += 1
        ws.add_chart(chart, f"{col_name(col)}{row + 1}")
    except Exception:  # a chart problem must never stop the file saving
        pass


def is_supported(path):
    return os.path.splitext(path)[1].lower() in (".xlsx", ".xlsm", ".csv")


def sanitize_sheet_input(text):
    return parse_input(text)
