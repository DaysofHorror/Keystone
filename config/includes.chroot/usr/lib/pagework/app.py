"""Pagework - a word processor for Keystone, in the style of Word."""
import datetime
import os
import sys
import time

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, Gio, GLib, Gtk  # noqa: E402

import docio  # noqa: E402
import render  # noqa: E402
from editor import Editor  # noqa: E402
from model import (FONTS, MARGINS, SIZES, SPACINGS, STYLE_ORDER, STYLES, new_doc,  # noqa: E402
                   word_count)

APP_ID = "uk.bedroomcode.pagework"
VERSION = "1.0"
RECOVERY = os.path.expanduser("~/.local/share/pagework/recovery")
SWATCHES = ["#000000", "#3a3f4c", "#7d828e", "#c9ccd6", "#ffffff",
            "#c0392b", "#e5534b", "#f2a541", "#f2c94c", "#ffe9a8",
            "#1e7d32", "#57ab5a", "#1f4e79", "#2f5496", "#4fa3e0",
            "#6b3fa0", "#b083f0", "#d16dd8", "#8b5a2b", "#375623"]
HIGHLIGHTS = ["#ffff00", "#00ff00", "#00ffff", "#ff00ff", "#c0c0c0", "#ffe9a8", "#b9dcff",
              "#ffc9c9", "#d9f2d0", "#e8dcff"]
SYMBOLS = ["£", "€", "©", "®", "™", "°", "±", "×", "÷", "½", "¼", "¾", "—", "–", "…", "•",
           "→", "←", "✓", "★", "♥", "§", "¶", "†"]

