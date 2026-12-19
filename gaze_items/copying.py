"""
Every text a person can read can be copied. The one home of the windows'
copy behaviour (what is copied is table_copy.py's):

  copyable_table(tree)   a table (ttk Treeview): Cmd/Ctrl+C copies the
                         selected rows (none selected: the whole table);
                         right-click offers Copy row and Copy whole table
                         (with the headings). Copied as a real table:
                         tab-separated text with HTML and RTF beside it.
  copyable_text(text)    a read-only text box: a click gives it the
                         keyboard, so Cmd/Ctrl+C and Cmd/Ctrl+A work, and
                         right-click offers Copy and Select all. It stays
                         read-only.

The system clipboard is written by the shared `clipboard` part (a Mac:
a moment later, off the window thread; Windows: at once). If the
formatted copy fails, the plain text is put there through Tk instead.
"""

import sys
import tkinter as tk

from workspace_shared import use_part

from gaze_items import table_copy

clipboard = use_part("clipboard", "gaze_items")

COPY, SELECT_ALL = "Copy", "Select all"
# Dev mode adds entries to every table's right-click menu: each is
# add(menu), called once when the menu is made.
menu_extras = []


def context_clicks(platform=sys.platform) -> tuple:
    """The Tk events of a right-click: on a Mac Button-2 (Tk 8.6), Button-3
    (Tk 9) and Ctrl-click; elsewhere Button-3 (Button-2 is the middle one)."""
    if platform == "darwin":
        return "<Button-2>", "<Button-3>", "<Control-Button-1>"
    return ("<Button-3>",)


# --- tables ----------------------------------------------------------------------
def put_table(widget, headings, rows, title=None) -> None:
    """Put rows (headings and a title line first, when given) on the
    clipboard as a table in the current format."""
    copy = table_copy.flavours(headings, rows, title=title)

    def done(ok):
        if ok:
            return
        try:                           # only the plain text, then
            widget.clipboard_clear()
            widget.clipboard_append(copy["plain"])
        except tk.TclError:
            pass                       # the window is gone

    clipboard.write(widget, copy["plain"], html=copy["html"],
                    rtf=copy["rtf"], on_done=done)


def headings(tree) -> list:
    return [tree.heading(column, "text") for column in tree["columns"]]


def values(tree, item) -> list:
    """A row's cells as shown. Read straight from Tk: tree.item() turns
    number-like cells into numbers ("007" would be copied as 7)."""
    return [str(v) for v in tree.tk.splitlist(
        tree.tk.call(str(tree), "item", item, "-values"))]


def every_row(tree) -> list:
    return [values(tree, item) for item in tree.get_children()]


def copy_selected(tree, title=None) -> None:
    """Cmd/Ctrl+C: the selected rows; none selected, the whole table."""
    heads, rows = table_copy.key_copy(
        [values(tree, item) for item in tree.selection()], every_row(tree),
        headings(tree))
    if rows or heads:
        put_table(tree, heads, rows, title=title if heads else None)


def copy_row(tree, item) -> None:
    if item:
        put_table(tree, None, [values(tree, item)])


def copy_whole(tree, title=None) -> None:
    put_table(tree, headings(tree), every_row(tree), title=title)


def copyable_table(tree, title=None):
    """Make a table copyable (see the top). `title()`, when given, is a
    line copied above the headings (e.g. which frame the rows are of)."""
    def heading_line():
        return title() if title is not None else None

    tree.bind("<<Copy>>", lambda _e: (
        copy_selected(tree, heading_line()), "break")[1], add="+")
    menu = tk.Menu(tree, tearoff=False)
    under = {}
    menu.add_command(label=table_copy.COPY_ROW,
                     command=lambda: copy_row(tree, under.get("row")))
    menu.add_command(label=table_copy.COPY_TABLE,
                     command=lambda: copy_whole(tree, heading_line()))
    for add in menu_extras:
        add(menu)
    tree.copy_menu = menu

    def show(event):
        under["row"] = (tree.identify_row(event.y)
                        or (tree.selection() or ("",))[0])
        menu.entryconfigure(0, state="normal" if under["row"] else "disabled")
        menu.tk_popup(event.x_root, event.y_root)
        return "break"

    for click in context_clicks():
        tree.bind(click, show, add="+")
    return tree


# --- read-only text --------------------------------------------------------------
def selected_or_all(text) -> str:
    """The box's selected text, or all of it when nothing is selected."""
    try:
        return text.get("sel.first", "sel.last")
    except tk.TclError:
        return text.get("1.0", "end-1c")


def copyable_text(text):
    """Make a read-only text box copyable (see the top); it stays
    read-only (disabled)."""
    text.configure(state="disabled", takefocus=True)
    # A disabled text box never takes the keyboard itself on a Mac.
    text.bind("<Button-1>", lambda _e: text.focus_set(), add="+")

    def select_all():
        text.tag_add("sel", "1.0", "end-1c")
        text.focus_set()

    text.bind("<<SelectAll>>", lambda _e: (select_all(), "break")[1])

    def copy():
        chosen = selected_or_all(text)
        if chosen:
            text.clipboard_clear()
            text.clipboard_append(chosen)

    menu = tk.Menu(text, tearoff=False)
    menu.add_command(label=COPY, command=copy)
    menu.add_command(label=SELECT_ALL, command=select_all)
    text.copy_menu = menu

    def show(event):
        menu.tk_popup(event.x_root, event.y_root)
        return "break"

    for click in context_clicks():
        text.bind(click, show, add="+")
    return text
