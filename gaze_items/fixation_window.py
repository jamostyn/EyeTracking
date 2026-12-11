"""
The fixation screen's window: full screen, the run's picture
(fixation.picture) with one dot at a time. Escape abandons it.

The run is saved as soon as the screen comes up, so even one that is
abandoned or interrupted can be linked to a recording of it, and saved
again at the end with the times each dot came on.

The run is made for the size the window really has once it fills the
screen (`_settle` waits for that: going full screen takes a moment, and
on some screens the window ends up smaller than the screen), so the
markers sit at the window's own edges.

What is on show is decided by `tick`, from the time since the screen
came up; the window only calls it again and again. `show=False` builds
the window without putting it on the screen (for the tests).
"""

import time
import tkinter as tk

import cv2
from PIL import Image, ImageTk

from gaze_items import fixation

TICK_MS = 15
SETTLE_MS = 250            # between looks at the window's size
MAX_WAIT_MS = 3000         # after which it is used as it is


class FixationWindow:
    def __init__(self, parent, on_done=None, folder=None, clock=time.time,
                 show=True, size=None, new_run=fixation.new_run):
        """`on_done(run, finished, problem)` is called once: when the
        last dot has gone, when Escape is pressed, or (run None, with
        what went wrong) when the screen could not be shown. `size()`
        gives the window's size and `new_run(width, height)` the run to
        show; both can be stood in for."""
        self.run = None
        self._new_run = new_run
        self._size = size or (lambda: (self.win.winfo_width(),
                                       self.win.winfo_height()))
        self._last_size, self._waited = None, 0
        self.folder = folder
        self.on_done = on_done
        self.clock = clock
        self.started = None              # the clock when the screen came up
        self.showing = "nothing yet"     # the dot on show; None: markers only
        self.shown = []                  # the clock when each dot came on
        self.closed = False
        self._photo = None
        self.win = tk.Toplevel(parent)
        self.win.title("Fixation screen")
        self.win.configure(background="black", cursor="none")
        self.label = tk.Label(self.win, borderwidth=0, highlightthickness=0,
                              background="black")
        self.label.pack(fill="both", expand=True)
        self.win.bind("<Escape>", lambda e: self.abandon())
        self.win.protocol("WM_DELETE_WINDOW", self.abandon)
        if show:
            self.win.attributes("-fullscreen", True)
            self.win.focus_force()
        else:
            self.win.withdraw()

    def start(self) -> None:
        """Begin once the window has taken its full-screen size."""
        self.win.after(SETTLE_MS, self._settle)

    def _settle(self) -> None:
        size = tuple(self._size())
        if size == self._last_size or self._waited >= MAX_WAIT_MS:
            self.begin(size)
            return
        self._last_size, self._waited = size, self._waited + SETTLE_MS
        self.win.after(SETTLE_MS, self._settle)

    def begin(self, size) -> None:
        """Make a run for a window of this size, save it and put the
        markers up; the dots follow."""
        try:
            self.run = self._new_run(*size)
            fixation.save(self.run, self.folder)
        except fixation.FixationError as e:
            self.closed = True
            self.win.destroy()
            if self.on_done is not None:
                self.on_done(None, False, str(e))
            return
        self.started = self.clock()
        self.tick()

    def tick(self) -> None:
        """Show what the time calls for; finish after the last dot."""
        if self.closed:
            return
        since = self.clock() - self.started
        if since >= fixation.total_seconds(self.run):
            self._finish(True)
            return
        dot = fixation.dot_at(self.run, since)
        if dot != self.showing:
            self.showing = dot
            if dot is not None:
                self.shown.append(self.clock())
            self._draw(dot)
        self.win.after(TICK_MS, self.tick)

    def _draw(self, dot) -> None:
        self._photo = ImageTk.PhotoImage(
            Image.fromarray(cv2.cvtColor(fixation.picture(self.run, dot),
                                         cv2.COLOR_BGR2RGB)),
            master=self.win)
        self.label.configure(image=self._photo)

    def abandon(self) -> None:
        if self.closed:
            return
        if self.run is None:               # Escape before anything showed
            self.closed = True
            self.win.destroy()
            if self.on_done is not None:
                self.on_done(None, False, "")
            return
        self._finish(False)

    def _finish(self, finished) -> None:
        self.closed = True
        self.run = self.run._replace(shown=list(self.shown),
                                     finished=finished)
        problem = ""
        try:
            fixation.save(self.run, self.folder)
        except fixation.FixationError as e:
            problem = str(e)
        self.win.destroy()
        if self.on_done is not None:
            self.on_done(self.run, finished, problem)
