"""Window sizes measured from what is inside the window (one home for every window).

A window can never be made so small that a control is hidden, cut off or overlapped:
- ``fit(win, size)`` sets the window's smallest size from its content (what the content asks
  for), never larger than the screen, and says what size to open at (never larger than the
  screen). After content changes, ``refit`` measures again.
- ``wrap_label`` lets a label of any length wrap to the room it has instead of pushing the
  window wider (and measures again when its text changes). It asks for its ``minimum`` width.
- ``scrolled`` is a frame whose content scrolls up and down; ``add_bars`` gives a table,
  list or text box its scrollbars. Both ask for very little room, so what sits around them
  (the buttons) decides the smallest size and stays in view.
- ``shorten`` cuts one very long name for display (the full name is kept by the caller).
The same idea, with the same names, is in Tutoring Software (``window_fit.py``); each project
keeps its own copy (nothing in ``shared/`` yet, see KNOWLEDGE.md).
"""

from __future__ import annotations

import math
import tkinter as tk
from tkinter import ttk

SCREEN_MARGIN = (40, 100)   # room kept for the taskbar / Dock, menu bar and window frame
REFIT_DELAY_MS = 30
TEXT_LONGEST = 300          # a wrapped text longer than this is cut for display
SCROLL_VIEW_HEIGHT = 60     # how tall a scrolling part asks to be (it grows when there is room)


def screen_limit(win: tk.Misc) -> tuple[int, int]:
    """The largest size a window may ask for on this screen."""
    return (max(200, win.winfo_screenwidth() - SCREEN_MARGIN[0]),
            max(200, win.winfo_screenheight() - SCREEN_MARGIN[1]))


def smallest_size(win: tk.Misc) -> tuple[int, int]:
    """What the window's content needs, capped to the screen."""
    win.update_idletasks()
    areas = getattr(win, "_scrolling_areas", ())
    for measure in areas:       # each asks for its content's size as it is now
        measure()
    if areas:
        win.update_idletasks()
    max_w, max_h = screen_limit(win)
    return min(win.winfo_reqwidth(), max_w), min(win.winfo_reqheight(), max_h)


def fit(win: tk.Wm, size: tuple[int, int] | None = None) -> tuple[int, int]:
    """Set the smallest size from the content; returns the size the window has or would open
    at. ``size`` (optional) is the wanted opening size, raised to the smallest size and
    capped to the screen. After content changes, call ``refit``."""
    w, h = smallest_size(win)
    win.minsize(w, h)
    win._fit_size = (w, h)          # also marks the window as built, for ``refit``
    max_w, max_h = screen_limit(win)
    want = size or (w, h)
    opening = (min(max(want[0], w), max_w), min(max(want[1], h), max_h))
    win.geometry(f"{opening[0]}x{opening[1]}")
    return opening


def refit(win: tk.Misc) -> None:
    """Measure again after content changed (a longer status, a rebuilt list, a pane shown or
    hidden). If the window is now smaller than its content needs, it grows. Many calls in a
    row measure once."""
    if getattr(win, "_refit_pending", None) or getattr(win, "_fit_size", None) is None:
        return          # already waiting to measure, or the window is not built yet

    def run():
        win._refit_pending = None
        try:
            w, h = smallest_size(win)
            win.minsize(w, h)
            win._fit_size = (w, h)
            if win.winfo_width() > 1 and (win.winfo_width() < w or win.winfo_height() < h):
                win.geometry(f"{max(win.winfo_width(), w)}x{max(win.winfo_height(), h)}")
        except tk.TclError:         # the window was closed meanwhile
            pass

    try:
        win._refit_pending = win.after(REFIT_DELAY_MS, run)
    except tk.TclError:
        pass


def side_padding(label) -> int:
    """The pixels of a ttk label's own padding, left and right together: the text gets the
    label's width less this."""
    given = label.cget("padding")
    parts = [int(label.winfo_fpixels(str(p))) for p in
             (given if isinstance(given, (tuple, list)) else str(given).split())]
    if not parts:
        return 0
    return parts[0] + parts[2 if len(parts) > 2 else 0]     # left, top, right, bottom


def digit_width(label) -> int:
    """The width of a "0" in this ttk label's font: the unit of its ``width`` option."""
    font = label.cget("font")
    if not str(font):
        font = ttk.Style(label).lookup(label.winfo_class(), "font") or "TkDefaultFont"
    return max(1, int(label.tk.call("font", "measure", font, "0")))


