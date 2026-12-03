"""Gridwork - a spreadsheet for Keystone, in the style of Excel."""
import datetime
import os
import sys
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk, Pango  # noqa: E402

import charts  # noqa: E402
import fileio  # noqa: E402
import funchelp  # noqa: E402
from functions import FUNCTIONS  # noqa: E402
from grid import Grid  # noqa: E402
from model import Workbook  # noqa: E402
from numfmt import PRESETS, format_value  # noqa: E402
from refs import MAX_COLS, MAX_ROWS, cell_name, parse_range, range_name  # noqa: E402

APP_ID = "uk.bedroomcode.gridwork"
VERSION = "1.0"
RECOVERY = os.path.expanduser("~/.local/share/gridwork/recovery")
FONTS = ["Inter", "DejaVu Sans", "DejaVu Serif", "DejaVu Sans Mono", "Noto Sans"]
SIZES = [8, 9, 10, 11, 12, 14, 16, 18, 20, 24, 28, 36, 48]
SWATCHES = ["#000000", "#3a3f4c", "#7d828e", "#c9ccd6", "#ffffff",
            "#e5534b", "#f47067", "#f2a541", "#f2c94c", "#ffe9a8",
            "#57ab5a", "#9be3b5", "#39c5cf", "#4fa3e0", "#b9dcff",
            "#b083f0", "#d16dd8", "#8b5a2b", "#1f4e79", "#375623"]

CSS = b"""
window.gridwork { background-color: #101218; }
.gridwork label { color: #e8e6e3; font-family: Inter, DejaVu Sans; }
.gridwork .dim { color: #8f949e; }
.gridwork notebook.ribbon header { background-color: #0c0e13; border: none; padding: 0 6px; }
.gridwork notebook.ribbon header tab { padding: 6px 14px; border: none; background: none;
  color: #a8adb8; }
.gridwork notebook.ribbon header tab:checked { color: #ffffff; box-shadow: inset 0 -2px #f2a541; }
.gridwork notebook.ribbon header tab label { font-weight: 600; }
.gridwork notebook.ribbon stack { background-color: #171a22; border-bottom: 1px solid #232735; }
.gridwork .group { padding: 4px 10px 2px 10px; border-right: 1px solid #262a37; }
.gridwork .group-label { font-size: 8pt; color: #7d828e; }
.gridwork button, .gridwork menubutton > button, .gridwork togglebutton {
  background-image: none; background-color: transparent; border: none; box-shadow: none;
  color: #e8e6e3; border-radius: 6px; padding: 3px 6px; min-height: 22px; text-shadow: none;
  -gtk-icon-shadow: none;
}
.gridwork button:hover, .gridwork togglebutton:hover, .gridwork menubutton > button:hover {
  background-color: #262b38; }
.gridwork togglebutton:checked, .gridwork button.on { background-color: rgba(242,165,65,0.25); }
.gridwork button.big { padding: 4px 8px; }
.gridwork button.file, .gridwork menubutton.file > button { background-color: #f2a541;
  color: #1a1205; font-weight: 700; padding: 4px 14px; margin: 4px 6px 4px 2px; }
.gridwork menubutton.file > button label { color: #1a1205; font-weight: 700; }
.gridwork button.file:hover, .gridwork menubutton.file > button:hover { background-color: #f6b55e; }
.gridwork entry { background-color: #0f1117; color: #ececec; border: 1px solid #262a37;
  border-radius: 6px; box-shadow: none; caret-color: #f2a541; }
.gridwork entry:focus { border-color: #f2a541; }
.gridwork entry.celledit { border-radius: 0; border: 2px solid #f2a541; padding: 0 3px;
  background-color: #1b1f29; }
.gridwork combobox button { background-color: #0f1117; border: 1px solid #262a37; }
.gridwork .formulabar { background-color: #13151c; border-bottom: 1px solid #232735;
  padding: 4px 6px; }
.gridwork .sheetbar { background-color: #0c0e13; border-top: 1px solid #232735; padding: 2px 6px; }
.gridwork .sheetbar togglebutton { border-radius: 0 0 6px 6px; padding: 3px 14px; color: #a8adb8; }
.gridwork .sheetbar togglebutton:checked { background-color: #171a22; color: #ffffff;
  box-shadow: inset 0 2px #f2a541; }
.gridwork .statusbar { background-color: #0c0e13; padding: 2px 10px; }
.gridwork .statusbar label { font-size: 9pt; color: #9aa0ab; }
.gridwork .findbar { background-color: #171a22; border-bottom: 1px solid #232735; padding: 4px 8px; }
.gridwork list, .gridwork list row { background-color: #15171e; }
.gridwork list row:selected { background-color: rgba(242,165,65,0.25); }
.gridwork .swatch { min-width: 20px; min-height: 20px; padding: 0; border-radius: 4px;
  border: 1px solid rgba(255,255,255,0.15); }
"""


def icon_button(icon, tip, cb, label=None, big=False):
    b = Gtk.Button()
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if big else Gtk.Orientation.HORIZONTAL,
                  spacing=2 if big else 4)
    img = Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR if big
                                       else Gtk.IconSize.SMALL_TOOLBAR)
    box.pack_start(img, False, False, 0)
    if label:
        box.pack_start(Gtk.Label(label=label), False, False, 0)
    b.add(box)
    b.set_tooltip_text(tip)
    if big:
        b.get_style_context().add_class("big")
    b.connect("clicked", lambda *_: cb())
    return b


def text_button(text, tip, cb, markup=False):
    b = Gtk.Button()
    lbl = Gtk.Label()
    if markup:
        lbl.set_markup(text)
    else:
        lbl.set_text(text)
    b.add(lbl)
    b.set_tooltip_text(tip)
    b.connect("clicked", lambda *_: cb())
    return b


def group(title, *rows):
    box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    box.get_style_context().add_class("group")
    inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
    for row in rows:
        if isinstance(row, (list, tuple)):
            line = Gtk.Box(spacing=1)
            for w in row:
                line.pack_start(w, False, False, 0)
            inner.pack_start(line, False, False, 0)
        else:
            inner.pack_start(row, False, False, 0)
    box.pack_start(inner, True, True, 0)
    lbl = Gtk.Label(label=title)
    lbl.get_style_context().add_class("group-label")
    box.pack_end(lbl, False, False, 0)
    return box


def big_row(*widgets):
    line = Gtk.Box(spacing=2)
    for w in widgets:
        line.pack_start(w, False, False, 0)
    return line


