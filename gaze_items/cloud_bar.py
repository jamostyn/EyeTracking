"""
The row of the results viewer for Pupil Cloud's answers (cloud.py). It
is there only when the recording has a `pupil_cloud` folder with one of
Pupil Cloud's files in it.

  Pupil Cloud:  [ ] Gaze   [ ] Areas   Pair areas…   Compare…   <note>

  Gaze        draws where Pupil Cloud puts the gaze on the picture, as a
              blue ring beside this program's red one
  Areas       says which of Pupil Cloud's areas of interest the eye is
              resting on in the frame on show, and draws a thin blue
              line under the paired item's row of the timeline wherever
              Pupil Cloud has a fixation on that area
  Pair areas… which area is which item (kept in the pupil_cloud folder)
  Compare…    every fixation of this run beside Pupil Cloud's answer:
              how many agree, a small table, and a csv file on request

The files are read the first time a box is ticked or a button pressed:
a gaze file is big. Only wires widgets; the reading and the comparing
are cloud.py's.
"""

import tkinter as tk
from tkinter import filedialog, messagebox, ttk

from gaze_items import cloud, copying, export, recording, window_fit

COLOUR = "#4aa3ff"              # Pupil Cloud's, on the timeline
RING_BGR = (255, 163, 74)       # ... and on the picture (blue, green, red)
NO_PAIR = "(no item)"
ROWS_HEIGHT = 300               # the pairing rows scroll beyond this height


