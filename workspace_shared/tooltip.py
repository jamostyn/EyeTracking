"""Tooltips for Tk windows: the hover part.

tkinter is imported only when a tip is first shown. Placement and wording live in ``tooltip_place``
(no window needed to test them).

- ``add`` (a whole widget), ``add_canvas`` (Canvas items with a tag), ``add_text`` (a Text widget's
  tagged text), ``add_area`` (any part of a widget, e.g. Treeview rows): the tip shows after
  ``delay_ms()`` of hovering (``DELAY_MS``, or the app's own from ``set_delay``), beside the thing pointed at (never over it), on screen, wrapped at
  ``WRAP_PX``; it hides on leave, click or key press, and when a check every ``WATCH_MS`` finds the
  pointer off the widget (a Mac does not always report leaving). After a click or any key press it
  stays hidden until the pointer leaves the widget and comes back; it never shows while a key was
  pressed in the last ``KEY_QUIET_MS``, never for a text box that has the keyboard, and never over
  one (no room beside both: no tip). Text is a string or a function returning one
  (asked when the tip shows; "" shows nothing). On a Mac the tip is drawn inside the window (a
  separate window would pull a full-screen window out of full screen); elsewhere it is a
  small window of its own.
"""
from __future__ import annotations

import time

from .tooltip_place import (check_text, place, place_inside, pointer_left, screen_around,  # noqa: F401
                            takes_text, wrap_inside)                                     # (check_text: for an app's tests)

DELAY_MS = 2500         # default hover before a tip shows (0.5 s got in the way of clicking, so 2.5 s)
_delay_ms = None        # the app's own wait (set_delay), else DELAY_MS
WRAP_PX = 360           # tip text wraps at this width
WATCH_MS = 300          # a shown tip checks this often that the pointer is still over its widget
KEY_QUIET_MS = 2500     # no tip while a key was pressed this recently (typing)
BG, FG, BORDER = "#fffbe6", "#1a1a1a", "#8a8a8a"
FONT = ("Helvetica", 12)

def set_delay(ms):
    """The app's own hover wait in ms; None = the
    default ``DELAY_MS``. Call once at start-up; hovers already waiting keep their wait."""
    global _delay_ms
    _delay_ms = None if ms is None else max(0, int(ms))


def delay_ms():
    """The hover wait in use: the app's own (``set_delay``) or the default."""
    return DELAY_MS if _delay_ms is None else _delay_ms


# -- the window part -------------------------------------------------------------------------------

_TIPS = {}              # root path -> _Tip (one shown tip per window root)
_KEYS = {"count": 0, "at": None}    # key presses anywhere in the app: how many, and when the last was
_KEY_CMD = f"ws_tooltip_key_{id(_KEYS)}"   # one per copy of this module (an app may load two)


def _now():
    return time.monotonic()


def _key_pressed(*_args):
    """Any key press anywhere: every tip hides, and hovers stay quiet (``_Hover._blocked``).
    Called straight from Tk, so it must never raise (an error here would stop the window)."""
    _KEYS["count"] += 1
    _KEYS["at"] = _now()
    for tip in list(_TIPS.values()):
        try:
            tip.hide()
        except Exception:
            pass


def _watch_keys(widget):
    """Bind ``_key_pressed`` to every key press of the widget's Tk, once per Tk."""
    try:
        if widget.tk.call("info", "commands", _KEY_CMD):
            return
        widget.tk.createcommand(_KEY_CMD, _key_pressed)
        widget.tk.call("bind", "all", "<KeyPress>", "+" + _KEY_CMD)
    except Exception:           # a stand-in widget, or the window is being destroyed
        pass


def _quiet_left_ms():
    """How much longer a tip must wait because a key was pressed recently (0 = none)."""
    if _KEYS["at"] is None:
        return 0
    return max(0, int(KEY_QUIET_MS - (_now() - _KEYS["at"]) * 1000))


def _focused_text_box(widget):
    """The widget with the keyboard if it is a text box a person types in, else None."""
    try:
        focus = widget.focus_get()
        if focus is None or not takes_text(focus.winfo_class()) or not focus.winfo_viewable():
            return None
        try:
            if str(focus.cget("state")) == "disabled":
                return None
        except Exception:
            pass
        return focus
    except Exception:           # focus in a menu or another app
        return None


def _screen_box(widget):
    x, y = widget.winfo_rootx(), widget.winfo_rooty()
    return x, y, x + widget.winfo_width(), y + widget.winfo_height()


def _text_of(text):
    value = text() if callable(text) else text
    return value or ""


LABEL = dict(justify="left", font=FONT, bg=BG, fg=FG, padx=6, pady=3, bd=1, relief="solid",
             highlightthickness=0)
CHROME = 2 * (6 + 1)    # label padding plus border, left and right


def inside_window(windowing_system):
    """True where the tip is drawn inside the window instead of in a window of its own: on a Mac.

    A Mac full-screen window has a Space of its own; a new window opens on the desktop Space and
    the Mac switches there, out of full screen. Elsewhere a tip window can
    reach past the edge of a small window, so it stays one.
    """
    return windowing_system == "aqua"


