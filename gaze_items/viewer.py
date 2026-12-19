"""
The results viewer: the video with every item's outline and the gaze
drawn on it, and beside it everything the run extracted.

  the picture    the frame, outlines coloured by how each item was found
                 (green direct, orange nearby, magenta flow), the item
                 being looked at thick and yellow, the gaze a red circle
  Looking at     the item under the gaze right now; "Blink" beside it
                 while the glasses' own blink list has a blink going on
  the timeline   one row per item, a bar wherever it was looked at, and
                 (when the recording lists blinks) a last row with a mark
                 per blink; the line is now; click or drag to move
                 through the video
  Looks          every look in order; click one to jump to it
  ◀ Frame, Frame ▶   one frame back or on (also the Left and Right
                 arrow keys); playing stops
  Items          per item: share of the video in view, time looked at,
                 number of looks, first look, and whether it is in the
                 picture now
  On the screen  (screen mode only) the screen drawn flat with its
                 markers, and the gaze on it in screen pixels, with the
                 last second's trail
  Export…        the gaze as one csv file, in a chosen form (export.py)
  Eyes           (tick boxes, top right) the eye cameras' picture for
                 the moment on show, above the lists; Eye overlay draws
                 the pupils' and lids' outlines on it from the data;
                 Pupil size draws two discs the size of the pupils
                 (eyes.py). A box is greyed out when the recording
                 lacks what it needs
  correcting     (objects, while paused) every outline has a handle on
                 each corner. Drag a handle, or the inside of an outline
                 to move it whole; right-click an edge to add a corner
                 there, or a corner to remove it. The corrected outline
                 is saved as one more angle of that item (adjust.py) for
                 the next Track. Undo and Redo step through the last 10
                 corrections (history.py)
  a new item     (objects) right-click the picture anywhere that is not
                 on an outline's edge or corner: a menu offers "New
                 item…". Then click round the thing's edge and click the
                 first dot to close the shape, or drag a box; a name is
                 asked for. Right-click takes the last dot back (with
                 none, it stops); Esc stops. The name box offers the
                 items there are (name_box.py). The shape is kept like a
                 correction (adjust.py): a new name is a new item for
                 the next Track
  not here       (objects) right-click INSIDE an outline that is not of
                 its item at all: the menu offers to mark the item "not
                 here" in this frame, in the whole stretch of frames it
                 was found in round this one, or in the whole video
                 (absent.py). The outline goes; the next Track gives the
                 item none there. Right-click a frame inside such a
                 stretch to bring the item back
  to check       (objects) an outline whose SHAPE is like none of its
                 item's logged angles is probably wrong (review.py). It
                 is only pointed out: amber corner handles, an amber
                 line over that stretch on the item's timeline row, and
                 a note at the top. ◀ Check and Check ▶ go to the worst
                 frame of the previous or next such stretch. Once one
                 has been corrected, the others of the same wrong shape
                 turn grey ("probably fixed": the next Track will know
                 that angle) and are skipped
  Pupil Cloud    (a row under the top one, only when the recording has
                 a pupil_cloud folder) Pupil Cloud's gaze as a blue
                 ring, its areas of interest for the frame on show and
                 on the timeline, which area is which item, and the
                 comparison (cloud_bar.py)
  Gaze correction  (a row under the top one, only when the run's gaze
                 was corrected from a fixation screen, or the video was
                 seen to show one) what the correction was; Original
                 gaze draws the glasses' own gaze as an orange ring
                 beside the corrected red one; and while the fixation
                 screen is in the picture its edge is outlined and the
                 dot on show ringed, as the program detected them
                 (correction_bar.py)
  the edge       nothing can be dragged or drawn off the picture: a
                 corner stops at its edge (onscreen.py). An outline
                 with a side along the edge is saved as a PARTIAL view
                 (items.py): it shows only what is in the picture

All of it is read from the run's files by results.py; this file only
wires widgets. Closing destroys the window after cancelling its timer.
"""

import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk

import cv2
from PIL import Image, ImageTk

from gaze_items import (absent, blinks, cloud_bar, copying, correction_bar,
                        drawing, export, eyes, items, motion, name_box,
                        onscreen, pipeline, recording, review, table_copy,
                        window_fit)
from gaze_items.adjust import WHOLE, Adjustments, same_state
from gaze_items.history import History
from gaze_items.nav_buttons import NavButtons
from gaze_items.places import Places
from gaze_items.marking import (ANGLE_COLOUR, EDGE_RADIUS_PX, FIRST_COLOUR,
                                GRAB_RADIUS_PX, Draft, box_outline, is_drag,
                                shape_outline, to_video)

TICK_MS = 33
SPEEDS = (0.25, 0.5, 1.0, 2.0)
PALETTE = ("#4e9af1", "#f1a14e", "#5fc97a", "#e0607e", "#b48af0",
           "#e8d44d", "#4ecfc9", "#f08a5d", "#9aa5b1", "#c9e265")
ROW_HEIGHT = 16
LOOKING_LONGEST = 40         # an item's name is cut here in the large "Looking at" line
# A body run's joint table shows this many rows and scrolls the rest (54 a
# frame): its own height, so the side column's lists keep theirs.
JOINT_ROWS_SHOWN = 10
TIMELINE_ROWS_SHOWN = 5      # more rows than this scroll, so many items never make the window tall
VIEWER_SIZE = (1240, 680)    # the size it opens at, or the screen's if smaller
FRAME_KEYS = (("<Left>", -1), ("<Right>", 1))    # a key, and its step
LABEL_WIDTH = 150
INSET_WIDTH = 330            # the flat screen drawn beside the picture
INSET_TRAIL_FRAMES = 30
TITLE = "Gaze items: results"
NEW_ITEM = "New item…"       # the right-click menu's entry
# The menu's entries on an outline, and on a frame an item is absent from.
NOT_HERE_FRAME = "{name} is not here: this frame"
NOT_HERE_STRETCH = "{name} is not here: frames {first} to {last}"
NOT_HERE_VIDEO = "{name} is not here: the whole video"
BRING_BACK = "Bring {name} back (not here, frames {first} to {last})"
# An outline to check, and one a correction has probably fixed: its
# corner handles, and the line over its stretch on the timeline.
FLAG_COLOURS = {review.CHECK: "#e6b54a", review.FIXED: "#8d8d99"}
DRAWING_TEXT = ("Drawing a new item: click round its edge and click the "
                "first dot to close it, or drag a box. Right-click takes "
                "the last dot back; Esc stops.")


def timeline_x(seconds, length, width) -> float:
    """Where a moment sits across a timeline `width` pixels wide, the
    first LABEL_WIDTH of which hold the item names."""
    share = max(0.0, min(1.0, seconds / max(length, 1e-9)))
    return LABEL_WIDTH + (max(width, LABEL_WIDTH + 6) - LABEL_WIDTH - 4) * share


