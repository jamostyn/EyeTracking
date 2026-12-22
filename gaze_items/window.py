"""
The window: open a recording, mark the items on a frame, run the tracking.

  1. Open recording...   the folder exported from the Neon Companion app.
     Or Scan inbox, which moves what was dropped in the Inbox into
     Recordings, and Recordings..., which lists them (catalog.py).
  2. Find items.         looks through the video for everyday objects
                         and lists them (discover.py). Remove what is not
                         wanted; Rename fixes a wrong name, and giving two
                         entries the SAME name makes them one item.
     Or, for anything it does not know: move the slider to a frame that
     shows the thing clearly and CLICK ROUND ITS EDGE, dot by dot; a
     click on the first dot closes the shape, and it is named. (Dragging
     instead makes a plain box. Right-click takes the last dot back;
     Escape abandons the shape.)
  2b. Add this angle.    on a frame that shows the items from another
                         side: every item that can be found there gets
                         that frame as one more view of it (angles.py).
                         As many frames as wanted; tracking uses them all.
  The strip under the slider has a tick for every frame that holds a
  view (yellow: an item's first; teal: an angle). Click a tick, or use
  the Angle buttons beside it, to go there. On such a frame the outlines
  have a handle at each corner: drag one to adjust the outline. Nothing
  can be dragged or drawn off the picture (onscreen.py).
  Violet half-ticks on the strip are SUGGESTED frames (motion.py): the
  head had turned somewhere new and settled, by the glasses' movement
  data, and no frame near that holds a view yet. ◀ Suggested and
  Suggested ▶ go through them.
  The list is in the order of the frames. "Partial on/off" marks the
  selected view as showing only part of its item (one half off the
  picture, say): such a view is used only where no whole view of the
  item is recognised (items.py).
  3. Track.              follows every item through the whole video and
                         writes the results beside the recording
                         (gaze_items_output), then shows the summary.
                         With no item listed it finds none by itself: the
                         run then has the gaze, the blinks and the gaze
                         correction only.
     At the right of the tracking-instance row, "While tracking, use":
     how much of the computer a job
     may take (all cores, half, one). Every job the window starts runs
     at low priority whatever is chosen, so the computer can still be
     used meanwhile (cpu.py).
     Above the Track button: Whole video, or Step by step (steps_bar.py,
     stepwise.py). Step by step, Track follows one step of about a
     minute and opens the results at that step; correct what is wrong,
     Track again, and Step ▶ when it is right. "Done" tracks the whole
     video. While any run goes, the line beside the bar says how far it
     has got and roughly how long is left.
     Batch… (same row) tracks several recordings in one go for chosen
     saved items, each in a tracking instance of its own called "Batch"
     (batch.py, batch_window.py).
  4. View results.       the video with the outlines and gaze drawn on,
                         the looks, the per-item totals and a timeline
                         (viewer.py). Works for any recording that has
                         been tracked, now or earlier.
  History…               every run made here: the views each had and
                         what it found, with a chart (runs_window.py).

There are two MODES, chosen at the top:
  Objects              the steps above: things in the scene.
  Screen with markers  a screen showing AprilTag markers: Choose screen
                       layout (where the markers are on the screen), then
                       Track turns gaze into screen pixels
                       (screen_pipeline.py). Nothing is marked by hand.

The window reopens on the recording, frame and mode it was closed on
(settings.py).

A recording can have several TRACKING INSTANCES (instances.py): separate
goes at it, each with its own items, angles, choice of saved items and
results. "Tracking instance" under the top bar picks the one being
worked on; "New tracking instance…" starts an empty one and leaves the
others as they are. Objects mode only.

Marked items are kept in `items.json` in the recording folder (a later
instance's in its own folder there), so the window can be closed and
reopened. All the work is pipeline.py's; this
file only wires widgets, and `Marking` holds what the widgets edit so it
can be tested without a window.
"""

import os
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk

import cv2
from PIL import Image, ImageTk

from gaze_items import __version__
from gaze_items import (absent, angles, batch, batch_window, catalog,
                        catalog_window, copying, cpu, detect,
                        discover, drawing, fixation_window, instances, items,
                        library, library_window, marking, motion, name_box,
                        onscreen,
                        pipeline, recording, region, region_pipeline,
                        region_window, results, runs, runs_window,
                        screen, screen_pipeline, settings, speedlog,
                        steps_bar,
                        stepwise, viewer, window_fit)
from gaze_items.history import History
from gaze_items.nav_buttons import NavButtons
from gaze_items.places import Places
from gaze_items.marking import (ANGLE_COLOUR, EDGE_RADIUS_PX, GRAB_RADIUS_PX,
                                Draft, Marking, fit, same_views, to_video)

ITEMS_NAME = pipeline.ITEMS_NAME
BOX_COLOUR = marking.FIRST_COLOUR
SUGGESTED_COLOUR = "#b48af0"
# How to outline an item, said just above the picture (the long text in
# the side panel says it too, but its end is off the bottom of the
# window unless the window is very tall).
HOW_IDLE = ("Outline an item: click round its edge, then click the first "
            "dot to close. Or drag for a box. Right-click an edge to add "
            "a corner.")
HOW_FEW = ("{dots} down: click on round the edge (a shape needs "
           f"{items.MIN_POINTS} dots or more). Right-click takes back the "
           "last dot; Esc gives the shape up.")
HOW_CLOSE = ("{dots} down: click the first dot (ringed) to close the "
             "shape. Right-click takes back the last dot; Esc gives the "
             "shape up.")
# The help beside the picture (a small box that scrolls).
HELP_OBJECTS = (
    "Find items looks for everyday objects itself. "
    "Remove what you do not want; Rename fixes a wrong "
    "name, and the SAME name on two entries makes them "
    "one item.\n\nAdd this angle: go to a frame that "
    "shows the items from another side and press it. "
    "Every item found there is learned from that side "
    "too. Do it for as many frames as you like. Remove "
    "this angle takes back the ones on the frame on "
    "show.\n\nThe strip under the slider shows every "
    "frame that holds an item (yellow) or an angle "
    "(teal): click a tick or use the Angle buttons to "
    "go there. Drag a corner handle to adjust an "
    "outline; right-click its edge to add a corner "
    "there, or a corner to remove it. Partial on/off "
    "marks the selected entry as showing only PART of "
    "its item (the rest off the picture or hidden): it "
    "is then used only where no whole view fits. Undo "
    "and Redo "
    "(Ctrl/Cmd+Z, with Shift to redo) step through the "
    "last 10 changes.\n\nSave to library keeps the selected "
    "item for other recordings; saving under a name "
    "already saved adds these angles to it. Saved "
    "items picks which saved items this recording "
    "looks for.\n\n"
    "To mark something yourself: on a "
    "frame that shows it clearly, click round its edge, "
    "dot by dot, and click the first dot again to close "
    "the shape. Right-click takes back the last dot; "
    "Escape abandons the shape. Dragging makes a box."
)
HELP_SCREEN = (
    "The layout says where the markers are on the "
    "screen. For a gang-experiment session, choose that "
    "session's Experiment_Log.csv (in its Data folder); "
    "otherwise a screen_layout.json.\n\nThen press "
    "Track. Every gaze sample is given a position on "
    "the screen, in the screen's own pixels."
)
# The size the window opens at, or the screen's if that is smaller.
MAIN_SIZE = (1200, 660)
SUMMARY_SIZE = (860, 460)   # the summary box opens at this size, or the screen's if smaller
SAVED_LONGEST = 90        # the saved-items line is cut here, so it stays a few lines
NAME_LONGEST = 40         # a recording's folder name is cut here under the top bar
# Added to Track's status when no item is listed: the run then has none.
NO_ITEMS_NOTE = " (no items listed: gaze only)"


