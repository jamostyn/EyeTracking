"""
The box that asks what a newly drawn shape is: a button for every item
there already is (one click names the shape after it), and under them a
field with a "New item" button for a name not yet used. Used wherever a
shape is finished: the main window and the results viewer.

A name typed in the field that an item already has means that item, the
same as pressing its button. Closing the box, or Esc, gives no name
(None): the shape is then given up, as it always was.

`ask` puts the box up and waits for the answer. `show=False` builds it
without putting it on the screen (for the tests).
"""

import tkinter as tk
from tkinter import ttk

from gaze_items import window_fit

TITLE = "Name this item"
NEW_BUTTON = "New item"
PER_COLUMN = 10            # buttons down, before a new column begins
MAX_COLUMNS = 4            # more names than fit make the columns longer, not more
LIST_HEIGHT = 300          # the buttons scroll beyond this height
NAME_LONGEST = 28          # a longer name is cut on its button (the name kept)


def options(*lists) -> list:
    """The names to offer: every name in the lists given, in order, each
    once, blanks left out."""
    out = []
    for names in lists:
        for name in names:
            name = (name or "").strip()
            if name and name not in out:
                out.append(name)
    return out


class NameBox:
    def __init__(self, parent, names, show=True):
        self.result = None           # the name chosen; None: none given
        self.names = options(names)
        self.win = tk.Toplevel(parent)
        if not show:
            self.win.withdraw()      # before measuring, which would show it
        self.win.title(TITLE)
        self.win.resizable(False, False)
        self.win.protocol("WM_DELETE_WINDOW", self.cancel)
        self.win.bind("<Escape>", lambda _e: self.cancel())
        body = ttk.Frame(self.win, padding=10)
        body.pack(fill="both", expand=True)
        self.buttons = []
        if self.names:
            ttk.Label(body, text="What is it? One of these:").pack(anchor="w")
            holder, grid = window_fit.scrolled(body, max_height=LIST_HEIGHT)
            holder.pack(fill="x", pady=(4, 10))
            down = max(PER_COLUMN, -(-len(self.names) // MAX_COLUMNS))
            for i, name in enumerate(self.names):
                button = ttk.Button(grid, text=window_fit.shorten(
                                        name, NAME_LONGEST),
                                    command=lambda n=name: self.choose(n))
                button.grid(row=i % down, column=i // down,
                            sticky="ew", padx=2, pady=1)
                self.buttons.append(button)
            ttk.Label(body, text="or something new:").pack(anchor="w")
        else:
            ttk.Label(body, text="What is it?").pack(anchor="w")
        bottom = ttk.Frame(body)
        bottom.pack(fill="x", pady=(4, 0))
        self.text = tk.StringVar(value="")
        self.entry = ttk.Entry(bottom, textvariable=self.text, width=24)
        self.entry.pack(side="left", fill="x", expand=True)
        self.entry.bind("<Return>", lambda _e: self.new())
        self.new_button = ttk.Button(bottom, text=NEW_BUTTON,
                                     command=self.new)
        self.new_button.pack(side="left", padx=(6, 0))
        window_fit.fit(self.win)
        if show:
            self.win.transient(parent)
            # By the mouse, so an existing name is one short move away.
            x, y = self.win.winfo_pointerxy()
            self.win.geometry(f"+{max(x - 40, 0)}+{max(y - 40, 0)}")
            self.entry.focus_set()       # typing a name and Return still works

    def choose(self, name) -> None:
        """Take `name` as the answer and close."""
        self.result = name
        self.win.destroy()

    def new(self) -> bool:
        """Take what is typed in the field as the answer. False, and the
        box stays up, with nothing typed."""
        name = self.text.get().strip()
        if not name:
            return False
        self.choose(name)
        return True

    def cancel(self) -> None:
        self.result = None
        self.win.destroy()


def ask(parent, names):
    """Put the box up over `parent`, offering `names`, and wait. The
    name chosen or typed, or None."""
    box = NameBox(parent, names)
    try:
        box.win.grab_set()               # nothing else until it is answered
    except tk.TclError:
        pass                             # not on the screen yet: still usable
    parent.wait_window(box.win)
    return box.result