CSS = b"""
window.pagework { background-color: #101218; }
.pagework label { color: #e8e6e3; font-family: Inter, DejaVu Sans; }
.pagework .dim { color: #8f949e; }
.pagework notebook.ribbon header { background-color: #0c0e13; border: none; padding: 0 6px; }
.pagework notebook.ribbon header tab { padding: 6px 14px; border: none; background: none; }
.pagework notebook.ribbon header tab label { color: #a8adb8; font-weight: 600; }
.pagework notebook.ribbon header tab:checked { box-shadow: inset 0 -2px #4f8fe0; }
.pagework notebook.ribbon header tab:checked label { color: #ffffff; }
.pagework notebook.ribbon stack { background-color: #171a22; border-bottom: 1px solid #232735; }
.pagework .group { padding: 4px 10px 2px 10px; border-right: 1px solid #262a37; }
.pagework .group-label { font-size: 8pt; color: #7d828e; }
.pagework button, .pagework menubutton > button, .pagework togglebutton {
  background-image: none; background-color: transparent; border: none; box-shadow: none;
  color: #e8e6e3; border-radius: 6px; padding: 3px 6px; min-height: 22px; text-shadow: none;
  -gtk-icon-shadow: none; }
.pagework button:hover, .pagework togglebutton:hover, .pagework menubutton > button:hover {
  background-color: #262b38; }
.pagework togglebutton:checked { background-color: rgba(79,143,224,0.30); }
.pagework button.big { padding: 4px 8px; }
.pagework menubutton.file > button { background-color: #2f6fc0; padding: 4px 14px;
  margin: 4px 6px 4px 2px; }
.pagework menubutton.file > button label { color: #ffffff; font-weight: 700; }
.pagework menubutton.file > button:hover { background-color: #3d80d6; }
.pagework button.style-chip { background-color: #f4f5f7; border-radius: 4px; padding: 2px 10px;
  margin: 1px; min-width: 62px; }
.pagework button.style-chip label { color: #1b1d22; }
.pagework button.style-chip:hover { background-color: #ffffff; box-shadow: 0 0 0 2px #4f8fe0; }
.pagework button.style-chip.on { box-shadow: 0 0 0 2px #4f8fe0; }
.pagework entry { background-color: #0f1117; color: #ececec; border: 1px solid #262a37;
  border-radius: 6px; box-shadow: none; caret-color: #4f8fe0; }
.pagework combobox button { background-color: #0f1117; border: 1px solid #262a37; }
.pagework .statusbar { background-color: #0c0e13; padding: 2px 10px; }
.pagework .statusbar label { font-size: 9pt; color: #9aa0ab; }
.pagework .findbar { background-color: #171a22; border-bottom: 1px solid #232735; padding: 4px 8px; }
.pagework .swatch { min-width: 20px; min-height: 20px; padding: 0; border-radius: 4px;
  border: 1px solid rgba(255,255,255,0.15); }
textview.page, textview.page text { background-color: #1a1c23; color: #141414;
  font-family: Carlito, Calibri, "Liberation Sans", sans-serif; font-size: 11pt;
  caret-color: #111111; }
textview.page text selection { background-color: rgba(79,143,224,0.35); color: #000000; }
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
    (lbl.set_markup if markup else lbl.set_text)(text)
    b.add(lbl)
    b.set_tooltip_text(tip)
    b.connect("clicked", lambda *_: cb())
    return b


def toggle_icon(icon, tip, cb):
    b = Gtk.ToggleButton()
    b.add(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.SMALL_TOOLBAR))
    b.set_tooltip_text(tip)
    b.cb_id = b.connect("toggled", lambda *_: cb())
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


def menu_button(child, tip, items):
    mb = Gtk.MenuButton()
    mb.set_tooltip_text(tip)
    mb.add(child)
    menu = Gtk.Menu()
    for item in items:
        if item is None:
            menu.append(Gtk.SeparatorMenuItem())
            continue
        label, cb = item
        it = Gtk.MenuItem(label=label)
        it.connect("activate", lambda _i, f=cb: f())
        menu.append(it)
    menu.show_all()
    mb.set_popup(menu)
    return mb


class Window(Gtk.ApplicationWindow):
    def __init__(self, app, path=None):
        super().__init__(application=app, title="Pagework")
        self.get_style_context().add_class("pagework")
        self.set_default_size(1200, 780)
        self.set_icon_name("pagework")
        self.path = None
        self.dirty = False
        self.syncing = True
        self.focus_mode = False

        root = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        self.add(root)
        self.ribbon = self.build_ribbon()
        root.pack_start(self.ribbon, False, False, 0)
        self.findbar = self.build_findbar()
        root.pack_start(self.findbar, False, False, 0)

        self.editor = Editor(on_change=self.on_change, on_cursor=self.on_cursor)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        sc.add(self.editor)
        root.pack_start(sc, True, True, 0)
        root.pack_start(self.build_status_bar(), False, False, 0)
        self.spell = self.setup_spelling()

        self.connect("key-press-event", self.on_key)
        self.connect("delete-event", self.on_close)
        GLib.timeout_add_seconds(120, self.autosave)
        GLib.timeout_add(700, self.update_status)
        self.syncing = False
        if path:
            self.open_path(path)
        else:
            self.editor.load_model(new_doc())
        self.update_title()
        self.on_cursor()

    # ================================================================= ribbon
    def build_ribbon(self):
        nb = Gtk.Notebook()
        nb.get_style_context().add_class("ribbon")
        file_btn = Gtk.MenuButton()
        file_btn.get_style_context().add_class("file")
        file_btn.add(Gtk.Label(label="File"))
        menu = Gtk.Menu()
        for label, cb, accel in (("New", self.on_new, "Ctrl+N"),
                                 ("Open…", self.on_open, "Ctrl+O"),
                                 ("Save", self.on_save, "Ctrl+S"),
                                 ("Save as…", self.on_save_as, "Ctrl+Shift+S"),
                                 ("Export as PDF…", self.on_export_pdf, ""),
                                 ("Print…", self.on_print, "Ctrl+P"),
                                 (None, None, None),
                                 ("Recover unsaved work…", self.on_recover, ""),
                                 ("About Pagework", self.on_about, ""),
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
        nb.append_page(self.layout_tab(), Gtk.Label(label="Layout"))
        nb.append_page(self.review_tab(), Gtk.Label(label="Review"))
        nb.append_page(self.view_tab(), Gtk.Label(label="View"))
        return nb

    def tab_box(self, *groups):
        box = Gtk.Box()
        box.set_margin_top(4)
        box.set_margin_bottom(2)
        for g in groups:
            box.pack_start(g, False, False, 0)
        sc = Gtk.ScrolledWindow()
        sc.set_policy(Gtk.PolicyType.AUTOMATIC, Gtk.PolicyType.NEVER)
        sc.add(box)
        sc.set_min_content_height(84)
        sc.set_max_content_height(96)
        sc.set_propagate_natural_height(True)
        return sc

    def home_tab(self):
        e = lambda: self.editor  # noqa: E731
        paste = icon_button("edit-paste-symbolic", "Paste (Ctrl+V)",
                            lambda: e().emit("paste-clipboard"), "Paste", big=True)
        small = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=1)
        small.pack_start(icon_button("edit-cut-symbolic", "Cut (Ctrl+X)",
                                     lambda: e().emit("cut-clipboard")), False, False, 0)
        small.pack_start(icon_button("edit-copy-symbolic", "Copy (Ctrl+C)",
                                     lambda: e().emit("copy-clipboard")), False, False, 0)
        clip_row = Gtk.Box(spacing=2)
        clip_row.pack_start(paste, False, False, 0)
        clip_row.pack_start(small, False, False, 0)
        clip = group("Clipboard", clip_row)

        self.font_combo = Gtk.ComboBoxText()
        for f in FONTS:
            self.font_combo.append(f, f)
        self.font_combo.connect("changed", lambda c: (not self.syncing) and self.set_font(
            c.get_active_id()))
        self.size_combo = Gtk.ComboBoxText.new_with_entry()
        for s in SIZES:
            self.size_combo.append(self.fmt_size(s), self.fmt_size(s))
        self.size_combo.get_child().set_width_chars(4)
        self.size_combo.connect("changed", self.on_size_changed)
        self.bold_btn = toggle_icon("format-text-bold-symbolic", "Bold (Ctrl+B)",
                                    lambda: self.tog("bold"))
        self.italic_btn = toggle_icon("format-text-italic-symbolic", "Italic (Ctrl+I)",
                                      lambda: self.tog("italic"))
        self.underline_btn = toggle_icon("format-text-underline-symbolic", "Underline (Ctrl+U)",
                                         lambda: self.tog("underline"))
        self.strike_btn = toggle_icon("format-text-strikethrough-symbolic", "Strikethrough",
                                      lambda: self.tog("strike"))
        self.sup_btn = Gtk.ToggleButton(label="x²")
        self.sup_btn.set_tooltip_text("Superscript (Ctrl+Shift+=)")
        self.sup_btn.connect("toggled", lambda *_: self.tog("sup"))
        self.sub_btn = Gtk.ToggleButton(label="x₂")
        self.sub_btn.set_tooltip_text("Subscript (Ctrl+=)")
        self.sub_btn.connect("toggled", lambda *_: self.tog("sub"))
        grow = text_button("<b>A</b><sup>+</sup>", "Bigger text (Ctrl+])",
                           lambda: self.step_size(1), markup=True)
        shrink = text_button("<b>A</b><sup>−</sup>", "Smaller text (Ctrl+[)",
                             lambda: self.step_size(-1), markup=True)
        colour = self.colour_button("Font colour", "fg:", "format-text-color-symbolic",
                                    SWATCHES, "Automatic")
        highlight = self.colour_button("Highlight", "bg:", "marker-symbolic", HIGHLIGHTS,
                                       "No highlight", fallback="format-fill-color-symbolic")
        clear = icon_button("edit-clear-symbolic", "Clear formatting (Ctrl+Space)",
                            lambda: e().clear_formatting())
        font = group("Font", [self.font_combo, self.size_combo, grow, shrink, clear],
                     [self.bold_btn, self.italic_btn, self.underline_btn, self.strike_btn,
                      self.sub_btn, self.sup_btn, colour, highlight])

        self.bullet_btn = toggle_icon("view-list-bullet-symbolic", "Bullets (Ctrl+Shift+L)",
                                      lambda: (not self.syncing) and e().toggle_list("bullet"))
        self.number_btn = toggle_icon("view-list-ordered-symbolic", "Numbering",
                                      lambda: (not self.syncing) and e().toggle_list("number"))
        self.align_btns = {}
        row2 = []
        for a, icon, tip in (("left", "format-justify-left-symbolic", "Align left (Ctrl+L)"),
                             ("center", "format-justify-center-symbolic", "Centre (Ctrl+E)"),
                             ("right", "format-justify-right-symbolic", "Align right (Ctrl+R)"),
                             ("justify", "format-justify-fill-symbolic", "Justify (Ctrl+J)")):
            b = toggle_icon(icon, tip, lambda a=a: (not self.syncing) and self.align(a))
            self.align_btns[a] = b
            row2.append(b)
        spacing = menu_button(Gtk.Image.new_from_icon_name("format-line-spacing-symbolic"
                                                           if Gtk.IconTheme.get_default()
                                                           .has_icon("format-line-spacing-symbolic")
                                                           else "view-continuous-symbolic",
                                                           Gtk.IconSize.SMALL_TOOLBAR),
                              "Line spacing",
                              [(f"{s:g}", lambda s=s: e().set_spacing(s)) for s in SPACINGS])
        para = group("Paragraph",
                     [self.bullet_btn, self.number_btn,
                      icon_button("format-indent-less-symbolic", "Decrease indent",
                                  lambda: e().indent(-1)),
                      icon_button("format-indent-more-symbolic", "Increase indent",
                                  lambda: e().indent(1))],
                     row2 + [spacing])

        self.style_btns = {}
        grid = Gtk.Grid(row_spacing=2, column_spacing=2)
        for i, name in enumerate(STYLE_ORDER):
            st = STYLES[name]
            b = Gtk.Button()
            b.get_style_context().add_class("style-chip")
            lbl = Gtk.Label()
            size = {"Title": 12, "Subtitle": 9, "Heading 1": 10.5, "Heading 2": 10,
                    "Heading 3": 9.5}.get(name, 9)
            weight = "bold" if st.get("b") else "normal"
            style = "italic" if st.get("i") else "normal"
            colour = st.get("fg", "#1b1d22")
            lbl.set_markup(f"<span font_family='Carlito' size='{int(size * 1024)}' "
                           f"weight='{weight}' style='{style}' foreground='{colour}'>"
                           f"{GLib.markup_escape_text(name)}</span>")
            b.add(lbl)
            b.set_tooltip_text(f"{name} style")
            b.connect("clicked", lambda _b, n=name: e().set_style(n))
            self.style_btns[name] = b
            grid.attach(b, i % 4, i // 4, 1, 1)
        styles = group("Styles", grid)

        editing = group("Editing",
                        icon_button("edit-find-symbolic", "Find (Ctrl+F)", self.show_find,
                                    "Find"),
                        icon_button("edit-find-replace-symbolic", "Replace (Ctrl+H)",
                                    lambda: self.show_find(True), "Replace"),
                        icon_button("edit-select-all-symbolic", "Select all (Ctrl+A)",
                                    lambda: e().buf.select_range(*e().buf.get_bounds()),
                                    "Select all"))
        return self.tab_box(clip, font, para, styles, editing)

    def insert_tab(self):
        e = lambda: self.editor  # noqa: E731
        pics = group("Pictures", icon_button("insert-image-symbolic", "Insert a picture",
                                             self.insert_picture, "Picture", big=True))
        pages = group("Pages", icon_button("document-page-setup-symbolic",
                                           "Page break (Ctrl+Enter)",
                                           lambda: e().insert_page_break(), "Page break",
                                           big=True))
        today = datetime.date.today()
        long_date = f"{today.day} {today.strftime('%B %Y')}"
        date = group("Date", text_button(long_date, "Insert today's date",
                                         lambda: e().insert_text(long_date)),
                     text_button(f"{today.day}/{today.month}/{today.year % 100:02d}",
                                 "Insert today's date (short)",
                                 lambda: e().insert_text(
                                     f"{today.day}/{today.month}/{today.year % 100:02d}")))
        grid = Gtk.Grid(row_spacing=1, column_spacing=1)
        for i, sym in enumerate(SYMBOLS):
            b = Gtk.Button(label=sym)
            b.set_tooltip_text(f"Insert {sym}")
            b.connect("clicked", lambda _b, s=sym: e().insert_text(s))
            grid.attach(b, i % 12, i // 12, 1, 1)
        symbols = group("Symbols", grid)
        return self.tab_box(pics, pages, date, symbols)

    def layout_tab(self):
        margins = menu_button(self.big_label("document-properties-symbolic", "Margins"),
                              "Page margins",
                              [(f"{k}", lambda k=k: self.set_page(margins=list(MARGINS[k])))
                               for k in MARGINS])
        orient = menu_button(self.big_label("object-rotate-right-symbolic", "Orientation"),
                             "Portrait or landscape",
                             [("Portrait", lambda: self.set_page(orientation="portrait")),
                              ("Landscape", lambda: self.set_page(orientation="landscape"))])
        size = menu_button(self.big_label("document-page-setup-symbolic", "Size"), "Paper size",
                           [("A4", lambda: self.set_page(size="A4")),
                            ("A5", lambda: self.set_page(size="A5")),
                            ("Letter (US)", lambda: self.set_page(size="Letter"))])
        row = Gtk.Box(spacing=2)
        for w in (margins, orient, size):
            row.pack_start(w, False, False, 0)
        return self.tab_box(group("Page setup", row))

    def review_tab(self):
        self.spell_btn = Gtk.ToggleButton()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.pack_start(Gtk.Image.new_from_icon_name("tools-check-spelling-symbolic",
                                                    Gtk.IconSize.LARGE_TOOLBAR), False, False, 0)
        box.pack_start(Gtk.Label(label="Spelling"), False, False, 0)
        self.spell_btn.add(box)
        self.spell_btn.set_tooltip_text("Underline spelling mistakes (UK English)")
        self.spell_btn.connect("toggled", lambda b: self.set_spelling(b.get_active()))
        count = icon_button("accessories-text-editor-symbolic", "Word count",
                            self.show_word_count, "Word count", big=True)
        return self.tab_box(group("Proofing", self.row(self.spell_btn, count)))

    def view_tab(self):
        zoom = group("Zoom", self.row(
            icon_button("zoom-out-symbolic", "Zoom out", lambda: self.set_zoom(
                self.editor.zoom - 0.1)),
            text_button("100%", "Actual size", lambda: self.set_zoom(1.0)),
            icon_button("zoom-in-symbolic", "Zoom in", lambda: self.set_zoom(
                self.editor.zoom + 0.1)),
            text_button("Page width", "Fit the page to the window", self.fit_width)))
        focus = group("Focus", icon_button("view-fullscreen-symbolic",
                                           "Hide the ribbon (F11 or Esc to come back)",
                                           self.toggle_focus, "Focus mode", big=True))
        return self.tab_box(zoom, focus)

    @staticmethod
    def row(*widgets):
        r = Gtk.Box(spacing=2)
        for w in widgets:
            r.pack_start(w, False, False, 0)
        return r

    @staticmethod
    def big_label(icon, text):
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        box.pack_start(Gtk.Image.new_from_icon_name(icon, Gtk.IconSize.LARGE_TOOLBAR),
                       False, False, 0)
        box.pack_start(Gtk.Label(label=text), False, False, 0)
        return box

    def colour_button(self, tip, prefix, icon, colours, none_label, fallback=None):
        mb = Gtk.MenuButton()
        mb.set_tooltip_text(tip)
        theme = Gtk.IconTheme.get_default()
        mb.add(Gtk.Image.new_from_icon_name(icon if theme.has_icon(icon) or not fallback
                                            else fallback, Gtk.IconSize.SMALL_TOOLBAR))
        pop = Gtk.Popover()
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        for side in ("top", "bottom", "start", "end"):
            getattr(box, f"set_margin_{side}")(8)
        flow = Gtk.FlowBox()
        flow.set_max_children_per_line(5)
        flow.set_selection_mode(Gtk.SelectionMode.NONE)
        for hexcol in colours:
            b = Gtk.Button()
            b.get_style_context().add_class("swatch")
            prov = Gtk.CssProvider()
            prov.load_from_data(f"button {{ background-color: {hexcol}; }}".encode())
            b.get_style_context().add_provider(prov, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION + 1)
            b.connect("clicked", lambda _b, c=hexcol: (pop.popdown(),
                                                        self.editor.set_char(prefix, c)))
            flow.add(b)
        box.pack_start(flow, False, False, 0)
        none = Gtk.Button(label=none_label)
        none.connect("clicked", lambda _b: (pop.popdown(), self.editor.set_char(prefix, None)))
        box.pack_start(none, False, False, 0)
        box.show_all()
        pop.add(box)
        mb.set_popover(pop)
        return mb

    def build_findbar(self):
        rev = Gtk.Revealer()
        bar = Gtk.Box(spacing=8)
        bar.get_style_context().add_class("findbar")
        self.find_entry = Gtk.SearchEntry()
        self.find_entry.set_placeholder_text("Find")
        self.find_entry.connect("activate", lambda *_: self.find_next())
        self.find_entry.connect("search-changed", lambda *_: self.find_next(fresh=True))
        self.replace_entry = Gtk.Entry()
        self.replace_entry.set_placeholder_text("Replace with")
        self.find_status = Gtk.Label()
        self.find_status.get_style_context().add_class("dim")
        bar.pack_start(self.find_entry, False, False, 0)
        bar.pack_start(icon_button("go-up-symbolic", "Previous", lambda: self.find_next(False)),
                       False, False, 0)
        bar.pack_start(icon_button("go-down-symbolic", "Next (Enter)", self.find_next),
                       False, False, 0)
        bar.pack_start(self.replace_entry, False, False, 0)
        bar.pack_start(text_button("Replace", "Replace this one", self.replace_one), False,
                       False, 0)
        bar.pack_start(text_button("Replace all", "Replace every match", self.replace_all),
                       False, False, 0)
        bar.pack_start(self.find_status, False, False, 0)
        bar.pack_end(icon_button("window-close-symbolic", "Close (Esc)",
                                 lambda: (rev.set_reveal_child(False),
                                          self.editor.grab_focus())), False, False, 0)
        rev.add(bar)
        return rev

    def build_status_bar(self):
        bar = Gtk.Box(spacing=18)
        bar.get_style_context().add_class("statusbar")
        self.page_label = Gtk.Label(xalign=0)
        self.words_label = Gtk.Label(xalign=0)
        self.lang_label = Gtk.Label(label="English (UK)")
        bar.pack_start(self.page_label, False, False, 0)
        bar.pack_start(self.words_label, False, False, 0)
        bar.pack_start(self.lang_label, False, False, 0)
        self.zoom_scale = Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL, 50, 300, 10)
        self.zoom_scale.set_draw_value(False)
        self.zoom_scale.set_size_request(140, -1)
        self.zoom_scale.set_value(100)
        self.zoom_scale.connect("value-changed",
                                lambda s: (not self.syncing) and self.set_zoom(s.get_value() / 100))
        self.zoom_label = Gtk.Label(label="100%")
        bar.pack_end(self.zoom_label, False, False, 0)
        bar.pack_end(self.zoom_scale, False, False, 0)
        return bar

    # ============================================================= spelling
    def setup_spelling(self):
        try:
            gi.require_version("Gspell", "1")
            from gi.repository import Gspell
        except (ValueError, ImportError):
            self.spell_btn.set_sensitive(False)
            self.spell_btn.set_tooltip_text("Spell checking isn't installed")
            return None
        lang = Gspell.Language.lookup("en_GB") or Gspell.Language.get_default()
        checker = Gspell.Checker.new(lang)
        gbuf = Gspell.TextBuffer.get_from_gtk_text_buffer(self.editor.get_buffer())
        gbuf.set_spell_checker(checker)
        gview = Gspell.TextView.get_from_gtk_text_view(self.editor)
        gview.set_enable_language_menu(True)
        if lang is not None:
            self.lang_label.set_text(lang.get_name())
        self.syncing = True
        self.spell_btn.set_active(True)
        self.syncing = False
        gview.set_inline_spell_checking(True)
        return gview

    def set_spelling(self, on):
        if getattr(self, "spell", None) is not None and not self.syncing:
            self.spell.set_inline_spell_checking(on)

    # ============================================================== commands
    @staticmethod
    def fmt_size(s):
        return str(int(s)) if float(s).is_integer() else str(s)

    def tog(self, name):
        if not self.syncing:
            self.editor.toggle(name)

    def set_font(self, family):
        if family:
            self.editor.set_char("font:", None if family == "Carlito" else family)
            self.editor.grab_focus()

    def on_size_changed(self, combo):
        if self.syncing:
            return
        text = combo.get_child().get_text().strip()
        try:
            size = float(text)
        except ValueError:
            return
        if 1 <= size <= 400 and combo.get_active() >= 0:
            self.apply_size(size)

    def apply_size(self, size):
        self.editor.set_char("size:", self.fmt_size(size))
        self.editor.grab_focus()

    def current_size(self):
        names = self.editor.current_char()
        for n in names:
            if n.startswith("size:"):
                return float(n[5:])
        style = self.editor.para_props(self.editor.para_lines()[0])["style"]
        return float(STYLES.get(style, STYLES["Normal"]).get("size", 11))

    def step_size(self, d):
        cur = self.current_size()
        if d > 0:
            bigger = [s for s in SIZES if s > cur]
            self.apply_size(bigger[0] if bigger else cur + 2)
        else:
            smaller = [s for s in SIZES if s < cur]
            self.apply_size(smaller[-1] if smaller else max(1, cur - 1))

    def align(self, a):
        self.editor.set_align(a)

    def set_zoom(self, z):
        self.editor.set_zoom(round(z, 2))
        self.syncing = True
        self.zoom_scale.set_value(self.editor.zoom * 100)
        self.syncing = False
        self.zoom_label.set_text(f"{round(self.editor.zoom * 100)}%")

    def fit_width(self):
        from editor import PX_PER_MM
        from model import page_mm
        pw, _ = page_mm({"page": self.editor.doc_page})
        avail = self.editor.get_allocated_width() - 60
        self.set_zoom(max(0.5, min(3.0, avail / (pw * PX_PER_MM))))

    def set_page(self, **kw):
        self.editor.checkpoint()
        self.editor.doc_page.update(kw)
        self.editor.update_margins()
        self.editor.queue_draw()
        self.on_change()

    def toggle_focus(self):
        self.focus_mode = not self.focus_mode
        self.ribbon.set_visible(not self.focus_mode)
        if self.focus_mode:
            self.fullscreen()
        else:
            self.unfullscreen()

    def insert_picture(self):
        dlg = Gtk.FileChooserDialog(title="Insert a picture", transient_for=self,
                                    action=Gtk.FileChooserAction.OPEN)
        dlg.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dlg.add_button("Insert", Gtk.ResponseType.OK)
        f = Gtk.FileFilter()
        f.set_name("Pictures")
        for p in ("*.png", "*.jpg", "*.jpeg", "*.gif", "*.bmp", "*.webp", "*.PNG", "*.JPG",
                  "*.JPEG"):
            f.add_pattern(p)
        dlg.add_filter(f)
        pics = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_PICTURES)
        if pics and os.path.isdir(pics):
            dlg.set_current_folder(pics)
        path = dlg.get_filename() if dlg.run() == Gtk.ResponseType.OK else None
        dlg.destroy()
        if path:
            try:
                with open(path, "rb") as fh:
                    data = fh.read()
                if path.lower().endswith((".gif", ".bmp", ".webp")):
                    from gi.repository import GdkPixbuf
                    pb = GdkPixbuf.Pixbuf.new_from_file(path)
                    ok, data = pb.save_to_bufferv("png", [], [])
                    data = bytes(data)
                self.editor.insert_image(data)
            except Exception as e:  # noqa: BLE001
                self.message("Couldn't insert that picture", str(e))

    def show_word_count(self):
        text = self.editor.plain_text()
        sel = ""
        b = self.editor.buf
        if b.get_has_selection():
            s, e = b.get_selection_bounds()
            st = b.get_text(s, e, True)
            sel = f"\nSelected: {word_count(st):,} words"
        paras = len([ln for ln in text.split("\n") if ln.strip()])
        self.message("Word count",
                     f"Pages: {getattr(self.editor, 'page_count', 1)}\n"
                     f"Words: {word_count(text):,}\n"
                     f"Characters (no spaces): {len(text.replace(' ', '').replace(chr(10), '')):,}\n"
                     f"Characters (with spaces): {len(text.replace(chr(10), '')):,}\n"
                     f"Paragraphs: {paras:,}{sel}")

    # find / replace
    def show_find(self, replace=False):
        self.findbar.set_reveal_child(True)
        b = self.editor.buf
        if b.get_has_selection():
            s, e = b.get_selection_bounds()
            t = b.get_text(s, e, True)
            if "\n" not in t and len(t) < 80:
                self.find_entry.set_text(t)
        (self.replace_entry if replace else self.find_entry).grab_focus()

    def find_next(self, forward=True, fresh=False):
        needle = self.find_entry.get_text()
        if fresh and self.editor.buf.get_has_selection():
            s, _e = self.editor.buf.get_selection_bounds()
            self.editor.buf.place_cursor(s)
        ok = self.editor.find(needle, forward)
        self.find_status.set_text("" if ok or not needle else "Not found")

    def replace_one(self):
        b = self.editor.buf
        needle = self.find_entry.get_text()
        if b.get_has_selection():
            s, e = b.get_selection_bounds()
            if b.get_text(s, e, True).lower() == needle.lower():
                self.editor.checkpoint()
                b.begin_user_action()
                b.delete(s, e)
                b.insert_at_cursor(self.replace_entry.get_text())
                b.end_user_action()
        self.find_next()

    def replace_all(self):
        n = self.editor.replace_all(self.find_entry.get_text(), self.replace_entry.get_text())
        self.find_status.set_text(f"Replaced {n}")

    # ================================================================ events
    def on_change(self):
        if not self.dirty:
            self.dirty = True
            self.update_title()

    def on_cursor(self):
        if not hasattr(self, "bold_btn"):
            return
        ed = self.editor
        names = ed.current_char()
        lines = ed.para_lines()
        props = ed.para_props(lines[0]) if lines else {}
        self.syncing = True
        for btn, name in ((self.bold_btn, "bold"), (self.italic_btn, "italic"),
                          (self.underline_btn, "underline"), (self.strike_btn, "strike"),
                          (self.sup_btn, "sup"), (self.sub_btn, "sub")):
            btn.set_active(name in names)
        style = props.get("style", "Normal")
        st = STYLES.get(style, STYLES["Normal"])
        font = next((n[5:] for n in names if n.startswith("font:")), st.get("font", "Carlito"))
        if not self.font_combo.set_active_id(font):
            self.font_combo.set_active(-1)
        size = next((n[5:] for n in names if n.startswith("size:")), self.fmt_size(st["size"]))
        self.size_combo.get_child().set_text(size)
        for a, b in self.align_btns.items():
            b.set_active(props.get("align", "left") == a)
        self.bullet_btn.set_active(props.get("list") == "bullet")
        self.number_btn.set_active(props.get("list") == "number")
        for n, b in self.style_btns.items():
            ctx = b.get_style_context()
            (ctx.add_class if n == style else ctx.remove_class)("on")
        self.syncing = False

    def update_status(self):
        ed = self.editor
        pages = getattr(ed, "page_count", 1)
        it = ed.buf.get_iter_at_mark(ed.buf.get_insert())
        y, _h = ed.get_line_yrange(it)
        y += ed.get_top_margin()
        from editor import GAP, PX_PER_MM
        t, r, b, l = ed.margins_px()
        _pw, ph = ed.page_px()
        content = ph - t - b
        page = max(1, min(pages, int((y - GAP - t) // content) + 1)) if content > 0 else 1
        self.page_label.set_text(f"Page {page} of {pages}")
        self.words_label.set_text(f"{word_count(ed.plain_text()):,} words")
        return True

    def on_key(self, win, ev):
        state = ev.state & Gtk.accelerator_get_default_mod_mask()
        ctrl = bool(state & Gdk.ModifierType.CONTROL_MASK)
        shift = bool(state & Gdk.ModifierType.SHIFT_MASK)
        alt = bool(state & Gdk.ModifierType.MOD1_MASK)
        k = Gdk.keyval_to_lower(ev.keyval)
        ed = self.editor
        if ev.keyval in (Gdk.KEY_F11,) or (ev.keyval == Gdk.KEY_Escape and self.focus_mode):
            self.toggle_focus()
            return True
        if ev.keyval == Gdk.KEY_Escape and self.findbar.get_reveal_child():
            self.findbar.set_reveal_child(False)
            ed.grab_focus()
            return True
        if not ctrl:
            return False
        focus = self.get_focus()
        in_entry = isinstance(focus, Gtk.Entry)
        if k == Gdk.KEY_s:
            (self.on_save_as if shift else self.on_save)()
            return True
        acts = {Gdk.KEY_o: self.on_open, Gdk.KEY_n: self.on_new, Gdk.KEY_p: self.on_print,
                Gdk.KEY_w: self.close, Gdk.KEY_f: self.show_find,
                Gdk.KEY_h: lambda: self.show_find(True)}
        if k in acts:
            acts[k]()
            return True
        if in_entry:
            return False
        if alt and k in (Gdk.KEY_1, Gdk.KEY_2, Gdk.KEY_3):
            ed.set_style({Gdk.KEY_1: "Heading 1", Gdk.KEY_2: "Heading 2",
                          Gdk.KEY_3: "Heading 3"}[k])
            return True
        if shift and k == Gdk.KEY_l:
            ed.toggle_list("bullet")
            return True
        if shift and ev.keyval in (Gdk.KEY_plus, Gdk.KEY_equal):
            ed.toggle("sup")
            return True
        if shift and ev.keyval in (Gdk.KEY_greater, Gdk.KEY_period):
            self.step_size(1)
            return True
        if shift and ev.keyval in (Gdk.KEY_less, Gdk.KEY_comma):
            self.step_size(-1)
            return True
        simple = {Gdk.KEY_b: lambda: ed.toggle("bold"), Gdk.KEY_i: lambda: ed.toggle("italic"),
                  Gdk.KEY_u: lambda: ed.toggle("underline"), Gdk.KEY_z: ed.undo,
                  Gdk.KEY_y: ed.redo, Gdk.KEY_e: lambda: ed.set_align("center"),
                  Gdk.KEY_l: lambda: ed.set_align("left"), Gdk.KEY_r: lambda: ed.set_align("right"),
                  Gdk.KEY_j: lambda: ed.set_align("justify"),
                  Gdk.KEY_bracketright: lambda: self.step_size(1),
                  Gdk.KEY_bracketleft: lambda: self.step_size(-1),
                  Gdk.KEY_equal: lambda: ed.toggle("sub"),
                  Gdk.KEY_space: ed.clear_formatting,
                  Gdk.KEY_1: lambda: ed.set_spacing(1.0), Gdk.KEY_5: lambda: ed.set_spacing(1.5),
                  Gdk.KEY_2: lambda: ed.set_spacing(2.0),
                  Gdk.KEY_Return: ed.insert_page_break, Gdk.KEY_KP_Enter: ed.insert_page_break}
        if shift and k == Gdk.KEY_z:
            ed.redo()
            return True
        if k in simple and not shift:
            simple[k]()
            return True
        return False

    # ================================================================= files
    def update_title(self):
        name = os.path.basename(self.path) if self.path else "Document1"
        self.set_title(("• " if self.dirty else "") + name + " - Pagework")

    def file_dialog(self, save, title, name=None, filters=("docs",)):
        dlg = Gtk.FileChooserDialog(title=title, transient_for=self,
                                    action=Gtk.FileChooserAction.SAVE if save
                                    else Gtk.FileChooserAction.OPEN)
        dlg.add_button("Cancel", Gtk.ResponseType.CANCEL)
        dlg.add_button("Save" if save else "Open", Gtk.ResponseType.OK)
        dlg.set_do_overwrite_confirmation(True)
        for kind in filters:
            f = Gtk.FileFilter()
            if kind == "docs":
                f.set_name("Documents (.docx, .txt)")
                for p in ("*.docx", "*.DOCX", "*.txt", "*.md"):
                    f.add_pattern(p)
            elif kind == "pdf":
                f.set_name("PDF")
                f.add_pattern("*.pdf")
            dlg.add_filter(f)
        docs = GLib.get_user_special_dir(GLib.UserDirectory.DIRECTORY_DOCUMENTS) or \
            os.path.expanduser("~/Documents")
        if os.path.isdir(docs):
            dlg.set_current_folder(docs)
        if save and name:
            dlg.set_current_name(name)
        path = dlg.get_filename() if dlg.run() == Gtk.ResponseType.OK else None
        dlg.destroy()
        return path

    def blank(self):
        return not self.path and not self.dirty and not self.editor.plain_text().strip()

    def on_new(self):
        self.get_application().new_window()

    def on_open(self):
        path = self.file_dialog(False, "Open a document")
        if not path:
            return
        if self.blank():
            self.open_path(path)
        else:
            self.get_application().new_window(path)

    def open_path(self, path):
        try:
            doc = docio.load(path)
        except Exception as e:  # noqa: BLE001
            self.message("Couldn't open that file", str(e))
            return
        self.editor.load_model(doc)
        self.path = path if path.lower().endswith((".docx", ".txt", ".md")) else None
        self.dirty = False
        self.update_title()
        self.recent_add(path)

    def on_save(self):
        if not self.path:
            return self.on_save_as()
        return self.save_to(self.path)

    def on_save_as(self):
        base = os.path.splitext(os.path.basename(self.path))[0] if self.path else "Document1"
        path = self.file_dialog(True, "Save as", base + ".docx")
        if not path:
            return False
        if not path.lower().endswith((".docx", ".txt", ".md")):
            path += ".docx"
        return self.save_to(path)

    def save_to(self, path):
        try:
            docio.save(self.editor.to_model(), path)
        except Exception as e:  # noqa: BLE001
            self.message("Couldn't save", str(e))
            return False
        self.path = path
        self.dirty = False
        self.update_title()
        self.recent_add(path)
        return True

    def on_export_pdf(self):
        base = os.path.splitext(os.path.basename(self.path))[0] if self.path else "Document1"
        path = self.file_dialog(True, "Export as PDF", base + ".pdf", filters=("pdf",))
        if not path:
            return
        if not path.lower().endswith(".pdf"):
            path += ".pdf"
        try:
            n = render.export_pdf(self.editor.to_model(), path)
        except Exception as e:  # noqa: BLE001
            self.message("Couldn't make the PDF", str(e))
            return
        self.recent_add(path)
        self.notify(f"Saved a {n}-page PDF: {os.path.basename(path)}")

    def on_print(self):
        doc = self.editor.to_model()
        op = Gtk.PrintOperation()
        op.set_unit(Gtk.Unit.POINTS)
        op.set_use_full_page(True)
        op.set_job_name(os.path.basename(self.path) if self.path else "Document1")
        setup = Gtk.PageSetup()
        from model import PAGE_SIZES
        w, h = PAGE_SIZES.get(doc["page"]["size"], PAGE_SIZES["A4"])
        paper = Gtk.PaperSize.new_custom("pagework", "Pagework", w, h, Gtk.Unit.MM)
        setup.set_paper_size(paper)
        setup.set_orientation(Gtk.PageOrientation.LANDSCAPE
                              if doc["page"]["orientation"] == "landscape"
                              else Gtk.PageOrientation.PORTRAIT)
        op.set_default_page_setup(setup)
        state = {}

        def begin(op, ctx):
            lay = render.Layout(doc)
            lay.paginate(ctx.create_pango_context())
            state["lay"] = lay
            op.set_n_pages(len(lay.pages))

        def draw(op, ctx, n):
            state["lay"].draw_page(ctx.get_cairo_context(), n)
        op.connect("begin-print", begin)
        op.connect("draw-page", draw)
        try:
            op.run(Gtk.PrintOperationAction.PRINT_DIALOG, self)
        except GLib.Error as e:
            self.message("Couldn't print", e.message)

    def recent_add(self, path):
        try:
            Gtk.RecentManager.get_default().add_item(Gio.File.new_for_path(path).get_uri())
        except Exception:  # noqa: BLE001
            pass

    def autosave(self):
        if self.dirty:
            os.makedirs(RECOVERY, exist_ok=True)
            base = os.path.splitext(os.path.basename(self.path or "Document1"))[0]
            try:
                docio.save_docx(self.editor.to_model(),
                                os.path.join(RECOVERY, f"{base} - {id(self)}.docx"))
            except Exception:  # noqa: BLE001
                pass
        return True

    def on_recover(self):
        files = []
        if os.path.isdir(RECOVERY):
            files = sorted((os.path.join(RECOVERY, f) for f in os.listdir(RECOVERY)
                            if f.endswith(".docx")), key=os.path.getmtime, reverse=True)
        if not files:
            self.message("Nothing to recover", "Pagework keeps a copy of unsaved work every two "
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
            win = self.get_application().new_window(row.path)
            win.path = None
            win.dirty = True
            win.update_title()

    def on_about(self):
        dlg = Gtk.AboutDialog(transient_for=self, modal=True)
        dlg.set_program_name("Pagework")
        dlg.set_version(VERSION)
        dlg.set_comments("A word processor for Keystone, in the style of Word.\n"
                         "Opens and saves .docx, exports PDF.")
        dlg.set_logo_icon_name("pagework")
        dlg.set_authors(["Bedroom Code Studios"])
        dlg.run()
        dlg.destroy()

    def on_close(self, *_):
        if not self.dirty:
            return False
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
            return not self.on_save()
        return resp != Gtk.ResponseType.NO

    def message(self, title, text):
        dlg = Gtk.MessageDialog(transient_for=self, modal=True,
                                message_type=Gtk.MessageType.INFO,
                                buttons=Gtk.ButtonsType.OK, text=title)
        dlg.format_secondary_text(text)
        dlg.run()
        dlg.destroy()

    def notify(self, text):
        try:
            import subprocess
            subprocess.Popen(["notify-send", "-i", "pagework", "Pagework", text],
                             stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        except OSError:
            pass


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

    def new_window(self, path=None):
        win = Window(self, path)
        win.show_all()
        win.editor.grab_focus()
        return win


def main():
    sys.exit(App().run(sys.argv))


if __name__ == "__main__":
    main()
