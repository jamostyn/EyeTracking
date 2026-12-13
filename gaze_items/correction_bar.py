"""
The row of the results viewer for the gaze correction (calibrate.py)
and the fixation screen it came from. It is there only when the run's
gaze was corrected, or the video was seen to show a fixation screen.

  Gaze corrected: shifted by (-24.0, +10.4) picture pixels …
                              [ ] Original gaze     Fixation screen: dot 3 of 10

  Original gaze   draws the glasses' own gaze as an orange ring beside
                  the corrected red one (greyed out when the run
                  corrected nothing: the red ring is then the glasses'
                  own)
  the picture     while the fixation screen is in view its edge is
                  outlined in light blue and named, and the dot on show
                  is ringed; the row says which dot. This is what the
                  program detected (fixation_seen.py), drawn whether or
                  not a correction came of it

Only wires widgets and draws; the correction is calibrate.py's and the
gaze the run's own files' (results.py).
"""

import tkinter as tk
from tkinter import ttk

import cv2
import numpy as np

from gaze_items import calibrate, fixation_seen, window_fit

ORIGINAL_BGR = (0, 140, 255)     # the glasses' own gaze (blue, green, red)
SCREEN_BGR = (255, 200, 60)      # the fixation screen's edge and dot
SCREEN_LABEL = "Fixation screen"


class CorrectionBar:
    def __init__(self, parent, results, on_change=None):
        """`results`: the run on show. `on_change()` is called when what
        should be drawn has changed."""
        self.results = results
        self.on_change = on_change
        path = results.rec.path
        self.seen = fixation_seen.read(fixation_seen.path_for(path))
        self.frame = ttk.Frame(parent, padding=(10, 0))
        self.text = calibrate.short(
            calibrate.load(calibrate.path_for(path)), self.corrected())
        said = ttk.Label(self.frame, text=self.text, justify="left",
                         foreground="#1f7a74")
        said.pack(side="left", fill="x", expand=True)
        window_fit.wrap_label(said, minimum=150)
        self.original_var = tk.BooleanVar(value=False)
        self.original_box = ttk.Checkbutton(
            self.frame, text="Original gaze", variable=self.original_var,
            command=self._ticked,
            state="normal" if self.corrected() else "disabled")
        self.original_box.pack(side="left", padx=(14, 0))
        self.seen_var = tk.StringVar(value="")
        # Wide enough for its longest text, so it never changes the bar's size.
        ttk.Label(self.frame, textvariable=self.seen_var, width=34,
                  foreground="#2b6cb0").pack(side="left", padx=(14, 0))

    def corrected(self) -> bool:
        """Whether the run on show wrote corrected gaze (and so kept the
        glasses' own beside it)."""
        return self.results.raw_points is not None

    def available(self) -> bool:
        return self.corrected() or bool(self.seen)

    def _ticked(self) -> None:
        if self.on_change is not None:
            self.on_change()

    # --- what the viewer draws -----------------------------------------------------
    def original(self, frame):
        """The glasses' own gaze in a frame, when it is to be drawn."""
        if not (self.corrected() and self.original_var.get()):
            return None
        return self.results.raw_points[frame]

    def draw(self, picture, frame) -> None:
        """Draw on a frame's picture, in place: the fixation screen as
        it was detected there, and the original gaze when asked for."""
        seen = self.seen.get(frame)
        if seen is not None:
            edge = np.int32(np.round(seen.corners))
            cv2.polylines(picture, [edge], True, SCREEN_BGR, 5)
            # Named just above its top left corner (inside it, when
            # that would be off the picture's top).
            x, y = (int(v) for v in edge[np.argmin(edge.sum(axis=1))])
            cv2.putText(picture, SCREEN_LABEL,
                        (x, y - 16 if y > 44 else y + 34),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.9, SCREEN_BGR, 2,
                        cv2.LINE_AA)
            if seen.place is not None:
                cv2.circle(picture, (int(round(seen.place[0])),
                                     int(round(seen.place[1]))), 14,
                           SCREEN_BGR, 3)
        point = self.original(frame)
        if point is not None:
            cv2.circle(picture, (int(round(point[0])), int(round(point[1]))),
                       22, ORIGINAL_BGR, 4)

    def show(self, frame) -> None:
        """Say what is detected in the frame on show."""
        seen = self.seen.get(frame)
        if seen is None:
            self.seen_var.set("")
        elif seen.dot is None:
            self.seen_var.set(f"{SCREEN_LABEL} in view")
        else:
            self.seen_var.set(f"{SCREEN_LABEL} in view: dot {seen.dot + 1}")