class _Tip:
    """The one tip of a window root: made on first use, then shown, moved and hidden.

    Mac: a Label placed inside the root (``inside_window``). Elsewhere: a borderless Toplevel.
    ``widget`` is the thing that shows (the Label or the Toplevel).
    """

    def __init__(self, root):
        import tkinter as tk
        self.root = root
        self.inside = inside_window(root.tk.call("tk", "windowingsystem"))
        if self.inside:
            self.widget = self.label = tk.Label(root, **LABEL)
        else:
            self.widget = tk.Toplevel(root)
            self.widget.withdraw()
            self.widget.overrideredirect(True)
            try:
                self.widget.attributes("-topmost", True)
            except tk.TclError:
                pass
            self.label = tk.Label(self.widget, wraplength=WRAP_PX, **LABEL)
            self.label.pack()
        self.label.configure(highlightbackground=BORDER)
        self.owner = None
        self._watch_job = None

    def show(self, owner, text, box, pointer_x, avoid=()):
        """box, pointer_x and avoid (boxes the tip must not cover) in screen pixels. Shows nothing
        when no side has room."""
        shown = (self._show_inside if self.inside else self._show_window)(text, box, pointer_x, avoid)
        if shown:
            self.owner = owner
            self._watch_later(owner)
        else:
            self.hide()

    def _show_window(self, text, box, pointer_x, avoid):
        self.label.configure(text=text)
        self.widget.update_idletasks()
        size = (self.widget.winfo_reqwidth(), self.widget.winfo_reqheight())
        screen = screen_around(box, self.root.winfo_screenwidth(), self.root.winfo_screenheight())
        spot = place(size, box, screen, pointer_x, avoid=avoid)
        if spot is None:
            return False
        self.widget.geometry(f"+{int(spot[0])}+{int(spot[1])}")
        self.widget.deiconify()
        self.widget.lift()
        return True

    def _show_inside(self, text, box, pointer_x, avoid):
        """Drawn in the root's own pixels, above every widget."""
        rx, ry = self.root.winfo_rootx(), self.root.winfo_rooty()
        ww, wh = self.root.winfo_width(), self.root.winfo_height()
        self.label.configure(text=text, wraplength=wrap_inside(ww, WRAP_PX, CHROME))
        self.label.update_idletasks()
        size = (self.label.winfo_reqwidth(), self.label.winfo_reqheight())

        def local(b):
            return b[0] - rx, b[1] - ry, b[2] - rx, b[3] - ry
        spot = place_inside(size, local(box), (ww, wh), None if pointer_x is None else pointer_x - rx,
                            avoid=[local(b) for b in avoid])
        if spot is None:            # no room beside it: no tip (over the thing it would flicker)
            return False
        self.label.place(x=int(spot[0]), y=int(spot[1]))
        self.label.lift()
        return True

    def _watch_later(self, owner):
        self._stop_watch()
        self._watch_job = self.root.after(WATCH_MS, lambda: self._watch(owner))

    def _stop_watch(self):
        if self._watch_job is not None:
            try:
                self.root.after_cancel(self._watch_job)
            except Exception:
                pass
            self._watch_job = None

    def _watch(self, owner):
        """Hide the tip once the pointer is off its widget or the widget is gone or hidden.

        Tk on a Mac does not always say the pointer left (a widget hidden or swapped out under the
        pointer, a fast move out of the window, another app in front): the tip then stayed stuck
        open. This check catches what the leave event misses.
        """
        self._watch_job = None
        if owner is not self.owner:
            return
        if _pointer_off(getattr(owner, "widget", None), self.root):
            if hasattr(owner, "_left"):
                owner._left()       # also forgets what was hovered, so coming back shows the tip again
            self.hide(owner)
        else:
            self._watch_later(owner)

    def hide(self, owner=None):
        if owner is None or owner is self.owner:
            self.owner = None
            self._stop_watch()
            try:
                if self.inside:
                    self.label.place_forget()
                else:
                    self.widget.withdraw()
            except Exception:       # the window is being destroyed
                pass

    @property
    def shown(self):
        return self.owner is not None


def _pointer_off(widget, root):
    """True when the widget is gone, hidden, or not under the pointer (any doubt: True)."""
    try:
        if widget is None or not widget.winfo_exists() or not widget.winfo_viewable():
            return True
        x, y = widget.winfo_rootx(), widget.winfo_rooty()
        return pointer_left(root.winfo_pointerxy(), (x, y, x + widget.winfo_width(), y + widget.winfo_height()))
    except Exception:           # the window is being destroyed
        return True


def _tip_for(widget):
    root = widget.winfo_toplevel()
    tip = _TIPS.get(str(root))
    try:
        alive = tip is not None and tip.root is root and bool(tip.widget.winfo_exists())
    except Exception:           # left from a destroyed window of the same name
        alive = False
    if not alive:
        tip = _TIPS[str(root)] = _Tip(root)
        root.bind("<Destroy>", lambda e, key=str(root): _TIPS.pop(key, None) if e.widget is root else None, add="+")
    return tip


