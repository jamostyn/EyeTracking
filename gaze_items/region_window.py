"""
The "Object in a region" box: set up which item is the region and which
the object, find both in every frame, and see where the object was in
the region. Two states in one window: Set up, then Result (the last
result is shown when the box opens again). The work is
region_pipeline.py's, run through the main window's job (its progress is
shown here too); what is shown is worked out in region.py, without a
window.
"""

import os
import tkinter as tk
from tkinter import ttk

from workspace_shared import use_part

from gaze_items import copying, region, region_pipeline, window_fit

tooltip = use_part("tooltip", "gaze_items")

BOX_SIZE = (760, 640)        # opening size, or the screen's if smaller
PLOT_SIZE = (520, 340)       # the plot's smallest size
BACKGROUND = "#17171c"       # as the viewer's picture
REGION_EDGE = "#d0d0d8"
LINE = "#6b6b75"
INSIDE = "#4e9af1"           # filled dot
OUTSIDE = "#f1a14e"          # hollow square
AXIS_TEXT = "#a0a0aa"
NAME_LONGEST = 60

TIPS = {
    "button": "Finds where one item sits inside another, frame by frame.",
    "region": "The surface positions are measured on.",
    "object": "The item whose center is located in every frame.",
    "known": "Positions in real units, with the camera's tilt undone.",
    "unknown": "Positions in pixels of the frame the region was "
               "outlined on.",
    "width": "Real length of the top edge.",
    "height": "Real length of the side edges.",
    "units": "Written beside every position in the results.",
    "layout": "The session's Experiment_Log.csv, or a screen_layout.json.",
    "find": "Follows both items through the whole video; replaces the "
            "earlier result.",
    "change": "Back to the set-up, filled in as last used.",
    "open": "The table with one row per frame, and the summary.",
}


def _read_only_text(parent, height):
    """A small read-only box whose text can be selected and copied."""
    box = tk.Text(parent, height=height, width=40, wrap="word",
                  relief="flat", background="#f4f4f4", foreground="#333")
    copying.copyable_text(box)
    window_fit.scroll.add(box)   # the wheel and trackpad scroll a long text
    return box


def _put(box, text):
    box.configure(state="normal")
    box.delete("1.0", "end")
    box.insert("1.0", text)
    box.configure(state="disabled")