class CloudBar:
    def __init__(self, parent, results, on_change=None):
        """`results`: the run on show. `on_change()` is called when what
        should be drawn has changed."""
        self.results = results
        self.rec = results.rec
        self.on_change = on_change
        self.kinds = cloud.kinds(self.rec.path)
        self.data = None                 # the cloud.Cloud, once read
        self._read = False
        self._points = None              # per frame, Pupil Cloud's gaze
        self._areas = None               # per frame, its areas
        self._timeline = None            # {area: [(start, end)]}
        self.pairs = {}                  # area -> item
        # Stood in for by the tests: each puts something on the screen.
        self.show_error = lambda text: messagebox.showerror(
            "Pupil Cloud", text, parent=self.frame)
        self.frame = ttk.Frame(parent, padding=(10, 0))
        ttk.Label(self.frame, text="Pupil Cloud:").pack(side="left")
        self.gaze_var = tk.BooleanVar(value=False)
        self.areas_var = tk.BooleanVar(value=False)
        self.gaze_box = ttk.Checkbutton(
            self.frame, text="Gaze", variable=self.gaze_var,
            command=self._ticked)
        self.gaze_box.pack(side="left", padx=(8, 0))
        self.areas_box = ttk.Checkbutton(
            self.frame, text="Areas", variable=self.areas_var,
            command=self._ticked)
        self.areas_box.pack(side="left", padx=(8, 0))
        self.pair_button = ttk.Button(self.frame, text="Pair areas…",
                                      command=self.pair_box)
        self.pair_button.pack(side="left", padx=(14, 0))
        self.compare_button = ttk.Button(self.frame, text="Compare…",
                                         command=self.compare_box)
        self.compare_button.pack(side="left", padx=(4, 0))
        self.said_var = tk.StringVar(value="")
        said = ttk.Label(self.frame, textvariable=self.said_var,
                         foreground="#2b6cb0", justify="left")
        said.pack(side="left", padx=(14, 0), fill="x", expand=True)
        window_fit.wrap_label(said, minimum=150, variable=self.said_var)
        self._enable()

    def available(self) -> bool:
        """Whether the recording has anything of Pupil Cloud's."""
        return bool(self.kinds & {"gaze", "aoi"})

    # --- reading -----------------------------------------------------------------
    def read(self) -> bool:
        """Read the files, once. False, with the reason shown, when they
        cannot be read."""
        if self._read:
            return self.data is not None
        self._read = True
        try:
            self.data = cloud.load(self.rec)
            if self.data is not None and self.data.has_aoi:
                self._timeline = cloud.timeline(self.rec, self.data)
                self._areas = cloud.frame_areas(self.rec, self.data)
                self.pairs = cloud.load_pairs(
                    self.rec.path, self.data.labels(), self.results.names)
            if self.data is not None and self.data.has_gaze:
                self._points = cloud.frame_points(self.rec, self.data)
        except (cloud.CloudError, recording.RecordingError) as e:
            self.data = None
            self.show_error(str(e))
        self._enable()
        return self.data is not None

    def _enable(self) -> None:
        """A box can be ticked only for what there is: before the files
        are read, a file of that kind; after, rows for this recording."""
        gaze = ("gaze" in self.kinds if not self._read
                else self.data is not None and self.data.has_gaze)
        areas = ("aoi" in self.kinds if not self._read
                 else self.data is not None and self.data.has_aoi)
        if not gaze:
            self.gaze_var.set(False)
        if not areas:
            self.areas_var.set(False)
        self.gaze_box.configure(state="normal" if gaze else "disabled")
        for widget in (self.areas_box, self.pair_button,
                       self.compare_button):
            widget.configure(state="normal" if areas else "disabled")

    def _ticked(self) -> None:
        self.read()
        if self.on_change is not None:
            self.on_change()

    # --- what the viewer draws -----------------------------------------------------
    def point(self, frame):
        """Pupil Cloud's gaze in a frame, or None (also when Gaze is not
        ticked)."""
        if not self.gaze_var.get() or self._points is None:
            return None
        return self._points[frame]

    def strips(self) -> list:
        """(item, start, end) in seconds for the timeline: Pupil Cloud's
        fixations on each area paired with an item. Empty when Areas is
        not ticked."""
        if not self.areas_var.get() or self._timeline is None:
            return []
        return [(self.pairs[label], start, end)
                for label, spans in self._timeline.items()
                if label in self.pairs for start, end in spans]

    def text(self, frame) -> str:
        """What to say about the frame on show."""
        said = list(self.data.notes) if self.data is not None else []
        if self.areas_var.get() and self._areas is not None:
            here = self._areas[frame]
            said.insert(0, "Pupil Cloud: on " + " + ".join(
                label + (f" (= {self.pairs[label]})"
                         if self.pairs.get(label, label) != label else "")
                for label in here) if here
                else "Pupil Cloud: on no area")
        return "   ".join(said)

    def show(self, frame) -> None:
        self.said_var.set(self.text(frame))

    # --- which area is which item ----------------------------------------------------
    def set_pairs(self, pairs) -> None:
        """Take, and keep, which area is which item."""
        labels = self.data.labels()
        self.pairs = {label: name for label, name in pairs.items()
                      if label in labels and name in self.results.names}
        try:
            cloud.save_pairs(self.rec.path, labels, self.pairs)
        except OSError as e:
            self.show_error(f"The pairs could not be kept: {e}")
        if self.on_change is not None:
            self.on_change()

    def pair_box(self):
        """The box that asks which item each area is; None when the
        files cannot be read."""
        if not self.read() or not self.data.has_aoi:
            return None
        box = tk.Toplevel(self.frame)
        box.transient(self.frame.winfo_toplevel())
        box.title("Pupil Cloud's areas and this run's items")
        chosen = {}

        def keep():
            self.set_pairs({label: var.get()
                            for label, var in chosen.items()})
            box.destroy()

        # Buttons first, at the bottom: they stay in view however many areas
        # there are; the rows above scroll.
        buttons = ttk.Frame(box, padding=12)
        buttons.pack(fill="x", side="bottom")
        ttk.Button(buttons, text="Keep", command=keep).pack(side="right")
        ttk.Button(buttons, text="Cancel",
                   command=box.destroy).pack(side="right", padx=6)
        ttk.Label(box, text="Which item is each of Pupil Cloud's areas?",
                  padding=(12, 10, 12, 4)).pack(anchor="w")
        holder, rows = window_fit.scrolled(box, max_height=ROWS_HEIGHT)
        holder.pack(fill="both", expand=True, padx=(12, 0))
        for n, label in enumerate(self.data.labels()):
            ttk.Label(rows, text=window_fit.shorten(label, 40)).grid(
                row=n, column=0, sticky="w", pady=2)
            chosen[label] = tk.StringVar(
                value=self.pairs.get(label, NO_PAIR))
            ttk.Combobox(rows, textvariable=chosen[label], state="readonly",
                         values=[NO_PAIR, *self.results.names],
                         width=24).grid(row=n, column=1, padx=(12, 0))
        window_fit.fit(box)
        box.chosen, box.keep = chosen, keep
        return box

    # --- the comparison --------------------------------------------------------------
    def comparison(self):
        """This run beside Pupil Cloud, or None with the reason shown."""
        if not self.read():
            return None
        try:
            return cloud.compare(self.rec, self.results.out_dir, self.data,
                                 self.pairs)
        except (export.ExportError, recording.RecordingError,
                cloud.CloudError) as e:
            self.show_error(str(e))
            return None

    def compare_box(self):
        """The box with the comparison in words; None when there is
        none."""
        result = self.comparison()
        if result is None:
            return None
        box = tk.Toplevel(self.frame)
        box.transient(self.frame.winfo_toplevel())
        box.title("This run beside Pupil Cloud")
        # Buttons first, at the bottom; the report above scrolls both ways.
        buttons = ttk.Frame(box, padding=12)
        buttons.pack(fill="x", side="bottom")
        holder = ttk.Frame(box)
        holder.pack(fill="both", expand=True, padx=12, pady=(12, 0))
        text = tk.Text(holder, width=78, height=10, font=("Courier", 12),
                       wrap="none")
        window_fit.add_bars(holder, text, horizontal=True)
        text.insert("1.0", cloud.report(result, self.pairs))
        copying.copyable_text(text)

        def save():
            path = filedialog.asksaveasfilename(
                parent=box, defaultextension=".csv",
                initialdir=self.results.out_dir,
                initialfile=export.default_name(self.rec.path,
                                                "pupil_cloud"),
                filetypes=[("CSV file", "*.csv")])
            if not path:
                return
            try:
                cloud.write(result, path)
            except cloud.CloudError as e:
                self.show_error(str(e))

        ttk.Button(buttons, text="Save every fixation as csv…",
                   command=save).pack(side="right")
        ttk.Button(buttons, text="Close",
                   command=box.destroy).pack(side="right", padx=6)
        window_fit.fit(box)
        box.text = text
        return box
