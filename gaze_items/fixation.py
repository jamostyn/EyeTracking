"""
The fixation screen: dots to look at, one at a time, on a screen with
markers round its edge.

A RUN is one showing of it: which six markers it had (and where), where
its ten dots were and in what order, and how long each stayed. Every run
picks its own six marker numbers at random, so a video that shows those
six holds THAT run and no other; the run is kept as a small file
(`save`) so that a recording made of it can be linked back to it
(`matching`). calibrate.py uses the link to correct the gaze.

`picture` draws the screen for a run with one dot on show (or none).
The window shows exactly this picture (fixation_window.py) and the tests
film it, so what is tested is what is shown.

Sizes are shares of the screen's height, so any screen gives the same
arrangement: the six markers are the size the gang experiment uses
(about 17% of the height) and sit at the four corners and the middle of
the top and bottom edges; the dots come from a 4 x 3 grid that keeps
clear of them.
"""

import collections
import json
import os
import time

import cv2
import numpy as np

from gaze_items import screen, settings

FOLDER = os.path.join(settings.DATA, "fixation_runs")
DOTS = 10                         # dots shown in one run
DOT_SECONDS = 4.0                 # how long each stays
LEAD_SECONDS = 3.0                # markers only, before the first dot
GRID_X = (0.15, 0.383, 0.617, 0.85)      # dot places, as shares of the
GRID_Y = (0.24, 0.50, 0.76)              # screen's width and height
# Marker numbers a run may use. The family (tag36h11) has 587; 0 to 5
# are the gang experiment's screen, which a recording may also show.
FIRST_ID, LAST_ID = 10, 586
MARKERS = 6
MARKER_SHARE = 0.17               # a marker's white square / screen height
DOT_SHARE = 0.015                 # a dot's radius / screen height
HOLE_SHARE = 0.2                  # the light point in a dot / its radius
BACKGROUND, DOT, HOLE = 200, 0, 255      # light gray; black; white

Run = collections.namedtuple(
    "Run", "name width height markers dots dot_seconds lead_seconds shown "
           "finished")
Run.__doc__ = """One showing. markers: {number: its black square (x, y,
w, h) in screen pixels}. dots: [(x, y)] in the order shown. shown: the
computer's clock (seconds since 1970) when each dot came on, as a record
only: timing is read from the video. finished: all the dots were shown."""


class FixationError(ValueError):
    pass


def grid(width, height) -> list:
    """The twelve places a dot can be, in screen pixels."""
    return [(round(x * width), round(y * height))
            for y in GRID_Y for x in GRID_X]


def _marker_boxes(width, height) -> list:
    """The six black squares: corners, then top and bottom middle."""
    side = int(round(MARKER_SHARE * height))
    cell = side // 10                    # 8 cells of tag, 1 of white each side
    black = 8 * cell
    right, bottom, middle = width - side, height - side, (width - side) // 2
    return [(x + cell, y + cell, black, black)
            for x, y in ((0, 0), (right, 0), (right, bottom), (0, bottom),
                         (middle, 0), (middle, bottom))]


def new_run(width, height, rng=None, name=None, dot_seconds=DOT_SECONDS,
            lead_seconds=LEAD_SECONDS) -> Run:
    """A run for a screen of this size: six marker numbers and ten of the
    twelve dot places, both picked at random."""
    if width < 400 or height < 300:
        raise FixationError(
            f"A {width} x {height} screen is too small for the fixation "
            "screen.")
    rng = rng or np.random.default_rng()
    numbers = rng.choice(np.arange(FIRST_ID, LAST_ID + 1), MARKERS,
                         replace=False)
    places = grid(width, height)
    order = rng.permutation(len(places))[:DOTS]
    return Run(name or time.strftime("%Y-%m-%d_%H-%M-%S"), int(width),
               int(height),
               {int(n): box for n, box in zip(numbers,
                                              _marker_boxes(width, height))},
               [places[int(i)] for i in order], float(dot_seconds),
               float(lead_seconds), [], False)


def layout(run) -> screen.Layout:
    """The run's screen as the marker code knows screens."""
    return screen.from_data({
        "screen": [run.width, run.height],
        "markers": [{"id": n, "black": list(box)}
                    for n, box in run.markers.items()]})


