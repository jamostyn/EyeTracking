"""Checks that a window, at its smallest size, hides and overlaps nothing, and that it comes to
rest. Used by test_window_fit.py on windows really on screen, on GitHub's machines only: a window
that was never shown is not laid out (GitHub, 2026-12-13: it reports 1x1).

Nothing here calls update(): it never comes back from a window whose parts keep setting each
other off. `settle` handles one event at a time and gives up after a while; `Events` counts what
happened to which widget, so a window that never rests names the widgets behind it.
"""

import collections
import platform
import sys
import textwrap
import threading
import time
import tkinter as tk
from tkinter import ttk

from gaze_items import window_fit

LAPTOP = (1280, 720)        # the smallest screen every window must fit
SETTLE_LIMIT_S = 5          # a window still changing after this long never comes to rest
QUIET_S = 4 * window_fit.REFIT_DELAY_MS / 1000      # no change for this long: the delayed measuring is done
DONT_WAIT = 2               # Tcl's TCL_DONT_WAIT: handle one waiting event, or return at once
RESIZE_STEP, RESIZE_STEPS = 37, 3       # an odd step, so that several widths are tried
LINE_CHARS, LINES_SHOWN = 170, 15       # what one test reports (findings; one can have more lines)
ASKS_CHARS = 24             # of a control's kind and text, where a row's controls are listed


def laptop_limit(_win=None):
    """What window_fit.screen_limit says on the smallest laptop (stands in for it in the tests,
    so every test machine, whatever its screen, checks the same thing)."""
    return tuple(side - margin for side, margin in zip(LAPTOP, window_fit.SCREEN_MARGIN))


class Events:
    """Counts the resize and redraw events of every widget under `root`. If `stop` is not called
    within `limit_s`, it prints the busiest ones, so they are in the log before the time limit
    of tests/__init__.py stops Python."""

    def __init__(self, root, limit_s):
        self.seen = collections.Counter()
        self.about = (f"{platform.system()}, Python {platform.python_version()}, "
                      f"Tk {root.tk.call('info', 'patchlevel')}")
        for event, said in (("<Configure>", "resized"), ("<Expose>", "redrawn")):
            root.bind_all(event, lambda e, said=said: self._count(said, e.widget), add="+")
        self._timer = threading.Timer(limit_s, lambda: print(
            "\n" + self.busiest() + "\n", file=sys.stderr, flush=True))
        self._timer.daemon = True
        self._timer.start()

    def _count(self, said, widget):
        self.seen[(said, str(widget))] += 1

    def stop(self):
        self._timer.cancel()

    def resizes(self) -> int:
        return sum(n for (said, _), n in self.seen.items() if said == "resized")

    def busiest(self, most=8) -> str:
        """The widgets with the most events. The heading is what build/failed_tests.py looks for."""
        rows = sorted(dict(self.seen).items(), key=lambda row: -row[1])[:most]
        return "\n".join([f"BUSIEST WIDGETS (events since the test began; {self.about}):"]
                         + [f"  {n} {said} {name}" for (said, name), n in rows])


def settle(win, events) -> bool:
    """Handle events until the window is on screen and nothing has changed size for a moment.
    False if that has not happened in SETTLE_LIMIT_S."""
    now = time.monotonic()
    end, seen, quiet_since = now + SETTLE_LIMIT_S, -1, now
    while now < end:
        worked = win.tk.dooneevent(DONT_WAIT)
        now = time.monotonic()
        if events.resizes() != seen or not win.winfo_viewable():
            seen, quiet_since = events.resizes(), now
        elif now - quiet_since >= QUIET_S:
            return True
        if not worked:
            time.sleep(0.005)
    return False


def size_of(win):
    return win.winfo_width(), win.winfo_height()


def to_smallest(win, events) -> bool:
    """Make the window its smallest size, as dragging its corner would. False: never rests."""
    for _ in range(4):          # narrower makes wrapped texts taller, so the smallest size can grow
        smallest = tuple(win.wm_minsize())
        win.geometry(f"{smallest[0]}x{smallest[1]}")
        if not settle(win, events):
            return False
        if tuple(win.wm_minsize()) == smallest:
            break
    return True


def _said(widget) -> str:
    """The widget's kind and its text, or its place when it has none."""
    try:
        text = str(widget.cget("text"))
    except tk.TclError:
        text = ""
    return f"{widget.winfo_class()} " + (f'"{text[:30]}"' if text
                                         else ".".join(str(widget).split(".")[-2:]))


def _text_width(label) -> int:
    """How wide the label's text is drawn: its longest line, or where it wraps."""
    font = label.cget("font")
    if not str(font):
        font = ttk.Style(label).lookup("TLabel", "font") or "TkDefaultFont"
    longest = max((int(label.tk.call("font", "measure", font, line))
                   for line in str(label.cget("text")).split("\n")), default=0)
    wrap = int(str(label.cget("wraplength")) or 0)
    return min(longest, wrap) if wrap > 0 else longest


