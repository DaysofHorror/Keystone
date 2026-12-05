"""Open and save Pagework documents: .docx (Word), .txt and .md."""
import io
import os
import re

from model import (FONT_TO_WORD, INDENT_MM, MARGINS, PAGE_SIZES, SPACINGS, STYLES,
                   WORD_TO_FONT, merge_runs, new_doc, new_para, new_run, page_mm, para_text)

W_NS = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
A_NS = "{http://schemas.openxmlformats.org/drawingml/2006/main}"
R_NS = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"
WP_NS = "{http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing}"
EMU_PER_PX = 9525
EMU_PER_MM = 36000

HIGHLIGHT = {"YELLOW": "#ffff00", "BRIGHT_GREEN": "#00ff00", "TURQUOISE": "#00ffff",
             "PINK": "#ff00ff", "BLUE": "#0000ff", "RED": "#ff0000", "DARK_BLUE": "#000080",
             "TEAL": "#008080", "GREEN": "#008000", "VIOLET": "#800080", "DARK_RED": "#800000",
             "DARK_YELLOW": "#808000", "GRAY_25": "#c0c0c0", "GRAY_50": "#808080",
             "BLACK": "#000000", "WHITE": "#ffffff"}


class FileError(Exception):
    pass


def load(path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        return load_docx(path)
    if ext in (".txt", ".md", ".text", ""):
        return load_text(path)
    raise FileError("Pagework opens .docx and .txt files.")


def save(doc, path):
    ext = os.path.splitext(path)[1].lower()
    if ext == ".docx":
        save_docx(doc, path)
    elif ext == ".md":
        save_markdown(doc, path)
    elif ext in (".txt", ".text"):
        save_text(doc, path)
    elif ext == ".pdf":
        import render
        render.export_pdf(doc, path)
    else:
        raise FileError("Save as .docx, .pdf or .txt.")


# --------------------------------------------------------------------- text
def load_text(path):
    with open(path, encoding="utf-8", errors="replace") as f:
        text = f.read()
    doc = new_doc()
    doc["paras"] = [new_para(line.rstrip("\r")) for line in text.split("\n")] or [new_para()]
    return doc


def save_text(doc, path):
    lines = []
    num = 0
    for p in doc["paras"]:
        if p.get("pagebreak"):
            lines.append("")
            continue
        t = para_text(p)
        if p.get("list") == "number":
            num += 1
            t = f"{num}. {t}"
        else:
            num = 0
            if p.get("list") == "bullet":
                t = "• " + t
        lines.append(t)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


def save_markdown(doc, path):
    out = []
    for p in doc["paras"]:
        if p.get("pagebreak"):
            out.append("\n---\n")
            continue
        text = ""
        for r in p.get("runs", []):
            t = r["text"]
            if t.strip():
                if r.get("b") and r.get("i"):
                    t = f"***{t}***"
                elif r.get("b"):
                    t = f"**{t}**"
                elif r.get("i"):
                    t = f"*{t}*"
            text += t
        st = p.get("style")
        prefix = {"Title": "# ", "Heading 1": "## ", "Heading 2": "### ",
                  "Heading 3": "#### ", "Quote": "> "}.get(st, "")
        if p.get("list") == "bullet":
            prefix = "  " * p.get("indent", 0) + "- "
        elif p.get("list") == "number":
            prefix = "  " * p.get("indent", 0) + "1. "
        out.append(prefix + text)
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n\n".join(out) + "\n")


# --------------------------------------------------------------------- docx
def _docx():
    try:
        import docx  # noqa: F401
        return docx
    except ImportError as e:
        raise FileError("Word files need python3-docx (installed with Keystone updates).") from e


def _font_in(name):
    if not name:
        return None
    return WORD_TO_FONT.get(name.lower(), name)


def _font_out(name):
    return FONT_TO_WORD.get(name, name) if name else None


def _nearest_spacing(v):
    return min(SPACINGS, key=lambda s: abs(s - v))


def _style_name(p):
    try:
        name = p.style.name if p.style is not None else "Normal"
    except (AttributeError, KeyError):
        name = "Normal"
    return name or "Normal"


def _list_kind(docx_doc, p, style_name):
    low = style_name.lower()
    if low.startswith("list bullet"):
        return "bullet", _level_from_name(low)
    if low.startswith("list number"):
        return "number", _level_from_name(low)
    ppr = p._p.pPr
    if ppr is None or ppr.numPr is None:
        return None, 0
    level = 0
    try:
        if ppr.numPr.ilvl is not None:
            level = int(ppr.numPr.ilvl.val)
        num_id = int(ppr.numPr.numId.val)
        numbering = docx_doc.part.numbering_part.element
        abstract = None
        for num in numbering.findall(W_NS + "num"):
            if int(num.get(W_NS + "numId")) == num_id:
                abstract = num.find(W_NS + "abstractNumId").get(W_NS + "val")
        for an in numbering.findall(W_NS + "abstractNum"):
            if an.get(W_NS + "abstractNumId") == abstract:
                for lvl in an.findall(W_NS + "lvl"):
                    if int(lvl.get(W_NS + "ilvl")) == level:
                        fmt = lvl.find(W_NS + "numFmt")
                        if fmt is not None and fmt.get(W_NS + "val") not in ("bullet", "none"):
                            return "number", level
        return "bullet", level
    except (AttributeError, TypeError, ValueError, KeyError, NotImplementedError):
        return "bullet", level


def _level_from_name(low):
    m = re.search(r"(\d)$", low)
    return max(0, int(m.group(1)) - 1) if m else 0


def _run_dict(run, text):
    f = run.font
    fg = None
    try:
        if f.color is not None and f.color.type is not None and f.color.rgb is not None:
            fg = "#" + str(f.color.rgb).lower()
    except (AttributeError, ValueError):
        fg = None
    bg = None
    try:
        if f.highlight_color is not None:
            bg = HIGHLIGHT.get(f.highlight_color.name)
    except (AttributeError, ValueError):
        bg = None
    if bg is None:
        shd = run._r.find(f"{W_NS}rPr/{W_NS}shd")
        if shd is not None and shd.get(W_NS + "fill") not in (None, "auto"):
            bg = "#" + shd.get(W_NS + "fill").lower()
    size = f.size.pt if f.size is not None else None
    return new_run(text, b=bool(run.bold), i=bool(run.italic), u=bool(run.underline),
                   s=bool(f.strike), font=_font_in(f.name), size=size, fg=fg, bg=bg,
                   sup=bool(f.superscript), sub=bool(f.subscript))


def _images_in(run, docx_doc):
    out = []
    for blip in run._r.iter(A_NS + "blip"):
        rid = blip.get(R_NS + "embed")
        if not rid:
            continue
        try:
            part = docx_doc.part.related_parts[rid]
        except KeyError:
            continue
        w = h = None
        inline = blip
        while inline is not None and inline.tag not in (WP_NS + "inline", WP_NS + "anchor"):
            inline = inline.getparent()
        if inline is not None:
            ext = inline.find(WP_NS + "extent")
            if ext is not None:
                w = int(ext.get("cx")) // EMU_PER_PX
                h = int(ext.get("cy")) // EMU_PER_PX
        out.append({"data": part.blob, "w": w or 300, "h": h or 200})
    return out


def _paragraph_into(paras, p, docx_doc):
    style_name = _style_name(p)
    style = style_name if style_name in STYLES else "Normal"
    if style_name.lower() in ("intense quote",):
        style = "Quote"
    kind, level = _list_kind(docx_doc, p, style_name)
    pf = p.paragraph_format
    align = "left"
    try:
        a = p.alignment if p.alignment is not None else (
            p.style.paragraph_format.alignment if p.style is not None else None)
        if a is not None:
            align = {0: "left", 1: "center", 2: "right", 3: "justify"}.get(int(a), "left")
    except (AttributeError, ValueError, TypeError):
        pass
    indent = level if kind else 0
    try:
        if not kind and pf.left_indent:
            indent = max(0, min(8, round(pf.left_indent.mm / INDENT_MM)))
    except (AttributeError, TypeError):
        pass
    spacing = 1.15
    try:
        if isinstance(pf.line_spacing, float):
            spacing = _nearest_spacing(pf.line_spacing)
    except (AttributeError, TypeError):
        pass
    base = dict(style=style, align=align, list=kind, indent=indent, spacing=spacing)
    cur = new_para(**base)

    def flush(force=False):
        nonlocal cur
        if cur["runs"] or force:
            cur["runs"] = merge_runs(cur["runs"])
            paras.append(cur)
        cur = new_para(**base)

    items = p.iter_inner_content() if hasattr(p, "iter_inner_content") else p.runs
    any_content = False
    for item in items:
        runs = item.runs if hasattr(item, "runs") and not hasattr(item, "font") else [item]
        for run in runs:
            for child in run._r:
                tag = child.tag
                if tag == W_NS + "t":
                    cur["runs"].append(_run_dict(run, child.text or ""))
                    any_content = True
                elif tag == W_NS + "tab":
                    cur["runs"].append(_run_dict(run, "\t"))
                elif tag == W_NS + "br":
                    if child.get(W_NS + "type") == "page":
                        flush(force=any_content)
                        paras.append(new_para(pagebreak=True))
                        any_content = False
                    else:
                        flush(force=True)
                elif tag in (W_NS + "drawing", W_NS + "pict"):
                    for img in _images_in(run, docx_doc):
                        flush()
                        paras.append(new_para(image=img, align=align))
    if cur["runs"] or not any_content:
        flush(force=True)


def load_docx(path):
    docx = _docx()
    from docx.table import Table
    from docx.text.paragraph import Paragraph
    try:
        d = docx.Document(path)
    except Exception as e:  # noqa: BLE001
        raise FileError(f"That doesn't look like a Word document ({e}).") from e
    doc = new_doc()
    try:
        sec = d.sections[0]
        w, h = sec.page_width.mm, sec.page_height.mm
        size = "A4"
        for name, (pw, ph) in PAGE_SIZES.items():
            if (abs(pw - w) < 3 and abs(ph - h) < 3) or (abs(pw - h) < 3 and abs(ph - w) < 3):
                size = name
        doc["page"]["size"] = size
        doc["page"]["orientation"] = "landscape" if w > h else "portrait"
        doc["page"]["margins"] = [round(sec.top_margin.mm, 1), round(sec.right_margin.mm, 1),
                                  round(sec.bottom_margin.mm, 1), round(sec.left_margin.mm, 1)]
    except (AttributeError, IndexError, TypeError):
        pass
    paras = []
    for el in d.element.body.iterchildren():
        if el.tag == W_NS + "p":
            _paragraph_into(paras, Paragraph(el, d), d)
        elif el.tag == W_NS + "tbl":
            # tables come in as one tab-separated paragraph per row
            for row in Table(el, d).rows:
                cells = []
                for c in row.cells:
                    t = " ".join(x.text for x in c.paragraphs).strip()
                    if not cells or cells[-1] != t:
                        cells.append(t)
                paras.append(new_para("\t".join(cells)))
    doc["paras"] = paras or [new_para()]
    return doc


def save_docx(doc, path):
    docx = _docx()
    from docx.enum.section import WD_ORIENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
    from docx.shared import Mm, Pt, RGBColor

    d = docx.Document()
    normal = d.styles["Normal"]
    normal.font.name = "Calibri"
    normal.font.size = Pt(11)
    sec = d.sections[0]
    w, h = page_mm(doc)
    sec.orientation = WD_ORIENT.LANDSCAPE if doc["page"].get("orientation") == "landscape" \
        else WD_ORIENT.PORTRAIT
    sec.page_width, sec.page_height = Mm(w), Mm(h)
    t, r, b, l = doc["page"].get("margins", MARGINS["Normal"])
    sec.top_margin, sec.right_margin, sec.bottom_margin, sec.left_margin = \
        Mm(t), Mm(r), Mm(b), Mm(l)
    # python-docx starts with one empty paragraph in some templates
    body = d.element.body
    for el in list(body):
        if el.tag == W_NS + "p":
            body.remove(el)

    aligns = {"left": WD_ALIGN_PARAGRAPH.LEFT, "center": WD_ALIGN_PARAGRAPH.CENTER,
              "right": WD_ALIGN_PARAGRAPH.RIGHT, "justify": WD_ALIGN_PARAGRAPH.JUSTIFY}
    highlights = {v: getattr(WD_COLOR_INDEX, k) for k, v in HIGHLIGHT.items()}
    styles = {s.name for s in d.styles}
    for p in doc["paras"]:
        if p.get("pagebreak"):
            d.add_page_break()
            continue
        if p.get("image"):
            img = p["image"]
            para = d.add_paragraph()
            para.alignment = aligns.get(p.get("align", "left"))
            try:
                para.add_run().add_picture(io.BytesIO(img["data"]),
                                           width=int(img["w"]) * EMU_PER_PX)
            except Exception:  # noqa: BLE001 - a picture Word can't take
                para.add_run("[picture]")
            continue
        style = p.get("style", "Normal")
        if p.get("list"):
            lvl = min(2, p.get("indent", 0))
            style = ("List Bullet" if p["list"] == "bullet" else "List Number") + \
                (f" {lvl + 1}" if lvl else "")
        if style not in styles:
            style = "Normal"
        para = d.add_paragraph(style=style)
        para.alignment = aligns.get(p.get("align", "left"))
        pf = para.paragraph_format
        if p.get("indent") and not p.get("list"):
            pf.left_indent = Mm(p["indent"] * 12.7)
        if p.get("spacing") and abs(p["spacing"] - 1.15) > 0.01:
            pf.line_spacing = p["spacing"]
        for r in p.get("runs", []):
            run = para.add_run(r["text"])
            run.bold = r.get("b") or None
            run.italic = r.get("i") or None
            run.underline = r.get("u") or None
            f = run.font
            if r.get("s"):
                f.strike = True
            if r.get("font"):
                f.name = _font_out(r["font"])
            if r.get("size"):
                f.size = Pt(r["size"])
            if r.get("fg"):
                f.color.rgb = RGBColor.from_string(r["fg"].lstrip("#").upper()[:6])
            if r.get("bg"):
                if r["bg"].lower() in highlights:
                    f.highlight_color = highlights[r["bg"].lower()]
                else:
                    from docx.oxml.ns import qn
                    from docx.oxml import OxmlElement
                    shd = OxmlElement("w:shd")
                    shd.set(qn("w:val"), "clear")
                    shd.set(qn("w:color"), "auto")
                    shd.set(qn("w:fill"), r["bg"].lstrip("#").upper())
                    run._r.get_or_add_rPr().append(shd)
            if r.get("sup"):
                f.superscript = True
            if r.get("sub"):
                f.subscript = True
    if not doc["paras"]:
        d.add_paragraph()
    d.save(path)
