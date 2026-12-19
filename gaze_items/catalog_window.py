"""
The Recordings box: every recording in Recordings, newest first, with
buttons to scan the Inbox, show the Inbox folder, and open the selected
recording. All the work is catalog.py's; this only shows it.
"""

import time
import tkinter as tk
from tkinter import ttk

from gaze_items import catalog, copying, window_fit


def when(start_ns) -> str:
    if start_ns is None:
        return ""
    return time.strftime("%Y-%m-%d  %H:%M:%S", time.localtime(start_ns / 1e9))


def length(seconds) -> str:
    if seconds is None:
        return ""
    return f"{int(seconds // 60)}:{int(seconds % 60):02d}"


class RecordingsBox:
    def __init__(self, parent, on_open, home=None, reveal=None, said=""):
        """`on_open(path)` is called with the chosen recording's folder.
        `reveal(folder)` shows a folder in the system's file browser.
        `said` is shown at the top (what a scan just did)."""
        self.on_open = on_open
        self.home = home
        self.reveal = reveal
        self.win = tk.Toplevel(parent)
        self.win.transient(parent)
        self.win.title("Recordings")
        self.said_var = tk.StringVar(value=said)
        # Buttons first, at the bottom: they stay in view however short the
        # window is; the table above shrinks and scrolls.
        buttons = ttk.Frame(self.win, padding=12)
        buttons.pack(fill="x", side="bottom")
        ttk.Button(buttons, text="Scan inbox",
                   command=self.scan).pack(side="left")
        ttk.Button(buttons, text="Show inbox folder",
                   command=self.show_inbox).pack(side="left", padx=6)
        ttk.Button(buttons, text="Open",
                   command=self.open_selected).pack(side="right")
        ttk.Button(buttons, text="Close",
                   command=self.win.destroy).pack(side="right", padx=6)
        said_label = ttk.Label(self.win, textvariable=self.said_var,
                               padding=(12, 10), justify="left")
        said_label.pack(fill="x", anchor="w")
        # A scan can name many recordings and say why some were left.
        window_fit.wrap_label(said_label, variable=self.said_var, longest=900)
        frame = ttk.Frame(self.win, padding=(12, 0))
        frame.pack(fill="both", expand=True)
        columns = (("when", "Recorded", 170), ("wearer", "Wearer", 110),
                   ("length", "Length", 60), ("tracked", "Tracked", 70),
                   ("folder", "Folder", 300))
        self.tree = ttk.Treeview(frame, columns=[c[0] for c in columns],
                                 show="headings", height=6,
                                 selectmode="browse")
        for key, title, width in columns:
            self.tree.heading(key, text=title)
            self.tree.column(key, width=width, anchor="w")
        window_fit.add_bars(frame, self.tree)
        copying.copyable_table(self.tree)
        self.tree.bind("<Double-1>", lambda _e: self.open_selected())
        self.paths = {}
        self.fill()
        window_fit.fit(self.win)

    def fill(self, select=()) -> None:
        """List what is in Recordings; `select`: paths to highlight."""
        self.tree.delete(*self.tree.get_children())
        self.paths = {}
        for n, entry in enumerate(catalog.entries(self.home)):
            self.paths[str(n)] = entry.path
            self.tree.insert("", "end", iid=str(n), values=(
                when(entry.start_ns), entry.wearer, length(entry.seconds),
                "yes" if entry.tracked else "", entry.name))
        chosen = [key for key, path in self.paths.items() if path in select]
        if chosen:
            self.tree.selection_set(chosen[0])
            self.tree.see(chosen[0])

    def scan(self) -> None:
        try:
            result = catalog.scan(self.home)
        except catalog.CatalogError as e:
            self.said_var.set(str(e))
            return
        self.said_var.set(catalog.report(result))
        self.fill([entry.path for entry in result.brought_in])

    def show_inbox(self) -> None:
        try:
            catalog.prepare(self.home)
        except catalog.CatalogError as e:
            self.said_var.set(str(e))
            return
        if self.reveal is not None:
            self.reveal(catalog.inbox(self.home))

    def selected(self):
        chosen = self.tree.selection()
        return self.paths.get(chosen[0]) if chosen else None

    def open_selected(self) -> None:
        path = self.selected()
        if path is None:
            self.said_var.set("Select a recording first.")
            return
        self.win.destroy()
        self.on_open(path)