def dot_radius(run) -> float:
    return DOT_SHARE * run.height


def total_seconds(run) -> float:
    return run.lead_seconds + len(run.dots) * run.dot_seconds


def dot_at(run, seconds):
    """Which dot (its place in the order) is on show `seconds` after the
    screen came up; None before the first and after the last."""
    since = seconds - run.lead_seconds
    if since < 0:
        return None
    index = int(since // run.dot_seconds)
    return index if index < len(run.dots) else None


def picture(run, dot=None) -> np.ndarray:
    """The screen as shown, run.width x run.height: the markers, and dot
    number `dot` (None for no dot). Markers are drawn the way up the gang
    experiment draws them (half a turn from OpenCV's numbering), on a
    white square."""
    shown = np.full((run.height, run.width, 3), BACKGROUND, np.uint8)
    family = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
    for number, (x, y, w, h) in run.markers.items():
        x, y, w = int(x), int(y), int(w)
        cell = w // 8
        tag = np.rot90(cv2.aruco.generateImageMarker(family, number, w), 2)
        shown[y - cell:y + w + cell, x - cell:x + w + cell] = 255
        shown[y:y + w, x:x + w] = cv2.cvtColor(np.ascontiguousarray(tag),
                                               cv2.COLOR_GRAY2BGR)
    if dot is not None:
        centre = tuple(int(v) for v in run.dots[dot])
        radius = dot_radius(run)
        cv2.circle(shown, centre, int(round(radius)), (DOT,) * 3, -1,
                   cv2.LINE_AA)
        cv2.circle(shown, centre, max(1, int(round(HOLE_SHARE * radius))),
                   (HOLE,) * 3, -1, cv2.LINE_AA)
    return shown


# --- keeping runs ---------------------------------------------------------------

def _path(run_name, folder) -> str:
    return os.path.join(folder or FOLDER, f"{run_name}.json")


def save(run, folder=None) -> str:
    """Keep a run; returns its file. Raises FixationError when the file
    cannot be written (without it a recording cannot be linked)."""
    path = _path(run.name, folder)
    data = {"name": run.name, "screen": [run.width, run.height],
            "markers": [{"id": n, "black": list(box)}
                        for n, box in run.markers.items()],
            "dots": [list(d) for d in run.dots],
            "dot_seconds": run.dot_seconds, "lead_seconds": run.lead_seconds,
            "shown": list(run.shown), "finished": bool(run.finished)}
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path + ".tmp", "w", encoding="utf-8") as f:
            json.dump(data, f, indent=1)
        os.replace(path + ".tmp", path)
    except OSError as e:
        raise FixationError(
            f"The fixation run could not be saved in {path}: {e}. Without "
            "it a recording of this screen cannot be linked to it.") from e
    return path


def _from_data(data) -> Run:
    width, height = data["screen"]
    return Run(str(data["name"]), int(width), int(height),
               {int(m["id"]): tuple(float(v) for v in m["black"])
                for m in data["markers"]},
               [tuple(float(v) for v in d) for d in data["dots"]],
               float(data["dot_seconds"]), float(data["lead_seconds"]),
               [float(t) for t in data.get("shown", [])],
               bool(data.get("finished", False)))


def saved(folder=None) -> list:
    """Every kept run, oldest name first. A file that cannot be read is
    skipped: one damaged run must not stop the others being used."""
    folder = folder or FOLDER
    runs = []
    try:
        names = sorted(n for n in os.listdir(folder) if n.endswith(".json"))
    except OSError:
        return runs
    for name in names:
        try:
            with open(os.path.join(folder, name), encoding="utf-8") as f:
                runs.append(_from_data(json.load(f)))
        except (OSError, ValueError, KeyError, TypeError):
            continue
    return runs


MIN_SHARED = 3      # of a run's six markers a video must show to be its


def matching(numbers_seen, runs):
    """The run whose markers these are, or None. `numbers_seen` are the
    marker numbers read reliably in a video. Three of a run's six must be
    among them; of several such runs, the one with most (then the
    newest)."""
    seen = set(int(n) for n in numbers_seen)
    best, most = None, MIN_SHARED - 1
    for run in runs:
        shared = len(seen & set(run.markers))
        if shared > most or (shared == most and best is not None):
            best, most = run, shared
    return best
