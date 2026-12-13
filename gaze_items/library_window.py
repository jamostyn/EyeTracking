"""
The Saved items box: every item in the library with a tick for "look for
it in this recording", and a button to delete one from the library. All
the work is library.py's; this only shows it.
"""

import tkinter as tk
from tkinter import messagebox, ttk

from gaze_items import library, window_fit


ROWS_HEIGHT = 300          # how tall the list may ask to be before it scrolls
ROW_LONGEST = 80           # a longer row is cut for display (the name kept)


def row_text(name, count, sources) -> str:
    return (f"{name}   ({count} angle{'s' if count != 1 else ''} from "
            f"{len(sources)} recording{'s' if len(sources) != 1 else ''})")


class SavedItemsBox:
    def __init__(self, parent, chosen, on_ok, folder=None):
        """`chosen`: the names ticked to start with. `on_ok(names)` is
        called with the ticked names when OK is pressed."""
        self.folder = folder
        self.on_ok = on_ok
        self.win = tk.Toplevel(parent)
        self.win.transient(parent)
        self.win.title("Saved items")
        # Buttons first, at the bottom: they stay in view however many items
        # are saved; the rows above scroll.
        buttons = ttk.Frame(self.win, padding=12)
        buttons.pack(fill="x", side="bottom")
        ttk.Button(buttons, text="OK", command=self.ok).pack(side="right")
        ttk.Button(buttons, text="Cancel",
                   command=self.win.destroy).pack(side="right", padx=6)
        intro = ttk.Label(
            self.win, padding=(12, 10, 12, 4), justify="left",
            text="Tick the saved items to look for in this "
                 "recording. They are followed beside the items "
                 "listed in the main window.")
        intro.pack(fill="x", anchor="w")
        window_fit.wrap_label(intro)
        holder, self.rows = window_fit.scrolled(self.win, max_height=ROWS_HEIGHT)
        holder.pack(fill="both", expand=True, padx=(12, 0))
        self.ticks = {}
        self._fill(set(chosen))
        window_fit.fit(self.win)

    def _fill(self, ticked):
        for child in self.rows.winfo_children():
            child.destroy()
        self.ticks = {}
        saved = library.rows(self.folder)
        if not saved:
            empty = ttk.Label(
                self.rows, foreground="#555", justify="left",
                text="Nothing is saved yet. In the main window, "
                     "select an item and press Save to library…")
            empty.pack(fill="x", pady=8)
            window_fit.wrap_label(empty, minimum=420)
        for name, count, sources in saved:
            line = ttk.Frame(self.rows)
            line.pack(fill="x", pady=1)
            self.ticks[name] = tk.BooleanVar(value=name in ticked)
            ttk.Checkbutton(line, text=window_fit.shorten(
                                row_text(name, count, sources), ROW_LONGEST),
                            variable=self.ticks[name]).pack(side="left")
            ttk.Button(line, text="Delete", width=7,
                       command=lambda n=name: self.ask_delete(n)).pack(
                           side="right")
        window_fit.refit(self.win)

    def ticked(self) -> list:
        return [name for name, var in self.ticks.items() if var.get()]

    def ask_delete(self, name):
        if messagebox.askyesno(
                "Delete saved item",
                f"Delete \"{name}\" from the library? Recordings set to "
                "look for it will no longer find it. This cannot be "
                "undone.", parent=self.win):
            self.delete(name)

    def delete(self, name) -> None:
        keep = [n for n in self.ticked() if n != name]
        library.remove(name, self.folder)
        self._fill(set(keep))

    def ok(self) -> None:
        names = self.ticked()
        self.win.destroy()
        self.on_ok(names)
