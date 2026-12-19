"""
The Batch box: choose the recordings and the saved items, and start
(batch.py does the work). Only wires widgets.

  Recordings   every recording in Recordings (catalog.py); click to
               choose, Ctrl/Cmd-click or Shift-click for several
  Saved items  every saved item (library.py), chosen the same way
  Run          hands (the recordings' folders, the items' names, whether
               to write the annotated videos) to `on_run` and closes
"""

import tkinter as tk
from tkinter import ttk

from gaze_items import catalog, copying, library, window_fit
from gaze_items.catalog_window import length, when


class BatchBox:
    def __init__(self, parent, on_run, home=None, library_folder=None):
        self.on_run = on_run
        self.win = tk.Toplevel(parent)
        self.win.transient(parent)
        self.win.title("Batch")
        self.said_var = tk.StringVar(
            value="Choose the recordings to track and the saved items to "
            "look for in each. Each recording is tracked in a tracking "
            "instance of its own called \"Batch\"; work done on it by hand "
            "is left as it is.")
        # Buttons first, at the bottom: they stay in view however short the
        # window is; the tables above shrink and scroll.
        buttons = ttk.Frame(self.win, padding=12)
        buttons.pack(fill="x", side="bottom")
        self.video_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(buttons, text="Also write the annotated videos",
                        variable=self.video_var).pack(side="left")
        ttk.Button(buttons, text="Run", command=self.run).pack(side="right")
        ttk.Button(buttons, text="Close",
                   command=self.win.destroy).pack(side="right", padx=6)
        said = ttk.Label(self.win, textvariable=self.said_var,
                         padding=(12, 10), justify="left")
        said.pack(fill="x", anchor="w")
        window_fit.wrap_label(said, variable=self.said_var)
        body = ttk.Frame(self.win, padding=(12, 0))
        body.pack(fill="both", expand=True)
        left = ttk.Frame(body)
        left.pack(side="left", fill="both", expand=True)
        right = ttk.Frame(body)
        right.pack(side="left", fill="y", padx=(10, 0))
        columns = (("when", "Recorded", 160), ("wearer", "Wearer", 100),
                   ("length", "Length", 60), ("folder", "Folder", 260))
        self.recordings = ttk.Treeview(
            left, columns=[c[0] for c in columns], show="headings",
            height=5, selectmode="extended")
        for key, title, width in columns:
            self.recordings.heading(key, text=title)
            self.recordings.column(key, width=width, anchor="w")
        window_fit.add_bars(left, self.recordings)
        copying.copyable_table(self.recordings)
        self.saved = ttk.Treeview(right, columns=("item", "views"),
                                  show="headings", height=5,
                                  selectmode="extended")
        self.saved.heading("item", text="Saved item")
        self.saved.heading("views", text="Views")
        self.saved.column("item", width=160, anchor="w")
        self.saved.column("views", width=50, anchor="w")
        window_fit.add_bars(right, self.saved)
        copying.copyable_table(self.saved)
        self.paths = {}
        for n, entry in enumerate(catalog.entries(home)):
            self.paths[str(n)] = entry.path
            self.recordings.insert("", "end", iid=str(n), values=(
                when(entry.start_ns), entry.wearer, length(entry.seconds),
                entry.name))
        for name, count, _sources in library.rows(library_folder):
            self.saved.insert("", "end", iid=name, values=(name, count))
        window_fit.fit(self.win)

    def chosen(self) -> tuple:
        """(the chosen recordings' folders, the chosen items' names), each
        in the order listed."""
        picked = set(self.recordings.selection())
        return ([path for key, path in self.paths.items() if key in picked],
                [name for name in self.saved.get_children()
                 if name in set(self.saved.selection())])

    def run(self) -> bool:
        """Start the batch, if a recording and an item are chosen."""
        paths, names = self.chosen()
        if not paths or not names:
            self.said_var.set("Choose at least one recording and at least "
                              "one saved item, then Run.")
            return False
        video = self.video_var.get()
        self.win.destroy()
        self.on_run(paths, names, video)
        return True