class Window:
    def __init__(self, root, restore=True, modes=()):
        """`modes`: more modes beside Objects and Screen with markers
        (dev features, e.g. dev_only/body_mode.py): each has `value`,
        `label`, `build_side(parent, window)`, `results_dir(path)`,
        `exists(path)`, `load(path, folder)`, `start(window)` and
        `shown(window)`."""
        self.root = root
        root.title(f"Gaze Items {__version__}"
                   + (" (dev)" if modes else ""))
        self.modes = {}                  # value -> one of `modes`
        root.protocol("WM_DELETE_WINDOW", self.close)
        self.rec = None
        self.mode = tk.StringVar(value=settings.MODE_OBJECTS)
        self.marking = Marking()
        self.draft = Draft()
        # What asks for a finished shape's name: (parent, the names there
        # are) -> a name or None. Stood in for by the tests.
        self.ask_name = name_box.ask
        self.instance = instances.FIRST  # the tracking instance worked on
        # What asks for a new instance's name: (a suggestion) -> a name
        # or None. Stood in for by the tests.
        self.ask_instance_name = lambda suggested: simpledialog.askstring(
            "New tracking instance",
            "A name for it (the one you are on is kept as it is):",
            initialvalue=suggested, parent=self.root)
        self.viewer = None
        self.runs_window = None
        self.region_box = None           # "Object in a region" (region_window)
        self.suggested = None            # the recording's motion.Suggestions
        self.frame_number = 0
        self.scale = 1.0
        self.size = None                 # the video's (width, height)
        self.results_dir = None
        self.summary_window = None
        self._cap = None
        self._photo = None
        self._drag_start = None
        self._drag_box = None
        self._grabbed = None             # (view, corner) being dragged
        self._messages = queue.Queue()
        self.library_folder = None       # None: the library's own place
        self.fixation_folder = None      # None: fixation.py's own place
        self.files_home = None           # None: catalog.py's own place
        self.history = History((), same_views)
        self.places = Places()           # Back and Forward (places.py)
        self._moving = False             # Back or Forward is moving
        self._busy = False
        self._doing = ""                 # what the run going on is doing
        self._pace = None                # how far it is (stepwise.Pace)
        self._step_run = False           # it tracks one step only
        self.clock = time.monotonic      # stood in for by the tests
        self._build()
        for mode in modes:
            self._add_mode(mode)
        window_fit.fit(root, MAIN_SIZE)
        if restore:
            self._restore()

    # --- remembering -----------------------------------------------------------
    def _restore(self):
        """Reopen what was open when the window was last closed, if it is
        still there."""
        remembered = settings.load()
        self.cores_var.set(cpu.LABELS[cpu.valid(remembered["cores"])])
        self.every_var.set(pipeline.search_text(
            remembered["every"]
            if remembered["every"] in pipeline.SEARCH_CHOICES else 1))
        self.mode.set(remembered["mode"])
        self._mode_changed()
        last = remembered["last_recording"]
        if last and os.path.isdir(last) and self.open_recording(
                last, quiet=True):
            frame = int(remembered["last_frame"] or 0)
            if 0 <= frame < len(self.rec.frame_times):
                self.slider.set(frame)
                self.show_frame(frame)
                self.places.note(self._place())

    def cores_level(self) -> str:
        """The level (cpu.LEVELS) chosen in the "While tracking, use"
        box."""
        chosen = self.cores_var.get()
        return next((level for level in cpu.LEVELS
                     if cpu.LABELS[level] == chosen), cpu.ALL)

    def cores_chosen(self) -> None:
        """Keep the choice for next time. A job already running keeps
        the level it started with."""
        settings.save({"cores": self.cores_level()})

    def every_step(self) -> int:
        """Which frames Track searches, as chosen in the "Search" box:
        1 for every frame, 2 for every second, 3 for every third."""
        chosen = self.every_var.get()
        return next((n for n in pipeline.SEARCH_CHOICES
                     if pipeline.search_text(n) == chosen), 1)

    def every_chosen(self) -> None:
        settings.save({"every": self.every_step()})

    def close(self):
        """Remember where things stand, then close."""
        if self.rec is not None:
            settings.save({"last_recording": self.rec.path,
                           "last_frame": self.frame_number,
                           "mode": self.mode.get()})
        else:
            settings.save({"mode": self.mode.get()})
        if self._cap is not None:
            self._cap.release()
        self.root.destroy()

    # --- widgets ---------------------------------------------------------------
    def _build(self):
        top = ttk.Frame(self.root, padding=(10, 8))
        top.pack(fill="x", side="top")
        # Left: Back and Forward, a line, what is done with recordings (one,
        # the list, the inbox, several at once), a line, then the fixation
        # screen (not about any recording). Right: the mode.
        self.nav = NavButtons(top, self.go_back, self.go_forward)
        ttk.Button(top, text="Open recording…",
                   command=self.choose_recording).pack(side="left")
        ttk.Button(top, text="Recordings…",
                   command=self.show_recordings).pack(side="left", padx=(6, 0))
        ttk.Button(top, text="Scan inbox",
                   command=self.scan_inbox).pack(side="left", padx=(6, 0))
        self.batch_button = ttk.Button(top, text="Batch…",
                                       command=self.show_batch)
        self.batch_button.pack(side="left", padx=(6, 0))
        ttk.Separator(top, orient="vertical").pack(side="left", fill="y",
                                                   padx=10)
        ttk.Button(top, text="Fixation screen",
                   command=self.fixation_screen).pack(side="left")
        self._mode_buttons = {}
        for label, value in (("Screen with markers", settings.MODE_SCREEN),
                             ("Objects", settings.MODE_OBJECTS)):
            self._mode_buttons[value] = ttk.Radiobutton(
                top, text=label, value=value, variable=self.mode,
                command=self._mode_changed)
            self._mode_buttons[value].pack(side="right", padx=4)
        ttk.Label(top, text="Mode:").pack(side="right")

        # The open recording's name has a line to itself, above its tracking
        # instance: on a small laptop neither row of controls has room for it.
        self.recording_var = tk.StringVar(value="No recording open.")
        named = ttk.Label(self.root, textvariable=self.recording_var,
                          foreground="#555", padding=(10, 0, 10, 4),
                          justify="left")
        named.pack(fill="x", side="top")
        window_fit.wrap_label(named, minimum=200, variable=self.recording_var)

        row = ttk.Frame(self.root, padding=(10, 0))
        row.pack(fill="x", side="top")
        ttk.Label(row, text="Tracking instance:").pack(side="left")
        self.instance_var = tk.StringVar(value="")
        self.instance_box = ttk.Combobox(
            row, textvariable=self.instance_var, state="disabled", width=24)
        self.instance_box.pack(side="left", padx=(6, 0))
        self.instance_box.bind(
            "<<ComboboxSelected>>",
            lambda _e: self.use_instance(self.instance_var.get()))
        self.new_instance_button = ttk.Button(
            row, text="New tracking instance…", command=self.new_instance,
            state="disabled")
        self.new_instance_button.pack(side="left", padx=(6, 0))
        # How much of the computer a job may take (cpu.py). Whatever is
        # chosen, a job runs at low priority.
        self.cores_var = tk.StringVar(value=cpu.LABELS[cpu.ALL])
        self.cores_box = ttk.Combobox(
            row, textvariable=self.cores_var, state="readonly", width=13,
            values=[cpu.LABELS[level] for level in cpu.LEVELS])
        self.cores_box.pack(side="right")
        ttk.Label(row, text="While tracking, use").pack(
            side="right", padx=(16, 4))
        self.cores_box.bind("<<ComboboxSelected>>",
                            lambda _e: self.cores_chosen())
        # Which frames Track searches (pipeline.SEARCH_CHOICES).
        self.every_var = tk.StringVar(value=pipeline.search_text(1))
        self.every_box = ttk.Combobox(
            row, textvariable=self.every_var, state="readonly", width=14,
            values=[pipeline.search_text(n)
                    for n in pipeline.SEARCH_CHOICES])
        self.every_box.pack(side="right")
        ttk.Label(row, text="Search").pack(side="right", padx=(16, 4))
        self.every_box.bind("<<ComboboxSelected>>",
                            lambda _e: self.every_chosen())
        # A speed log of the next job (speedlog.py). Not remembered: it
        # is for finding out why one computer is slow, not for always.
        self.speed_log_var = tk.BooleanVar(value=False)
        ttk.Checkbutton(row, text="Speed log",
                        variable=self.speed_log_var).pack(
                            side="right", padx=(10, 0))
        # Left of the line: this recording's tracking instance. Right of
        # it: how the next job runs.
        ttk.Separator(row, orient="vertical").pack(side="right", fill="y")
        self._speed_log = None           # the file of the job running

        # The status line has the lowest row to itself: a long text wraps
        # to the window's width instead of pushing the buttons out.
        self.status_var = tk.StringVar(value="")
        status = ttk.Label(self.root, textvariable=self.status_var,
                           padding=(10, 0, 10, 4), justify="left")
        status.pack(fill="x", side="bottom")
        window_fit.wrap_label(status, minimum=200, variable=self.status_var)
        bottom = ttk.Frame(self.root, padding=(10, 6))
        bottom.pack(fill="x", side="bottom")
        self.track_button = ttk.Button(bottom, text="Track",
                                       command=self.track)
        self.track_button.pack(side="left")
        self.video_var = tk.BooleanVar(value=True)
        ttk.Checkbutton(bottom, text="Also write the annotated video",
                        variable=self.video_var).pack(side="left", padx=10)
        self.progress = ttk.Progressbar(bottom, length=260)
        self.progress.pack(side="left", padx=10)
        self.open_button = ttk.Button(bottom, text="Open results folder",
                                      command=self.open_results,
                                      state="disabled")
        self.open_button.pack(side="right")
        self.view_button = ttk.Button(bottom, text="View results",
                                      command=self.view_results,
                                      state="disabled")
        self.view_button.pack(side="right", padx=6)
        self.history_button = ttk.Button(bottom, text="History…",
                                         command=self.show_history)
        self.history_button.pack(side="right")

        # Above the bottom bar: the whole video, or a step at a time.
        self.steps_bar = steps_bar.StepsBar(
            self.root, on_change=self._steps_changed, on_done=self.track)
        self.steps_bar.frame.pack(fill="x", side="bottom")

        # Under the slider: where the reference frames are.
        strip_row = ttk.Frame(self.root, padding=(10, 0))
        strip_row.pack(fill="x", side="bottom")
        self.references_var = tk.StringVar(value="")
        ttk.Label(strip_row, textvariable=self.references_var,
                  width=54).pack(side="right")
        ttk.Button(strip_row, text="◀ Angle", width=8,
                   command=lambda: self.go_to_reference(-1)).pack(side="left")
        ttk.Button(strip_row, text="Angle ▶", width=8,
                   command=lambda: self.go_to_reference(1)).pack(side="right")
        ttk.Button(strip_row, text="◀ Suggested", width=11,
                   command=lambda: self.go_to_suggested(-1)).pack(side="left")
        ttk.Button(strip_row, text="Suggested ▶", width=11,
                   command=lambda: self.go_to_suggested(1)).pack(side="right")
        self.strip = tk.Canvas(strip_row, height=18, width=60,
                               background="#1d1d23",
                               highlightthickness=0, cursor="hand2")
        self.strip.pack(side="left", fill="x", expand=True, padx=4)
        self.strip.bind("<Configure>", lambda _e: self._draw_strip())
        self.strip.bind("<ButtonPress-1>",
                        lambda e: self.strip_clicked(e.x))

        slider = ttk.Frame(self.root, padding=(10, 0))
        slider.pack(fill="x", side="bottom")
        self.frame_var = tk.StringVar(value="")
        ttk.Label(slider, textvariable=self.frame_var, width=26).pack(
            side="right")
        self.slider = ttk.Scale(slider, from_=0, to=0, command=self._slid)
        self.slider.pack(side="left", fill="x", expand=True)

        body = ttk.Frame(self.root, padding=(10, 4))
        body.pack(fill="both", expand=True)
        self.screen_side = ttk.Frame(body)
        ttk.Label(self.screen_side, text="Screen with markers").pack(
            anchor="w")
        self.layout_var = tk.StringVar(value="No screen layout chosen.")
        layout = ttk.Label(self.screen_side, textvariable=self.layout_var,
                           justify="left")
        layout.pack(anchor="w", fill="x", pady=4)
        window_fit.wrap_label(layout, minimum=220, variable=self.layout_var)
        ttk.Button(self.screen_side, text="Choose screen layout…",
                   command=self.choose_layout).pack(fill="x", pady=4)
        self._help_box(self.screen_side, HELP_SCREEN).pack(
            fill="both", expand=True)
        self._body = body                # where a mode's side panel goes
        side = ttk.Frame(body)
        self.objects_side = side
        self.sides = {settings.MODE_SCREEN: self.screen_side,
                      settings.MODE_OBJECTS: side}
        side.pack(side="right", fill="y", padx=(8, 0))
        # The list's own line: what is marked, and where one item sits in
        # another (it uses the whole list).
        heading = ttk.Frame(side)
        heading.pack(fill="x")
        ttk.Label(heading, text="Items marked").pack(side="left")
        self.region_button = ttk.Button(heading, text="Object in a region…",
                                        command=self.object_in_region)
        self.region_button.pack(side="right")
        region_window.tooltip.add(self.region_button,
                                  region_window.TIPS["button"])
        holder = ttk.Frame(side)
        holder.pack(fill="both", expand=True)
        self.listbox = tk.Listbox(holder, width=30, height=3)
        window_fit.add_bars(holder, self.listbox)
        # The buttons sit in groups, a thin line between them, each group
        # for what it acts on; they stay in view whatever the window's height.
        buttons = ttk.Frame(side)
        buttons.pack(fill="x", pady=(4, 0))
        buttons.columnconfigure(0, weight=1, uniform="side")
        buttons.columnconfigure(1, weight=1, uniform="side")

        def put(row, column, widget):
            widget.grid(row=row, column=column, sticky="ew",
                        padx=(0, 2) if column == 0 else (2, 0), pady=1)
            return widget

        def line(row):
            ttk.Separator(buttons).grid(row=row, column=0, columnspan=2,
                                        sticky="ew", pady=3)

        # The whole list of items marked: one row of three (a row saved is
        # what lets the panel fit a 720 high screen).
        whole = ttk.Frame(buttons)
        whole.grid(row=0, column=0, columnspan=2, sticky="ew", pady=1)
        self.find_button = ttk.Button(whole, text="Find items",
                                      command=self.find_items)
        self.undo_button = ttk.Button(whole, text="Undo", width=6,
                                      command=self.undo, state="disabled")
        self.redo_button = ttk.Button(whole, text="Redo", width=6,
                                      command=self.redo, state="disabled")
        for button, gap in ((self.find_button, 0), (self.undo_button, 4),
                            (self.redo_button, 4)):
            button.pack(side="left", fill="x", expand=True, padx=(gap, 0))
        line(2)
        # The frame on show.
        self.angle_button = put(3, 0, ttk.Button(
            buttons, text="Add this angle", command=self.add_angle))
        put(3, 1, ttk.Button(buttons, text="Remove this angle",
                             command=self.remove_angle))
        line(4)
        # The item selected in the list.
        put(5, 0, ttk.Button(buttons, text="Rename selected…",
                             command=self.rename_selected))
        put(5, 1, ttk.Button(buttons, text="Partial on/off (selected)",
                             command=self.toggle_partial))
        put(6, 0, ttk.Button(buttons, text="Remove selected",
                             command=self.remove_selected))
        line(7)
        # The library of saved items (all of them, whatever is selected).
        put(8, 0, ttk.Button(buttons, text="Save to library…",
                             command=self.save_selected_to_library))
        put(8, 1, ttk.Button(buttons, text="Saved items…",
                             command=self.saved_items))
        self.saved_var = tk.StringVar(value="")
        saved = ttk.Label(buttons, textvariable=self.saved_var,
                          justify="left", foreground="#1f7a74")
        saved.grid(row=9, column=0, columnspan=2, sticky="we", pady=(2, 0))
        window_fit.wrap_label(saved, minimum=200, variable=self.saved_var)
        self._help_box(side, HELP_OBJECTS).pack(fill="both", expand=True,
                                                pady=(4, 0))
        self.listbox.bind("<<ListboxSelect>>", self._item_picked)
        picture = self.picture = ttk.Frame(body)
        picture.pack(side="left", fill="both", expand=True)
        self.how_var = tk.StringVar(value="")
        how = ttk.Label(picture, textvariable=self.how_var,
                        foreground="#1f7a74", justify="left")
        how.pack(anchor="w", fill="x", pady=(0, 4))
        # In a narrow window the line wraps rather than losing its end.
        window_fit.wrap_label(how, minimum=100, variable=self.how_var)
        self.canvas = tk.Canvas(picture, background="#17171c", width=320,
                                height=160, highlightthickness=0,
                                cursor="crosshair")
        self.canvas.pack(fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _e: self.show_frame())
        self.canvas.bind("<ButtonPress-1>", self._press)
        self.canvas.bind("<B1-Motion>", self._motion)
        self.canvas.bind("<ButtonRelease-1>", self._release)
        self.canvas.bind("<Motion>", self._hover)
        for button in ("<ButtonPress-2>", "<ButtonPress-3>"):
            self.canvas.bind(
                button, lambda e: self.right_click_at((e.x, e.y)))
        self.nav.bind_keys(self.root)
        for keys in ("<Command-z>", "<Control-z>"):
            self.root.bind(keys, lambda _e: self.undo())
        for keys in ("<Command-Shift-z>", "<Command-Z>", "<Control-Shift-z>",
                     "<Control-Z>", "<Control-y>"):
            self.root.bind(keys, lambda _e: self.redo())
        self.root.bind("<Escape>", lambda _e: self.abandon_outline())

    @staticmethod
    def _help_box(parent, text):
        """The help text, in a small box that scrolls (it is long)."""
        holder = ttk.Frame(parent)
        box = tk.Text(holder, width=30, height=2, wrap="word",
                      relief="flat", background="#f4f4f4",
                      foreground="#555")
        box.insert("1.0", text)
        copying.copyable_text(box)
        window_fit.add_bars(holder, box)
        return holder

    # --- recording -------------------------------------------------------------
    def choose_recording(self):
        """Ask for a recording folder, starting where the last one was."""
        last = (self.rec.path if self.rec is not None
                else settings.load()["last_recording"])
        start = os.path.dirname(os.path.normpath(last)) if last else None
        path = filedialog.askdirectory(
            parent=self.root, title="The recording's folder",
            initialdir=start if start and os.path.isdir(start) else None)
        if path:
            self.open_recording(path)

    # --- the inbox and the recordings ------------------------------------------
    def scan_inbox(self):
        """Bring in what is new in the Inbox (catalog.py), then list the
        recordings, the new ones first in sight."""
        try:
            result = catalog.scan(self.files_home)
        except catalog.CatalogError as e:
            messagebox.showerror("Scan inbox", str(e), parent=self.root)
            return None
        said = catalog.report(result)
        if not result.brought_in and not result.left:
            said += ("\nDrop a recording's folder, as it comes off the "
                     "phone, into " + catalog.inbox(self.files_home)
                     + " and scan again.")
        box = self.show_recordings(said)
        box.fill([entry.path for entry in result.brought_in])
        return box

    def show_recordings(self, said=""):
        return catalog_window.RecordingsBox(
            self.root, self.open_recording, self.files_home,
            reveal=open_folder, said=said)

    def items_path(self):
        return instances.items_path(self.rec.path, self.instance)

    def work_folder(self):
        """Where the tracking instance being worked on keeps its items,
        its choice of saved items and its results."""
        return instances.folder(self.rec.path, self.instance)

    # --- tracking instances --------------------------------------------------------
    def _show_instances(self):
        """The list of instances, the one being worked on, and whether
        they can be changed now (not while busy, not in screen mode)."""
        ready = (self.rec is not None and not self._busy
                 and self.objects_mode())
        self.instance_box.configure(
            values=instances.names(self.rec.path) if self.rec is not None
            else [], state="readonly" if ready else "disabled")
        self.instance_var.set(self.instance if self.rec is not None else "")
        self.new_instance_button.configure(
            state="normal" if ready else "disabled")
        self.steps_bar.enable(ready)
        self._name_track()

    def _load_instance(self):
        """Take up the items, saved items and results of the instance
        being worked on."""
        self._close_region_box()     # it shows the instance left
        self.marking = Marking(size=self.size)
        if os.path.exists(self.items_path()):
            try:
                loaded = items.load(self.items_path())
                self.marking = self._marked(loaded)
                if onscreen.changed(loaded, self.marking.views):
                    self._write_items()   # as they are now on show
            except items.ItemsError as e:
                messagebox.showwarning(
                    "Saved items not read",
                    f"{e}\nStarting with none.", parent=self.root)
        self.history = History(tuple(self.marking.views), same_views)
        self._show_steps()
        self._refresh_list()
        self._show_saved()
        self.steps_bar.set_video(self.rec.frame_times, self.work_folder())
        self._mode_changed()

    def _marked(self, views) -> Marking:
        """The views as a Marking, every outline held to the picture
        (one made before outlines were held there can run off it)."""
        return Marking(onscreen.bound(views, self.size)
                       if self.size else views, self.size)

    def use_instance(self, name) -> bool:
        """Work on another tracking instance of the recording that is
        open. False, and nothing changed, if that cannot be done now."""
        if (self.rec is None or self._busy or not self.objects_mode()
                or name not in instances.names(self.rec.path)):
            self._show_instances()               # the box back as it was
            return False
        if name == self.instance:
            return True
        # An open viewer shows, and would correct, the instance left.
        if self.viewer is not None and self.viewer.win.winfo_exists():
            self.viewer.close()
        self.instance = name
        try:
            instances.choose(self.rec.path, name)
        except instances.InstanceError:
            pass                                 # not remembered; still used
        self._load_instance()
        self.show_frame()
        self.status_var.set(f"Working on {name}.")
        return True

    def new_instance(self):
        """Ask for a name and start a new, empty tracking instance."""
        if self.rec is None or self._busy or not self.objects_mode():
            return None
        name = self.ask_instance_name(instances.next_name(self.rec.path))
        if name is None:
            return None
        return self.add_instance(name)

    def add_instance(self, name):
        """Make a new, empty tracking instance called `name` and work on
        it; the others stay as they are. Its name, or None (with the
        reason shown) if it could not be made."""
        if self.rec is None or self._busy or not self.objects_mode():
            return None
        try:
            made = instances.create(self.rec.path, name)
        except instances.InstanceError as e:
            messagebox.showerror("New tracking instance", str(e),
                                 parent=self.root)
            return None
        left = self.instance
        self.use_instance(made)
        self.status_var.set(
            f"{made}: a fresh start, with no items. {left} is kept; pick "
            "it under Tracking instance to go back.")
        return made

    def open_recording(self, path, quiet=False) -> bool:
        """Open a recording folder. `quiet`: say nothing if it cannot be
        opened (a remembered recording that has since gone)."""
        try:
            rec = recording.load(path)
        except recording.RecordingError as e:
            if not quiet:
                messagebox.showerror("Not a recording", str(e),
                                     parent=self.root)
            return False
        self._note_frame()           # where it was, for Back
        if self._cap is not None:
            self._cap.release()
        if self.viewer is not None and self.viewer.win.winfo_exists():
            self.viewer.close()                  # it shows the one left
        self.rec = rec
        try:
            self.suggested = motion.for_recording(rec)
        except motion.MotionError:
            self.suggested = None        # no suggestions; all else works
        self._cap = cv2.VideoCapture(rec.video_path)
        self.size = (int(self._cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                     int(self._cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
        if self.runs_window is not None \
                and self.runs_window.win.winfo_exists():
            self.runs_window.win.destroy()       # it shows the one left
        self.instance = instances.current(rec.path)
        self.recording_var.set(
            window_fit.shorten(os.path.basename(os.path.normpath(rec.path)),
                               NAME_LONGEST)
            + f"   {len(rec.frame_times)} frames, "
            f"{rec.frame_times[-1]:.0f} s")
        self.slider.configure(to=max(len(rec.frame_times) - 1, 0))
        settings.save({"last_recording": rec.path, "last_frame": 0})
        self._load_instance()
        self.show_frame(0)
        self._arrived()
        return True

    # --- modes -----------------------------------------------------------------
    def screen_mode(self) -> bool:
        return self.mode.get() == settings.MODE_SCREEN

    def objects_mode(self) -> bool:
        return self.mode.get() == settings.MODE_OBJECTS

    def extra_mode(self):
        """The added mode (a dev feature) chosen, or None."""
        return self.modes.get(self.mode.get())

    def _add_mode(self, mode) -> None:
        """A mode more: its choice after the others in the Mode row, its
        side panel, and a remembered choice of it kept."""
        settings.add_mode(mode.value)
        self.modes[mode.value] = mode
        self.sides[mode.value] = mode.build_side(self._body, self)
        button = ttk.Radiobutton(
            self._mode_buttons[settings.MODE_OBJECTS].master,
            text=mode.label, value=mode.value, variable=self.mode,
            command=self._mode_changed)
        # Packed from the right: before Objects is to the right of it.
        button.pack(side="right", padx=4,
                    before=self._mode_buttons[settings.MODE_OBJECTS])
        self._mode_buttons[mode.value] = button

    def _mode_changed(self):
        """Show the side panel of the mode chosen, and offer the results
        that mode has for the recording that is open."""
        self.draft.clear()
        self._close_region_box()     # it works on Objects mode's items
        self._note_frame()           # where it was, for Back
        shown = self.sides.get(self.mode.get(), self.objects_side)
        for side in self.sides.values():
            if side is not shown:
                side.pack_forget()
        # Before the picture, as when built: the panel keeps its room and
        # the picture takes what is left.
        shown.pack(side="right", fill="y", padx=(8, 0), before=self.picture)
        tracked = False
        extra = self.extra_mode()
        if extra is not None:
            extra.shown(self)
        if self.rec is not None:
            if extra is not None:
                self.results_dir = extra.results_dir(self.rec.path)
                tracked = extra.exists(self.rec.path)
            elif self.screen_mode():
                tracked = screen_pipeline.exists(self.rec.path)
                self.results_dir = os.path.join(
                    self.rec.path, screen_pipeline.OUTPUT_NAME)
                self._show_layout()
            else:
                self.results_dir = instances.results_folder(
                    self.rec.path, self.instance)
                tracked = results.exists(self.rec.path, self.results_dir)
        for button in (self.open_button, self.view_button):
            button.configure(state="normal" if tracked else "disabled")
        self._show_instances()
        self._say_how()
        window_fit.refit(self.root)         # the other side panel is on show
        self._arrived()

    def _show_layout(self):
        path = screen_pipeline.layout_path(self.rec.path)
        if not os.path.exists(path):
            self.layout_var.set("No screen layout chosen for this "
                                "recording.")
            return
        try:
            layout = screen.load(path)
        except screen.LayoutError as e:
            self.layout_var.set(str(e))
            return
        self.layout_var.set(
            f"Screen {layout.width:.0f} x {layout.height:.0f} pixels, "
            f"{len(layout.markers)} markers (ids "
            f"{', '.join(str(i) for i in sorted(layout.markers))}).")

    def choose_layout(self, parent=None):
        if self.rec is None or self._busy:
            return
        path = filedialog.askopenfilename(
            parent=parent or self.root,
            title="Experiment_Log.csv of the session, or a screen_layout.json",
            filetypes=[("Layout", "*.csv *.json"), ("All files", "*")])
        if path:
            self.set_layout(path, parent)

    def set_layout(self, path, parent=None) -> bool:
        """Take the screen layout from a file and keep it with the
        recording. False (and the reason shown) if it is not one."""
        try:
            layout = screen.load(path)
        except screen.LayoutError as e:
            messagebox.showerror("Not a screen layout", str(e),
                                 parent=parent or self.root)
            return False
        screen.save(screen_pipeline.layout_path(self.rec.path), layout)
        self._show_layout()
        return True

    # --- the picture -----------------------------------------------------------
    def _slid(self, value):
        number = int(round(float(value)))
        if self.rec is not None and number != self.frame_number:
            self.show_frame(number)

    def show_frame(self, number=None):
        if self.rec is None:
            return
        if number is not None:
            if int(number) != self.frame_number:
                self.draft.clear()         # a shape belongs to one frame
            self.frame_number = int(number)
        self._cap.set(cv2.CAP_PROP_POS_FRAMES, self.frame_number)
        ok, frame = self._cap.read()
        if not ok:
            return
        h, w = frame.shape[:2]
        self.scale = fit((w, h), (max(self.canvas.winfo_width(), 2),
                                  max(self.canvas.winfo_height(), 2)))
        shown = cv2.resize(frame, (max(1, int(w * self.scale)),
                                   max(1, int(h * self.scale))))
        self._photo = ImageTk.PhotoImage(
            Image.fromarray(cv2.cvtColor(shown, cv2.COLOR_BGR2RGB)),
            master=self.root)
        self.canvas.delete("all")
        self.canvas.create_image(0, 0, anchor="nw", image=self._photo)
        for i, view in enumerate(self.marking.views):
            if view.frame != self.frame_number or not self.objects_mode():
                continue
            colour = (ANGLE_COLOUR if self.marking.is_angle(i)
                      else BOX_COLOUR)
            flat = [float(v) * self.scale for v in view.outline.ravel()]
            self.canvas.create_polygon(*flat, outline=colour, fill="",
                                       width=2)
            self.canvas.create_text(flat[0] + 4, flat[1] - 4, anchor="sw",
                                    text=view.name, fill=colour)
            for x, y in view.outline:           # a handle on each corner
                x, y = x * self.scale, y * self.scale
                self.canvas.create_rectangle(x - 4, y - 4, x + 4, y + 4,
                                             outline=colour, fill="#17171c")
        self._draw_draft()
        self._draw_strip()
        self._highlight_rows()
        self.frame_var.set(
            f"frame {self.frame_number}   "
            f"{self.rec.frame_times[self.frame_number]:.1f} s")

    # --- marking ---------------------------------------------------------------
    def _draw_draft(self):
        """The shape being clicked out: its dots joined up, the first dot
        ringed (clicking it closes the shape)."""
        drawing.draw_draft(self.canvas, self.draft.points, self.scale)
        self._say_how()

    def how_text(self) -> str:
        """What the line above the picture should say now: how to
        outline an item, or, with a shape under way, what comes next.
        Nothing when nothing can be marked (no recording, screen mode)."""
        if self.rec is None or not self.objects_mode():
            return ""
        count = len(self.draft.points)
        if not count:
            return HOW_IDLE
        dots = "1 dot" if count == 1 else f"{count} dots"
        return (HOW_FEW if count < items.MIN_POINTS
                else HOW_CLOSE).format(dots=dots)

    def _say_how(self) -> None:
        self.how_var.set(self.how_text())

    def _press(self, event):
        # Nothing is marked by hand in screen mode.
        if self.rec is None or self._busy or not self.objects_mode():
            return
        if self.grab_at((event.x, event.y)):
            return
        self._drag_start = (event.x, event.y)

    # --- adjusting an outline ----------------------------------------------------
    def grab_at(self, position) -> bool:
        """Take hold of the outline corner under a canvas position, if
        there is one on the frame on show and no shape is being clicked
        out (then a click near a corner is just another dot)."""
        if self.draft.points:
            return False
        self._grabbed = self.marking.grab(
            self.frame_number, to_video(position, self.scale),
            GRAB_RADIUS_PX / self.scale)
        return self._grabbed is not None

    def drag_to(self, position) -> None:
        """Move the corner in hand to a canvas position."""
        if self._grabbed is not None:
            self.marking.move_corner(
                *self._grabbed, to_video(position, self.scale, self.size))
            self.show_frame()

    def drop(self) -> None:
        """Let go of the corner in hand; the adjusted outline is saved."""
        if self._grabbed is not None:
            self._grabbed = None
            self._keep()

    def _moved(self, start, end) -> bool:
        return marking.is_drag(start, end)

    def _motion(self, event):
        """Dragging a corner adjusts its outline; dragging with no shape
        under way draws a box."""
        if self._grabbed is not None:
            self.drag_to((event.x, event.y))
            return
        if self._drag_start is None or self.draft.points:
            return
        if self._drag_box is not None:
            self.canvas.delete(self._drag_box)
            self._drag_box = None
        if self._moved(self._drag_start, (event.x, event.y)):
            self._drag_box = self.canvas.create_rectangle(
                *self._drag_start, event.x, event.y, outline=BOX_COLOUR,
                width=2)

    def _hover(self, event):
        """A line from the last dot to the pointer, while a shape is
        under way."""
        drawing.draw_rubber(self.canvas, self.draft.points, self.scale,
                            (event.x, event.y))
        self.show_hint((event.x, event.y))

    def show_hint(self, position):
        """Mark what a right-click here would do: a ring on the edge
        where a corner would be added, a red ring round the corner that
        would be removed. Returns ("add" or "remove", place) or None."""
        self.canvas.delete("hint")
        if (self.rec is None or self._busy or not self.objects_mode()
                or self.draft.points):
            return None
        found = self.marking.node_hint(
            self.frame_number, to_video(position, self.scale),
            GRAB_RADIUS_PX / self.scale, EDGE_RADIUS_PX / self.scale)
        if found is not None:
            x, y = found[1][0] * self.scale, found[1][1] * self.scale
            r = 5 if found[0] == "add" else 8
            self.canvas.create_oval(
                x - r, y - r, x + r, y + r, width=2, tags="hint",
                outline="#ffffff" if found[0] == "add" else "#ff5a4a")
        return found

    def right_click_at(self, position) -> bool:
        """A right-click on the picture. While a shape is being clicked
        out it takes back the last dot. Otherwise: on an outline's corner
        it removes that corner; on an outline's edge it adds a corner
        there. True if an outline changed."""
        if self.rec is None or self._busy or not self.objects_mode():
            return False
        if self.draft.points:
            self.undo_dot()
            return False
        changed = self.marking.edit_node(
            self.frame_number, to_video(position, self.scale),
            GRAB_RADIUS_PX / self.scale, EDGE_RADIUS_PX / self.scale)
        if changed:
            self._keep()
            self.show_frame()
        return changed

    # --- keeping, undoing, redoing -------------------------------------------------
    def _write_items(self):
        if self.marking.views:
            items.save(self.items_path(), self.marking.views)
        elif os.path.exists(self.items_path()):
            os.remove(self.items_path())

    def _keep(self):
        """The marking has changed: save it, and remember the change as a
        move that can be undone."""
        self._write_items()
        self._note_move()

    def _note_move(self):
        self.history.record(tuple(self.marking.views))
        self._show_steps()

    def _show_steps(self):
        self.undo_button.configure(
            state="normal" if self.history.can_undo() else "disabled")
        self.redo_button.configure(
            state="normal" if self.history.can_redo() else "disabled")

    def _step(self, state) -> bool:
        if state is None or self.rec is None or self._busy:
            return False
        self.draft.clear()
        self.marking = Marking(state, self.size)
        self._write_items()
        self._show_steps()
        self._refresh_list()
        self.show_frame()
        return True

    def undo(self) -> bool:
        """Take back the last change to the items (one of the last 10)."""
        if self.rec is None or self._busy:
            return False
        return self._step(self.history.undo())

    def redo(self) -> bool:
        """Put back the change last undone."""
        if self.rec is None or self._busy:
            return False
        return self._step(self.history.redo())

    def _release(self, event):
        if self._grabbed is not None:
            self.drop()
            return
        if self._drag_start is None:
            return
        start, self._drag_start = self._drag_start, None
        end = (event.x, event.y)
        if self.draft.points or not self._moved(start, end):
            if self.click_at(end):                     # the shape closed
                self.finish_outline(self._ask_name())
            return
        if marking.box_outline(to_video(start, self.scale, self.size),
                               to_video(end, self.scale, self.size)) is None:
            self.show_frame()        # a slip: no box, and no name asked
            return
        self.add_item(self._ask_name(), start, end)

    def _ask_name(self):
        """Ask what the finished shape is, offering the items there
        already are (name_box.py)."""
        return self.ask_name(self.root, items.names(self.marking.views))

    def click_at(self, position) -> bool:
        """One click on the picture at a canvas position: a dot of the
        shape under way, or -- on its first dot -- the end of it. True
        when the shape has just been closed and wants a name."""
        closed = self.draft.click(
            to_video(position, self.scale, self.size), self.scale)
        self._draw_draft()
        return closed

    def finish_outline(self, name) -> bool:
        """Name the closed shape and keep it as an item (saved). With no
        name it is abandoned. False if nothing was added."""
        added = self.marking.add_outline(name, self.frame_number,
                                         self.draft.points)
        self.draft.clear()
        if added:
            self._keep()
            self._refresh_list()
        self.show_frame()
        return added

    def undo_dot(self):
        self.draft.undo()
        self._draw_draft()

    def abandon_outline(self):
        self.draft.clear()
        self.canvas.delete("rubber")
        self._draw_draft()

    def add_item(self, name, start, end) -> bool:
        """Add the box dragged from `start` to `end` (canvas positions) on
        the frame on show; saves the items. False if it was not added."""
        added = self.marking.add_box(
            name, self.frame_number,
            to_video(start, self.scale, self.size),
            to_video(end, self.scale, self.size))
        if added:
            self._keep()
            self._refresh_list()
        self.show_frame()
        return added

    def selected_view(self):
        """The index, among the views, of the entry selected in the
        list (which is in frame order, not the views' own), or None."""
        chosen = self.listbox.curselection()
        order = self.marking.order()
        if not chosen or chosen[0] >= len(order):
            return None
        return order[chosen[0]]

    def select_view(self, index) -> None:
        """Select the list entry of the view at `index`."""
        self.listbox.selection_clear(0, "end")
        if 0 <= index < len(self.marking.views):
            self.listbox.selection_set(self.marking.order().index(index))

    def remove_selected(self):
        chosen = self.selected_view()
        if chosen is None or self._busy:
            return
        self.marking.remove(chosen)
        self._keep()
        self._refresh_list()
        self.show_frame()

    def rename_selected(self):
        chosen = self.selected_view()
        if chosen is None or self._busy:
            return
        name = simpledialog.askstring(
            "Rename", "New name (an existing name joins the two):",
            initialvalue=self.marking.views[chosen].name,
            parent=self.root)
        self.rename_item(chosen, name)

    def toggle_partial(self):
        """Mark the selected view as partial, or as whole again. Returns
        what it now is, or None with nothing selected."""
        chosen = self.selected_view()
        if chosen is None or self._busy:
            return None
        partial = not self.marking.views[chosen].partial
        self.marking.set_partial(chosen, partial)
        self._keep()
        self._refresh_list()
        self.select_view(chosen)
        return partial

    def rename_item(self, index, name) -> bool:
        old = (self.marking.views[index].name
               if 0 <= index < len(self.marking.views) else None)
        if not self.marking.rename(index, name):
            return False
        # Its "not here" stretches go with it to the new name.
        path = absent.path_beside(self.items_path())
        try:
            absent.save(path, absent.renamed(absent.load(path), old,
                                             name.strip()))
        except (absent.AbsentError, OSError):
            pass                     # unreadable: the next Track says so
        self._keep()
        self._refresh_list()
        self.show_frame()
        return True

    def _item_picked(self, _event=None):
        """Show the frame an item was found or marked on."""
        chosen = self.selected_view()
        if chosen is not None and self.rec is not None and not self._busy:
            frame = self.marking.views[chosen].frame
            self._note_frame()
            self.slider.set(frame)
            self.show_frame(frame)
            self._arrived()

    def _refresh_list(self):
        self.listbox.delete(0, "end")
        for row in self.marking.rows():
            self.listbox.insert("end", row)
        self._highlight_rows()
        self._draw_strip()

    def _highlight_rows(self):
        """Tint the list entries that are on the frame on show, so the
        ones Remove selected and Rename would act on here stand out."""
        for row, i in enumerate(self.marking.order()):
            if row >= self.listbox.size():
                break
            self.listbox.itemconfig(
                row, background="#fff3c4"
                if self.marking.views[i].frame == self.frame_number else "")

    # --- the reference frames strip ------------------------------------------------
    def _draw_strip(self):
        """A tick for every frame that holds a view: yellow where an item
        was first found or marked, teal where there are only angles; a
        violet half-tick for every suggested frame still open
        (motion.py); and a white line for the frame on show."""
        strip = self.strip
        strip.delete("all")
        if self.rec is None or not self.objects_mode():
            self.references_var.set("")
            return
        width, total = strip.winfo_width(), len(self.rec.frame_times)
        frames = self.marking.reference_frames()
        suggested = self.suggested_frames()
        for frame in suggested:
            x = marking.strip_x(frame, total, width)
            strip.create_rectangle(x - 1, 2, x + 1, 9, outline="",
                                   fill=SUGGESTED_COLOUR, tags="suggested")
        for frame, first, _extra in frames:
            x = marking.strip_x(frame, total, width)
            strip.create_rectangle(
                x - 2, 2, x + 2, 16, outline="",
                fill=BOX_COLOUR if first else ANGLE_COLOUR)
        x = marking.strip_x(self.frame_number, total, width)
        strip.create_line(x, 0, x, 18, fill="#ffffff")
        angles_only = sum(1 for _f, first, _e in frames if not first)
        self.references_var.set(
            f"{len(frames)} reference frame{'s' if len(frames) != 1 else ''}"
            + (f", {angles_only} of them angles" if angles_only else "")
            + (f"; {len(suggested)} suggested" if suggested else ""))

    def strip_clicked(self, x) -> None:
        """Go to the reference frame whose tick was clicked; a click
        between ticks goes to that place in the video."""
        if self.rec is None or not self.objects_mode():
            return
        target = self.marking.strip_target(
            x, len(self.rec.frame_times), self.strip.winfo_width(),
            also=self.suggested_frames())
        self._note_frame()
        self.slider.set(target)
        self.show_frame(target)
        self._arrived()

    def suggested_frames(self) -> list:
        """The frames suggested for a new angle that no view answers
        yet (motion.py); none in screen mode or without movement data."""
        if (self.rec is None or self.suggested is None
                or not self.objects_mode()):
            return []
        return self.suggested.open([v.frame for v in self.marking.views])

    def go_to_suggested(self, delta):
        """Go to the next or previous suggested frame; stays put at the
        ends. Returns the frame gone to, or None."""
        target = motion.step(self.suggested_frames(), self.frame_number,
                             delta)
        if target is not None:
            self._note_frame()
            self.slider.set(target)
            self.show_frame(target)
            self._arrived()
        return target

    def go_to_reference(self, delta):
        """Go to the next or previous reference frame; stays put at the
        ends. Returns the frame gone to, or None."""
        if self.rec is None or not self.objects_mode():
            return None
        target = self.marking.step_reference(self.frame_number, delta)
        if target is not None:
            self._note_frame()
            self.slider.set(target)
            self.show_frame(target)
            self._arrived()
        return target

    # --- Back and Forward ------------------------------------------------------
    # Places (places.py): (recording folder, mode, frame, (name, frame) of
    # the item selected or None). Jumps make steps; sliding and playing do
    # not: the frame reached is noted at the next jump, or at Back.
    def _place(self):
        if self.rec is None:
            return None
        chosen = self.selected_view() if self.objects_mode() else None
        item = (None if chosen is None else
                (self.marking.views[chosen].name,
                 self.marking.views[chosen].frame))
        return (self.rec.path, self.mode.get(), self.frame_number, item)

    def _note_frame(self) -> None:
        """Before a jump: the frame the person got to in this place, kept
        in it (no step), so Back returns to where they were."""
        here = self.places.current
        if (not self._moving and self.rec is not None and here is not None
                and here[0] == self.rec.path):
            self.places.note(here[:2] + (self.frame_number,) + here[3:])

    def _arrived(self) -> None:
        """After a jump the person made: a step, unless Back or Forward."""
        if not self._moving:
            self.places.visit(self._place())
        self._show_nav()

    @staticmethod
    def _exists(place) -> bool:
        return os.path.isdir(place[0])

    def _show_nav(self) -> None:
        """The buttons: greyed with nowhere to go, and while a run goes
        (a recording is not changed under it)."""
        free = not self._busy
        self.nav.show(free and self.places.can_back(self._exists),
                      free and self.places.can_forward(self._exists))

    def go_back(self) -> bool:
        return self._navigate(self.places.back)

    def go_forward(self) -> bool:
        return self._navigate(self.places.forward)

    def _navigate(self, move) -> bool:
        """Show the place `move` gives. Only shows: nothing is tracked,
        loaded or changed; another recording is opened as by hand."""
        if self._busy:
            return False
        self._note_frame()
        place = move(self._exists)
        self._show_nav()
        if place is None:
            return False
        self._moving = True
        try:
            return self._show_place(place)
        finally:
            self._moving = False
            self._show_nav()

    def _show_place(self, place) -> bool:
        path, mode, frame, item = place
        if mode != self.mode.get():
            self.mode.set(mode)
            self._mode_changed()
        if self.rec is None or self.rec.path != path:
            if not self.open_recording(path):
                return False
        frame = max(0, min(frame, len(self.rec.frame_times) - 1))
        self.slider.set(frame)
        self.show_frame(frame)
        self.select_view(next((i for i, view in enumerate(self.marking.views)
                               if item == (view.name, view.frame)), -1))
        return True

    def remove_angle(self):
        """Take back the angles on the frame on show (Marking.remove_angle);
        says what was removed, or that there was nothing to remove."""
        if self.rec is None or self._busy:
            return []
        removed = self.marking.remove_angle(self.frame_number)
        if removed:
            self._keep()
            self._refresh_list()
            self.show_frame()
            text = (f"Frame {self.frame_number} is no longer an angle for: "
                    + ", ".join(removed) + ".")
        else:
            text = (f"No angle to remove on frame {self.frame_number}. "
                    "Click an angle in the list to go to its frame. (An "
                    "item's first entry is the item itself: use Remove "
                    "selected for that.)")
        messagebox.showinfo("Remove this angle", text, parent=self.root)
        return removed

    # --- reference angles ------------------------------------------------------
    def add_angle(self):
        """Make the frame on show a reference angle for every item that
        can be found in it; says which were and were not. Returns
        angles.Added, or None if nothing could be done."""
        if self.rec is None or self._busy:
            return None
        try:
            result = angles.add_angle(
                self.rec, self.marking.views, self.frame_number,
                saved=library.for_recording(self.rec, self.marking.views,
                                            self.library_folder,
                                            self.work_folder()))
        except items.ItemsError as e:
            messagebox.showinfo("Add this angle", str(e), parent=self.root)
            return None
        if result.added:
            self.marking = self._marked(result.views)
            self._keep()
            self._refresh_list()
            self.show_frame()
        messagebox.showinfo(
            "Add this angle", angles.report_text(result, self.frame_number),
            parent=self.root)
        return result

    # --- saved items -----------------------------------------------------------
    def save_selected_to_library(self):
        """Ask what to save the selected item as, and save it."""
        chosen = self.selected_view()
        if self.rec is None or self._busy:
            return None
        if chosen is None:
            messagebox.showinfo(
                "Save to library", "Select an item in the list first.",
                parent=self.root)
            return None
        name = simpledialog.askstring(
            "Save to library",
            "Save as (the name of an item already saved adds these "
            "angles to it):",
            initialvalue=self.marking.views[chosen].name,
            parent=self.root)
        if not name:
            return None
        try:
            added, replaced = self.save_to_library(chosen, name)
        except items.ItemsError as e:
            messagebox.showerror("Not saved", str(e), parent=self.root)
            return None
        total = dict((row[0], row) for row in library.rows(
            self.library_folder))[name.strip()]
        messagebox.showinfo(
            "Saved",
            f"\"{total[0]}\": {added} angle{'s' if added != 1 else ''} "
            f"added" + (f", {replaced} updated" if replaced else "")
            + f". It now has {total[1]} from {len(total[2])} "
            f"recording{'s' if len(total[2]) != 1 else ''}.",
            parent=self.root)
        return added, replaced

    def save_to_library(self, index, name) -> tuple:
        """Save every view of the item whose view is at `index` (among
        the views) to the library as `name`; (views added, views
        replaced)."""
        item = self.marking.views[index].name
        views = [v for v in self.marking.views if v.name == item]
        pictures = pipeline.read_frames(self.rec.video_path,
                                        [v.frame for v in views])
        return library.save_item(name, views, pictures,
                                 library.source_of(self.rec),
                                 self.library_folder)

    def saved_items(self):
        """Open the box that picks which saved items this recording
        looks for."""
        if self.rec is None or self._busy:
            return None
        self.saved_box = library_window.SavedItemsBox(
            self.root, library.chosen(self.work_folder()), self.use_saved,
            self.library_folder)
        return self.saved_box

    def use_saved(self, names) -> None:
        """Set the saved items this recording looks for."""
        library.choose(self.work_folder(), names)
        self._show_saved()

    def _show_saved(self):
        names = (library.chosen(self.work_folder())
                 if self.rec is not None else [])
        self.saved_var.set(window_fit.shorten(
            "Saved items looked for: " + ", ".join(names), SAVED_LONGEST)
            if names else "")

    # --- finding the items ---------------------------------------------------------
    def find_items(self):
        """Look through the video for items (in the background) and list
        them. Replaces the list, after asking if there is one."""
        if self.rec is None or self._busy:
            return
        if self.marking.views and not messagebox.askyesno(
                "Find items", "This replaces the items listed now. Go on?",
                parent=self.root):
            return
        self._start("Finding items…", self._find_work, self.rec,
                    self.items_path())

    def _find_work(self, rec, items_path):
        try:
            found = discover.find_and_save(
                rec, items_path,
                progress=lambda done, total: self._messages.put(
                    ("progress", done, total)))
            self._messages.put(("found", found))
        except Exception as e:            # shown to the person, not lost
            self._messages.put(("failed", e))

    def _start(self, status, work, *args):
        self._busy = True
        self._show_nav()
        for button in (self.track_button, self.find_button,
                       self.batch_button):
            button.configure(state="disabled")
        self._show_instances()                   # no change of instance now
        self.status_var.set(status)
        if self._region_box_open():
            self.region_box.busy(True)
        self._doing, self._pace = status, stepwise.Pace(self.clock())
        level = self.cores_level()         # read here: Tk's own thread
        self._speed_log = (speedlog.new_path(self.files_home)
                           if self.speed_log_var.get() else None)
        log, about = self._speed_log, {
            "job": status.rstrip("…"),
            "cores allowed": f"{cpu.LABELS[level]} ({cpu.cores(level)} of "
                             f"{cpu.cores(cpu.ALL)}; features of "
                             f"{cpu.at_once(level)} frames at once)"}

        def gently(*given):
            # Low priority, and no more cores than chosen (cpu.py); a
            # speed log if asked for (speedlog.py).
            with cpu.eased(level), speedlog.recording(log, about):
                speedlog.note("priority", f"{cpu.priority()} "
                                          f"({cpu.describe()})")
                work(*given)
        threading.Thread(target=gently, daemon=True, args=args).start()
        self.root.after(100, self._poll)

    # --- the fixation screen ---------------------------------------------------
    def fixation_screen(self):
        """Show the dots, full screen (fixation_window.py). A recording
        that films them has its gaze corrected when it is tracked."""
        if self._busy or not messagebox.askokcancel(
                "Fixation screen",
                "Start the glasses recording first, and sit as you will "
                "for the task.\n\nThe screen shows 10 dots, one at a "
                "time, 4 seconds each. Look at the middle of each dot "
                "until it goes. Escape stops it.\n\nWhen that recording "
                "is tracked, its gaze is corrected from the dots.",
                parent=self.root):
            return
        fixation_window.FixationWindow(
            self.root, self._fixation_done, self.fixation_folder).start()

    def _fixation_done(self, run, finished, problem=""):
        if problem:
            messagebox.showerror("Fixation screen", problem,
                                 parent=self.root)
        if run is None:
            self.status_var.set("The fixation screen was not shown.")
        elif finished:
            self.status_var.set(
                f"Fixation screen shown (run {run.name}). Track the "
                "recording that filmed it to correct its gaze.")
        else:
            self.status_var.set(
                f"Fixation screen stopped early (run {run.name}); a "
                "recording of it is corrected only if four dots were "
                "looked at.")

    # --- tracking --------------------------------------------------------------
    def _only(self):
        """The frames Track follows: one step's (first, one past the
        last), or None for the whole video (always, in screen mode)."""
        return self.steps_bar.only() if self.objects_mode() else None

    def _name_track(self):
        self.track_button.configure(
            text="Track" if self._only() is None else "Track this step")

    def _steps_changed(self, moved=False):
        """The steps row was used: name the Track button for what it
        will do now, and show the step gone to."""
        self._name_track()
        only = self._only()
        if moved and only is not None and self.rec is not None:
            self.slider.set(only[0])
            self.show_frame(only[0])

    def track(self):
        if self.rec is None or self._busy:
            return
        self._step_run = False
        if self.extra_mode() is not None:
            self.extra_mode().start(self)
            return
        if self.screen_mode():
            if not os.path.exists(screen_pipeline.layout_path(self.rec.path)):
                messagebox.showinfo(
                    "No screen layout",
                    "Choose the screen layout first: the session's "
                    "Experiment_Log.csv, or a screen_layout.json.",
                    parent=self.root)
                return
            self._start("Finding the screen…", self._screen_work,
                        self.rec.path, self.video_var.get())
            return
        only = self._only()
        self._step_run = only is not None
        what = ("tracking" if only is None
                else "tracking s" + self.steps_bar.text()[1:])
        # With nothing listed the run has no items: it writes the gaze
        # (corrected, if the video shows a fixation screen) and finds
        # nothing by itself. Finding is the Find items button's.
        listed = self.marking.views or library.chosen(self.work_folder())
        self._start("T" + what[1:] + ("" if listed else NO_ITEMS_NOTE) + "…",
                    self._work,
                    self.rec.path, self.items_path(), self.video_var.get(),
                    self.work_folder(), only, self.every_step())

    def _screen_work(self, path, video):
        try:
            run = screen_pipeline.run(
                path, video=video, fixation_folder=self.fixation_folder,
                progress=lambda done, total: self._messages.put(
                    ("progress", done, total)))
            self._messages.put(("done", run))
        except Exception as e:            # shown to the person, not lost
            self._messages.put(("failed", e))

    def _work(self, path, items_path, video, work_folder=None, only=None,
              every=1):
        try:
            result = pipeline.run(
                path, items_path, video=video, work_folder=work_folder,
                only=only, every=every,
                library_folder=self.library_folder,
                fixation_folder=self.fixation_folder,
                progress=lambda done, total: self._messages.put(
                    ("progress", done, total)))
            self._messages.put(("done", result))
        except Exception as e:            # shown to the person, not lost
            self._messages.put(("failed", e))

    # --- an object in a region (region_window.py, region_pipeline.py) -------------
    def object_in_region(self):
        """Open the "Object in a region" box (or bring it forward)."""
        if self.rec is None:
            self.status_var.set("Open a recording first.")
            return None
        if self._region_box_open():
            self.region_box.win.lift()
            return self.region_box
        self.region_box = region_window.RegionBox(self.root, self)
        return self.region_box

    def _region_box_open(self) -> bool:
        return self.region_box is not None and self.region_box.exists()

    def _close_region_box(self):
        if self._region_box_open():
            self.region_box.close()
        self.region_box = None

    def region_views(self) -> list:
        """The items marked in the instance worked on."""
        return list(self.marking.views)

    def layout_chosen(self) -> bool:
        return self.rec is not None and os.path.exists(
            screen_pipeline.layout_path(self.rec.path))

    def layout_text(self) -> str:
        """The screen layout of the recording open, in a line."""
        if not self.layout_chosen():
            return "Layout: none chosen for this recording."
        try:
            layout = screen.load(screen_pipeline.layout_path(self.rec.path))
        except screen.LayoutError as e:
            return f"Layout: {e}"
        return (f"Layout: screen {layout.width:.0f} x {layout.height:.0f} "
                f"pixels, {len(layout.markers)} markers.")

    @staticmethod
    def open_folder(folder) -> None:
        open_folder(folder)

    def start_region(self, setup):
        """Save the set-up and find the region and the object in every
        frame. Raises region.RegionError if the set-up cannot be saved."""
        if self.rec is None or self._busy:
            raise region.RegionError("Wait for the job running to finish.")
        region.save_setup(self.work_folder(), setup)
        self._step_run = False
        self._start("Finding the region and the object…", self._region_work,
                    self.rec.path, self.work_folder())

    def _region_work(self, path, folder):
        try:
            run = region_pipeline.run(
                path, folder, progress=lambda done, total: self._messages.put(
                    ("progress", done, total)))
            self._messages.put(("region_done", run))
        except Exception as e:            # shown to the person, not lost
            self._messages.put(("region_failed", str(e)))

    # --- a batch ----------------------------------------------------------------
    def show_batch(self):
        """Open the Batch box (batch_window.py): which recordings, which
        saved items."""
        if self._busy:
            return None
        return batch_window.BatchBox(self.root, self.run_batch,
                                     self.files_home, self.library_folder)

    def run_batch(self, paths, names, video=False) -> None:
        """Track each of the recordings for the saved items named, in
        the background (batch.py)."""
        if self._busy:
            return
        self._step_run = False
        self._start(f"Batch: recording 1 of {len(paths)}…",
                    self._batch_work, list(paths), list(names), video,
                    self.every_step())

    def _batch_work(self, paths, names, video, every=1):
        try:
            outcomes = batch.run(
                paths, names, video=video, every=every,
                library_folder=self.library_folder,
                fixation_folder=self.fixation_folder,
                progress=lambda index, done, total: self._messages.put(
                    ("batch", index, len(paths), done, total)))
            self._messages.put(("batch_done", outcomes))
        except Exception as e:            # shown to the person, not lost
            self._messages.put(("failed", e))

    def _poll(self):
        try:
            while True:
                self.handle(self._messages.get_nowait())
        except queue.Empty:
            pass
        if self._busy:
            self.root.after(100, self._poll)

    def handle(self, message):
        kind = message[0]
        if kind == "batch":              # (index, recordings, done, total)
            self._doing = (f"Batch: recording {message[1] + 1} of "
                           f"{message[2]}…")
            kind, message = "progress", ("progress", *message[3:])
        if kind == "progress":
            self.progress.configure(maximum=max(message[2], 1),
                                    value=message[1])
            if self._region_box_open():
                self.region_box.show_progress(message[1], message[2])
            if self._pace is not None:   # "Tracking…  42%  about 3 min left"
                self.status_var.set(self._doing + "  " + self._pace.text(
                    message[1], message[2], self.clock()))
            return
        self._busy = False
        self._show_nav()
        self._pace = None
        # Where the job's speed log is, if it kept one: said with the
        # job's own last words.
        kept = ("" if self._speed_log is None
                else f"Speed log: {self._speed_log}")
        self._speed_log = None
        for button in (self.track_button, self.find_button,
                       self.batch_button):
            button.configure(state="normal")
        self._show_instances()
        self.progress.configure(value=0)
        if self._region_box_open():
            self.region_box.busy(False)
        if kind == "region_done":
            self.status_var.set("Object in a region: done.")
            if self._region_box_open():
                self.region_box.show_result(message[1])
        elif kind == "region_failed":
            self.status_var.set("Object in a region: not done.")
            if self._region_box_open():
                self.region_box.show_failure(message[1])
            else:
                messagebox.showerror("Object in a region", message[1],
                                     parent=self.root)
        elif kind == "found":
            self.marking = self._marked(message[1].views)
            self._note_move()
            self._refresh_list()
            self.show_frame()
            self.status_var.set(f"Found {len(items.names(message[1].views))}"
                                " items.")
            messagebox.showinfo("Items found",
                                discover.report_text(message[1]),
                                parent=self.root)
        elif kind == "done":
            self.results_dir = message[1].out_dir
            self.open_button.configure(state="normal")
            self.view_button.configure(state="normal")
            if self._step_run:           # straight to looking at the step
                self.status_var.set(
                    f"{self.steps_bar.text()} tracked. Correct it and "
                    "Track again, or Step ▶ for the next.")
                self.view_results()
            else:
                self.status_var.set("Done.")
                self._show_summary(message[1].summary
                                   + (f"\n{kept}\n" if kept else ""))
        elif kind == "batch_done":
            outcomes = message[1]
            self.status_var.set("Batch done.")
            # The recording open may have been in it: take up its Batch
            # instance and results.
            if self.rec is not None and any(
                    os.path.samefile(o.path, self.rec.path)
                    for o in outcomes if os.path.exists(o.path)):
                self.open_recording(self.rec.path, quiet=True)
            self._show_summary(batch.report(outcomes)
                               + (f"\n\n{kept}\n" if kept else ""))
        else:
            self.status_var.set("Failed.")
            messagebox.showerror("Tracking failed", str(message[1]),
                                 parent=self.root)
        if kept and (kind not in ("done", "batch_done") or self._step_run):
            # No summary box for these: the status line says it.
            self.status_var.set(self.status_var.get() + "  Speed log kept "
                                f"(in \"{speedlog.FOLDER_NAME}\").")

    def _show_summary(self, text):
        box = tk.Toplevel(self.root)
        box.transient(self.root)
        box.title("Summary")
        holder = ttk.Frame(box)
        holder.pack(fill="both", expand=True)
        widget = tk.Text(holder, width=60, height=12, wrap="none")
        window_fit.add_bars(holder, widget, horizontal=True)
        widget.insert("1.0", text)
        copying.copyable_text(widget)
        window_fit.fit(box, SUMMARY_SIZE)
        self.summary_window = box

    def view_results(self):
        """Open the viewer on this recording's results (step by step:
        at the step being worked on); says why if there are none to
        show. A viewer already open is closed: it shows an older run."""
        if self.rec is None:
            return None
        if self.viewer is not None and self.viewer.win.winfo_exists():
            self.viewer.close()
        try:
            loaded = (self.extra_mode().load(self.rec.path, self.results_dir)
                      if self.extra_mode() is not None
                      else screen_pipeline.load(self.rec.path,
                                                self.results_dir)
                      if self.screen_mode()
                      else results.load(self.rec.path, self.results_dir))
        except (results.ResultsError, recording.RecordingError) as e:
            messagebox.showerror("No results to view", str(e),
                                 parent=self.root)
            return None
        only = self._only()
        self.viewer = viewer.Viewer(
            self.root, loaded,
            items_path=self.items_path() if self.objects_mode() else None,
            on_adjusted=self.reload_items, on_retrack=self.track,
            label=(self.instance if self.objects_mode()
                   else self.extra_mode().label if self.extra_mode()
                   else "")
            + ("" if only is None else f", {self.steps_bar.text()}"),
            start_frame=0 if only is None else only[0])
        return self.viewer

    def reload_items(self) -> None:
        """Take up the items file again after something else wrote it
        (outlines corrected in the viewer)."""
        try:
            views = (items.load(self.items_path())
                     if os.path.exists(self.items_path()) else [])
        except items.ItemsError:
            views = []
        self.marking = self._marked(views)
        self._note_move()
        self._refresh_list()
        self.show_frame()

    def show_history(self):
        """Open the History box on the runs made here; says so if there
        are none yet, or why they cannot be shown."""
        if self.rec is None or not self.objects_mode():
            return None
        try:
            if not runs.load(self.work_folder()):
                messagebox.showinfo(
                    "History",
                    "No run has been recorded here yet. Every Track from "
                    "now on is added to the history.", parent=self.root)
                return None
            self.runs_window = runs_window.RunsWindow(
                self.root, self.work_folder(), label=self.instance)
        except runs.RunsError as e:
            messagebox.showerror("History", str(e), parent=self.root)
            return None
        return self.runs_window

    def open_results(self):
        if self.results_dir:
            open_folder(self.results_dir)


def open_folder(folder) -> None:
    """Show a folder in the system's file browser."""
    if sys.platform == "darwin":
        subprocess.run(["open", folder], check=False)
    elif os.name == "nt":
        os.startfile(folder)                           # noqa: windows only


def main(modes=()) -> int:
    """Open the window; `modes`: dev modes beside the two (Window)."""
    root = tk.Tk()
    Window(root, modes=modes)
    root.mainloop()
    return 0