def _asks(row) -> str:
    """What each control packed side by side in a too-narrow row asks for, its side gaps after a
    "+", as more lines of the finding: the exact numbers for making the row fit."""
    said = []
    for kid in row.winfo_children():
        if kid.winfo_manager() != "pack":
            continue
        packed = kid.pack_info()
        if packed["side"] not in ("left", "right"):
            continue
        gaps = packed["padx"]       # one number for each side, or a pair (Tk may give it as text)
        gaps = [int(g) for g in (gaps if isinstance(gaps, tuple) else str(gaps).split())]
        gaps = sum(gaps) * (2 if len(gaps) == 1 else 1)
        said.append(f"{_said(kid)[:ASKS_CHARS]} {kid.winfo_reqwidth()}+{gaps}")
    if not said:
        return ""
    return "\n" + textwrap.fill("asks: " + "; ".join(said), LINE_CHARS)


def problems(win) -> list:
    """What is hidden, cut off or overlapping in the window as it is now. What a scrolling area
    holds is measured against its content, not against the part in view: that may be taller."""
    found = []

    def look(parent):
        kids = [k for k in parent.winfo_children() if k.winfo_manager() in ("pack", "grid", "place")]
        boxes = []
        for kid in kids:
            x, y, w, h = kid.winfo_x(), kid.winfo_y(), kid.winfo_width(), kid.winfo_height()
            need = kid.winfo_reqwidth(), kid.winfo_reqheight()
            if not kid.winfo_ismapped():
                found.append(f"{_said(kid)} has no room and is not shown")
                continue
            if x < 0 or y < 0 or x + w > parent.winfo_width() or y + h > parent.winfo_height():
                found.append(f"{_said(kid)} sticks out of its parent")
            if w < need[0] or h < need[1]:
                found.append(f"{_said(kid)} is {w}x{h} but needs {need[0]}x{need[1]}"
                             + (_asks(kid) if w < need[0] else ""))
            if kid.winfo_class() == "TLabel":
                room = w - window_fit.side_padding(kid)
                if _text_width(kid) > room:
                    found.append(f"{_said(kid)}: text {_text_width(kid)} wide in {room}")
            boxes.append((kid, x, y, x + w, y + h))
        for i, (a, ax1, ay1, ax2, ay2) in enumerate(boxes):
            for b, bx1, by1, bx2, by2 in boxes[i + 1:]:
                if min(ax2, bx2) > max(ax1, bx1) and min(ay2, by2) > max(ay1, by1):
                    found.append(f"{_said(a)} overlaps {_said(b)}")
        for kid in kids:
            look(kid)
        if parent.winfo_class() == "Canvas":            # a scrolling area: its content
            for inner in parent.winfo_children():
                if inner.winfo_manager() != "canvas":
                    continue
                area = [float(v) for v in parent.tk.splitlist(parent.cget("scrollregion"))] or [0] * 4
                need = inner.winfo_reqwidth(), inner.winfo_reqheight()
                if parent.winfo_width() < need[0] or area[2] < need[0] or area[3] < need[1]:
                    found.append(f"{_said(parent)} {size_of(parent)} scrolls to {area[2:]}, "
                                 f"its content needs {need}")
                look(inner)

    look(win)
    return found


def check(win, events) -> list:
    """Everything wrong with a shown window: it is made its smallest size, looked over, and
    then resized a few times (each size must come to rest)."""
    def restless(when):
        return [f"never comes to rest {when}, {size_of(win)}, smallest {tuple(win.wm_minsize())}",
                *events.busiest().splitlines()]

    if not settle(win, events):
        return restless("when opened") if win.winfo_viewable() else ["was never shown"]
    limit, found = laptop_limit(), []
    if size_of(win)[0] > limit[0] or size_of(win)[1] > limit[1]:
        found.append(f"opens at {size_of(win)}, a small laptop has room for {limit}")
    if not to_smallest(win, events):
        return found + restless("at its smallest size")
    smallest, need = tuple(win.wm_minsize()), (win.winfo_reqwidth(), win.winfo_reqheight())
    if need[0] > limit[0] or need[1] > limit[1]:
        found.append(f"needs {need}, a small laptop has room for {limit}")
    if size_of(win) != smallest:
        found.append(f"is {size_of(win)}, its smallest size is {smallest}")
    found += problems(win)
    for i in (*range(1, RESIZE_STEPS + 1), *reversed(range(RESIZE_STEPS))):
        win.geometry("{}x{}".format(*(side + i * RESIZE_STEP for side in smallest)))
        if not settle(win, events):
            return found + restless("when resized")
    return found


def report(found, events) -> str:
    """The findings as one message: how many and on what, then one short line each
    (a row that is too narrow: more lines, what its controls ask for)."""
    lines = [f"{len(found)} findings ({events.about})"]
    lines += [line if len(line) <= LINE_CHARS else line[:LINE_CHARS - 3] + "..."
              for f in found[:LINES_SHOWN] for line in f.split("\n")]
    if len(found) > LINES_SHOWN:
        lines.append(f"... and {len(found) - LINES_SHOWN} more")
    return "\n".join(lines)