class RegionBox:
    """`host`: the main window (window.Window), which owns the
    recording, the items, the screen layout and the job thread."""

    def __init__(self, parent, host):
        self.host = host
        self.win = tk.Toplevel(parent)
        self.win.transient(parent)
        self.win.title("Object in a region")
        self.win.bind("<Escape>", lambda _e: self.close())
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.status_var = tk.StringVar(value="")
        self._build_setup()
        self._build_result()
        last = None
        try:
            last = region_pipeline.load(host.work_folder())
        except region.RegionError as e:
            self.status_var.set(str(e))
        self._fill_setup(last.setup if last is not None else None)
        if last is not None:
            self.show_result(last)
        else:
            self.show_setup()
        self.busy(host._busy)
        window_fit.fit(self.win, BOX_SIZE)

    # --- set up ------------------------------------------------------------------
    def _build_setup(self):
        page = self.setup_page = ttk.Frame(self.win)
        bottom = ttk.Frame(page, padding=(12, 8))
        bottom.pack(fill="x", side="bottom")
        ttk.Button(bottom, text="Close", command=self.close).pack(side="left")
        self.find_button = ttk.Button(bottom, text="Find in every frame",
                                      command=self.find)
        self.find_button.pack(side="right")
        tooltip.add(self.find_button, TIPS["find"])
        self.progress = ttk.Progressbar(bottom, length=200)
        self.progress.pack(side="right", padx=10)
        self.reason = _read_only_text(page, 2)
        self.reason.pack(fill="x", side="bottom", padx=12)

        holder, form = window_fit.scrolled(page)
        holder.pack(fill="both", expand=True, padx=12, pady=(10, 0))
        form.columnconfigure(1, weight=1)
        self.region_var = tk.StringVar(value="")
        self.object_var = tk.StringVar(value="")
        label = ttk.Label(form, text="1. Region")
        label.grid(row=0, column=0, sticky="w", pady=3)
        tooltip.add(label, TIPS["region"])
        self.region_box = ttk.Combobox(form, textvariable=self.region_var,
                                       state="readonly", width=34)
        self.region_box.grid(row=0, column=1, sticky="we", pady=3)
        self.region_box.bind("<<ComboboxSelected>>",
                             lambda _e: self._region_chosen())
        label = ttk.Label(form, text="2. Object")
        label.grid(row=1, column=0, sticky="w", pady=3)
        tooltip.add(label, TIPS["object"])
        self.object_box = ttk.Combobox(form, textvariable=self.object_var,
                                       state="readonly", width=34)
        self.object_box.grid(row=1, column=1, sticky="we", pady=3)
        self.object_box.bind("<<ComboboxSelected>>",
                             lambda _e: self._check())
        ttk.Label(form, text="3. Region size").grid(row=2, column=0,
                                                    sticky="nw", pady=(8, 3))
        size = self.size_part = ttk.Frame(form)
        size.grid(row=2, column=1, sticky="we", pady=(8, 3))

        self.known_var = tk.BooleanVar(value=True)
        self.known = ttk.Radiobutton(size, text="I know its real size",
                                     value=True, variable=self.known_var,
                                     command=self._region_chosen)
        tooltip.add(self.known, TIPS["known"])
        self.unknown = ttk.Radiobutton(size, text="No real size",
                                       value=False, variable=self.known_var,
                                       command=self._region_chosen)
        tooltip.add(self.unknown, TIPS["unknown"])
        self.layout_var = tk.StringVar(value="")
        self.layout_line = ttk.Label(size, textvariable=self.layout_var,
                                     justify="left")
        window_fit.wrap_label(self.layout_line, minimum=260,
                              variable=self.layout_var)
        self.layout_button = ttk.Button(size, text="Choose screen layout…",
                                        command=self.choose_layout)
        tooltip.add(self.layout_button, TIPS["layout"])
        self.numbers = ttk.Frame(size)
        self.width_var = tk.StringVar(value="")
        self.height_var = tk.StringVar(value="")
        self.units_var = tk.StringVar(value="cm")
        for column, (text, var, tip) in enumerate((
                ("Width", self.width_var, "width"),
                ("Height", self.height_var, "height"))):
            label = ttk.Label(self.numbers, text=text)
            label.grid(row=0, column=2 * column, sticky="w",
                       padx=(0 if column == 0 else 10, 4))
            tooltip.add(label, TIPS[tip])
            entry = ttk.Entry(self.numbers, textvariable=var, width=8)
            entry.grid(row=0, column=2 * column + 1)
            var.trace_add("write", lambda *_a: self._check())
        label = ttk.Label(self.numbers, text="Units")
        label.grid(row=0, column=4, sticky="w", padx=(10, 4))
        tooltip.add(label, TIPS["units"])
        ttk.Combobox(self.numbers, textvariable=self.units_var, width=6,
                     values=region.UNIT_CHOICES).grid(row=0, column=5)
        self.note_var = tk.StringVar(value="")
        self.note = ttk.Label(size, textvariable=self.note_var,
                              foreground="#555", justify="left")
        window_fit.wrap_label(self.note, minimum=260, variable=self.note_var)

    def _fill_setup(self, setup):
        views = self.host.region_views()
        choices = region.region_choices(views)
        names = choices[:-1]
        self.region_box.configure(values=choices)
        self.object_box.configure(values=names)
        if setup is not None:
            self.region_var.set(region.SCREEN_CHOICE
                                if setup.kind == region.KIND_MARKERS
                                else setup.region or "")
            self.object_var.set(setup.object or "")
            self.known_var.set(setup.kind != region.KIND_OUTLINE)
            for var, value in ((self.width_var, setup.width),
                               (self.height_var, setup.height)):
                var.set("" if value is None else f"{value:g}")
            if setup.units:
                self.units_var.set(setup.units)
        else:
            if names and not self.region_var.get():
                self.region_var.set(names[0])
            if len(names) > 1 and not self.object_var.get():
                self.object_var.set(names[1])
        self._region_chosen()

    def _region_chosen(self):
        """Show the size part that fits the region chosen."""
        views = self.host.region_views()
        name = self.region_var.get()
        for child in self.size_part.winfo_children():
            child.pack_forget()
        view = region.first_whole(views, name)
        if name == region.SCREEN_CHOICE:
            self.layout_var.set(self.host.layout_text())
            self.layout_line.pack(anchor="w", fill="x")
            self.layout_button.pack(anchor="w", pady=4)
            self.numbers.pack(anchor="w", pady=4)
        elif view is not None and len(view.outline) == 4:
            self.known.pack(anchor="w")
            self.unknown.pack(anchor="w")
            if self.known_var.get():
                self.numbers.pack(anchor="w", pady=4)
        self.note_var.set(region.size_note(views, name,
                                           self.known_var.get()))
        self.note.pack(anchor="w", fill="x", pady=(2, 0))
        self._check()
        window_fit.refit(self.win)

    def setup(self) -> region.Setup:
        """What the set-up part says, as a region.Setup (not checked)."""
        name = self.region_var.get()
        views = self.host.region_views()
        view = region.first_whole(views, name)
        if name == region.SCREEN_CHOICE:
            kind = region.KIND_MARKERS
        elif (view is not None and len(view.outline) == 4
                and self.known_var.get()):
            kind = region.KIND_CORNERS
        else:
            kind = region.KIND_OUTLINE
        return region.Setup(None if kind == region.KIND_MARKERS else name,
                            self.object_var.get(), kind,
                            self.width_var.get(), self.height_var.get(),
                            self.units_var.get())

    def _check(self) -> str:
        """Grey Find out, saying why, until it can run."""
        why = region.blocked(self.host.region_views(), self.region_var.get(),
                             self.object_var.get(), self.host.layout_chosen())
        if not why:
            try:
                region.check(self.setup())
            except region.RegionError as e:
                why = str(e)
        if not why and self.host._busy:
            why = "Wait for the job running to finish."
        _put(self.reason, why or self.status_var.get())
        self.find_button.configure(state="disabled" if why else "normal")
        return why

    def choose_layout(self):
        self.host.choose_layout(parent=self.win)
        self._region_chosen()

    def find(self):
        if self._check():
            return
        try:
            self.host.start_region(self.setup())
        except region.RegionError as e:
            _put(self.reason, str(e))
            return
        self.status_var.set("Finding the region and the object…")
        _put(self.reason, self.status_var.get())

    # --- result ------------------------------------------------------------------
    def _build_result(self):
        page = self.result_page = ttk.Frame(self.win)
        bottom = ttk.Frame(page, padding=(12, 8))
        bottom.pack(fill="x", side="bottom")
        change = ttk.Button(bottom, text="Change set-up",
                            command=self.show_setup)
        change.pack(side="left")
        tooltip.add(change, TIPS["change"])
        ttk.Button(bottom, text="Close", command=self.close).pack(
            side="right")
        self.open_button = ttk.Button(bottom, text="Open results folder",
                                      command=self.open_results)
        self.open_button.pack(side="right", padx=6)
        tooltip.add(self.open_button, TIPS["open"])
        self.legend = _read_only_text(page, 3)
        self.legend.pack(fill="x", side="bottom", padx=12)
        _put(self.legend, region.LEGEND)
        self.summary = _read_only_text(page, 6)
        self.summary.pack(fill="x", side="top", padx=12, pady=(10, 4))
        self.plot = tk.Canvas(page, background=BACKGROUND,
                              width=PLOT_SIZE[0], height=PLOT_SIZE[1],
                              highlightthickness=0)
        self.plot.pack(fill="both", expand=True, padx=12, pady=4)
        self.plot.bind("<Configure>", lambda _e: self.draw())
        self.result = None

    def show_setup(self):
        self.result_page.pack_forget()
        self.setup_page.pack(fill="both", expand=True)
        if self.result is not None:
            self.status_var.set("Finding again replaces the earlier result.")
        self._fill_setup(self.result.setup if self.result is not None
                         else None)
        window_fit.refit(self.win)

    def show_result(self, run):
        """Show a finished run (region_pipeline.RegionRun)."""
        self.result = run
        self.status_var.set("")
        self.progress.configure(value=0)
        setup = run.setup
        named = (f"Object: {setup.object}. Region: "
                 f"{setup.region or region.MARKER_REGION}.")
        _put(self.summary, "\n".join([
            window_fit.shorten(named, NAME_LONGEST * 2),
            f"Positions in: {run.units}."
            + (f" Found on {run.when}." if run.when else ""),
            *region_pipeline.summary_lines(run.rows),
            region.POINT_NOTE]))
        self.setup_page.pack_forget()
        self.result_page.pack(fill="both", expand=True)
        self.draw()
        window_fit.refit(self.win)

    def show_failure(self, text):
        self.status_var.set(text)
        self.progress.configure(value=0)
        self.show_setup()
        _put(self.reason, text)

    def draw(self):
        """The region to scale and the object's path in it."""
        canvas = self.plot
        canvas.delete("all")
        if self.result is None:
            return
        width = max(canvas.winfo_width(), PLOT_SIZE[0])
        height = max(canvas.winfo_height(), PLOT_SIZE[1])
        runs = region.path_runs(self.result.rows)
        points = [(x, y) for run in runs for x, y, _in in run]
        scale = region.PlotScale(self.result.shape, points or
                                 self.result.shape, width, height)
        corners = [scale(p) for p in self.result.shape]
        canvas.create_polygon(*[v for c in corners for v in c],
                              outline=REGION_EDGE, fill="", width=2)
        for axis, (low, high) in enumerate(zip(scale.low, scale.high)):
            for value in region.ticks(low, high):
                if axis == 0:
                    x, _y = scale((value, scale.low[1]))
                    canvas.create_text(x, height - 14, text=f"{value:g}",
                                       fill=AXIS_TEXT)
                else:
                    _x, y = scale((scale.low[0], value))
                    canvas.create_text(20, y, text=f"{value:g}",
                                       fill=AXIS_TEXT)
        canvas.create_text(width / 2, height - 2, anchor="s",
                           text=f"x ({self.result.units})", fill=AXIS_TEXT)
        canvas.create_text(4, 4, anchor="nw",
                           text=f"y ({self.result.units}), down",
                           fill=AXIS_TEXT)
        for run in runs:
            line = []
            for x, y, _in in run:
                cx, cy = scale((x, y))
                if not line or abs(cx - line[-2]) + abs(cy - line[-1]) >= 1:
                    line += [cx, cy]
            if len(line) >= 4:
                canvas.create_line(*line, fill=LINE)
        for cx, cy, inside in region.marks(runs, scale):
            if inside:
                canvas.create_oval(cx - 3, cy - 3, cx + 3, cy + 3,
                                   fill=INSIDE, outline=INSIDE)
            else:
                canvas.create_rectangle(cx - 3, cy - 3, cx + 3, cy + 3,
                                        outline=OUTSIDE, fill="")
        if points:
            sx, sy = scale(points[0])
            canvas.create_oval(sx - 7, sy - 7, sx + 7, sy + 7,
                               outline="white", width=2)
            ex, ey = scale(points[-1])
            canvas.create_polygon(ex, ey - 8, ex - 7, ey + 6, ex + 7, ey + 6,
                                  outline="white", fill="", width=2)

    def open_results(self):
        if self.result is not None and os.path.isdir(self.result.out_dir):
            self.host.open_folder(self.result.out_dir)

    # --- the job ----------------------------------------------------------------------
    def busy(self, running):
        """The main window says a job started or ended."""
        self._check()

    def show_progress(self, done, total):
        self.progress.configure(maximum=max(total, 1), value=done)

    def close(self):
        self.win.destroy()

    def exists(self) -> bool:
        try:
            return bool(self.win.winfo_exists())
        except tk.TclError:
            return False
