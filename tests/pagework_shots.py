"""Open Pagework with a sample letter, take screenshots and export a PDF (GitHub test).

  xvfb-run python3 tests/pagework_shots.py OUTDIR
"""
import os
import sys
import traceback

sys.path.insert(0, "/usr/lib/pagework")
import gi  # noqa: E402
gi.require_version("Gtk", "3.0")
from gi.repository import GLib, Gtk  # noqa: E402

import app  # noqa: E402
import docio  # noqa: E402
import render  # noqa: E402
from model import new_doc, new_para, new_run  # noqa: E402

OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "pw")
os.makedirs(OUT, exist_ok=True)
errors = []


def sample():
    d = new_doc()
    d["paras"] = [
        new_para("The Lighthouse Keeper", style="Title"),
        new_para("A short story, draft two", style="Subtitle"),
        new_para("Chapter One", style="Heading 1"),
        new_para(runs=[new_run("The lamp had burned for "), new_run("ninety-one years", b=True),
                       new_run(" without missing a single night. Mara knew this because her "
                               "grandmother had written every evening into the "),
                       new_run("great green ledger", i=True),
                       new_run(", and her mother after that, and now it was her turn.")]),
        new_para("Things to check before dusk:", style="Heading 2"),
        new_para("Wick trimmed and oil topped up", list="bullet"),
        new_para("Lens polished, both sides", list="bullet"),
        new_para("Shutters latched against the wind", list="bullet"),
        new_para(runs=[new_run("“Keep the light, and the light keeps you.”")], style="Quote"),
        new_para(runs=[new_run("She smiled, "), new_run("underlined", u=True),
                       new_run(" the date, and wrote: "), new_run("calm seas", bg="#ffff00"),
                       new_run(", wind from the "),
                       new_run("north-west", fg="#c0392b"), new_run(".")]),
        new_para("Steps for the morning", style="Heading 2"),
        new_para("Put out the lamp at sunrise", list="number"),
        new_para("Record the weather", list="number"),
        new_para("Walk down to the harbour for bread", list="number"),
    ] + [new_para("The sea was quiet that week. " * 9) for _ in range(6)]
    return d


def shot(win, name):
    import cairo
    while Gtk.events_pending():
        Gtk.main_iteration_do(False)
    a = win.get_allocation()
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, a.width, a.height)
    win.draw(cairo.Context(surf))
    surf.write_to_png(os.path.join(OUT, name + ".png"))
    print("saved", name, flush=True)


def safe(f):
    try:
        f()
    except Exception:
        errors.append(traceback.format_exc())
        traceback.print_exc()
    return False


def run():
    s = Gtk.Settings.get_default()
    s.set_property("gtk-icon-theme-name", "Papirus-Dark")
    s.set_property("gtk-font-name", "Inter 10")
    application = app.App()
    doc = sample()

    def started(a):
        win = a.new_window()
        win.resize(1366, 768)
        win.editor.load_model(doc)

        def s1():
            win.editor.grab_focus()
            b = win.editor.buf
            it = b.get_iter_at_line(3)
            it.forward_chars(25)
            b.place_cursor(it)
            shot(win, "1-pagework")

        def s2():
            # type with formatting, as a person would
            ed = win.editor
            b = ed.buf
            b.place_cursor(b.get_end_iter())
            for ch in "\nTyped in the test: ":
                b.begin_user_action()
                b.insert_interactive_at_cursor(ch, -1, True)
                b.end_user_action()
            ed.toggle("bold")
            for ch in "bold words":
                b.begin_user_action()
                b.insert_interactive_at_cursor(ch, -1, True)
                b.end_user_action()
            m = ed.to_model()
            last = m["paras"][-1]["runs"]
            print("typed runs:", [(r["text"], r["b"]) for r in last], flush=True)
            assert last[-1]["b"] and last[-1]["text"] == "bold words", last
            ed.undo()
            ed.redo()
            win.set_zoom(0.8)
            shot(win, "2-zoomed-out")
            win.set_zoom(1.0)
            b.place_cursor(b.get_end_iter())
            ed.scroll_to_mark(b.get_insert(), 0.0, True, 0, 1.0)

        def s3():
            shot(win, "3-scrolled")
            m = win.editor.to_model()
            docio.save(m, os.path.join(OUT, "sample.docx"))
            back = docio.load(os.path.join(OUT, "sample.docx"))
            print("docx paragraphs:", len(back["paras"]), flush=True)
            n = render.export_pdf(m, os.path.join(OUT, "sample.pdf"))
            print("pdf pages:", n, flush=True)
            win.dirty = False
            a.quit()
        for i, f in enumerate((s1, s2, s3)):
            GLib.timeout_add(1500 + i * 1500, lambda f=f: safe(f))

    def watchdog():
        errors.append("Timed out")
        application.quit()
        return False
    GLib.timeout_add_seconds(60, watchdog)
    application.connect("activate", started)
    application.run([sys.argv[0]])
    if errors:
        print("ERRORS:")
        for e in errors:
            print(e)
        sys.exit(1)


if __name__ == "__main__":
    run()