def wrap_label(label, minimum: int = 120, variable: tk.Variable | None = None,
               longest: int = TEXT_LONGEST) -> None:
    """Let this label wrap to the width it is given. It asks for room for ``minimum`` pixels
    of text and no more, so a long text never makes the window wider; it gets taller instead
    (put the label where it can stretch sideways: ``fill="x"`` or ``sticky="we"``).
    ``variable``: the text to show; the window is measured again when it changes. A text over
    ``longest`` characters is cut for display (``variable`` keeps it whole): one that could
    grow without limit would need a window taller than the screen."""
    label.configure(width=math.ceil(minimum / digit_width(label)))
    padding = side_padding(label)

    def adjust(event):
        want = max(minimum, event.width - padding)
        if int(str(label.cget("wraplength")) or 0) != want:
            label.configure(wraplength=want)
            refit(label.winfo_toplevel())

    label.bind("<Configure>", adjust, add="+")
    if variable is None:
        return
    shown = label._shown_text = tk.StringVar(label, shorten(variable.get(), longest))
    label.configure(textvariable=shown)

    def changed(*_):            # the viewer sets its texts at every frame, mostly the same
        text = shorten(variable.get(), longest)
        if text != shown.get():
            shown.set(text)
            refit(label.winfo_toplevel())

    variable.trace_add("write", changed)


def shorten(text: str, longest: int) -> str:
    """``text`` cut to ``longest`` characters, with "…" where it was cut."""
    return text if len(text) <= longest else text[:max(longest - 1, 1)].rstrip() + "…"


def add_bars(frame: tk.Misc, widget, horizontal: bool = False) -> None:
    """Put ``widget`` (a Treeview, Listbox or Text made with ``frame`` as its parent) and its
    scrollbars in ``frame`` (with ``grid``). The caller packs ``frame``."""
    widget.grid(row=0, column=0, sticky="nsew")
    frame.rowconfigure(0, weight=1)
    frame.columnconfigure(0, weight=1)
    bar = ttk.Scrollbar(frame, orient="vertical", command=widget.yview)
    bar.grid(row=0, column=1, sticky="ns")
    widget.configure(yscrollcommand=bar.set)
    if horizontal:
        across = ttk.Scrollbar(frame, orient="horizontal", command=widget.xview)
        across.grid(row=1, column=0, sticky="ew")
        widget.configure(xscrollcommand=across.set)


def scrolled(parent: tk.Misc, max_height: int | None = None):
    """A frame whose content scrolls up and down. Returns ``(outer, inner)``: pack ``outer``,
    put the content in ``inner``. It asks for the content's width and, in height, only
    ``SCROLL_VIEW_HEIGHT`` (or, with ``max_height``, the content's height up to that), so it
    never forces the window tall; it fills any room the window has, and scrolls when short.
    When content is added or taken away after the window is built, call ``refit``: the content
    has a set height here, so it sends no event of its own when it needs more."""
    outer = ttk.Frame(parent)
    canvas = tk.Canvas(outer, highlightthickness=0, borderwidth=0, width=1,
                       height=SCROLL_VIEW_HEIGHT)
    bar = ttk.Scrollbar(outer, orient="vertical", command=canvas.yview)
    canvas.configure(yscrollcommand=bar.set)
    bar.pack(side="right", fill="y")
    canvas.pack(side="left", fill="both", expand=True)
    inner = ttk.Frame(canvas)
    window_id = canvas.create_window(0, 0, window=inner, anchor="nw")
    # What was last set: what the canvas asks for, and what the content is stretched to. The
    # same value is never set twice, so an event these two handlers cause ends with them.
    last = {"asked": None, "stretched": None}

    def place(_event=None):
        size = (max(canvas.winfo_width(), inner.winfo_reqwidth()),
                max(canvas.winfo_height(), inner.winfo_reqheight()))
        if size != last["stretched"]:
            last["stretched"] = size
            canvas.itemconfigure(window_id, width=size[0], height=size[1])
            canvas.configure(scrollregion=(0, 0, size[0], size[1]))

    def measure() -> bool:
        """Ask for what the content needs now; whether that changed."""
        need_w, need_h = inner.winfo_reqwidth(), inner.winfo_reqheight()
        want = (need_w, SCROLL_VIEW_HEIGHT if max_height is None
                else min(need_h, max_height))
        changed = want != last["asked"]
        if changed:
            last["asked"] = want
            canvas.configure(width=want[0], height=want[1])
        place()
        return changed

    def content_resized(_event):
        if measure():
            refit(canvas.winfo_toplevel())

    def wheel(event):
        step = -1 if (event.delta > 0 or getattr(event, "num", 0) == 4) else 1
        canvas.yview_scroll(step, "units")

    win = outer.winfo_toplevel()
    win._scrolling_areas = [*getattr(win, "_scrolling_areas", ()), measure]
    inner.bind("<Configure>", content_resized)
    canvas.bind("<Configure>", place)
    for widget in (canvas, inner):
        widget.bind("<MouseWheel>", wheel)
        widget.bind("<Button-4>", wheel)
        widget.bind("<Button-5>", wheel)
    outer.canvas, outer.inner = canvas, inner
    return outer, inner
