"""
The Back and Forward buttons and their keys, one home for both windows.

They only move through places (places.py); they are not Undo and Redo
(history.py), which change corrections. Different words, a different
place in the window (top left, not beside the corrections) and different
keys: Cmd+[ and Cmd+] on a Mac, Alt+Left and Alt+Right elsewhere.
"""

import sys
from tkinter import ttk

BACK = "Back"
FORWARD = "Forward"


def keys() -> tuple:
    """The key patterns for Back and Forward on this computer."""
    if sys.platform == "darwin":
        return "<Command-bracketleft>", "<Command-bracketright>"
    return "<Alt-Left>", "<Alt-Right>"


class NavButtons:
    def __init__(self, parent, back, forward):
        """Put the pair at the left of `parent`, a line after them.
        `back` and `forward` are called with no argument."""
        self._back, self._forward = back, forward
        self.back_button = ttk.Button(parent, text=BACK, command=back,
                                      state="disabled")
        self.back_button.pack(side="left")
        self.forward_button = ttk.Button(parent, text=FORWARD,
                                         command=forward, state="disabled")
        self.forward_button.pack(side="left", padx=(6, 0))
        ttk.Separator(parent, orient="vertical").pack(side="left", fill="y",
                                                      padx=10)

    def bind_keys(self, *widgets) -> None:
        """The keys, on each widget given (a window; and any widget in it
        that already answers the left and right keys itself)."""
        back_key, forward_key = keys()
        for widget in widgets:
            widget.bind(back_key, lambda _e: self._moved(self._back))
            widget.bind(forward_key, lambda _e: self._moved(self._forward))

    @staticmethod
    def _moved(move):
        move()
        return "break"

    def show(self, can_back, can_forward) -> None:
        """Grey a button when there is nowhere to go that way."""
        for button, can in ((self.back_button, can_back),
                            (self.forward_button, can_forward)):
            button.configure(state="normal" if can else "disabled")