class _Hover:
    """One widget's hover: finds what is under the pointer, waits, shows; hides on leave, click, key.

    find(x, y) -> (key, text, box) or None, with x, y and box in the widget's own pixels. A new key
    under the pointer restarts the wait. After a click on the widget or a key press anywhere, no tip
    shows until the pointer leaves the widget and comes back (``armed`` = the key count when it came in).
    """

    def __init__(self, widget, find):
        self.widget, self.find = widget, find
        self.key = None
        self.job = None
        self.armed = None           # key count when the pointer came in; None = pointer not in
        self.clicked = False
        _watch_keys(widget)
        for seq, handler in (("<Enter>", self._moved), ("<Motion>", self._moved), ("<Leave>", self._left),
                             ("<ButtonPress>", self._clicked), ("<Destroy>", self._left)):
            widget.bind(seq, handler, add="+")

    def _cancel(self):
        if self.job is not None:
            try:
                self.widget.after_cancel(self.job)
            except Exception:
                pass
            self.job = None

    def _blocked(self):
        return self.clicked or self.armed != _KEYS["count"]

    def _moved(self, event):
        if self.armed is None:
            self.armed = _KEYS["count"]
        if self._blocked():
            return
        found = self.find(event.x, event.y)
        key = found[0] if found else None
        if key == self.key:
            return
        self._cancel()
        _tip_for(self.widget).hide(self)
        self.key = key
        if found:
            self.job = self.widget.after(delay_ms(), lambda: self._show(found, event.x_root))

    def _show(self, found, pointer_x):
        self.job = None
        if self._blocked():
            return
        wait = _quiet_left_ms()
        if wait > 0:                # typing just now: wait until the keys have been quiet long enough
            self.job = self.widget.after(wait, lambda: self._show(found, pointer_x))
            return
        key, text, (x0, y0, x1, y1) = found
        text = _text_of(text)
        if not text or _pointer_off(self.widget, self.widget.winfo_toplevel()):
            return                  # a missed leave during the wait: no brief flash of a tip
        typing = _focused_text_box(self.widget)
        if typing is self.widget:
            return                  # never a tip for the box being typed in
        avoid = () if typing is None else (_screen_box(typing),)
        rx, ry = self.widget.winfo_rootx(), self.widget.winfo_rooty()
        _tip_for(self.widget).show(self, text, (rx + x0, ry + y0, rx + x1, ry + y1), pointer_x, avoid)

    def _hide(self):
        self._cancel()
        try:
            tip = _TIPS.get(str(self.widget.winfo_toplevel()))
        except Exception:           # the widget is being destroyed
            return
        if tip is not None:
            tip.hide(self)

    def _left(self, _event=None):
        self.key = None
        self.armed, self.clicked = None, False
        self._hide()

    def _clicked(self, _event=None):
        self.clicked = True         # hidden until the pointer leaves the widget and comes back
        self._hide()


def add_area(widget, find):
    """Tips for parts of a widget: find(x, y) -> (key, text, box in widget pixels) or None."""
    return _Hover(widget, find)


def add(widget, text):
    """A tip for the whole widget. text: a string, or a function returning one ("" = no tip)."""
    return _Hover(widget, lambda x, y: (widget, text, (0, 0, widget.winfo_width(), widget.winfo_height())))


def add_canvas(canvas, tag, text):
    """A tip for the Canvas items carrying `tag` (the topmost such item under the pointer)."""
    tags = getattr(canvas, "_ws_tip_tags", None)
    if tags is None:
        tags = canvas._ws_tip_tags = {}

        def find(x, y):
            cx, cy = canvas.canvasx(x), canvas.canvasy(y)
            for item in reversed(canvas.find_overlapping(cx, cy, cx, cy)):
                for t in canvas.gettags(item):
                    if t in tags:
                        x0, y0, x1, y1 = canvas.bbox(item)
                        dx, dy = canvas.canvasx(0), canvas.canvasy(0)
                        return item, tags[t], (x0 - dx, y0 - dy, x1 - dx, y1 - dy)
            return None
        canvas._ws_tip_hover = _Hover(canvas, find)
    tags[tag] = text


def add_text(text_widget, tag, text):
    """A tip for a Text widget's text carrying `tag`; the tip keeps clear of the hovered line."""
    tags = getattr(text_widget, "_ws_tip_tags", None)
    if tags is None:
        tags = text_widget._ws_tip_tags = {}

        def find(x, y):
            index = text_widget.index(f"@{x},{y}")
            for t in text_widget.tag_names(index):
                if t in tags:
                    span = text_widget.tag_prevrange(t, index + "+1c")
                    line = text_widget.dlineinfo(index)
                    if line is None:
                        return None
                    lx, ly, lw, lh, _base = line
                    return (t, span[0] if span else index), tags[t], (lx, ly, lx + lw, ly + lh)
            return None
        text_widget._ws_tip_hover = _Hover(text_widget, find)
    tags[tag] = text
