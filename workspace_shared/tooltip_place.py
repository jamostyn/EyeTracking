"""Tooltip placement and wording, without a window (the pure half of ``tooltip``; no tkinter).

- ``place``: where a tip of a given size goes next to the thing pointed at: below it, else above,
  else to the right, else to the left; always on the screen; never over the thing pointed at, nor
  over any box in ``avoid`` (a text box the person is typing in). No side with room: None, no tip.
- ``place_inside`` / ``wrap_inside``: the same inside one window, for a tip drawn in the window
  itself (Mac: a window of its own would leave a full-screen window's Space).
- ``takes_text``: whether a widget class is one a person types into (a tip never covers it while it
  has the keyboard, and never shows for it then).
- ``screen_around``: the screen-sized area that holds the thing pointed at (a second monitor sits
  beside the first one; Tk reports only one screen's size).
- ``check_text``: what is wrong with a tooltip's wording (banned words, restating the label, too
  long), so an app's tests can fail on it.
"""
from __future__ import annotations

import re

GAP = 6                 # space between the tip and the thing pointed at
MAX_CHARS = 220         # longer than this is not "one line, at most two short sentences"

# -- placement ------------------------------------------------------------------------------


def _fits(x, y, w, h, screen):
    sx0, sy0, sx1, sy1 = screen
    return x >= sx0 and y >= sy0 and x + w <= sx1 and y + h <= sy1


def _clamp(v, lo, hi):
    return max(lo, min(v, hi))


def _overlaps(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def place(size, box, screen, pointer_x=None, gap=GAP, avoid=()):
    """(x, y) of the tip's top-left corner, in screen pixels, or None when no side has room.

    size: (w, h) of the tip; box: (x0, y0, x1, y1) of the thing pointed at; screen: (x0, y0, x1, y1);
    avoid: more boxes the tip must not cover (the text box being typed in).
    Below the box, starting at the pointer (or the box's left edge); else above; else right; else
    left. Along the free side the tip slides to stay on screen. Never over the box or an avoided
    box: a tip there hides what the person points at or types, so no room means no tip.
    """
    w, h = size
    bx0, by0, bx1, by1 = box
    sx0, sy0, sx1, sy1 = screen
    start = bx0 if pointer_x is None else pointer_x - 12
    x_free = _clamp(start, sx0, sx1 - w)                 # slide along a row above / below
    y_free = _clamp(by0, sy0, sy1 - h)                   # slide along a column left / right
    keep_clear = (box,) + tuple(avoid)
    for x, y in ((x_free, by1 + gap), (x_free, by0 - gap - h),
                 (bx1 + gap, y_free), (bx0 - gap - w, y_free)):
        tip = (x, y, x + w, y + h)
        if _fits(x, y, w, h, screen) and not any(_overlaps(tip, b) for b in keep_clear):
            return x, y
    return None


def place_inside(size, box, window_size, pointer_x=None, gap=GAP, avoid=()):
    """(x, y) of a tip drawn inside a window, in the window's own pixels (box, pointer_x and avoid
    too), or None when no side has room.

    The same rules as ``place``, with the window as the screen: beside the box and always inside the
    window (a Mac full-screen window). Never over the box: a tip drawn there takes the pointer
    off the box, which hides it, and it would flicker; so no room means no tip.
    """
    w, h = window_size
    return place(size, box, (0, 0, w, h), pointer_x, gap, avoid)


def wrap_inside(window_width, wrap, chrome, gap=GAP, least=40):
    """Wrap width for a tip drawn inside a window: ``wrap``, or narrower so the whole tip (text plus
    ``chrome``, its padding and border) fits the window with ``gap`` on both sides."""
    return max(least, min(wrap, window_width - chrome - 2 * gap))


TEXT_CLASSES = frozenset({"Entry", "TEntry", "Text", "Spinbox", "TSpinbox", "TCombobox"})


def takes_text(widget_class):
    """True for the Tk widget classes a person types into (``winfo_class()`` names)."""
    return widget_class in TEXT_CLASSES


def screen_around(box, screen_w, screen_h):
    """The screen-sized area holding the box's centre (screens side by side, same size)."""
    cx, cy = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
    x0, y0 = (cx // screen_w) * screen_w, (cy // screen_h) * screen_h
    return x0, y0, x0 + screen_w, y0 + screen_h


def pointer_left(pointer, box):
    """True when the screen point is outside the box (x0, y0, x1, y1; x1 and y1 just outside it)."""
    x, y = pointer
    return not (box[0] <= x < box[2] and box[1] <= y < box[3])


# -- wording (pure) --------------------------------------------------------------------------------

BANNED = (
    r"\bthis (button|field|setting|box|option)\b", r"\ballows? you\b", r"\bhelps? you\b", r"\beasily\b",
    r"\bseamless(ly)?\b", r"\bpowerful\b", r"\brobust\b", r"\bleverag", r"\bensures?\b", r"\bvarious\b",
    r"\boptions\b", r"\bfunctionality\b", r"\bmay\b", r"\bcan help\b", r"\bmight\b", r"!",
)
_STOP = {"a", "an", "the", "of", "to", "and", "or", "it", "its", "is", "this", "for", "in", "on", "s"}


def _stem(word):
    """'saves', 'saved', 'saving' -> 'sav': enough to see a label said again."""
    for suffix in ("ing", "ed", "s"):
        if word.endswith(suffix) and len(word) - len(suffix) >= 3:
            word = word[:-len(suffix)]
            break
    return word.rstrip("e") or word


def _words(text):
    return {_stem(w) for w in re.findall(r"[a-z0-9]+", text.lower()) if w not in _STOP}


def check_text(label, text):
    """Problems with one tooltip's wording, as plain sentences; [] = fine."""
    problems = []
    for pattern in BANNED:
        found = re.search(pattern, text, re.IGNORECASE)
        if found:
            problems.append(f"banned wording {found.group(0)!r}")
    if not text.strip():
        problems.append("empty")
    elif _words(text) <= _words(label):
        problems.append("only repeats its label")
    if len(text) > MAX_CHARS:
        problems.append(f"{len(text)} characters (at most {MAX_CHARS})")
    return problems
