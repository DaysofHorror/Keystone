"""Pagework's document model, shared by the editor, the file formats and PDF/printing.

A document is a dict:
  {"page": {"size": "A4", "orientation": "portrait", "margins": [top, right, bottom, left] mm},
   "paras": [para, ...]}
A para is a dict:
  {"style": "Normal", "align": "left", "list": None|"bullet"|"number", "indent": 0,
   "spacing": 1.15, "pagebreak": False, "image": None|{"data": bytes, "w": px, "h": px},
   "runs": [{"text": "...", "b": bool, "i": bool, "u": bool, "s": bool, "font": str|None,
             "size": float|None, "fg": "#rrggbb"|None, "bg": "#rrggbb"|None,
             "sup": bool, "sub": bool}, ...]}
"""
import copy

DEFAULT_FONT = "Carlito"      # metric twin of Calibri
DEFAULT_SIZE = 11.0
SPACINGS = [1.0, 1.15, 1.5, 2.0]
INDENT_MM = 12.7              # one indent step = 0.5 inch

PAGE_SIZES = {"A4": (210.0, 297.0), "Letter": (215.9, 279.4), "A5": (148.0, 210.0)}
MARGINS = {"Normal": [25.4, 25.4, 25.4, 25.4], "Narrow": [12.7, 12.7, 12.7, 12.7],
           "Moderate": [25.4, 19.1, 25.4, 19.1], "Wide": [25.4, 50.8, 25.4, 50.8]}

# Paragraph styles (sizes in points)
STYLES = {
    "Normal": {"size": 11, "after": 8},
    "Title": {"size": 28, "font": "Carlito", "after": 6, "fg": "#1f2937", "light": True},
    "Subtitle": {"size": 14, "after": 10, "fg": "#5a6372"},
    "Heading 1": {"size": 16, "b": True, "before": 18, "after": 6, "fg": "#2f5496"},
    "Heading 2": {"size": 13, "b": True, "before": 12, "after": 4, "fg": "#2f5496"},
    "Heading 3": {"size": 12, "b": True, "before": 10, "after": 4, "fg": "#1f3763"},
    "Quote": {"size": 11, "i": True, "before": 8, "after": 8, "fg": "#4b5563", "quote": True},
}
STYLE_ORDER = ["Normal", "Title", "Subtitle", "Heading 1", "Heading 2", "Heading 3", "Quote"]

# Fonts on Keystone, and their Microsoft Word equivalents (same shapes and widths)
FONT_TO_WORD = {"Carlito": "Calibri", "Caladea": "Cambria", "Liberation Sans": "Arial",
                "Liberation Serif": "Times New Roman", "Liberation Mono": "Courier New"}
WORD_TO_FONT = {v.lower(): k for k, v in FONT_TO_WORD.items()}
WORD_TO_FONT.update({"calibri light": "Carlito", "helvetica": "Liberation Sans",
                     "times": "Liberation Serif", "courier": "Liberation Mono"})
FONTS = ["Carlito", "Caladea", "Liberation Sans", "Liberation Serif", "Liberation Mono",
         "Inter", "DejaVu Sans", "DejaVu Serif", "Noto Sans", "Noto Serif"]
SIZES = [8, 9, 10, 10.5, 11, 12, 14, 16, 18, 20, 24, 28, 36, 48, 72]

RUN_KEYS = ("b", "i", "u", "s", "font", "size", "fg", "bg", "sup", "sub")


def new_run(text="", **kw):
    r = {"text": text, "b": False, "i": False, "u": False, "s": False, "font": None,
         "size": None, "fg": None, "bg": None, "sup": False, "sub": False}
    r.update(kw)
    return r


def new_para(text="", style="Normal", **kw):
    p = {"style": style, "align": "left", "list": None, "indent": 0, "spacing": 1.15,
         "pagebreak": False, "image": None, "runs": [new_run(text)] if text else []}
    p.update(kw)
    return p


def new_doc():
    return {"page": {"size": "A4", "orientation": "portrait",
                     "margins": list(MARGINS["Normal"])},
            "paras": [new_para()]}


def page_mm(doc):
    w, h = PAGE_SIZES.get(doc["page"].get("size", "A4"), PAGE_SIZES["A4"])
    if doc["page"].get("orientation") == "landscape":
        w, h = h, w
    return w, h


def para_text(p):
    return "".join(r["text"] for r in p.get("runs", []))


def doc_text(doc):
    return "\n".join(para_text(p) for p in doc["paras"])


def word_count(text):
    return len([w for w in text.split() if any(ch.isalnum() for ch in w)])


def merge_runs(runs):
    """Join neighbouring runs with the same formatting."""
    out = []
    for r in runs:
        if not r["text"]:
            continue
        if out and all(out[-1].get(k) == r.get(k) for k in RUN_KEYS):
            out[-1]["text"] += r["text"]
        else:
            out.append(dict(r))
    return out


def clone(doc):
    return copy.deepcopy(doc)


def style_font(p):
    st = STYLES.get(p.get("style"), STYLES["Normal"])
    return st.get("font", DEFAULT_FONT), float(st.get("size", DEFAULT_SIZE))