def timeline_seconds(x, length, width) -> float:
    """The moment a click at `x` on the timeline means: timeline_x's
    inverse, held to the video's length."""
    share = (x - LABEL_WIDTH) / (max(width, LABEL_WIDTH + 6) - LABEL_WIDTH - 4)
    return length * max(0.0, min(1.0, share))


def item_colour(names, name) -> str:
    return PALETTE[names.index(name) % len(PALETTE)] if name in names \
        else "#888888"


class Viewer:
    def __init__(self, parent, results, items_path=None, on_adjusted=None,
                 on_retrack=None, label="", start_frame=0):
        """`items_path`: the recording's items file; given, outlines can
        be corrected and are saved there. `on_adjusted` is called after
        each save; `on_retrack` when Track again is pressed. `label`
        goes in the window's title (the tracking instance on show).
        `start_frame` is the frame it opens on (a step's first, when
        the run tracked one step)."""
        self.results = results
        self.items_path = items_path if results.screen is None else None
        self.on_adjusted = on_adjusted
        self.on_retrack = on_retrack
        # The picture's (width, height): nothing is dragged off it.
        self.size = pipeline.video_size(results.rec.video_path)
        spans = []
        if self.items_path is not None:
            try:
                spans = absent.load(absent.path_beside(self.items_path))
            except absent.AbsentError:
                pass             # unreadable: begun again at the next save
        self._spans_then = tuple(spans)   # already in the run on show
        self.adjust = Adjustments(self.size, spans)
        self.history = History(self.adjust.state(), same_state)
        self.places = Places()   # Back and Forward: frames (places.py)
        # Which outlines to point out as probably wrong: none without an
        # items file to judge them by (_judge).
        self.review = review.Review(results.locations, self.size)
        self.scale = 1.0
        self._grabbed = None     # (name, corner, outline then, press point)
        self.draft = None        # the shape being drawn (marking.Draft),
                                 # or None when no new item is under way
        self._draw_start = None  # where the press came, while drawing
        self._pointer = (0, 0)   # the mouse's last place on the picture
        # Stood in for by the tests: both put something on the screen.
        # ask_name: (parent, the names there are) -> a name or None.
        self.ask_name = name_box.ask
        self.post_menu = self._post_menu
        self.win = tk.Toplevel(parent)
        self.win.transient(parent)
        self.win.title(TITLE + (f": {label}" if label else ""))
        self.win.protocol("WM_DELETE_WINDOW", self.close)
        self.frame_number = 0
        self.playing = False
        self._timer = None
        self._last_tick = None
        self._clock = 0.0                # seconds into the video while playing
        self._cap = cv2.VideoCapture(results.rec.video_path)
        self._next_read = 0
        self._kept = None                # (frame number, its picture)
        self._photo = None
        self.eyes = eyes.Eyes(results.rec)
        # The glasses' blinks: a list, or None when the recording has none.
        self.blinks = blinks.read(results.rec).blinks
        self.eye_shown = None            # the eye panel's picture, if up
        self._eye_photo = None
        self._eye_size = None            # the eye panel's, while it is up
        self._build()
        self._fill_tables()
        self._judge()
        self.show_frame(start_frame)
        self.places.note(self.frame_number)
        self._show_nav()
        window_fit.fit(self.win, VIEWER_SIZE)

    # --- widgets ---------------------------------------------------------------
    def _build(self):
        top = ttk.Frame(self.win, padding=(10, 8))
        top.pack(fill="x", side="top")
        self._top = top
        line = ttk.Frame(top)
        line.pack(fill="x")
        # The right-hand parts first: they keep their room; the long text
        # on the left wraps to what is left.
        self.time_var = tk.StringVar(value="")
        ttk.Label(line, textvariable=self.time_var, width=30,
                  anchor="e").pack(side="right")
        self.eyes_var = tk.BooleanVar(value=False)
        self.overlay_var = tk.BooleanVar(value=False)
        self.pupils_var = tk.BooleanVar(value=False)
        self.pupils_box = ttk.Checkbutton(
            line, text="Pupil size", variable=self.pupils_var,
            command=self.eyes_changed)
        self.pupils_box.pack(side="right", padx=(0, 14))
        self.overlay_box = ttk.Checkbutton(
            line, text="Eye overlay", variable=self.overlay_var,
            command=self.eyes_changed)
        self.overlay_box.pack(side="right", padx=(0, 6))
        self.eyes_box = ttk.Checkbutton(
            line, text="Eyes", variable=self.eyes_var,
            command=self.eyes_changed)
        self.eyes_box.pack(side="right", padx=(0, 6))
        self.blink_var = tk.StringVar(value="")
        ttk.Label(line, textvariable=self.blink_var, foreground="#c0392b",
                  font=("", 14, "bold"), width=6).pack(side="right",
                                                        padx=(0, 16))
        self.nav = NavButtons(line, self.go_back, self.go_forward)
        self.looking_var = tk.StringVar(value="")
        looking = ttk.Label(line, textvariable=self.looking_var,
                            font=("", 16, "bold"), justify="left")
        looking.pack(side="left", fill="x", expand=True)
        window_fit.wrap_label(looking, minimum=150,
                              variable=self.looking_var)
        self.review_var = tk.StringVar(value="")
        review_line = ttk.Label(top, textvariable=self.review_var,
                                foreground="#9a7b1e", justify="left")
        review_line.pack(fill="x", anchor="w")
        window_fit.wrap_label(review_line, variable=self.review_var)
        self.adjust_var = tk.StringVar(value="")
        # The frame's button, a line, then the whole run's (packed from the
        # right).
        self.adjust_row = ttk.Frame(self.win, padding=(10, 0))
        ttk.Button(self.adjust_row, text="Track again",
                   command=self.retrack).pack(side="right", padx=(6, 0))
        self.redo_button = ttk.Button(self.adjust_row, text="Redo",
                                      command=self.redo)
        self.redo_button.pack(side="right")
        self.undo_button = ttk.Button(self.adjust_row, text="Undo",
                                      command=self.undo)
        self.undo_button.pack(side="right", padx=6)
        ttk.Separator(self.adjust_row, orient="vertical").pack(
            side="right", fill="y", padx=(6, 0))
        ttk.Button(self.adjust_row, text="Undo this frame's corrections",
                   command=self.undo_frame).pack(side="right")
        said = ttk.Label(self.adjust_row, textvariable=self.adjust_var,
                         foreground="#1f7a74", justify="left")
        said.pack(side="left", fill="x", expand=True)
        window_fit.wrap_label(said, minimum=150, variable=self.adjust_var)
        for keys in ("<Command-z>", "<Control-z>"):
            self.win.bind(keys, lambda _e: self.undo())
        for keys in ("<Command-Shift-z>", "<Command-Z>", "<Control-Shift-z>",
                     "<Control-Z>", "<Control-y>"):
            self.win.bind(keys, lambda _e: self.redo())
        self.win.bind("<Escape>", lambda _e: self.stop_drawing())
        self.menu = tk.Menu(self.win, tearoff=0)
        self.menu.add_command(label=NEW_ITEM, command=self.start_drawing)
        # Pupil Cloud's answers, when the recording has them.
        self.cloud_bar = cloud_bar.CloudBar(self.win, self.results,
                                            on_change=self._cloud_changed)
        if self.cloud_bar.available():
            self.cloud_bar.frame.pack(fill="x", side="top")
        # The gaze correction and the fixation screen it came from.
        self.correction_bar = correction_bar.CorrectionBar(
            self.win, self.results, on_change=self.show_frame)
        if self.correction_bar.available():
            self.correction_bar.frame.pack(fill="x", side="top")

        controls = ttk.Frame(self.win, padding=(10, 6))
        controls.pack(fill="x", side="bottom")
        ttk.Button(controls, text="◀ Look",
                   command=lambda: self.step_look(-1)).pack(side="left")
        self.frame_back_button = ttk.Button(
            controls, text="◀ Frame", command=lambda: self.step_frame(-1))
        self.frame_back_button.pack(side="left", padx=(4, 0))
        self.play_button = ttk.Button(controls, text="Play", width=7,
                                      command=self.toggle)
        self.play_button.pack(side="left", padx=4)
        self.frame_on_button = ttk.Button(
            controls, text="Frame ▶", command=lambda: self.step_frame(1))
        self.frame_on_button.pack(side="left", padx=(0, 4))
        ttk.Button(controls, text="Look ▶",
                   command=lambda: self.step_look(1)).pack(side="left")
        self.check_back_button = ttk.Button(
            controls, text="◀ Check", command=lambda: self.step_check(-1))
        self.check_back_button.pack(side="left", padx=(10, 0))
        self.check_on_button = ttk.Button(
            controls, text="Check ▶", command=lambda: self.step_check(1))
        self.check_on_button.pack(side="left", padx=(4, 0))
        ttk.Button(controls, text="Export…",
                   command=self.export_dialog).pack(side="right")
        ttk.Label(controls, text="Speed:").pack(side="left", padx=(14, 4))
        self.speed = tk.DoubleVar(value=1.0)
        ttk.Combobox(controls, textvariable=self.speed, width=5,
                     state="readonly", values=SPEEDS).pack(side="left")
        self.slider = ttk.Scale(
            controls, from_=0, to=max(self.results.n_frames - 1, 1),
            command=self._slid)
        self.slider.pack(side="left", fill="x", expand=True, padx=12)
        # The arrow keys step a frame wherever the keyboard is in this
        # window. On the slider they would also move it by its own step,
        # so there the key is handled once and goes no further.
        for key, delta in FRAME_KEYS:
            self.win.bind(key, lambda _e, d=delta: self.step_frame(d))
            self.slider.bind(key, lambda _e, d=delta: self._key_on_slider(d))
        # Back and Forward: on the slider too, whose own Left and Right
        # keys would otherwise take Alt+Left as a frame step.
        self.nav.bind_keys(self.win, self.slider)

        rows = len(self.results.names) + (self.blinks is not None)
        self._timeline_total = ROW_HEIGHT * rows + 8
        shown = ROW_HEIGHT * min(rows, TIMELINE_ROWS_SHOWN) + 8
        timeline_row = ttk.Frame(self.win, padding=(10, 0))
        timeline_row.pack(fill="x", side="bottom")
        self.timeline = tk.Canvas(
            timeline_row, height=shown, width=200,
            background="#1d1d23", highlightthickness=0,
            scrollregion=(0, 0, 200, self._timeline_total),
            yscrollincrement=ROW_HEIGHT)
        if self._timeline_total > shown:       # many items: the rows scroll
            bar = ttk.Scrollbar(timeline_row, orient="vertical",
                                command=self.timeline.yview)
            self.timeline.configure(yscrollcommand=bar.set)
            bar.pack(side="right", fill="y")
        self.timeline.pack(side="left", fill="x", expand=True)
        self.timeline.bind("<Configure>", lambda _e: self.draw_timeline())
        self.timeline.bind("<ButtonPress-1>", self._timeline_pressed)
        self.timeline.bind("<B1-Motion>", self._timeline_clicked)
        # Wheel and trackpad: a row per step, a row's height of finger movement per row.
        window_fit.scroll.add(self.timeline, step_px=ROW_HEIGHT)

        body = ttk.Frame(self.win, padding=(10, 0))
        body.pack(fill="both", expand=True)
        # The side column scrolls when the window is short: its pictures
        # and tables keep their size, and the picture takes what is left.
        side_holder, side = window_fit.scrolled(body)
        side_holder.pack(side="right", fill="y", padx=(8, 0))
        # The eye panel sits above the lists; the holder keeps its place
        # while the panel is hidden.
        holder = ttk.Frame(side)
        holder.pack(side="top")
        self.eye_label = tk.Label(holder, borderwidth=0,
                                  background="#101014")
        self._enable_eye_boxes()
        self.inset = None
        if self.results.screen is not None:
            layout = self.results.screen.layout
            self.screen_var = tk.StringVar(value="")
            ttk.Label(side, textvariable=self.screen_var).pack(anchor="w")
            self.inset = tk.Canvas(
                side, width=INSET_WIDTH,
                height=int(INSET_WIDTH * layout.height / layout.width),
                background="#101014", highlightthickness=1,
                highlightbackground="#4a4a58")
            self.inset.pack(pady=(2, 8))
        parts = self.results.body         # body mode (dev): parts, joints
        word = parts.WORD if parts is not None else "Item"
        ttk.Label(side, text="Looks (click one to go to it)").pack(anchor="w")
        self.looks_tree = self._tree(side, (
            ("item", word, 150), ("start", "Start", 60),
            ("end", "End", 60), ("seconds", "Lasted", 60)), height=8)
        self.looks_tree.bind("<<TreeviewSelect>>", self._look_picked)
        ttk.Label(side, text=word + "s").pack(anchor="w", pady=(8, 0))
        self.items_tree = self._tree(side, (
            ("item", word, 130), ("view", "In view", 58),
            ("looked", "Looked at", 70), ("looks", "Looks", 46),
            ("first", "First look", 70), ("now", "Now", 62)), height=6)
        self.joints_tree = None
        if parts is not None:
            self._build_joints(side, parts)
        self.canvas = tk.Canvas(body, background="#17171c", width=240,
                                height=140, highlightthickness=0)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.canvas.bind("<Configure>", lambda _e: self.show_frame())
        self.canvas.bind("<ButtonPress-1>",
                         lambda e: self.press_at((e.x, e.y)))
        self.canvas.bind("<B1-Motion>", lambda e: self.drag_to((e.x, e.y)))
        self.canvas.bind("<ButtonRelease-1>", lambda _e: self.drop())
        for button in ("<ButtonPress-2>", "<ButtonPress-3>"):
            self.canvas.bind(
                button, lambda e: self.right_click_at(
                    (e.x, e.y), (e.x_root, e.y_root)))
        self.canvas.bind("<Motion>", lambda e: self.show_hint((e.x, e.y)))

    def _build_joints(self, side, body) -> None:
        """The per-frame table of a body run's joints, under the lists:
        its own height and scroll bar, a Copy button for the whole of it."""
        head = ttk.Frame(side)
        head.pack(fill="x", pady=(8, 0))
        ttk.Button(head, text="Copy", command=self.copy_joints).pack(
            side="right")
        self.joints_var = tk.StringVar(value=body.TABLE_TITLE)
        ttk.Label(head, textvariable=self.joints_var).pack(side="left")
        # Cmd/Ctrl+C and right-click copy it too (copying.py), the frame
        # line above the headings.
        self.joints_tree = self._tree(side, body.HEADINGS,
                                      height=JOINT_ROWS_SHOWN,
                                      title=self.joints_title)

    def _show_joints(self, n) -> None:
        """Frame n's joints in the table, the rows there changed in place
        (the table keeps its scroll position while playing)."""
        rows = self.results.body.table(n)
        self.joints_var.set(self.results.body.TABLE_TITLE if rows
                            else self.results.body.NONE_FOUND)
        tree = self.joints_tree
        have = tree.get_children()
        for i, row in enumerate(rows):
            if i < len(have):
                tree.item(have[i], values=row)
            else:
                tree.insert("", "end", iid=str(i), values=row)
        if len(have) > len(rows):
            tree.delete(*have[len(rows):])

    def joints_title(self) -> list:
        """The line copied above the joints table: the frame, and when."""
        return table_copy.joints_title(self.frame_number, self.seconds())

    def copy_joints(self) -> None:
        """The joints table on show, as a table, the frame line first."""
        copying.copy_whole(self.joints_tree, self.joints_title())

    @staticmethod
    def _tree(parent, columns, height, title=None):
        frame = ttk.Frame(parent)
        frame.pack(fill="both", expand=True)
        tree = ttk.Treeview(frame, columns=[c[0] for c in columns],
                            show="headings", height=height,
                            selectmode="browse")
        for name, heading, width in columns:
            tree.heading(name, text=heading)
            tree.column(name, width=width, anchor="w", stretch=False)
        bar = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=bar.set)
        window_fit.scroll.add(tree)
        tree.pack(side="left", fill="both", expand=True)
        bar.pack(side="left", fill="y")
        return copying.copyable_table(tree, title=title)

    def _fill_tables(self):
        for i, look in enumerate(self.results.looks):
            self.looks_tree.insert("", "end", iid=str(i), values=(
                look.item, f"{look.start:.2f}", f"{look.end:.2f}",
                f"{look.end - look.start:.2f}"))
        for name, in_view, seconds, count, first, _how in \
                self.results.item_rows:
            self.items_tree.insert("", "end", iid=name, values=(
                name, f"{100 * in_view:.0f}%", f"{seconds:.2f} s", count,
                "-" if first is None else f"{first:.2f} s", ""))

    # --- the picture -----------------------------------------------------------
    def _read(self, number):
        """Frame `number`'s picture, reading on from the last one where
        that is possible (seeking in the file is much slower)."""
        if self._kept is not None and self._kept[0] == number:
            return self._kept[1].copy()      # redrawn, as while dragging
        if number != self._next_read:
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, number)
        ok, frame = self._cap.read()
        self._next_read = number + 1
        self._kept = (number, frame.copy()) if ok else None
        return frame if ok else None

    def seconds(self) -> float:
        return float(self.results.rec.frame_times[self.frame_number])

    def show_frame(self, number=None):
        results = self.results
        if number is not None:
            number = int(min(max(number, 0), results.n_frames - 1))
            if number != self.frame_number:
                self.stop_drawing(redraw=False)   # a shape is one frame's
            self.frame_number = number
        n = self.frame_number
        frame = self._read(n)
        if frame is not None:
            locations = self.adjust.shown(n, results.locations[n])
            if results.body is not None:
                results.body.draw(frame, n)
            pipeline.draw(frame, locations, results.points[n],
                          results.looked[n])
            theirs = self.cloud_bar.point(n)
            if theirs is not None:               # Pupil Cloud's gaze
                cv2.circle(frame, (int(round(theirs[0])),
                                   int(round(theirs[1]))), 22,
                           cloud_bar.RING_BGR, 4)
            self.correction_bar.draw(frame, n)
            h, w = frame.shape[:2]
            scale = min(max(self.canvas.winfo_width(), 2) / w,
                        max(self.canvas.winfo_height(), 2) / h)
            self.scale = scale
            shown = cv2.resize(frame, (max(1, int(w * scale)),
                                       max(1, int(h * scale))))
            self._photo = ImageTk.PhotoImage(
                Image.fromarray(cv2.cvtColor(shown, cv2.COLOR_BGR2RGB)),
                master=self.win)
            self.canvas.delete("all")
            self.canvas.create_image(0, 0, anchor="nw", image=self._photo)
            self._draw_handles(locations)
            self._draw_draft()

        looked = results.looked[n]
        self.looking_var.set(
            "Looking at: " + window_fit.shorten(looked, LOOKING_LONGEST)
            if looked
            else ("Looking at: nothing marked" if results.points[n] is not None
                  else "No gaze in this frame"))
        self.blink_var.set(
            "Blink" if blinks.at(self.blinks, self.seconds()) is not None
            else "")
        self.time_var.set(f"{self.seconds():.2f} s   frame {n} of "
                          f"{results.n_frames - 1}")
        self.review_var.set(self.review.frame_text(n) or self.review.text())
        self.cloud_bar.show(n)
        self.correction_bar.show(n)
        if abs(float(self.slider.get()) - n) > 0.5:
            self.slider.set(n)
        if self.joints_tree is not None:
            self._show_joints(n)
        now = dict(results.in_view(n))
        for name in results.names:
            self.items_tree.set(name, "now", now.get(name, "not found"))
        current = results.look_at(self.seconds())
        if current is not None:
            if self.looks_tree.selection() != (str(current),):
                # This fires the list's "selected" event too, later, when
                # Tk gets round to it: _look_picked tells it from a click.
                self.looks_tree.selection_set(str(current))
                self.looks_tree.see(str(current))
        self._draw_cursor()
        self._draw_inset()
        self._draw_eyes()

    # --- the eyes --------------------------------------------------------------
    def _enable_eye_boxes(self):
        """A box can be ticked only when the recording has what it needs
        (and the overlay only while the eyes are shown)."""
        data = self.eyes
        if not data.has_video:
            self.eyes_var.set(False)
        if not (data.can_overlay and self.eyes_var.get()):
            self.overlay_var.set(False)
        if not data.has_state:
            self.pupils_var.set(False)
        self.eyes_box.configure(
            state="normal" if data.has_video else "disabled")
        self.overlay_box.configure(
            state="normal" if data.can_overlay and self.eyes_var.get()
            else "disabled")
        self.pupils_box.configure(
            state="normal" if data.has_state else "disabled")

    def eyes_changed(self):
        self._enable_eye_boxes()
        self._draw_eyes()

    def eye_picture(self):
        """The eye panel's picture for the frame on show (BGR), or None
        when nothing is ticked."""
        return eyes.panel(self.eyes, self.seconds(), self.eyes_var.get(),
                          self.overlay_var.get(), self.pupils_var.get())

    def _draw_eyes(self):
        picture = self.eye_shown = self.eye_picture()
        size = None if picture is None else picture.shape[:2]
        if size != self._eye_size:       # the side column holds more, or less
            self._eye_size = size
            window_fit.refit(self.win)
        if picture is None:
            self.eye_label.pack_forget()
            self._eye_photo = None
            return
        self._eye_photo = ImageTk.PhotoImage(
            Image.fromarray(cv2.cvtColor(picture, cv2.COLOR_BGR2RGB)),
            master=self.win)
        self.eye_label.configure(image=self._eye_photo)
        self.eye_label.pack(pady=(0, 8))

    # --- correcting outlines ---------------------------------------------------
    def can_adjust(self) -> bool:
        return self.items_path is not None

    def _draw_handles(self, locations):
        """A handle on every corner of every outline in the frame, while
        paused: teal on an outline that has been corrected, amber on one
        to check, grey on one a correction has probably fixed."""
        if not self.can_adjust() or self.playing:
            return
        corrected = set(self.adjust.on_frame(self.frame_number))
        flagged = self.review.on_frame(self.frame_number)
        for name, location in locations.items():
            if location is None:
                continue
            colour = (ANGLE_COLOUR if name in corrected
                      else FLAG_COLOURS.get(flagged.get(name), "#ffffff"))
            for x, y in location.outline:
                cx, cy = x * self.scale, y * self.scale
                self.canvas.create_rectangle(
                    cx - 4, cy - 4, cx + 4, cy + 4, fill=colour,
                    outline="#17171c", tags="handle")

    def press_at(self, position) -> bool:
        """A press on the picture (canvas pixels): pauses, and takes hold
        of the corner or the outline under it. False if nothing is
        there."""
        if not self.can_adjust():
            return False
        self.pause()
        self._pointer = position
        if self.draft is not None:       # drawing: a dot or a box begins
            self._draw_start = position
            return False
        point = to_video(position, self.scale)
        locations = self.results.locations[self.frame_number]
        held = self.adjust.grab(self.frame_number, locations, point,
                                GRAB_RADIUS_PX / self.scale)
        if held is None:
            self._grabbed = None
            self.show_frame()                    # handles appear on pause
            return False
        name, corner = held
        outline = self.adjust.shown(self.frame_number,
                                    locations)[name].outline
        self._grabbed = (name, corner, outline, point)
        return True

    def drag_to(self, position) -> None:
        self._pointer = position
        if self.draft is not None:
            self._draw_draft()                   # the box being dragged
            return
        if self._grabbed is None:
            return
        name, corner, outline, origin = self._grabbed
        self.adjust.drag(self.frame_number, name, corner, outline, origin,
                         to_video(position, self.scale, self.size))
        self.show_frame()

    def drop(self) -> None:
        """The mouse is let go: a corrected outline is saved as an angle
        of its item. A press that was not dragged changes nothing.
        While a new item is being drawn it is a dot, or the end of a
        dragged box."""
        if self.draft is not None:
            self._drawn_to(self._pointer)
            return
        held, self._grabbed = self._grabbed, None
        if held is None or (self.frame_number, held[0]) not in \
                self.adjust.changed:
            return
        self._save_adjustments()

    def _reach(self) -> tuple:
        return GRAB_RADIUS_PX / self.scale, EDGE_RADIUS_PX / self.scale

    def show_hint(self, position):
        """Mark what a right-click here would do (while paused): a ring
        on the edge where a corner would be added, a red ring round the
        corner that would be removed. Returns what it found, or None."""
        self.canvas.delete("hint")
        if not self.can_adjust() or self.playing:
            return None
        if self.draft is not None:               # no corner work meanwhile
            drawing.draw_rubber(self.canvas, self.draft.points, self.scale,
                                position)
            return None
        found = self.adjust.node_hint(
            self.frame_number, self.results.locations[self.frame_number],
            to_video(position, self.scale), *self._reach())
        if found is not None:
            x, y = found[1][0] * self.scale, found[1][1] * self.scale
            r = 5 if found[0] == "add" else 8
            self.canvas.create_oval(
                x - r, y - r, x + r, y + r, width=2, tags="hint",
                outline="#ffffff" if found[0] == "add" else "#ff5a4a")
        return found

    def right_click_at(self, position, at=None) -> bool:
        """A right-click on the picture: pauses; on an outline's corner
        it removes that corner, on an outline's edge it adds a corner
        there. The outline is saved as a correction. True if one
        changed. Anywhere else the menu offering a new item comes up, at
        `at` on the screen (worked out from the picture's place if not
        given). While a new item is being drawn it takes the last dot
        back, and with no dot left stops the drawing."""
        if not self.can_adjust():
            return False
        self.pause()
        if self.draft is not None:
            if self.draft.points:
                self.draft.undo()
                self._draw_draft()
            else:
                self.stop_drawing()
            return False
        locations = self.results.locations[self.frame_number]
        point = to_video(position, self.scale)
        changed = self.adjust.edit_node(self.frame_number, locations, point,
                                        *self._reach())
        if changed:
            self._save_adjustments()
            return True
        held = self.adjust.grab(self.frame_number, locations, point,
                                self._reach()[0])
        if held is None or held[1] is WHOLE:
            self._fill_menu(held[0] if held else None)
            self.post_menu(at or (self.canvas.winfo_rootx() + position[0],
                                  self.canvas.winfo_rooty() + position[1]))
        # else: on a corner that cannot be spared (a triangle's): nothing
        return False

    # --- "not here" --------------------------------------------------------------
    def _fill_menu(self, name=None) -> None:
        """The right-click menu for the frame on show: a new item; for
        the outline clicked inside (`name`), the ways to say it is not
        here; and for every item marked not here in this frame, the way
        to bring it back."""
        self.menu.delete(0, "end")
        self.menu.add_command(label=NEW_ITEM, command=self.start_drawing)
        n = self.frame_number
        if name is not None:
            first, last = self.stretch(name)
            end = self.results.n_frames - 1
            self.menu.add_separator()
            self.menu.add_command(
                label=NOT_HERE_FRAME.format(name=name),
                command=lambda: self.mark_not_here(name, n, n))
            if (first, last) not in ((n, n), (0, end)):
                self.menu.add_command(
                    label=NOT_HERE_STRETCH.format(name=name, first=first,
                                                  last=last),
                    command=lambda: self.mark_not_here(name, first, last))
            self.menu.add_command(
                label=NOT_HERE_VIDEO.format(name=name),
                command=lambda: self.mark_not_here(name, 0, end))
        gone = self.adjust.absent_here(n)
        if gone:
            self.menu.add_separator()
        for span in gone:
            self.menu.add_command(
                label=BRING_BACK.format(name=span.name, first=span.first,
                                        last=span.last),
                command=lambda s=span: self.bring_back(s.name))

    def stretch(self, name) -> tuple:
        """(first, last) frame of the unbroken run of frames round the
        one on show in which `name` has an outline."""
        return absent.stretch(
            self.results.locations, name, self.frame_number,
            shown=lambda n: self.adjust.shown(n, self.results.locations[n]))

    def mark_not_here(self, name, first, last) -> None:
        """Say `name` is not in the picture from frame `first` to
        `last` (saved; Undo takes it back)."""
        if not self.can_adjust():
            return
        self.adjust.not_here(name, first, last)
        self._save_adjustments()

    def bring_back(self, name) -> bool:
        """Take back the "not here" covering the frame on show for
        `name`. False if there was none."""
        if not self.can_adjust() or not self.adjust.bring_back(
                name, self.frame_number):
            return False
        self._save_adjustments()
        return True

    # --- drawing a new item ------------------------------------------------------
    def _post_menu(self, at) -> None:
        try:
            self.menu.tk_popup(int(at[0]), int(at[1]))
        finally:
            self.menu.grab_release()

    def start_drawing(self) -> bool:
        """Begin a new item on the frame on show (the menu's "New
        item…"): from now the mouse draws instead of correcting, until
        the shape is closed and named or the drawing is stopped."""
        if not self.can_adjust():
            return False
        self.pause()
        self._grabbed, self._draw_start = None, None
        self.draft = Draft()
        self._show_adjust_row()
        self.show_frame()
        return True

    def stop_drawing(self, redraw=True) -> None:
        """Give up the shape under way, if there is one."""
        if self.draft is None:
            return
        self.draft, self._draw_start = None, None
        self.canvas.delete(drawing.TAG, drawing.RUBBER_TAG)
        self._show_adjust_row()
        if redraw:
            self.show_frame()

    def _draw_draft(self) -> None:
        """The shape under way, and the box while one is being dragged."""
        self.canvas.delete(drawing.TAG, drawing.RUBBER_TAG)
        if self.draft is None:
            return
        drawing.draw_draft(self.canvas, self.draft.points, self.scale)
        if (self._draw_start is not None and not self.draft.points
                and is_drag(self._draw_start, self._pointer)):
            self.canvas.create_rectangle(
                *self._draw_start, *self._pointer, outline=FIRST_COLOUR,
                width=2, tags=drawing.TAG)

    def click_at(self, position) -> bool:
        """One click while drawing: a dot of the shape, or -- on its
        first dot -- the end of it. True when the shape has just been
        closed and wants a name."""
        closed = self.draft.click(
            to_video(position, self.scale, self.size), self.scale)
        self._draw_draft()
        return closed

    def _drawn_to(self, end) -> None:
        """The mouse is let go at `end` while drawing: a drag with no dots
        down is a box; anything else is a click."""
        start, self._draw_start = self._draw_start, None
        if start is None:
            return
        if not self.draft.points and is_drag(start, end):
            outline = box_outline(to_video(start, self.scale, self.size),
                                  to_video(end, self.scale, self.size))
        elif self.click_at(end):
            outline = shape_outline(self.draft.points)
        else:
            return                               # one more dot
        if outline is None:                      # too small to be meant
            self.draft.clear()
            self._draw_draft()
            return
        self.finish_item(self.ask_name(self.win, self.name_options()),
                         outline)

    def name_options(self) -> list:
        """The names a drawn shape is offered: the run's items, then any
        drawn here since."""
        return name_box.options(
            self.results.names, [name for _f, name in self.adjust.changed])

    def finish_item(self, name, outline) -> bool:
        """Keep the finished shape under `name` (saved, and a move Undo
        can take back) and stop drawing. With no name it is given up.
        False if nothing was kept."""
        added = self.adjust.add(self.frame_number, name, outline)
        self.draft, self._draw_start = None, None
        if added:
            self._save_adjustments()
        else:
            self._show_adjust_row()
            self.show_frame()
        return added

    def undo_frame(self) -> None:
        if self.adjust.undo(self.frame_number):
            self._save_adjustments()

    def undo(self) -> bool:
        """Take back the last correction (one of the last 10)."""
        return self._step(self.history.undo())

    def redo(self) -> bool:
        """Put back the correction last undone."""
        return self._step(self.history.redo())

    def _step(self, state) -> bool:
        if state is None or not self.can_adjust():
            return False
        self.pause()
        self._grabbed, self.draft, self._draw_start = None, None, None
        self.adjust.restore(state)
        self._save_adjustments()
        return True

    def _partial(self) -> set:
        """The corrected and drawn outlines that show only part of
        their item: those with a side along the picture's edge, where
        the item runs off it. Saved as partial views."""
        return {key for key, outline in self.adjust.changed.items()
                if onscreen.at_edge(outline, self.size)}

    def _save_adjustments(self):
        """Write the corrections to the items file, remember them as a
        move for Undo (after an undo or redo they are the state already
        held, which is no move), and show where things stand."""
        views = self.adjust.save(self.items_path, self._partial())
        self.history.record(self.adjust.state())
        self._judge(views)
        self.draw_timeline()
        self._show_adjust_row()
        if self.on_adjusted is not None:
            self.on_adjusted()
        self.show_frame()

    def _show_adjust_row(self):
        """The line under the top bar: what to do while drawing, else how
        many outlines are corrected and how many new items drawn; hidden
        when there is nothing to say or undo."""
        count = self.adjust.count()
        new = self.adjust.drawn(self.results.names)
        said = []
        if count - new:
            said.append(f"{count - new} outline{'s' if count - new != 1 else ''}"
                        " corrected and saved as new angles")
        if new:
            said.append(f"{new} new item{'s' if new != 1 else ''} drawn and "
                        "saved")
        gone = len([s for s in self.adjust.absent
                    if s not in self._spans_then])
        if gone:
            said.append(f"{gone} stretch{'es' if gone != 1 else ''} marked "
                        "not here")
        self.adjust_var.set(
            DRAWING_TEXT if self.draft is not None
            else " and ".join(said) + ". The looks here are still the old "
            "run's: Track again to use them." if said
            else "No corrections now.")
        self.undo_button.configure(
            state="normal" if self.history.can_undo() else "disabled")
        self.redo_button.configure(
            state="normal" if self.history.can_redo() else "disabled")
        if (self.draft is not None or count or gone
                or self.history.can_undo() or self.history.can_redo()):
            self.adjust_row.pack(fill="x", side="top", after=self._top)
        else:
            self.adjust_row.pack_forget()

    # --- outlines to check -------------------------------------------------------
    def _judge(self, views=None) -> None:
        """Work out again which outlines to point out (review.py), from
        the item views on file now (`views`, when they have just been
        written) and the "not here" marks."""
        if views is None and self.can_adjust():
            try:
                views = items.load(self.items_path)
            except items.ItemsError:
                views = None         # no file to judge by: nothing flagged
        self.review.update(views or [], self.adjust.absent)
        state = "normal" if self.review.frames() else "disabled"
        self.check_back_button.configure(state=state)
        self.check_on_button.configure(state=state)

    def _cloud_changed(self) -> None:
        """A Pupil Cloud box was ticked, or its pairs changed."""
        self.draw_timeline()
        self.show_frame()

    def step_check(self, delta):
        """Go to the worst frame of the next (`delta` 1) or previous
        (-1) stretch to check; the frame gone to, or None at the ends."""
        frame = motion.step(self.review.frames(), self.frame_number, delta)
        if frame is not None:
            self._note_frame()
            self.pause()
            self.show_frame(frame)
            self._arrived()
        return frame

    def retrack(self) -> None:
        """Close and run the tracking again with the corrections."""
        self.close()
        if self.on_retrack is not None:
            self.on_retrack()

    def screen_text(self) -> str:
        """Where on the screen the gaze is in the frame on show."""
        point = self.results.screen.points[self.frame_number]
        if point is None:
            return "On the screen: no position in this frame"
        layout = self.results.screen.layout
        inside = (0 <= point[0] <= layout.width
                  and 0 <= point[1] <= layout.height)
        return (f"On the screen: x {point[0]:.0f}, y {point[1]:.0f} px"
                + ("" if inside else "  (off the screen)"))

    def _draw_inset(self):
        """The screen drawn flat: its markers, the gaze now and its
        trail. Gaze off the screen is drawn at the edge, hollow."""
        if self.inset is None:
            return
        view = self.results.screen
        layout = view.layout
        scale = INSET_WIDTH / layout.width
        self.inset.delete("all")
        for x, y, w, h in layout.markers.values():
            self.inset.create_rectangle(x * scale, y * scale, (x + w) * scale,
                                        (y + h) * scale, fill="#f0f0f0",
                                        outline="")
        height = layout.height * scale

        def place(point):
            x, y = point[0] * scale, point[1] * scale
            cx = min(max(x, 3), INSET_WIDTH - 3)
            cy = min(max(y, 3), height - 3)
            return cx, cy, (cx, cy) == (x, y)

        start = max(0, self.frame_number - INSET_TRAIL_FRAMES)
        trail = [p for p in view.points[start:self.frame_number]
                 if p is not None]
        for point in trail:
            x, y, _inside = place(point)
            self.inset.create_oval(x - 2, y - 2, x + 2, y + 2, outline="",
                                   fill="#8a7a3a")
        point = view.points[self.frame_number]
        if point is not None:
            x, y, inside = place(point)
            self.inset.create_oval(x - 6, y - 6, x + 6, y + 6, width=2,
                                   outline="#ffd24a",
                                   fill="#ffd24a" if inside else "")
        self.screen_var.set(self.screen_text())

    # --- the timeline ----------------------------------------------------------
    def _timeline_x(self, seconds) -> float:
        return timeline_x(seconds, float(self.results.rec.frame_times[-1]),
                          self.timeline.winfo_width())

    def _timeline_seconds(self, x) -> float:
        return timeline_seconds(x, float(self.results.rec.frame_times[-1]),
                                self.timeline.winfo_width())

    def draw_timeline(self):
        canvas, names = self.timeline, self.results.names
        canvas.delete("all")
        canvas.configure(scrollregion=(0, 0, max(canvas.winfo_width(), 1),
                                       self._timeline_total))
        for row, (name, spans) in enumerate(self.results.timeline().items()):
            y = 4 + row * ROW_HEIGHT
            canvas.create_text(6, y + ROW_HEIGHT / 2, anchor="w",
                               text=name[:22], fill="#d8d8e0",
                               font=("", 10))
            for start, end in spans:
                canvas.create_rectangle(
                    self._timeline_x(start), y + 2,
                    max(self._timeline_x(end), self._timeline_x(start) + 1),
                    y + ROW_HEIGHT - 2, outline="",
                    fill=item_colour(names, name))
        times = self.results.rec.frame_times
        for stretch in self.review.stretches:   # a thin line over the row
            if stretch.name not in names:
                continue
            y = 5 + names.index(stretch.name) * ROW_HEIGHT
            x = self._timeline_x(float(times[stretch.first]))
            canvas.create_line(
                x, y, max(self._timeline_x(float(times[stretch.last])),
                          x + 2), y, width=2,
                fill=FLAG_COLOURS[stretch.state],
                tags=("flag", stretch.state.replace(" ", "_")))
        for name, start, end in self.cloud_bar.strips():
            if name in names:                   # under the item's own bars
                y = 2 + (names.index(name) + 1) * ROW_HEIGHT
                x = self._timeline_x(start)
                canvas.create_line(x, y, max(self._timeline_x(end), x + 1),
                                   y, width=2, fill=cloud_bar.COLOUR,
                                   tags="cloud")
        if self.blinks is not None:             # the last row
            y = 4 + len(self.results.timeline()) * ROW_HEIGHT
            canvas.create_text(6, y + ROW_HEIGHT / 2, anchor="w",
                               text="blinks", fill="#d8d8e0", font=("", 10))
            for blink in self.blinks:
                canvas.create_rectangle(
                    self._timeline_x(blink.start), y + 2,
                    max(self._timeline_x(blink.end),
                        self._timeline_x(blink.start) + 1),
                    y + ROW_HEIGHT - 2, outline="", fill="#f0f0f5",
                    tags="blink")
        self._draw_cursor()

    def _draw_cursor(self):
        self.timeline.delete("cursor")
        x = self._timeline_x(self.seconds())
        self.timeline.create_line(x, 0, x, self._timeline_total,
                                  fill="#ffffff", tags="cursor")

    def _timeline_pressed(self, event):
        """A press is a jump (a step for Back); dragging on from it is not."""
        self._note_frame()
        self._timeline_clicked(event)
        self._arrived()

    def _timeline_clicked(self, event):
        self.pause()
        self.seek(self._timeline_seconds(event.x))

    # --- moving about ------------------------------------------------------------
    def seek(self, seconds):
        self.show_frame(int(self.results.rec.frame_at(seconds)))

    def _slid(self, value):
        number = int(round(float(value)))
        if number != self.frame_number and not self.playing:
            self.show_frame(number)

    def go_to_look(self, index):
        """Show the first frame of a look. A look usually starts partway
        through a frame, most of which still belongs to the look before;
        the next frame is then the first that shows this one."""
        look = self.results.looks[index]
        frame = int(self.results.rec.frame_at(look.start))
        if (self.results.looked[frame] != look.item
                and frame + 1 < self.results.n_frames):
            frame += 1
        self._note_frame()
        self.pause()
        self.show_frame(frame)
        self._arrived()

    def _look_picked(self, _event=None):
        """The list's selection changed. A click on another look goes to
        it. The selection also changes when the video itself moves into a
        look (show_frame highlights it): that one is the look going on
        now, and is left alone -- or playback would be thrown back to the
        start of every look it reached."""
        chosen = self.looks_tree.selection()
        if chosen and int(chosen[0]) != self.results.look_at(self.seconds()):
            self.go_to_look(int(chosen[0]))

    def step_frame(self, delta):
        """Go one frame on (`delta` 1) or back (-1), and stay there:
        playing stops. At the video's ends it stays where it is
        (show_frame keeps the number inside the video)."""
        self.pause()
        self.show_frame(self.frame_number + delta)

    def _key_on_slider(self, delta):
        self.step_frame(delta)
        return "break"

    def step_look(self, delta):
        """Go to the start of the next or previous look."""
        index = self.results.step_look(self.seconds(), delta)
        if index is not None:
            self.go_to_look(index)

    # --- Back and Forward ------------------------------------------------------
    # The place is the frame (the look and item at it follow from it). A
    # jump (a look, a stretch to check, a press on the timeline) is a step;
    # frame steps, playing and dragging are not: their frame is noted at
    # the next jump or at Back. Only moves the picture: no correction is
    # touched (Undo and Redo, above, are the ones that change those).
    def _note_frame(self) -> None:
        self.places.note(self.frame_number)

    def _arrived(self) -> None:
        self.places.visit(self.frame_number)
        self._show_nav()

    def _show_nav(self) -> None:
        self.nav.show(self.places.can_back(), self.places.can_forward())

    def go_back(self) -> bool:
        return self._navigate(self.places.back)

    def go_forward(self) -> bool:
        return self._navigate(self.places.forward)

    def _navigate(self, move) -> bool:
        self._note_frame()
        frame = move()
        self._show_nav()
        if frame is None:
            return False
        self.pause()
        self.show_frame(frame)
        return True

    # --- playing ---------------------------------------------------------------
    def toggle(self):
        if self.playing:
            self.pause()
        else:
            self.play()

    def play(self):
        if self.playing:
            return
        if self.frame_number >= self.results.n_frames - 1:     # replay
            self.show_frame(0)
        self.stop_drawing(redraw=False)          # a shape is one frame's
        self.playing = True
        self._clock = self.seconds()
        self.play_button.configure(text="Pause")
        self._last_tick = time.perf_counter()
        self._timer = self.win.after(TICK_MS, self._tick)

    def pause(self):
        was_playing, self.playing = self.playing, False
        self.play_button.configure(text="Play")
        if self._timer is not None:
            self.win.after_cancel(self._timer)
            self._timer = None
        if was_playing and self.can_adjust():
            self.show_frame()                    # the handles come back

    def advance(self, seconds):
        """Move on by `seconds` of the video; stops at its end."""
        self._clock += seconds
        frame = int(self.results.rec.frame_at(self._clock))
        if frame != self.frame_number:
            self.show_frame(frame)
        if frame >= self.results.n_frames - 1:
            self.pause()

    def _tick(self):
        self._timer = None
        if not self.playing:
            return
        now = time.perf_counter()
        elapsed, self._last_tick = now - self._last_tick, now
        self.advance(elapsed * float(self.speed.get()))
        if self.playing:
            self._timer = self.win.after(TICK_MS, self._tick)

    # --- exporting -------------------------------------------------------------
    def export(self, kind, path) -> int:
        """Write this run's gaze to `path` in the form `kind`; the number
        of rows written."""
        return export.write(self.results.rec.path, self.results.out_dir,
                            kind, path)

    def export_dialog(self):
        """Ask which form and where to save it, then write it."""
        box = tk.Toplevel(self.win)
        box.transient(self.win)
        box.title("Export gaze data")
        choice = tk.StringVar(value=export.FIXATIONS)

        def save():
            path = filedialog.asksaveasfilename(
                parent=box, defaultextension=".csv",
                initialdir=self.results.out_dir,
                initialfile=export.default_name(self.results.rec.path,
                                                choice.get()),
                filetypes=[("CSV file", "*.csv")])
            if not path:
                return
            try:
                rows = self.export(choice.get(), path)
            except (export.ExportError, recording.RecordingError) as e:
                messagebox.showerror("Not exported", str(e), parent=box)
                return
            box.destroy()
            messagebox.showinfo("Exported", f"{rows} rows written to\n{path}",
                                parent=self.win)

        # Buttons first, at the bottom: they stay in view whatever the
        # window's size.
        buttons = ttk.Frame(box, padding=12)
        buttons.pack(fill="x", side="bottom")
        ttk.Button(buttons, text="Save as…", command=save).pack(side="right")
        ttk.Button(buttons, text="Cancel",
                   command=box.destroy).pack(side="right", padx=6)
        for key, label, about in export.formats(self.results.out_dir):
            ttk.Radiobutton(box, text=label, value=key,
                            variable=choice).pack(anchor="w", padx=12,
                                                  pady=(10, 0))
            said = ttk.Label(box, text=about, foreground="#555",
                             justify="left")
            said.pack(fill="x", padx=34)
            window_fit.wrap_label(said, minimum=420)
        window_fit.fit(box)
        self.export_box = box
        return box

    def close(self):
        self.pause()
        self._cap.release()
        self.eyes.close()
        self.win.destroy()