class Window(Gtk.ApplicationWindow):
    def __init__(self, app, path=None):
        super().__init__(application=app, title="Gridwork")
        self.get_style_context().add_class("gridwork")
        self.set_default_size(1200, 760)
        self.set_icon_name("gridwork")
        self.book = Workbook()
        self.sheet = self.book.sheets[0]
        self.editing = False
        self.edit_mode = "enter"
        self.edit_cell = None
        self.syncing = False
        self.point_span = None
        self.clip = None
        self.clip_text = None
        self.view_state = {}
        self.active = (0, 0)
        self.syncing = True  # building: don't react to controls being set up

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(root)
        root.pack_start(self.build_ribbon(), False, False, 0)
        self.findbar = self.build_findbar()
        root.pack_start(self.findbar, False, False, 0)
        root.pack_start(self.build_formula_bar(), False, False, 0)

        # grid + scrollbars + in-cell editor
        self.grid = Grid(self)
        self.editor = Gtk.Entry()
        self.editor.get_style_context().add_class("celledit")
        self.editor.set_halign(Gtk.Align.START)
        self.editor.set_valign(Gtk.Align.START)
        self.editor.set_no_show_all(True)
        self.editor.set_has_frame(False)
        self.editor.connect("key-press-event", self.on_editor_key)
        self.editor.connect("changed", self.on_editor_changed)
        self.editor.connect("notify::cursor-position", lambda *_: self.grid.queue_draw())
        overlay = Gtk.Overlay()
        overlay.add(self.grid)
        overlay.add_overlay(self.editor)
        self.vadj = Gtk.Adjustment(value=0, lower=0, upper=200, step_increment=1,
                                   page_increment=20, page_size=30)
        self.hadj = Gtk.Adjustment(value=0, lower=0, upper=60, step_increment=1,
                                   page_increment=5, page_size=10)
        self.vadj.connect("value-changed", self.on_vscroll)
        self.hadj.connect("value-changed", self.on_hscroll)
        table = Gtk.Grid()
        table.attach(overlay, 0, 0, 1, 1)
        overlay.set_hexpand(True)
        overlay.set_vexpand(True)
        table.attach(Gtk.Scrollbar(orientation=Gtk.Orientation.VERTICAL, adjustment=self.vadj),
                     1, 0, 1, 1)
        table.attach(Gtk.Scrollbar(orientation=Gtk.Orientation.HORIZONTAL,
                                   adjustment=self.hadj), 0, 1, 1, 1)
        root.pack_start(table, True, True, 0)

        root.pack_start(self.build_sheet_bar(), False, False, 0)
        root.pack_start(self.build_status_bar(), False, False, 0)

        self.connect("key-press-event", self.on_key)
        self.connect("delete-event", self.on_close)
        self.grid.connect("size-allocate", lambda *_: self.sync_scrollbars())
        GLib.timeout_add_seconds(120, self.autosave)

        self.syncing = False
        if path:
            self.open_path(path)
        self.refresh_all()

    # ================================================================ ribbon
    def build_ribbon(self):
        bar = Gtk.Box()
        bar.set_name("ribbonbar")
        nb = Gtk.Notebook()
        nb.get_style_context().add_class("ribbon")
        nb.set_hexpand(True)

        file_btn = Gtk.MenuButton()
        file_btn.get_style_context().add_class("file")
        file_btn.add(Gtk.Label(label="File"))
        menu = Gtk.Menu()
        for label, cb, accel in (("New", self.on_new, "Ctrl+N"),
                                 ("Open…", self.on_open, "Ctrl+O"),
                                 ("Save", self.on_save, "Ctrl+S"),
                                 ("Save as…", self.on_save_as, "Ctrl+Shift+S"),
                                 ("Export this sheet as CSV…", self.on_export_csv, ""),
                                 (None, None, None),
                                 ("Recover unsaved work…", self.on_recover, ""),
                                 ("About Gridwork", self.on_about, ""),
                                 (None, None, None),
                                 ("Close", lambda: self.close(), "Ctrl+W")):
            if label is None:
                menu.append(Gtk.SeparatorMenuItem())
                continue
            item = Gtk.MenuItem()
            row = Gtk.Box(spacing=24)
            row.pack_start(Gtk.Label(label=label, xalign=0), True, True, 0)
            if accel:
                a = Gtk.Label(label=accel)
                a.get_style_context().add_class("dim")
                row.pack_end(a, False, False, 0)
            item.add(row)
            item.connect("activate", lambda _i, f=cb: f())
            menu.append(item)
        menu.show_all()
        file_btn.set_popup(menu)
        nb.set_action_widget(file_btn, Gtk.PackType.START)
        file_btn.show_all()

        nb.append_page(self.home_tab(), Gtk.Label(label="Home"))
        nb.append_page(self.insert_tab(), Gtk.Label(label="Insert"))
        nb.append_page(self.formulas_tab(), Gtk.Label(label="Formulas"))
        nb.append_page(self.data_tab(), Gtk.Label(label="Data"))
        nb.append_page(self.view_tab(), Gtk.Label(label="View"))
        bar.pack_start(nb, True, True, 0)
        return bar

    def tab_box(self, *groups):
        box = Gtk.Box(spacing=0)
        box.set_margin_top(4)
        box.set_margin_bottom(2)
        for g in groups:
            box.pack_start(g, False, False, 0)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        sc.add(box)
        sc.set_min_content_height(78)
        return sc

    def home_tab(self):
        paste = icon_button("edit-paste-symbolic", "Paste (Ctrl+V)", self.paste, "Paste", big=True)
        clip_small = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        clip_small.pack_start(icon_button("edit-cut-symbolic", "Cut (Ctrl+X)", self.cut), False,
                              False, 0)
        clip_small.pack_start(icon_button("edit-copy-symbolic", "Copy (Ctrl+C)", self.copy),
                              False, False, 0)
        clip = group("Clipboard", big_row(paste, clip_small))

        self.font_combo = Gtk.ComboBoxText()
        for f in FONTS:
            self.font_combo.append(f, f)
        self.font_combo.set_active_id("Inter")
        self.font_combo.connect("changed", lambda c: (not self.syncing) and self.apply_style(
            font=None if c.get_active_id() == "Inter" else c.get_active_id()))
        self.size_combo = Gtk.ComboBoxText()
        for s in SIZES:
            self.size_combo.append(str(s), str(s))
        self.size_combo.set_active_id("11")
        self.size_combo.connect("changed", lambda c: (not self.syncing) and self.apply_style(
            size=None if c.get_active_id() == "11" else float(c.get_active_id())))
        self.bold_btn = Gtk.ToggleButton()
        self.bold_btn.add(Gtk.Image.new_from_icon_name("format-text-bold-symbolic",
                                                       Gtk.IconSize.SMALL_TOOLBAR))
        self.bold_btn.set_tooltip_text("Bold (Ctrl+B)")
        self.bold_btn.connect("toggled", lambda b: (not self.syncing) and self.toggle("bold"))
        self.italic_btn = Gtk.ToggleButton()
        self.italic_btn.add(Gtk.Image.new_from_icon_name("format-text-italic-symbolic",
                                                         Gtk.IconSize.SMALL_TOOLBAR))
        self.italic_btn.set_tooltip_text("Italic (Ctrl+I)")
        self.italic_btn.connect("toggled", lambda b: (not self.syncing) and self.toggle("italic"))
        self.underline_btn = Gtk.ToggleButton()
        self.underline_btn.add(Gtk.Image.new_from_icon_name("format-text-underline-symbolic",
                                                            Gtk.IconSize.SMALL_TOOLBAR))
        self.underline_btn.set_tooltip_text("Underline (Ctrl+U)")
        self.underline_btn.connect("toggled",
                                   lambda b: (not self.syncing) and self.toggle("underline"))
        strike = icon_button("format-text-strikethrough-symbolic", "Strikethrough",
                             lambda: self.toggle("strike"))
        borders = self.borders_button()
        fill = self.colour_button("Fill colour", "fill", "color-fill-symbolic",
                                  fallback="format-fill-color-symbolic")
        colour = self.colour_button("Font colour", "color", "format-text-color-symbolic")
        font = group("Font", [self.font_combo, self.size_combo],
                     [self.bold_btn, self.italic_btn, self.underline_btn, strike, borders, fill,
                      colour])

        align = group("Alignment",
                      [icon_button("format-justify-left-symbolic", "Align left",
                                   lambda: self.apply_style(align="left")),
                       icon_button("format-justify-center-symbolic", "Centre",
                                   lambda: self.apply_style(align="center")),
                       icon_button("format-justify-right-symbolic", "Align right",
                                   lambda: self.apply_style(align="right"))],
                      [icon_button("go-top-symbolic", "Top", lambda: self.apply_style(valign="top")),
                       icon_button("format-justify-fill-symbolic", "Middle",
                                   lambda: self.apply_style(valign=None)),
                       text_button("Wrap", "Wrap text", lambda: self.toggle("wrap"))])

        self.fmt_combo = Gtk.ComboBoxText()
        for name, code in PRESETS:
            self.fmt_combo.append(code, name)
        self.fmt_combo.set_active_id("General")
        self.fmt_combo.connect("changed", lambda c: (not self.syncing) and self.apply_style(
            fmt=None if c.get_active_id() == "General" else c.get_active_id()))
        number = group("Number", [self.fmt_combo],
                       [text_button("£", "Currency", lambda: self.apply_style(fmt="£#,##0.00")),
                        text_button("%", "Percentage", lambda: self.apply_style(fmt="0%")),
                        text_button(",", "Thousands separator",
                                    lambda: self.apply_style(fmt="#,##0.00")),
                        text_button(".0+", "More decimal places", lambda: self.decimals(1)),
                        text_button(".0−", "Fewer decimal places", lambda: self.decimals(-1))])

        cells = group("Cells",
                      [icon_button("list-add-symbolic", "Insert rows above",
                                   lambda: self.insert_rc("row", 1), "Rows"),
                       icon_button("list-add-symbolic", "Insert columns to the left",
                                   lambda: self.insert_rc("col", 1), "Columns")],
                      [icon_button("list-remove-symbolic", "Delete selected rows",
                                   lambda: self.insert_rc("row", -1), "Rows"),
                       icon_button("list-remove-symbolic", "Delete selected columns",
                                   lambda: self.insert_rc("col", -1), "Columns")])

        autosum = Gtk.MenuButton()
        autosum.set_tooltip_text("AutoSum")
        abox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        sig = Gtk.Label()
        sig.set_markup("<span size='large' weight='bold'>Σ</span>")
        abox.pack_start(sig, False, False, 0)
        abox.pack_start(Gtk.Label(label="AutoSum"), False, False, 0)
        autosum.add(abox)
        amenu = Gtk.Menu()
        for fn in ("SUM", "AVERAGE", "COUNT", "MAX", "MIN"):
            it = Gtk.MenuItem(label=fn.title())
            it.connect("activate", lambda _i, f=fn: self.autosum(f))
            amenu.append(it)
        amenu.show_all()
        autosum.set_popup(amenu)

        clear = Gtk.MenuButton()
        clear.set_tooltip_text("Clear")
        cbox = Gtk.Box(spacing=4)
        cbox.pack_start(Gtk.Image.new_from_icon_name("edit-clear-symbolic",
                                                     Gtk.IconSize.SMALL_TOOLBAR), False, False, 0)
        cbox.pack_start(Gtk.Label(label="Clear"), False, False, 0)
        clear.add(cbox)
        cmenu = Gtk.Menu()
        for label, cb in (("Clear all", lambda: self.clear_cells(True, True)),
                          ("Clear contents", lambda: self.clear_cells(True, False)),
                          ("Clear formats", lambda: self.clear_cells(False, True))):
            it = Gtk.MenuItem(label=label)
            it.connect("activate", lambda _i, f=cb: f())
            cmenu.append(it)
        cmenu.show_all()
        clear.set_popup(cmenu)
        ed_small = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        ed_small.pack_start(clear, False, False, 0)
        ed_small.pack_start(icon_button("edit-find-symbolic", "Find and replace (Ctrl+F)",
                                        self.show_find, "Find"), False, False, 0)
        editing = group("Editing", big_row(autosum, ed_small))
        return self.tab_box(clip, font, align, number, cells, editing)

    def insert_tab(self):
        btns = []
        icons = {"column": "view-continuous-symbolic", "bar": "view-list-symbolic",
                 "line": "network-cellular-signal-good-symbolic", "area": "weather-fog-symbolic",
                 "pie": "content-loading-symbolic", "scatter": "view-more-symbolic"}
        for kind, label in charts.KINDS:
            btns.append(icon_button(icons.get(kind, "image-x-generic-symbolic"),
                                    f"Insert a {label.lower()} chart from the selected cells",
                                    lambda k=kind: self.insert_chart(k), label, big=True))
        chart_group = group("Charts", big_row(*btns))
        fx = group("Functions", big_row(icon_button("accessories-calculator-symbolic",
                                                    "Insert a function", self.insert_function,
                                                    "Function", big=True)))
        today = group("Date", big_row(
            text_button("Today's date", "Insert today's date (Ctrl+;)", self.insert_today),
            text_button("Time now", "Insert the time now", self.insert_now)))
        return self.tab_box(chart_group, fx, today)

    def formulas_tab(self):
        sums = [text_button(f"<b>{lbl}</b>", f"=({fn}) below or beside the selection",
                            lambda f=fn: self.autosum(f), markup=True)
                for fn, lbl in (("SUM", "Σ Sum"), ("AVERAGE", "Average"), ("COUNT", "Count"),
                                ("MAX", "Max"), ("MIN", "Min"))]
        auto = group("AutoSum", sums[:3], sums[3:])
        lib_btns = []
        for cat in ("Maths", "Statistics", "Logical", "Lookup", "Text", "Date & time", "Finance"):
            lib_btns.append(text_button(cat, f"{cat} functions",
                                        lambda c=cat: self.insert_function(c)))
        lib = group("Function library",
                    [icon_button("accessories-calculator-symbolic", "Insert a function",
                                 self.insert_function, "Insert function")] + lib_btns[:3],
                    lib_btns[3:])
        calc = group("Calculation", big_row(icon_button(
            "view-refresh-symbolic", "Recalculate everything (F9)", self.recalculate,
            "Calculate now", big=True)))
        return self.tab_box(auto, lib, calc)

    def data_tab(self):
        sort = group("Sort & filter", big_row(
            icon_button("view-sort-ascending-symbolic", "Sort A to Z / smallest first",
                        lambda: self.sort(False), "A → Z", big=True),
            icon_button("view-sort-descending-symbolic", "Sort Z to A / largest first",
                        lambda: self.sort(True), "Z → A", big=True),
            icon_button("funnel-symbolic", "Turn filters on or off (Ctrl+Shift+L)",
                        self.toggle_filter, "Filter", big=True),
            icon_button("edit-clear-all-symbolic", "Show all rows again", self.clear_filters,
                        "Clear", big=True)))
        tools = group("Data tools", big_row(
            icon_button("edit-delete-symbolic", "Remove duplicate rows", self.remove_duplicates,
                        "Remove duplicates", big=True)))
        return self.tab_box(sort, tools)

    def view_tab(self):
        freeze = Gtk.MenuButton()
        fbox = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        fbox.pack_start(Gtk.Image.new_from_icon_name("view-pin-symbolic",
                                                     Gtk.IconSize.LARGE_TOOLBAR), False, False, 0)
        fbox.pack_start(Gtk.Label(label="Freeze panes"), False, False, 0)
        freeze.add(fbox)
        fmenu = Gtk.Menu()
        for label, cb in (("Freeze top row", lambda: self.set_freeze(1, 0)),
                          ("Freeze first column", lambda: self.set_freeze(0, 1)),
                          ("Freeze at the selected cell", lambda: self.set_freeze(*self.grid.cursor)),
                          ("Unfreeze", lambda: self.set_freeze(0, 0))):
            it = Gtk.MenuItem(label=label)
            it.connect("activate", lambda _i, f=cb: f())
            fmenu.append(it)
        fmenu.show_all()
        freeze.set_popup(fmenu)
        grid_toggle = Gtk.CheckButton(label="Gridlines")
        grid_toggle.set_active(True)
        grid_toggle.connect("toggled", self.on_gridlines)
        zoom = group("Zoom", big_row(
            icon_button("zoom-out-symbolic", "Zoom out", lambda: self.set_zoom(self.grid.zoom / 1.1)),
            text_button("100%", "Actual size", lambda: self.set_zoom(1.0)),
            icon_button("zoom-in-symbolic", "Zoom in", lambda: self.set_zoom(self.grid.zoom * 1.1))))
        return self.tab_box(group("Window", big_row(freeze)), group("Show", grid_toggle), zoom)

    def colour_button(self, tip, key, icon, fallback=None):
        mb = Gtk.MenuButton()
        mb.set_tooltip_text(tip)
        theme = Gtk.IconTheme.get_default()
        name = icon if theme.has_icon(icon) or not fallback else fallback
        mb.add(Gtk.Image.new_from_icon_name(name, Gtk.IconSize.SMALL_TOOLBAR))
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{side}")(8)
        flow = Gtk.FlowBox()
        flow.set_max_children_per_line(5)
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        for hexcol in SWATCHES:
            b = Gtk.Button()
            b.get_style_context().add_class("swatch")
            prov = Gtk.CssProvider()
            prov.load_from_data(f"button {{ background-color: {hexcol}; }}".encode())
            b.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
            b.set_tooltip_text(hexcol)
            b.connect("clicked", lambda _b, c=hexcol: (pop.popdown(),
                                                        self.apply_style(**{key: c})))
            flow.add(b)
        box.pack_start(flow, False, False, 0)
        none = Gtk.Button(label="No colour" if key == "fill" else "Automatic")
        none.connect("clicked", lambda _b: (pop.popdown(), self.apply_style(**{key: None})))
        box.pack_start(none, False, False, 0)
        box.show_all()
        pop.add(box)
        mb.set_popover(pop)
        return mb

    def borders_button(self):
        mb = Gtk.MenuButton()
        mb.set_tooltip_text("Borders")
        mb.add(Gtk.Image.new_from_icon_name("view-grid-symbolic", Gtk.IconSize.SMALL_TOOLBAR))
        menu = Gtk.Menu()
        for label, kind in (("All borders", "all"), ("Outside borders", "outside"),
                            ("Thick outside borders", "thick"), ("Bottom border", "bottom"),
                            ("Top border", "top"), ("Bottom double/thick", "bottom-thick"),
                            ("No border", "none")):
            it = Gtk.MenuItem(label=label)
            it.connect("activate", lambda _i, k=kind: self.apply_borders(k))
            menu.append(it)
        menu.show_all()
        mb.set_popup(menu)
        return mb

    # ============================================================= other bars
    def build_formula_bar(self):
        bar = Gtk.Box(spacing=6)
        bar.get_style_context().add_class("formulabar")
        self.namebox = Gtk.Entry()
        self.namebox.set_width_chars(9)
        self.namebox.set_tooltip_text("Type a cell like B7 or a range like A1:C10 and press Enter")
        self.namebox.connect("activate", self.on_namebox)
        bar.pack_start(self.namebox, False, False, 0)
        fx = Gtk.Button()
        lbl = Gtk.Label()
        lbl.set_markup("<i><b>fx</b></i>")
        fx.add(lbl)
        fx.set_tooltip_text("Insert function")
        fx.connect("clicked", lambda *_: self.insert_function())
        bar.pack_start(fx, False, False, 0)
        self.fbar = Gtk.Entry()
        self.fbar.set_hexpand(True)
        self.fbar.connect("changed", self.on_fbar_changed)
        self.fbar.connect("activate", lambda *_: (self.commit_edit(), self.move(1, 0),
                                                  self.grid.grab_focus()))
        self.fbar.connect("key-press-event", self.on_fbar_key)
        self.fbar.connect("focus-in-event", self.on_fbar_focus)
        bar.pack_start(self.fbar, True, True, 0)
        return bar

    def build_findbar(self):
        rev = Gtk.Revealer()
        bar = Gtk.Box(spacing=8)
        bar.get_style_context().add_class("findbar")
        self.find_entry = Gtk.SearchEntry()
        self.find_entry.set_placeholder_text("Find")
        self.find_entry.connect("activate", lambda *_: self.find_next())
        self.replace_entry = Gtk.Entry()
        self.replace_entry.set_placeholder_text("Replace with")
        self.find_status = Gtk.Label()
        self.find_status.get_style_context().add_class("dim")
        bar.pack_start(Gtk.Label(label="Find"), False, False, 0)
        bar.pack_start(self.find_entry, False, False, 0)
        bar.pack_start(text_button("Find next", "Find next (Enter)", self.find_next), False,
                       False, 0)
        bar.pack_start(self.replace_entry, False, False, 0)
        bar.pack_start(text_button("Replace all", "Replace every match on this sheet",
                                   self.replace_all), False, False, 0)
        bar.pack_start(self.find_status, False, False, 0)
        bar.pack_end(icon_button("window-close-symbolic", "Close",
                                 lambda: rev.set_reveal_child(False)), False, False, 0)
        rev.add(bar)
        return rev

    def build_sheet_bar(self):
        bar = Gtk.Box(spacing=2)
        bar.get_style_context().add_class("sheetbar")
        self.tabs = Gtk.Box(spacing=2)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        sc.add(self.tabs)
        sc.set_propagate_natural_height(True)
        add = icon_button("list-add-symbolic", "New sheet", self.add_sheet)
        bar.pack_start(sc, True, True, 0)
        bar.pack_start(add, False, False, 0)
        return bar

    def build_status_bar(self):
        bar = Gtk.Box(spacing=16)
        bar.get_style_context().add_class("statusbar")
        self.mode_label = Gtk.Label(label="Ready", xalign=0)
        self.stats_label = Gtk.Label(xalign=1)
        self.zoom_label = Gtk.Label(label="100%")
        bar.pack_start(self.mode_label, False, False, 0)
        bar.pack_end(self.zoom_label, False, False, 0)
        bar.pack_end(self.stats_label, False, False, 0)
        return bar

    # ============================================================== refresh
    def refresh_all(self):
        self.book.recalc()
        self.rebuild_tabs()
        self.selection_changed()
        self.update_title()
        self.sync_scrollbars()

    def rebuild_tabs(self):
        for child in self.tabs.get_children():
            self.tabs.remove(child)
        for sh in self.book.sheets:
            b = Gtk.ToggleButton(label=sh.name)
            b.set_active(sh is self.sheet)
            b.connect("button-press-event", self.on_tab_press, sh.name)
            self.tabs.pack_start(b, False, False, 0)
        self.tabs.show_all()

    def update_title(self):
        name = os.path.basename(self.book.path) if self.book.path else "Book1"
        self.set_title(("• " if self.book.dirty else "") + name + " - Gridwork")

    def selection_changed(self, keep_cursor_cell=None):
        g = self.grid
        r1, c1, r2, c2 = g.selection()
        if (r1, c1) == (r2, c2):
            self.namebox.set_text(cell_name(r1, c1))
        elif r1 == 0 and r2 == MAX_ROWS - 1:
            self.namebox.set_text(f"{range_name(0, c1, 0, c2).replace('1', '')}")
        else:
            self.namebox.set_text(f"{r2 - r1 + 1}R × {c2 - c1 + 1}C")
        r, c = g.anchor if keep_cursor_cell is None else keep_cursor_cell
        if r >= MAX_ROWS - 1 or c >= MAX_COLS - 1:
            r, c = keep_cursor_cell or (r1, c1)
        self.active = (r, c)
        cell = self.sheet.get(r, c)
        if not self.editing:
            self.syncing = True
            self.fbar.set_text(cell.input_text() if cell else "")
            self.syncing = False
        self.sync_format_controls(cell)
        self.update_stats()
        g.queue_draw()

    def sync_format_controls(self, cell):
        st = (cell.style if cell else None) or {}
        self.syncing = True
        self.bold_btn.set_active(bool(st.get("bold")))
        self.italic_btn.set_active(bool(st.get("italic")))
        self.underline_btn.set_active(bool(st.get("underline")))
        self.font_combo.set_active_id(st.get("font", "Inter"))
        size = st.get("size", 11)
        self.size_combo.set_active_id(str(int(size)) if float(size).is_integer() else "11")
        fmt = st.get("fmt", "General")
        if not self.fmt_combo.set_active_id(fmt):
            self.fmt_combo.set_active(-1)
        self.syncing = False

    def update_stats(self):
        r1, c1, r2, c2 = self.clamped_selection()
        if (r1, c1) == (r2, c2):
            self.stats_label.set_text("")
            return
        nums, count, fmt = [], 0, "General"
        for r in range(r1, r2 + 1):
            for c in range(c1, c2 + 1):
                if (r, c) not in self.sheet.cells:
                    continue
                v = self.book.value(self.sheet.name, r, c)
                if v is None or v == "":
                    continue
                count += 1
                if isinstance(v, (int, float)) and not isinstance(v, bool):
                    nums.append(v)
        parts = []
        if nums:
            fmt = "General"
            cell = self.sheet.get(r1, c1)
            if cell and cell.style and cell.style.get("fmt"):
                fmt = cell.style["fmt"]
            parts.append("Average: " + format_value(sum(nums) / len(nums), fmt)[0])
        parts.append(f"Count: {count}")
        if nums:
            parts.append("Sum: " + format_value(sum(nums), fmt)[0])
        self.stats_label.set_text("     ".join(parts))

    def clamped_selection(self):
        r1, c1, r2, c2 = self.grid.selection()
        br, bc = self.sheet.bounds()
        return r1, c1, min(r2, max(br, r1)), min(c2, max(bc, c1))

    def style_cells(self):
        r1, c1, r2, c2 = self.grid.selection()
        br, bc = self.sheet.bounds()
        r2 = min(r2, max(br, r1, 199))
        c2 = min(c2, max(bc, c1, 25))
        return [(r, c) for r in range(r1, r2 + 1) for c in range(c1, c2 + 1)]

    # ============================================================ scrolling
    def sync_scrollbars(self):
        g = self.grid
        g.layout_lines()
        br, bc = self.sheet.bounds()
        self.syncing_scroll = True
        self.vadj.configure(g.top, 0, max(br + 100, g.top + g.visible_rows() + 20), 1,
                            max(1, g.visible_rows() - 1), g.visible_rows())
        self.hadj.configure(g.left, 0, max(bc + 20, g.left + g.visible_cols() + 5), 1,
                            max(1, g.visible_cols() - 1), g.visible_cols())
        self.syncing_scroll = False
        self.place_editor()
        g.queue_draw()

    def on_vscroll(self, adj):
        if getattr(self, "syncing_scroll", False):
            return
        self.grid.top = int(adj.get_value())
        self.place_editor()
        self.grid.queue_draw()

    def on_hscroll(self, adj):
        if getattr(self, "syncing_scroll", False):
            return
        self.grid.left = int(adj.get_value())
        self.place_editor()
        self.grid.queue_draw()

    def set_zoom(self, z):
        z = max(0.5, min(3.0, z))
        self.grid.zoom = z
        self.grid.font_cache.clear()
        self.zoom_label.set_text(f"{round(z * 100)}%")
        self.sync_scrollbars()

    # ============================================================== editing
    def edit_text(self):
        return self.editor.get_text() if self.editing else ""

    def start_edit(self, initial=None, mode="enter"):
        if self.editing:
            return
        r, c = self.grid.cursor
        self.grid.ensure_visible(r, c)
        self.editing = True
        self.edit_mode = mode
        self.edit_cell = (self.sheet.name, r, c)
        self.point_span = None
        cell = self.sheet.get(r, c)
        self.syncing = True
        if initial is None:
            self.editor.set_text(cell.input_text() if cell else "")
        else:
            self.editor.set_text(initial)
        self.fbar.set_text(self.editor.get_text())
        self.syncing = False
        st = (cell.style if cell else None) or {}
        self.editor.modify_font(self.grid.font_for(st))
        self.place_editor()
        self.editor.show()
        self.editor.grab_focus_without_selecting()
        self.editor.set_position(-1)
        self.mode_label.set_text("Enter" if mode == "enter" else "Edit")
        self.grid.queue_draw()

    def place_editor(self):
        if not self.editing:
            return
        sheet, r, c = self.edit_cell
        rect = self.grid.cell_rect(r, c) if sheet == self.sheet.name else None
        if rect is None:
            self.editor.set_opacity(0)
            return
        self.editor.set_opacity(1)
        x, y, w, h = rect
        layout_w = self.grid.measure(self.editor.get_text() + "MM", None)[0]
        self.editor.set_margin_start(int(x) - 1)
        self.editor.set_margin_top(int(y) - 1)
        self.editor.set_size_request(int(max(w + 2, min(layout_w, 600))), int(h + 2))

    def on_editor_changed(self, entry):
        if self.syncing:
            return
        self.syncing = True
        self.fbar.set_text(entry.get_text())
        self.syncing = False
        self.point_span = None
        self.place_editor()
        self.mode_label.set_text("Point" if self.point_mode() else
                                 ("Enter" if self.edit_mode == "enter" else "Edit"))
        self.grid.queue_draw()

    def on_fbar_focus(self, *_):
        if not self.editing:
            r, c = self.grid.cursor
            cell = self.sheet.get(r, c)
            self.start_edit(mode="edit")
            self.syncing = True
            self.fbar.set_text(cell.input_text() if cell else "")
            self.syncing = False
            GLib.idle_add(lambda: (self.fbar.grab_focus_without_selecting(), False)[1])
        return False

    def on_fbar_changed(self, entry):
        if self.syncing:
            return
        if not self.editing:
            self.start_edit(initial=entry.get_text(), mode="edit")
            self.fbar.grab_focus_without_selecting()
            return
        self.syncing = True
        pos = entry.get_position()
        self.editor.set_text(entry.get_text())
        self.syncing = False
        self.place_editor()
        self.grid.queue_draw()

    def on_fbar_key(self, entry, ev):
        if ev.keyval == Gdk.KEY_Escape:
            self.cancel_edit()
            self.grid.grab_focus()
            return True
        if ev.keyval == Gdk.KEY_Tab:
            self.commit_edit()
            self.move(0, 1)
            self.grid.grab_focus()
            return True
        return False

    def point_mode(self):
        if not self.editing:
            return False
        text = self.edit_text()
        if not text.startswith("="):
            return False
        entry = self.fbar if self.fbar.has_focus() else self.editor
        pos = entry.get_position()
        if self.point_span and self.point_span[1] == pos:
            return True
        before = text[:pos].rstrip()
        return bool(before) and before[-1] in "=(,+-*/^&<>:;"

    def insert_reference(self, r1, c1, r2, c2):
        ref = range_name(r1, c1, r2, c2)
        if self.edit_cell and self.edit_cell[0] != self.sheet.name:
            from refs import quote_sheet
            ref = quote_sheet(self.sheet.name) + "!" + ref
        text = self.editor.get_text()
        entry = self.fbar if self.fbar.has_focus() else self.editor
        if self.point_span:
            start, end = self.point_span
        else:
            start = end = entry.get_position()
        new = text[:start] + ref + text[end:]
        self.syncing = True
        self.editor.set_text(new)
        self.fbar.set_text(new)
        self.syncing = False
        self.point_span = (start, start + len(ref))
        entry.set_position(start + len(ref))
        self.place_editor()
        self.mode_label.set_text("Point")
        self.grid.queue_draw()

    def commit_edit(self):
        if not self.editing:
            return False
        sheet_name, r, c = self.edit_cell
        text = self.editor.get_text()
        self.editing = False
        self.editor.hide()
        if text.startswith("=") and text.count("(") > text.count(")"):
            text += ")" * (text.count("(") - text.count(")"))
        token = self.book.begin(sheet_name, [(r, c)], "Typing")
        self.book.set_input(sheet_name, r, c, text)
        self.book.commit(token)
        self.after_change()
        self.mode_label.set_text("Ready")
        return True

    def cancel_edit(self):
        if not self.editing:
            return
        self.editing = False
        self.editor.hide()
        self.mode_label.set_text("Ready")
        self.selection_changed()
        self.grid.grab_focus()

    def after_change(self):
        if self.sheet.filter:
            self.book.apply_filter(self.sheet.name)
        self.update_title()
        self.selection_changed()
        self.sync_scrollbars()

    def on_editor_key(self, entry, ev):
        k = ev.keyval
        shift = bool(ev.state & Gdk.ModifierType.SHIFT_MASK)
        if k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.commit_edit()
            self.move(-1 if shift else 1, 0)
            self.grid.grab_focus()
            return True
        if k == Gdk.KEY_Tab or k == Gdk.KEY_ISO_Left_Tab:
            self.commit_edit()
            self.move(0, -1 if shift or k == Gdk.KEY_ISO_Left_Tab else 1)
            self.grid.grab_focus()
            return True
        if k == Gdk.KEY_Escape:
            self.cancel_edit()
            return True
        if k == Gdk.KEY_F2:
            self.edit_mode = "edit" if self.edit_mode == "enter" else "enter"
            self.mode_label.set_text("Edit" if self.edit_mode == "edit" else "Enter")
            return True
        if self.edit_mode == "enter" and k in (Gdk.KEY_Up, Gdk.KEY_Down, Gdk.KEY_Left,
                                               Gdk.KEY_Right):
            if self.point_mode():
                return True
            self.commit_edit()
            self.move(*{Gdk.KEY_Up: (-1, 0), Gdk.KEY_Down: (1, 0), Gdk.KEY_Left: (0, -1),
                        Gdk.KEY_Right: (0, 1)}[k])
            self.grid.grab_focus()
            return True
        return False

    # ============================================================ keyboard
    def move(self, dr, dc, extend=False, jump=False):
        g = self.grid
        r, c = g.cursor if extend else self.active
        if jump:
            r, c = self.data_edge(r, c, dr, dc)
        else:
            r = max(0, min(MAX_ROWS - 1, r + dr))
            c = max(0, min(MAX_COLS - 1, c + dc))
            while 0 < r < MAX_ROWS - 1 and r in self.sheet.hidden_rows:
                r += 1 if dr >= 0 else -1
        g.cursor = (r, c)
        if not extend:
            g.anchor = (r, c)
        g.ensure_visible(r, c)
        self.selection_changed()

    def data_edge(self, r, c, dr, dc):
        cells = self.sheet.cells

        def filled(rr, cc):
            cell = cells.get((rr, cc))
            return bool(cell and (cell.formula or cell.value is not None))
        br, bc = self.sheet.bounds()
        nr, nc = r + dr, c + dc
        if not (0 <= nr < MAX_ROWS and 0 <= nc < MAX_COLS):
            return r, c
        if filled(r, c) and filled(nr, nc):
            while 0 <= nr + dr < MAX_ROWS and 0 <= nc + dc < MAX_COLS and \
                    filled(nr + dr, nc + dc):
                nr, nc = nr + dr, nc + dc
            return nr, nc
        while 0 <= nr < MAX_ROWS and 0 <= nc < MAX_COLS and not filled(nr, nc):
            if (dr > 0 and nr > br) or (dc > 0 and nc > bc):
                return (max(br, r) if dr else r, max(bc, c) if dc else c) if \
                    (dr and nr > br) or (dc and nc > bc) else (nr, nc)
            nr, nc = nr + dr, nc + dc
        nr = max(0, min(MAX_ROWS - 1, nr))
        nc = max(0, min(MAX_COLS - 1, nc))
        return nr, nc

    def on_key(self, win, ev):
        focus = self.get_focus()
        if focus in (self.fbar, self.namebox, self.find_entry, self.replace_entry, self.editor):
            ctrl = ev.state & Gdk.ModifierType.CONTROL_MASK
            if ctrl and ev.keyval in (Gdk.KEY_s, Gdk.KEY_S):
                self.commit_edit()
                self.on_save()
                return True
            return False
        k = ev.keyval
        ctrl = bool(ev.state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(ev.state & Gdk.ModifierType.SHIFT_MASK)
        g = self.grid
        if g.selected_chart and k in (Gdk.KEY_Delete, Gdk.KEY_BackSpace):
            self.sheet.charts.remove(g.selected_chart)
            g.selected_chart = None
            self.book.dirty = True
            self.update_title()
            g.queue_draw()
            return True
        if ctrl:
            kl = Gdk.keyval_to_lower(k)
            actions = {
                Gdk.KEY_c: self.copy, Gdk.KEY_x: self.cut, Gdk.KEY_v: self.paste,
                Gdk.KEY_z: self.undo, Gdk.KEY_y: self.redo,
                Gdk.KEY_b: lambda: self.toggle("bold"), Gdk.KEY_i: lambda: self.toggle("italic"),
                Gdk.KEY_u: lambda: self.toggle("underline"), Gdk.KEY_o: self.on_open,
                Gdk.KEY_n: self.on_new, Gdk.KEY_f: self.show_find, Gdk.KEY_h: self.show_find,
                Gdk.KEY_w: self.close, Gdk.KEY_semicolon: self.insert_today,
                Gdk.KEY_d: lambda: self.fill_direction("down"),
                Gdk.KEY_r: lambda: self.fill_direction("right"),
            }
            if kl == Gdk.KEY_s:
                (self.on_save_as if shift else self.on_save)()
                return True
            if kl == Gdk.KEY_a:
                br, bc = self.sheet.bounds()
                g.anchor, g.cursor = (0, 0), (max(br, 0), max(bc, 0))
                self.selection_changed()
                return True
            if kl == Gdk.KEY_l and shift:
                self.toggle_filter()
                return True
            if kl in (Gdk.KEY_plus, Gdk.KEY_equal) and shift:
                self.insert_rc("row", 1)
                return True
            if kl == Gdk.KEY_minus:
                self.insert_rc("row", -1)
                return True
            if kl == Gdk.KEY_Home:
                g.anchor = g.cursor = (0, 0)
                g.top, g.left = 0, 0
                self.sync_scrollbars()
                self.selection_changed()
                return True
            if kl == Gdk.KEY_End:
                br, bc = self.sheet.bounds()
                self.move(0, 0)
                g.anchor = g.cursor = (br, bc)
                g.ensure_visible(br, bc)
                self.selection_changed()
                return True
            if kl == Gdk.KEY_Page_Down:
                self.switch_sheet(1)
                return True
            if kl == Gdk.KEY_Page_Up:
                self.switch_sheet(-1)
                return True
            if kl in actions:
                actions[kl]()
                return True
            arrows = {Gdk.KEY_Up: (-1, 0), Gdk.KEY_Down: (1, 0), Gdk.KEY_Left: (0, -1),
                      Gdk.KEY_Right: (0, 1)}
            if k in arrows:
                self.move(*arrows[k], extend=shift, jump=True)
                return True
            return False
        arrows = {Gdk.KEY_Up: (-1, 0), Gdk.KEY_Down: (1, 0), Gdk.KEY_Left: (0, -1),
                  Gdk.KEY_Right: (0, 1)}
        if k in arrows:
            self.move(*arrows[k], extend=shift)
            return True
        if k in (Gdk.KEY_Return, Gdk.KEY_KP_Enter):
            self.move(-1 if shift else 1, 0)
            return True
        if k in (Gdk.KEY_Tab, Gdk.KEY_ISO_Left_Tab):
            self.move(0, -1 if shift or k == Gdk.KEY_ISO_Left_Tab else 1)
            return True
        if k == Gdk.KEY_Page_Down:
            self.move(g.visible_rows(), 0, extend=shift)
            return True
        if k == Gdk.KEY_Page_Up:
            self.move(-g.visible_rows(), 0, extend=shift)
            return True
        if k == Gdk.KEY_Home:
            g.cursor = (g.cursor[0], 0)
            if not shift:
                g.anchor = g.cursor
            g.ensure_visible(*g.cursor)
            self.selection_changed()
            return True
        if k in (Gdk.KEY_Delete, Gdk.KEY_BackSpace):
            if k == Gdk.KEY_BackSpace:
                self.start_edit(initial="")
            else:
                self.clear_cells(True, False)
            return True
        if k == Gdk.KEY_F2:
            self.start_edit(mode="edit")
            return True
        if k == Gdk.KEY_F9:
            self.recalculate()
            return True
        if k == Gdk.KEY_Escape:
            if g.copy_range:
                g.copy_range = None
                self.clip = None
                g.queue_draw()
            return True
        uni = Gdk.keyval_to_unicode(k)
        if uni and uni >= 32 and not (ev.state & Gdk.ModifierType.MOD1_MASK):
            self.start_edit(initial=chr(uni))
            return True
        return False

    # =========================================================== commands
    def toggle(self, key):
        r, c = self.active
        cell = self.sheet.get(r, c)
        on = not ((cell and cell.style or {}).get(key, False))
        self.apply_style(**{key: True if on else None})

    def apply_style(self, **kw):
        self.commit_edit()
        cells = self.style_cells()
        token = self.book.begin(self.sheet.name, cells, "Format")
        self.book.set_style(self.sheet.name, cells, **kw)
        self.book.commit(token)
        self.after_change()

    def apply_borders(self, kind):
        self.commit_edit()
        cells = self.style_cells()
        if not cells:
            return
        r1, c1 = cells[0]
        r2, c2 = cells[-1]
        token = self.book.begin(self.sheet.name, cells, "Borders")
        for (r, c) in cells:
            cell = self.sheet.get(r, c)
            b = dict(((cell.style or {}).get("border") or {}) if cell else {})
            if kind == "none":
                b = {}
            elif kind == "all":
                b = {"top": "thin", "bottom": "thin", "left": "thin", "right": "thin"}
            elif kind in ("outside", "thick"):
                w = "thick" if kind == "thick" else "thin"
                if r == r1:
                    b["top"] = w
                if r == r2:
                    b["bottom"] = w
                if c == c1:
                    b["left"] = w
                if c == c2:
                    b["right"] = w
            elif kind == "bottom" and r == r2:
                b["bottom"] = "thin"
            elif kind == "bottom-thick" and r == r2:
                b["bottom"] = "thick"
            elif kind == "top" and r == r1:
                b["top"] = "thin"
            self.book.set_style(self.sheet.name, [(r, c)], border=b or None)
        self.book.commit(token)
        self.after_change()

    def decimals(self, delta):
        r, c = self.active
        cell = self.sheet.get(r, c)
        fmt = ((cell.style if cell else None) or {}).get("fmt", "General")
        if fmt == "General":
            v = self.book.value(self.sheet.name, r, c)
            places = 0
            if isinstance(v, float) and v != int(v):
                places = min(len(repr(v).split(".")[1]), 10)
            fmt = "0" + ("." + "0" * places if places else "")
        import re
        m = re.search(r"0(\.0*)?", fmt)
        if not m:
            return
        dec = len(m.group(1)) - 1 if m.group(1) else 0
        dec = max(0, dec + delta)
        new = "0" + ("." + "0" * dec if dec else "")
        fmt = fmt[:m.start()] + new + fmt[m.end():]
        self.apply_style(fmt=fmt)

    def clear_cells(self, contents, formats):
        self.commit_edit()
        cells = [rc for rc in self.style_cells() if rc in self.sheet.cells]
        token = self.book.begin(self.sheet.name, cells, "Clear")
        self.book.clear(self.sheet.name, cells, contents, formats)
        self.book.commit(token)
        self.after_change()

    def undo(self):
        self.commit_edit()
        if self.book.undo():
            self.sheet = self.book.sheet(self.sheet.name) or self.book.sheets[0]
            self.refresh_all()

    def redo(self):
        self.commit_edit()
        if self.book.redo():
            self.sheet = self.book.sheet(self.sheet.name) or self.book.sheets[0]
            self.refresh_all()

    def recalculate(self):
        self.book.recalc()
        self.grid.queue_draw()
        self.update_stats()

    # clipboard
    def tsv(self, r1, c1, r2, c2):
        lines = []
        for r in range(r1, r2 + 1):
            if r in self.sheet.hidden_rows:
                continue
            lines.append("\t".join(self.book.display(self.sheet.name, r, c)[0]
                                   for c in range(c1, c2 + 1)))
        return "\n".join(lines)

    def copy(self, cut=False):
        self.commit_edit()
        r1, c1, r2, c2 = self.clamped_selection()
        self.clip = {"block": self.book.copy_block(self.sheet.name, r1, c1, r2, c2),
                     "cut": cut, "range": (self.sheet.name, r1, c1, r2, c2)}
        self.clip_text = self.tsv(r1, c1, r2, c2)
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(self.clip_text, -1)
        self.grid.copy_range = (self.sheet.name, r1, c1, r2, c2)
        self.grid.queue_draw()

    def cut(self):
        self.copy(cut=True)

    def paste(self):
        self.commit_edit()
        cb = Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD)
        text = cb.wait_for_text()
        r, c = self.grid.selection()[:2]
        if self.clip and (text is None or text == self.clip_text):
            blk = self.clip["block"]
            h, w = len(blk["rows"]), len(blk["rows"][0]) if blk["rows"] else 0
            targets = [(r + i, c + j) for i in range(h) for j in range(w)]
            src_sheet, sr1, sc1, sr2, sc2 = self.clip["range"]
            if self.clip["cut"]:
                token = self.book.snapshot_book("Cut and paste")
                self.book.clear(src_sheet, [(i, j) for i in range(sr1, sr2 + 1)
                                            for j in range(sc1, sc2 + 1)], True, True)
                self.book.paste_block(self.sheet.name, r, c, blk)
                self.book.commit_book(token)
                self.clip = None
                self.grid.copy_range = None
            else:
                token = self.book.begin(self.sheet.name, targets, "Paste")
                self.book.paste_block(self.sheet.name, r, c, blk)
                self.book.commit(token)
            self.grid.anchor = (r, c)
            self.grid.cursor = (r + h - 1, c + w - 1)
        elif text:
            rows = [line.split("\t") for line in text.rstrip("\n").split("\n")]
            targets = [(r + i, c + j) for i, row in enumerate(rows) for j in range(len(row))]
            token = self.book.begin(self.sheet.name, targets, "Paste")
            for i, row in enumerate(rows):
                for j, val in enumerate(row):
                    self.book.set_input(self.sheet.name, r + i, c + j, val.strip("\r"))
            self.book.commit(token)
        self.after_change()

    def do_fill(self, src, dest):
        cells = [(r, c) for r in range(dest[0], dest[2] + 1) for c in range(dest[1], dest[3] + 1)]
        token = self.book.begin(self.sheet.name, cells, "Fill")
        self.book.fill(self.sheet.name, src, dest)
        self.book.commit(token)
        self.grid.anchor = (dest[0], dest[1])
        self.grid.cursor = (dest[2], dest[3])
        self.after_change()

    def fill_direction(self, which):
        r1, c1, r2, c2 = self.clamped_selection()
        if which == "down" and r2 > r1:
            self.do_fill((r1, c1, r1, c2), (r1, c1, r2, c2))
        elif which == "right" and c2 > c1:
            self.do_fill((r1, c1, r2, c1), (r1, c1, r2, c2))

    # rows / columns
    def insert_rc(self, axis, sign):
        self.commit_edit()
        r1, c1, r2, c2 = self.grid.selection()
        if axis == "row":
            at, n = r1, (r2 - r1 + 1 if r2 < MAX_ROWS - 1 else 1)
        else:
            at, n = c1, (c2 - c1 + 1 if c2 < MAX_COLS - 1 else 1)
        token = self.book.snapshot_book("Insert" if sign > 0 else "Delete")
        self.book.insert(self.sheet.name, axis, at, n * sign)
        self.book.commit_book(token)
        self.sheet = self.book.sheet(self.sheet.name)
        self.refresh_all()

    # autosum
    def autosum(self, fn="SUM"):
        self.commit_edit()
        r1, c1, r2, c2 = self.clamped_selection()
        name = self.sheet.name

        def is_num(r, c):
            v = self.book.value(name, r, c)
            return isinstance(v, (int, float)) and not isinstance(v, bool) and \
                (r, c) in self.sheet.cells
        if (r1, c1) == (r2, c2):
            r, c = r1, c1
            top = r - 1
            while top >= 0 and is_num(top, c):
                top -= 1
            if top < r - 1:
                rng = range_name(top + 1, c, r - 1, c)
            else:
                left = c - 1
                while left >= 0 and is_num(r, left):
                    left -= 1
                rng = range_name(r, left + 1, r, c - 1) if left < c - 1 else ""
            self.grid.anchor = self.grid.cursor = (r, c)
            self.start_edit(initial=f"={fn}({rng})", mode="edit")
            return
        targets = []
        token_cells = [(r2 + 1, c) for c in range(c1, c2 + 1)]
        token = self.book.begin(name, token_cells, "AutoSum")
        for c in range(c1, c2 + 1):
            self.book.set_input(name, r2 + 1, c, f"={fn}({range_name(r1, c, r2, c)})")
            targets.append((r2 + 1, c))
        self.book.commit(token)
        self.after_change()

    def insert_today(self):
        self.commit_edit()
        r, c = self.active
        token = self.book.begin(self.sheet.name, [(r, c)])
        self.book.set_input(self.sheet.name, r, c, datetime.date.today().strftime("%d/%m/%Y"))
        self.book.commit(token)
        self.after_change()

    def insert_now(self):
        self.commit_edit()
        r, c = self.active
        token = self.book.begin(self.sheet.name, [(r, c)])
        self.book.set_input(self.sheet.name, r, c, datetime.datetime.now().strftime("%H:%M"))
        self.book.commit(token)
        self.after_change()

    # sort / filter
    def current_region(self, r, c):
        """The block of filled cells around (r, c), like Excel's Ctrl+A."""
        cells = self.sheet.cells

        def filled(rr, cc):
            cell = cells.get((rr, cc))
            return bool(cell and (cell.formula or cell.value is not None))
        r1 = r2 = r
        c1 = c2 = c
        changed = True
        while changed:
            changed = False
            if r1 > 0 and any(filled(r1 - 1, cc) for cc in range(c1, c2 + 1)):
                r1 -= 1
                changed = True
            if any(filled(r2 + 1, cc) for cc in range(c1, c2 + 1)):
                r2 += 1
                changed = True
            if c1 > 0 and any(filled(rr, c1 - 1) for rr in range(r1, r2 + 1)):
                c1 -= 1
                changed = True
            if any(filled(rr, c2 + 1) for rr in range(r1, r2 + 1)):
                c2 += 1
                changed = True
        return r1, c1, r2, c2

    def has_header(self, r1, c1, r2, c2):
        if r2 <= r1:
            return False
        first = [self.book.value(self.sheet.name, r1, c) for c in range(c1, c2 + 1)]
        second = [self.book.value(self.sheet.name, r1 + 1, c) for c in range(c1, c2 + 1)]
        text_first = all(isinstance(v, str) for v in first if v is not None)
        num_second = any(isinstance(v, float) for v in second)
        return text_first and (num_second or bool(self.sheet.get(r1, c1) and
                                                  (self.sheet.get(r1, c1).style or {}).get("bold")))

    def sort(self, descending):
        self.commit_edit()
        r1, c1, r2, c2 = self.clamped_selection()
        if (r1, c1) == (r2, c2) or r2 == r1:
            r1, c1, r2, c2 = self.current_region(*self.active)
        header = self.has_header(r1, c1, r2, c2)
        key = min(max(self.active[1], c1), c2)
        token = self.book.snapshot_book("Sort")
        self.book.sort(self.sheet.name, r1, c1, r2, c2, key, descending, header)
        self.book.commit_book(token)
        self.sheet = self.book.sheet(self.sheet.name)
        self.refresh_all()

    def toggle_filter(self):
        self.commit_edit()
        if self.sheet.filter:
            self.sheet.filter = None
            self.sheet.hidden_rows = set()
        else:
            rng = self.current_region(*self.active)
            self.sheet.filter = {"range": rng, "keep": {}}
        self.book.dirty = True
        self.after_change()

    def clear_filters(self):
        if self.sheet.filter:
            self.sheet.filter["keep"] = {}
            self.book.apply_filter(self.sheet.name)
            self.after_change()

    def filter_popup(self, col, x, y):
        flt = self.sheet.filter
        r1, _c1, r2, _c2 = flt["range"]
        maxr = max(r2, self.sheet.bounds()[0])
        values = []
        for r in range(r1 + 1, maxr + 1):
            t = self.book.display(self.sheet.name, r, col)[0]
            if t not in values:
                values.append(t)
        try:
            values.sort(key=lambda s: (0, float(s.replace(",", "").replace("£", "")))
                        if s.replace(",", "").replace("£", "").replace(".", "", 1)
                        .lstrip("-").isdigit() else (1, s.lower()))
        except ValueError:
            values.sort()
        keep = flt["keep"].get(col)
        pop = Gtk.Popover()
        pop.set_relative_to(self.grid)
        rect = Gdk.Rectangle()
        rect.x, rect.y, rect.width, rect.height = int(x), int(y), 120, int(24 * self.grid.zoom)
        pop.set_pointing_to(rect)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{side}")(10)
        r1_, c1_, r2_, c2_ = flt["range"]
        srow = Gtk.Box(spacing=6)
        srow.pack_start(text_button("Sort A → Z", "Sort this column",
                                    lambda: (pop.popdown(), self.sort_filtered(col, False))),
                        False, False, 0)
        srow.pack_start(text_button("Sort Z → A", "Sort this column",
                                    lambda: (pop.popdown(), self.sort_filtered(col, True))),
                        False, False, 0)
        box.pack_start(srow, False, False, 0)
        checks = []
        all_box = Gtk.CheckButton(label="(Select all)")
        all_box.set_active(keep is None)
        box.pack_start(all_box, False, False, 0)
        lst = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        for v in values:
            cb = Gtk.CheckButton(label=v if v != "" else "(Blanks)")
            cb.set_active(keep is None or v in keep)
            cb.value = v
            checks.append(cb)
            lst.pack_start(cb, False, False, 0)
        all_box.connect("toggled", lambda b: [c.set_active(b.get_active()) for c in checks])
        sc = Gtk.ScrolledWindow()
        sc.set_min_content_height(min(260, 26 * len(values) + 4))
        sc.set_min_content_width(220)
        sc.add(lst)
        box.pack_start(sc, True, True, 0)

        def apply(*_):
            chosen = {c.value for c in checks if c.get_active()}
            flt["keep"][col] = None if len(chosen) == len(checks) else chosen
            self.book.apply_filter(self.sheet.name)
            self.book.dirty = True
            pop.popdown()
            self.after_change()
        ok = Gtk.Button(label="OK")
        ok.connect("clicked", apply)
        box.pack_start(ok, False, False, 0)
        box.show_all()
        pop.add(box)
        pop.popup()

    def sort_filtered(self, col, descending):
        r1, c1, r2, c2 = self.sheet.filter["range"]
        token = self.book.snapshot_book("Sort")
        self.book.sort(self.sheet.name, r1, c1, r2, c2, col, descending, header=True)
        self.book.commit_book(token)
        self.sheet = self.book.sheet(self.sheet.name)
        self.book.apply_filter(self.sheet.name)
        self.refresh_all()

    def remove_duplicates(self):
        self.commit_edit()
        r1, c1, r2, c2 = self.current_region(*self.active)
        header = self.has_header(r1, c1, r2, c2)
        start = r1 + (1 if header else 0)
        seen, keep_rows = set(), []
        for r in range(start, r2 + 1):
            key = tuple(self.book.display(self.sheet.name, r, c)[0] for c in range(c1, c2 + 1))
            if key not in seen:
                seen.add(key)
                keep_rows.append(r)
        removed = (r2 - start + 1) - len(keep_rows)
        if removed:
            token = self.book.snapshot_book("Remove duplicates")
            block = {r: [self.sheet.get(r, c) for c in range(c1, c2 + 1)] for r in keep_rows}
            for r in range(start, r2 + 1):
                for c in range(c1, c2 + 1):
                    self.sheet.cells.pop((r, c), None)
            for i, r in enumerate(keep_rows):
                for j, cell in enumerate(block[r]):
                    if cell:
                        self.sheet.cells[(start + i, c1 + j)] = cell
            self.sheet.touch()
            self.book.commit_book(token)
            self.sheet = self.book.sheet(self.sheet.name)
            self.refresh_all()
        self.message("Remove duplicates",
                     f"Removed {removed} duplicate row{'s' if removed != 1 else ''}." if removed
                     else "No duplicate rows found.")

    def set_freeze(self, rows, cols):
        self.sheet.freeze = (rows, cols)
        self.grid.top = max(self.grid.top, rows)
        self.grid.left = max(self.grid.left, cols)
        self.book.dirty = True
        self.update_title()
        self.sync_scrollbars()

    def on_gridlines(self, btn):
        self.grid.show_gridlines = btn.get_active()
        self.grid.queue_draw()

    # find / replace
    def show_find(self):
        self.commit_edit()
        self.findbar.set_reveal_child(True)
        self.find_entry.grab_focus()

    def find_next(self):
        needle = self.find_entry.get_text().lower()
        if not needle:
            return
        keys = sorted(self.sheet.cells)
        start = self.grid.cursor
        after = [k for k in keys if k > start] + [k for k in keys if k <= start]
        for (r, c) in after:
            text = self.book.display(self.sheet.name, r, c)[0].lower()
            cell = self.sheet.get(r, c)
            if needle in text or (cell and cell.formula and needle in cell.formula.lower()):
                self.grid.anchor = self.grid.cursor = (r, c)
                self.grid.ensure_visible(r, c)
                self.selection_changed()
                self.find_status.set_text("")
                return
        self.find_status.set_text("Not found")

    def replace_all(self):
        needle = self.find_entry.get_text()
        repl = self.replace_entry.get_text()
        if not needle:
            return
        import re
        rx = re.compile(re.escape(needle), re.I)
        hits = [(r, c) for (r, c), cell in self.sheet.cells.items()
                if rx.search(cell.input_text() or "")]
        token = self.book.begin(self.sheet.name, hits, "Replace")
        for (r, c) in hits:
            self.book.set_input(self.sheet.name, r, c,
                                rx.sub(repl, self.sheet.get(r, c).input_text()))
        self.book.commit(token)
        self.find_status.set_text(f"Replaced {len(hits)}")
        self.after_change()

    # namebox
    def on_namebox(self, entry):
        rng = parse_range(entry.get_text().replace("$", ""))
        if rng:
            r1, c1, r2, c2 = rng
            self.grid.anchor, self.grid.cursor = (r1, c1), (r2, c2)
            self.grid.ensure_visible(r1, c1)
            self.selection_changed()
        self.grid.grab_focus()

    # ============================================================== sheets
    def on_tab_press(self, btn, ev, name):
        if ev.button == 3:
            menu = Gtk.Menu()
            for label, cb in (("Rename…", lambda: self.rename_sheet(name)),
                              ("Duplicate", lambda: self.duplicate_sheet(name)),
                              ("Move left", lambda: self.move_sheet(name, -1)),
                              ("Move right", lambda: self.move_sheet(name, 1)),
                              ("Delete", lambda: self.delete_sheet(name))):
                it = Gtk.MenuItem(label=label)
                it.connect("activate", lambda _i, f=cb: f())
                menu.append(it)
            menu.show_all()
            menu.popup_at_pointer(ev)
            return True
        if ev.type == Gdk.EventType._2BUTTON_PRESS:
            self.rename_sheet(name)
            return True
        self.select_sheet(name)
        return True

    def select_sheet(self, name):
        self.commit_edit()
        g = self.grid
        self.view_state[self.sheet.name] = (g.top, g.left, g.anchor, g.cursor)
        self.sheet = self.book.sheet(name)
        g.top, g.left, g.anchor, g.cursor = self.view_state.get(name, (0, 0, (0, 0), (0, 0)))
        g.selected_chart = None
        self.rebuild_tabs()
        self.selection_changed()
        self.sync_scrollbars()

    def switch_sheet(self, delta):
        names = self.book.sheet_names()
        i = names.index(self.sheet.name)
        self.select_sheet(names[(i + delta) % len(names)])

    def add_sheet(self):
        token = self.book.snapshot_book("New sheet")
        sh = self.book.add_sheet(index=self.book.sheets.index(self.sheet) + 1)
        self.book.commit_book(token)
        self.sheet = self.book.sheet(self.sheet.name)
        self.select_sheet(sh.name)

    def rename_sheet(self, name):
        new = self.ask_text("Rename sheet", "New name for this sheet:", name)
        if new and new != name:
            if not self.book.rename_sheet(name, new[:31]):
                self.message("Can't rename", "That name is already used or not allowed.")
            self.sheet = self.book.sheet(new[:31]) or self.sheet
            self.refresh_all()

    def duplicate_sheet(self, name):
        import copy as _copy
        src = self.book.sheet(name)
        token = self.book.snapshot_book("Duplicate sheet")
        dup = _copy.deepcopy(src)
        base = f"{name} (2)"
        n = 2
        while self.book.sheet(base):
            n += 1
            base = f"{name} ({n})"
        dup.name = base[:31]
        self.book.sheets.insert(self.book.sheets.index(src) + 1, dup)
        self.book.commit_book(token)
        self.sheet = self.book.sheet(self.sheet.name)
        self.select_sheet(dup.name)

    def move_sheet(self, name, delta):
        names = self.book.sheet_names()
        i = names.index(name)
        j = max(0, min(len(names) - 1, i + delta))
        sh = self.book.sheets.pop(i)
        self.book.sheets.insert(j, sh)
        self.book.dirty = True
        self.rebuild_tabs()
        self.update_title()

    def delete_sheet(self, name):
        if len(self.book.sheets) <= 1:
            self.message("Can't delete", "A workbook needs at least one sheet.")
            return
        if not self.confirm(f"Delete the sheet “{name}”?", "You can undo this with Ctrl+Z."):
            return
        token = self.book.snapshot_book("Delete sheet")
        self.book.delete_sheet(name)
        self.book.commit_book(token)
        self.sheet = self.book.sheets[0]
        self.refresh_all()

    # ============================================================== charts
    def insert_chart(self, kind):
        self.commit_edit()
        r1, c1, r2, c2 = self.clamped_selection()
        if (r1, c1) == (r2, c2):
            r1, c1, r2, c2 = self.current_region(*self.active)
        if (r1, c1) == (r2, c2):
            self.message("Select some data first",
                         "Select the cells to chart (including their headings), then choose a "
                         "chart.")
            return
        title = ""
        first = self.book.value(self.sheet.name, r1, c2)
        if isinstance(first, str) and c2 - c1 <= 1:
            title = first
        ch = self.book.add_chart(self.sheet.name, kind, (r1, c1, r2, c2), title)
        # place it just to the right of the data, at the top of the view
        x = sum(self.sheet.col_width(c) for c in range(0, c2 + 1)) + 24
        y = sum(self.sheet.row_height(r) for r in range(0, max(r1, self.grid.top))) + 8
        ch["x"], ch["y"] = x, y
        self.grid.selected_chart = ch
        self.update_title()
        cx = c2 + 1
        self.grid.ensure_visible(r1, cx)
        self.grid.queue_draw()

    def chart_menu(self, ev, ch):
        menu = Gtk.Menu()
        for label, cb in (("Chart settings…", lambda: self.chart_settings(ch)),
                          ("Delete chart", lambda: self.delete_chart(ch))):
            it = Gtk.MenuItem(label=label)
            it.connect("activate", lambda _i, f=cb: f())
            menu.append(it)
        menu.show_all()
        menu.popup_at_pointer(ev)

    def delete_chart(self, ch):
        if ch in self.sheet.charts:
            self.sheet.charts.remove(ch)
        self.grid.selected_chart = None
        self.book.dirty = True
        self.update_title()
        self.grid.queue_draw()

    def chart_settings(self, ch):
        dlg = Gtk.Dialog(title="Chart settings", transient_for=self, modal=True)
        dlg.get_style_context().add_class("gridwork")
        dlg.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dlg.add_button("OK", Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.OK)
        area = dlg.get_content_area()
        grid = Gtk.Grid(column_spacing=12, row_spacing=10)
        for side in ("top", "bottom", "start", "end"):
            getattr(grid, f"set_margin_{side}")(16)
        title = Gtk.Entry()
        title.set_text(ch.get("title", ""))
        title.set_activates_default(True)
        kind = Gtk.ComboBoxText()
        for k, label in charts.KINDS:
            kind.append(k, label)
        kind.set_active_id(ch["type"])
        rng = Gtk.Entry()
        rng.set_text(range_name(*ch["range"]))
        legend = Gtk.CheckButton(label="Show legend")
        legend.set_active(ch.get("legend", True))
        for i, (lbl, w) in enumerate((("Title", title), ("Type", kind), ("Data", rng))):
            grid.attach(Gtk.Label(label=lbl, xalign=0), 0, i, 1, 1)
            grid.attach(w, 1, i, 1, 1)
        grid.attach(legend, 1, 3, 1, 1)
        area.add(grid)
        dlg.show_all()
        if dlg.run() == Gtk.ResponseType.OK:
            ch["title"] = title.get_text()
            ch["type"] = kind.get_active_id() or ch["type"]
            ch["legend"] = legend.get_active()
            r = parse_range(rng.get_text().replace("$", ""))
            if r:
                ch["range"] = r
            self.book.dirty = True
            self.update_title()
        dlg.destroy()
        self.grid.queue_draw()

    # ======================================================== insert function
    def insert_function(self, category=None):
        dlg = Gtk.Dialog(title="Insert function", transient_for=self, modal=True)
        dlg.get_style_context().add_class("gridwork")
        dlg.set_default_size(560, 460)
        dlg.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dlg.add_button("Insert", Gtk.ResponseType.OK)
        area = dlg.get_content_area()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{side}")(14)
        top = Gtk.Box(spacing=8)
        search = Gtk.SearchEntry()
        search.set_placeholder_text("Search, e.g. lookup, average, date")
        search.set_hexpand(True)
        cat = Gtk.ComboBoxText()
        for c in funchelp.categories():
            cat.append(c, c)
        cat.set_active_id(category if category in funchelp.categories() else "All")
        top.pack_start(search, True, True, 0)
        top.pack_start(cat, False, False, 0)
        box.pack_start(top, False, False, 0)
        lb = Gtk.ListBox()
        sc = Gtk.ScrolledWindow()
        sc.set_vexpand(True)
        sc.add(lb)
        box.pack_start(sc, True, True, 0)
        syntax = Gtk.Label(xalign=0)
        syntax.set_selectable(True)
        desc = Gtk.Label(xalign=0)
        desc.set_line_wrap(True)
        desc.get_style_context().add_class("dim")
        box.pack_start(syntax, False, False, 0)
        box.pack_start(desc, False, False, 0)
        area.add(box)
        names = sorted(FUNCTIONS)

        def fill(*_):
            for child in lb.get_children():
                lb.remove(child)
            q = search.get_text().strip().lower()
            want = cat.get_active_id()
            for n in names:
                c, syn, d = funchelp.info(n)
                if want not in ("All", None) and c != want:
                    continue
                if q and q not in n.lower() and q not in d.lower():
                    continue
                row = Gtk.ListBoxRow()
                row.fname = n
                row.add(Gtk.Label(label=n, xalign=0))
                lb.add(row)
            lb.show_all()
            first = lb.get_row_at_index(0)
            if first:
                lb.select_row(first)

        def selected(_lb, row):
            if row is None:
                return
            _c, syn, d = funchelp.info(row.fname)
            syntax.set_markup(f"<b>{GLib.markup_escape_text(syn)}</b>")
            desc.set_text(d)
        search.connect("search-changed", fill)
        cat.connect("changed", fill)
        lb.connect("row-selected", selected)
        lb.connect("row-activated", lambda *_: dlg.response(Gtk.ResponseType.OK))
        fill()
        dlg.show_all()
        resp = dlg.run()
        row = lb.get_selected_row()
        dlg.destroy()
        if resp == Gtk.ResponseType.OK and row:
            if not self.editing:
                self.start_edit(initial="", mode="edit")
            text = self.editor.get_text()
            ins = ("" if text.startswith("=") else "=") + row.fname + "("
            pos = self.editor.get_position()
            new = text[:pos] + ins + text[pos:]
            self.editor.set_text(new)
            self.editor.grab_focus_without_selecting()
            self.editor.set_position(pos + len(ins))

    # ============================================================ context menu
    def context_menu(self, ev):
        menu = Gtk.Menu()
        items = (("Cut", self.cut), ("Copy", self.copy), ("Paste", self.paste), None,
                 ("Insert rows above", lambda: self.insert_rc("row", 1)),
                 ("Insert columns left", lambda: self.insert_rc("col", 1)),
                 ("Delete rows", lambda: self.insert_rc("row", -1)),
                 ("Delete columns", lambda: self.insert_rc("col", -1)), None,
                 ("Clear contents", lambda: self.clear_cells(True, False)),
                 ("Clear formats", lambda: self.clear_cells(False, True)), None,
                 ("Sort A → Z", lambda: self.sort(False)), ("Sort Z → A", lambda: self.sort(True)),
                 None, ("Insert column chart", lambda: self.insert_chart("column")))
        for item in items:
            if item is None:
                menu.append(Gtk.SeparatorMenuItem())
                continue
            it = Gtk.MenuItem(label=item[0])
            it.connect("activate", lambda _i, f=item[1]: f())
            menu.append(it)
        menu.show_all()
        menu.popup_at_pointer(ev)

    # ================================================================ files
    def file_dialog(self, save, title, name=None, csv_only=False):
        dlg = Gtk.FileChooserDialog(title=title, transient_for=self,
                                    action=Gtk.FileChooserAction.SAVE if save
                                    else Gtk.FileChooserAction.OPEN)
        dlg.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dlg.add_button("Save" if save else "Open", Gtk.ResponseType.OK)
        dlg.set_do_overwrite_confirmation(True)
        f = Gtk.FileFilter()
        if csv_only:
            f.set_name("CSV (comma separated)")
            f.add_pattern("*.csv")
        else:
            f.set_name("Spreadsheets (.xlsx, .csv)")
            for p in ("*.xlsx", "*.xlsm", "*.csv", "*.XLSX", "*.CSV"):
                f.add_pattern(p)
        dlg.add_filter(f)
        docs = os.path.expanduser("~/Documents")
        if os.path.isdir(docs):
            dlg.set_current_folder(docs)
        if save and name:
            dlg.set_current_name(name)
        path = dlg.get_filename() if dlg.run() == Gtk.ResponseType.OK else None
        dlg.destroy()
        return path

    def maybe_save_first(self):
        if not self.book.dirty:
            return True
        dlg = Gtk.MessageDialog(transient_for=self, modal=True,
                                message_type=Gtk.MessageType.QUESTION,
                                text="Save your changes first?")
        dlg.format_secondary_text("If you don't save, your changes will be lost.")
        dlg.add_button("Don't save", Gtk.ResponseType.NO)
        dlg.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dlg.add_button("Save", Gtk.ResponseType.YES)
        resp = dlg.run()
        dlg.destroy()
        if resp == Gtk.ResponseType.YES:
            return self.on_save()
        return resp == Gtk.ResponseType.NO

    def on_new(self):
        self.get_application().new_window()

    def on_open(self):
        path = self.file_dialog(False, "Open a spreadsheet")
        if not path:
            return
        if self.book.dirty or self.book.path or any(s.cells for s in self.book.sheets):
            self.get_application().new_window(path)
        else:
            self.open_path(path)
            self.refresh_all()

    def open_path(self, path):
        try:
            self.book = fileio.load(path)
        except Exception as e:  # noqa: BLE001 - show any problem to the user
            self.message("Couldn't open that file", str(e))
            return
        self.sheet = self.book.sheets[0]
        self.grid.top = self.grid.left = 0
        self.grid.anchor = self.grid.cursor = (0, 0)
        self.recent_add(path)

    def on_save(self):
        self.commit_edit()
        if not self.book.path or not self.book.path.lower().endswith((".xlsx", ".csv")):
            return self.on_save_as()
        return self.save_to(self.book.path)

    def on_save_as(self):
        self.commit_edit()
        base = os.path.splitext(os.path.basename(self.book.path))[0] if self.book.path \
            else "Book1"
        path = self.file_dialog(True, "Save as", base + ".xlsx")
        if not path:
            return False
        if not path.lower().endswith((".xlsx", ".csv")):
            path += ".xlsx"
        return self.save_to(path)

    def save_to(self, path):
        try:
            if path.lower().endswith(".csv") and len(self.book.sheets) > 1:
                if not self.confirm("Save as CSV?", "CSV files only keep the first sheet, with "
                                    "no formatting or formulas. Save anyway?"):
                    return False
            fileio.save(self.book, path)
        except Exception as e:  # noqa: BLE001
            self.message("Couldn't save", str(e))
            return False
        self.recent_add(path)
        self.update_title()
        self.mode_label.set_text("Saved")
        GLib.timeout_add_seconds(2, lambda: (self.mode_label.set_text("Ready"), False)[1])
        return True

    def on_export_csv(self):
        base = os.path.splitext(os.path.basename(self.book.path))[0] if self.book.path \
            else "Book1"
        path = self.file_dialog(True, "Export as CSV", f"{base} - {self.sheet.name}.csv",
                                csv_only=True)
        if path:
            if not path.lower().endswith(".csv"):
                path += ".csv"
            fileio.save_csv(self.book, path, self.sheet.name)

    def recent_add(self, path):
        try:
            Gtk.RecentManager.get_default().add_item(Gio.File.new_for_path(path).get_uri())
        except Exception:  # noqa: BLE001
            pass

    def autosave(self):
        if self.book.dirty:
            os.makedirs(RECOVERY, exist_ok=True)
            base = os.path.splitext(os.path.basename(self.book.path or "Book1"))[0]
            target = os.path.join(RECOVERY, f"{base} - {id(self)}.xlsx")
            try:
                fileio.save_xlsx(self.book, target)
            except Exception:  # noqa: BLE001
                pass
        return True

    def on_recover(self):
        files = []
        if os.path.isdir(RECOVERY):
            files = sorted((os.path.join(RECOVERY, f) for f in os.listdir(RECOVERY)
                            if f.endswith(".xlsx")), key=os.path.getmtime, reverse=True)
        if not files:
            self.message("Nothing to recover", "Gridwork keeps a copy of unsaved work every two "
                         "minutes. There isn't any to recover.")
            return
        dlg = Gtk.Dialog(title="Recover unsaved work", transient_for=self, modal=True)
        dlg.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dlg.add_button("Open", Gtk.ResponseType.OK)
        lb = Gtk.ListBox()
        for f in files:
            row = Gtk.ListBoxRow()
            row.path = f
            when = time.strftime("%d/%m/%y %H:%M", time.localtime(os.path.getmtime(f)))
            row.add(Gtk.Label(label=f"{os.path.basename(f)[:-5]}   ·   {when}", xalign=0))
            lb.add(row)
        lb.select_row(lb.get_row_at_index(0))
        dlg.get_content_area().add(lb)
        dlg.show_all()
        resp = dlg.run()
        row = lb.get_selected_row()
        dlg.destroy()
        if resp == Gtk.ResponseType.OK and row:
            self.get_application().new_window(row.path, recovered=True)

    def on_about(self):
        dlg = Gtk.AboutDialog(transient_for=self, modal=True)
        dlg.set_program_name("Gridwork")
        dlg.set_version(VERSION)
        dlg.set_comments("A spreadsheet for Keystone, in the style of Excel.\n"
                         f"{len(FUNCTIONS)} functions · opens and saves .xlsx and .csv")
        dlg.set_logo_icon_name("gridwork")
        dlg.set_authors(["Bedroom Code Studios"])
        dlg.run()
        dlg.destroy()

    def on_close(self, *_):
        self.commit_edit()
        if not self.maybe_save_first():
            return True
        return False

    # ============================================================== dialogs
    def message(self, title, text):
        dlg = Gtk.MessageDialog(transient_for=self, modal=True,
                                message_type=Gtk.MessageType.INFO,
                                buttons=Gtk.ButtonsType.OK, text=title)
        dlg.format_secondary_text(text)
        dlg.run()
        dlg.destroy()

    def confirm(self, title, text):
        dlg = Gtk.MessageDialog(transient_for=self, modal=True,
                                message_type=Gtk.MessageType.QUESTION,
                                buttons=Gtk.ButtonsType.OK_CANCEL, text=title)
        dlg.format_secondary_text(text)
        ok = dlg.run() == Gtk.ResponseType.OK
        dlg.destroy()
        return ok

    def ask_text(self, title, prompt, initial=""):
        dlg = Gtk.Dialog(title=title, transient_for=self, modal=True)
        dlg.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dlg.add_button("OK", Gtk.ResponseType.OK)
        dlg.set_default_response(Gtk.ResponseType.OK)
        box = dlg.get_content_area()
        box.set_spacing(8)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{side}")(14)
        box.pack_start(Gtk.Label(label=prompt, xalign=0), False, False, 0)
        e = Gtk.Entry()
        e.set_text(initial)
        e.set_activates_default(True)
        box.pack_start(e, False, False, 0)
        dlg.show_all()
        text = e.get_text().strip() if dlg.run() == Gtk.ResponseType.OK else None
        dlg.destroy()
        return text


class App(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)

    def do_startup(self):
        Gtk.Application.do_startup(self)
        Gtk.Settings.get_default().set_property("gtk-application-prefer-dark-theme", True)
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)

    def do_activate(self):
        self.new_window()

    def do_open(self, files, n_files, hint):
        for f in files:
            self.new_window(f.get_path())

    def new_window(self, path=None, recovered=False):
        win = Window(self, path)
        if recovered:
            win.book.path = None
            win.book.dirty = True
            win.update_title()
        win.show_all()
        win.grid.grab_focus()
        return win


def main():
    sys.exit(App().run(sys.argv))


if __name__ == "__main__":
    main()
