"""
The row of the main window that says how Track goes: the whole video in
one go, or a step at a time (stepwise.py).

  Track:  (o) Whole video  ( ) Step by step
          ◀ Step   Step 2 of 7 (1:00 to 2:00)   Step ▶
          Done: track the whole video

Step by step, Track follows only the step named; ◀ Step and Step ▶ move
to the one before or after. "Done" goes back to the whole video and
tracks it. The choice and the step are remembered per work folder.

Only wires widgets: the steps themselves are stepwise.py's.
"""

import tkinter as tk
from tkinter import ttk

from gaze_items import stepwise


class StepsBar:
    def __init__(self, parent, on_change=None, on_done=None):
        """`on_change(moved)` is called when the mode or the step changes
        (`moved`: the person went to another step); `on_done()` when
        "Done" is pressed, after the mode is back on the whole video."""
        self.on_change = on_change
        self.on_done = on_done
        self.steps = []                   # (first frame, one past the last)
        self.step = 0
        self.times = ()                   # each frame's seconds
        self.folder = None                # where the choice is remembered
        # A step's length, and the shortest a last step may be (seconds).
        self.seconds = stepwise.STEP_SECONDS
        self.least = stepwise.MIN_STEP_SECONDS
        self._ready = False
        self.frame = ttk.Frame(parent, padding=(10, 2))
        ttk.Label(self.frame, text="Track:").pack(side="left")
        self.mode = tk.StringVar(value=stepwise.WHOLE)
        self.radios = []
        for mode in stepwise.MODES:
            radio = ttk.Radiobutton(
                self.frame, text=mode, value=mode, variable=self.mode,
                command=lambda: self.choose(self.mode.get()))
            radio.pack(side="left", padx=(6, 0))
            self.radios.append(radio)
        self.back_button = ttk.Button(self.frame, text="◀ Step", width=7,
                                      command=lambda: self.go(-1))
        self.back_button.pack(side="left", padx=(16, 0))
        self.label_var = tk.StringVar(value="")
        ttk.Label(self.frame, textvariable=self.label_var,
                  width=30, anchor="center").pack(side="left", padx=4)
        self.next_button = ttk.Button(self.frame, text="Step ▶", width=7,
                                      command=lambda: self.go(1))
        self.next_button.pack(side="left")
        self.done_button = ttk.Button(
            self.frame, text="Done: track the whole video",
            command=self.done)
        self.done_button.pack(side="left", padx=(16, 0))
        self.enable(False)

    # --- what is open ----------------------------------------------------------
    def set_video(self, frame_times, folder) -> None:
        """Take up a video's steps and what `folder` remembers of them."""
        self.times, self.folder = frame_times, folder
        self.steps = stepwise.steps(frame_times, self.seconds, self.least)
        self.step, on = stepwise.load(folder, len(self.steps))
        self.mode.set(stepwise.STEPS if on and self.steps
                      else stepwise.WHOLE)
        self._show()

    def clear(self) -> None:
        """No video open."""
        self.times, self.folder, self.steps, self.step = (), None, [], 0
        self.mode.set(stepwise.WHOLE)
        self._show()

    # --- what Track should do ----------------------------------------------------
    def stepping(self) -> bool:
        return self.mode.get() == stepwise.STEPS and bool(self.steps)

    def only(self):
        """The frames Track should follow, (first, one past the last);
        None for the whole video."""
        return self.steps[self.step] if self.stepping() else None

    def text(self) -> str:
        """"Step 2 of 7 (1:00 to 2:00)", or "" for the whole video."""
        if not self.stepping():
            return ""
        return stepwise.label(self.steps, self.step, self.times)

    # --- the person's moves ------------------------------------------------------
    def choose(self, mode) -> None:
        """Track the whole video, or step by step."""
        self.mode.set(mode if mode in stepwise.MODES and self.steps
                      else stepwise.WHOLE)
        self._changed(moved=self.stepping())

    def go(self, delta) -> bool:
        """To the step `delta` on (1) or back (-1); False at either end."""
        to = self.step + delta
        if not self.stepping() or not 0 <= to < len(self.steps):
            return False
        self.step = to
        self._changed(moved=True)
        return True

    def done(self) -> None:
        """Enough steps looked at: back to the whole video, and track."""
        self.choose(stepwise.WHOLE)
        if self.on_done is not None:
            self.on_done()

    # --- showing -------------------------------------------------------------------
    def enable(self, ready) -> None:
        """`ready`: a video is open and nothing is running."""
        self._ready = bool(ready)
        self._show()

    def _changed(self, moved) -> None:
        if self.folder is not None:
            try:
                stepwise.save(self.folder, self.step, self.stepping())
            except OSError:
                pass                      # not remembered; still used
        self._show()
        if self.on_change is not None:
            self.on_change(moved)

    def _show(self) -> None:
        ready = self._ready and bool(self.steps)
        stepping = self.stepping()
        self.label_var.set(self.text())
        for radio in self.radios:
            radio.configure(state="normal" if ready else "disabled")
        for button, there in (
                (self.back_button, self.step > 0),
                (self.next_button, self.step < len(self.steps) - 1),
                (self.done_button, True)):
            button.configure(state="normal" if ready and stepping and there
                             else "disabled")
