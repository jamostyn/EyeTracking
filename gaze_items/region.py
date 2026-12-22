"""
A region and an object in it: what the person sets up, and the
measuring (no video, no windows; the run is region_pipeline.py's).

The person outlines the region and the object once, as items (Objects
mode, items.json); the run finds both in every frame and says where the
object was in the region's own units. Three kinds of region:

  corners   a four-cornered outline whose real width and height are
            typed in (a table top 120 x 80 cm). Its corners are put in
            order once, clockwise from the top left as first outlined:
            the top edge is the width. In each frame the four corners
            give the perspective transform to width x height with the
            lens bend undone, as screen mode does (`screen.from_outline`,
            `screen.to_screen`): camera tilt is undone, so the numbers
            are true distances on the region.
  markers   a box found by its AprilTag markers, as screen mode finds a
            screen, from the recording's screen layout. Units: the
            layout's own, or scaled to a typed real width and height.
  outline   any outline (three or more corners). Such a shape has no
            known size and no corners to fit to, so its frame is the
            shape AS FIRST OUTLINED: pixels of the frame it was outlined
            on, origin the top left of the upright box round that
            outline, x to the right, y down. Each frame's object point is
            carried back to that frame by the inverse of the motion found
            for the region. The numbers say where the object would be on
            the frame the person outlined it on; they are not corrected
            for the camera's tilt on that frame.

Inside: the point in the region's shape, in its units. Edge distance:
to the nearest edge of that shape, positive inside, negative outside.

region.json (in the tracking instance's folder; docs/DATA_FORMATS.md):
  {"v": 1, "region": "table", "object": "cup", "kind": "corners",
   "width": 120.0, "height": 80.0, "units": "cm"}
"""

import collections
import json
import os

import cv2
import numpy as np

from gaze_items import screen

SETUP_NAME = "region.json"
VERSION = 1                                  # "v" in region.json
KIND_CORNERS, KIND_MARKERS, KIND_OUTLINE = "corners", "markers", "outline"
KINDS = (KIND_CORNERS, KIND_MARKERS, KIND_OUTLINE)
MARKER_REGION = "screen"                     # a markers region's name
LAYOUT_UNITS = "screen px"                   # a markers region with no size
NO_UNITS = "units not given"

Setup = collections.namedtuple(
    "Setup", "region object kind width height units",
    defaults=(None, None, ""))


class RegionError(ValueError):
    pass


# --- the set-up ----------------------------------------------------------------

def setup_path(folder) -> str:
    return os.path.join(folder, SETUP_NAME)


def check(setup) -> Setup:
    """The set-up, tidied, or RegionError saying what is wrong."""
    if setup.kind not in KINDS:
        raise RegionError(f"Unknown kind of region \"{setup.kind}\": it is "
                          f"one of {', '.join(KINDS)}.")
    if not str(setup.object or "").strip():
        raise RegionError("Choose the object: one of the items marked.")
    if setup.kind != KIND_MARKERS and not str(setup.region or "").strip():
        raise RegionError("Choose the region: one of the items marked.")
    if setup.kind != KIND_MARKERS and setup.region == setup.object:
        raise RegionError(f"\"{setup.object}\" is chosen as both the region "
                          "and the object: choose two different items.")
    region = None if setup.kind == KIND_MARKERS else setup.region
    blank = all(str(v if v is not None else "").strip() == ""
                for v in (setup.width, setup.height))
    if setup.kind == KIND_OUTLINE or (setup.kind == KIND_MARKERS and blank):
        return setup._replace(region=region, width=None, height=None,
                              units="")
    try:
        width, height = float(setup.width), float(setup.height)
    except (TypeError, ValueError):
        raise RegionError("Type the region's real width and height as "
                          "numbers (for example 120 and 80).") from None
    if not (width > 0 and height > 0 and np.isfinite(width)
            and np.isfinite(height)):
        raise RegionError("The region's width and height must be more "
                          "than 0.")
    return setup._replace(region=region, width=width, height=height,
                          units=str(setup.units or "").strip())


def _newer(data) -> bool:
    return isinstance(data, dict) and int(data.get("v", 1)) > VERSION


def save_setup(folder, setup) -> Setup:
    """Write region.json (beside, then renamed over the old one); the
    set-up as written. Never overwrites one made by a newer version."""
    setup = check(setup)
    path = setup_path(folder)
    try:
        with open(path, encoding="utf-8") as f:
            there = json.load(f)
    except (OSError, ValueError):
        there = None                 # none yet, or unreadable: replaced
    if _newer(there):
        raise RegionError(f"{SETUP_NAME} here was set up by a newer version "
                          "of Gaze Items; it is left as it is.")
    try:
        with open(path + ".new", "w", encoding="utf-8") as f:
            json.dump({"v": VERSION, **setup._asdict()}, f, indent=1)
        os.replace(path + ".new", path)
    except OSError as e:
        raise RegionError(f"The set-up could not be saved: {e.strerror}. "
                          "Is the recording's folder still there?") from e
    return setup


def load_setup(folder) -> Setup:
    """The set-up in `folder`, or RegionError."""
    path = setup_path(folder)
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if _newer(data):
            raise RegionError(f"{SETUP_NAME} was set up by a newer version "
                              "of Gaze Items: update Gaze Items to use it.")
        known = {k: data[k] for k in Setup._fields if k in data}
        return check(Setup(**{"region": None, "object": None,
                              "kind": None, **known}))
    except FileNotFoundError:
        raise RegionError("No region is set up for this recording yet: "
                          "choose the region and the object first.") from None
    except (OSError, ValueError, TypeError, AttributeError) as e:
        if isinstance(e, RegionError):
            raise
        raise RegionError(f"{SETUP_NAME} cannot be read ({type(e).__name__})."
                          " Set the region up again.") from e


def default_kind(outline) -> str:
    """A four-cornered outline is most likely a box of known size."""
    return KIND_CORNERS if len(outline) == 4 else KIND_OUTLINE


def units_name(setup, frame=None) -> str:
    """What the positions are measured in."""
    if setup.kind == KIND_OUTLINE:
        return f"px of frame {frame}"
    if setup.width is None:
        return LAYOUT_UNITS
    return setup.units or NO_UNITS


# --- geometry ------------------------------------------------------------------

def clockwise_from_top_left(quad) -> np.ndarray:
    """The order (indices) that puts a four-cornered outline clockwise as
    seen on the picture (y down), starting at the corner nearest the
    picture's top left."""
    quad = np.float64(quad).reshape(-1, 2)
    x, y = quad[:, 0], quad[:, 1]
    turning = float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
    order = np.arange(len(quad)) if turning > 0 else np.arange(len(quad))[::-1]
    start = int(np.argmin(quad[order, 0] + quad[order, 1]))
    return np.roll(order, -start)


def centre(outline) -> tuple:
    """The centre of an outline's area (its corners' mean when it has
    no area)."""
    points = np.float64(outline).reshape(-1, 2)
    x, y = points[:, 0], points[:, 1]
    x1, y1 = np.roll(x, -1), np.roll(y, -1)
    cross = x * y1 - x1 * y
    area = cross.sum() / 2
    if abs(area) < 1e-9:
        return float(x.mean()), float(y.mean())
    return (float(((x + x1) * cross).sum() / (6 * area)),
            float(((y + y1) * cross).sum() / (6 * area)))


def where(point, shape) -> tuple:
    """(inside, distance to the nearest edge: positive inside) of a
    point and a shape in the same units."""
    distance = cv2.pointPolygonTest(
        np.float32(shape).reshape(-1, 1, 2),
        (float(point[0]), float(point[1])), True)
    return distance >= 0, float(distance)


def rectangle(width, height) -> np.ndarray:
    return np.float32([[0, 0], [width, 0], [width, height], [0, height]])


def carry(points, matrix) -> np.ndarray:
    return cv2.perspectiveTransform(
        np.float32(points).reshape(-1, 1, 2),
        np.float64(matrix)).reshape(-1, 2)


def _size(width, height) -> screen.Layout:
    return screen.Layout(float(width), float(height), {}, (0, 0, 0, 0))


class Place:
    """Where the region is in one frame: `outline` in picture pixels,
    and the way from picture pixels to its units (`units`)."""

    def __init__(self, outline, to_units):
        self.outline = np.float32(outline)
        self._to_units = to_units

    def units(self, point) -> tuple:
        x, y = self._to_units(np.float32(point).reshape(1, 2))[0]
        return float(x), float(y)


def corners_place(corners, width, height, lens) -> Place:
    """A corners region in one frame, from its four corners in the
    picture (clockwise from its own top left)."""
    to_picture = screen.from_outline(corners, _size(width, height), lens)
    return Place(corners,
                 lambda p: screen.to_screen(p, to_picture, lens))


def markers_place(to_picture, layout, scale, lens) -> Place:
    """A markers region in one frame: the layout's units, scaled."""
    corners = lens.redo(carry(screen.screen_corners(layout), to_picture))
    return Place(corners, lambda p: screen.to_screen(p, to_picture, lens)
                 * np.float32(scale))


def outline_place(reference, reference_box, box_now) -> Place:
    """An outline region in one frame: back to the frame it was outlined
    on by the inverse of the motion that took its box there to
    `box_now`, then from the top left of the box round the outline."""
    motion = cv2.getPerspectiveTransform(np.float32(reference_box),
                                         np.float32(box_now))
    back = np.linalg.inv(motion)
    origin = np.float32(reference).min(axis=0)
    return Place(carry(reference, motion),
                 lambda p: carry(p, back) - origin)


# --- what the window shows (no window here, so it is tested without one) --------

SCREEN_CHOICE = "Screen found by markers"
UNIT_CHOICES = ("mm", "cm", "m", "in")
PLOT_MARGIN = 44           # canvas pixels round the plot, for the axis labels


def region_choices(views) -> list:
    """The region drop-down: each item's name once (in list order),
    then the marked screen."""
    names = []
    for view in views:
        if view.name not in names:
            names.append(view.name)
    return names + [SCREEN_CHOICE]


def first_whole(views, name):
    """An item's first whole view (what a region is followed by), or
    None."""
    return next((v for v in views if v.name == name and not v.partial),
                None)


def blocked(views, region_name, object_name, layout_chosen) -> str:
    """Why Find in every frame cannot be pressed yet; "" if it can."""
    names = {v.name for v in views}
    if len(names) < (1 if region_name == SCREEN_CHOICE else 2):
        return "Mark the region and the object first (Objects mode)."
    if region_name == SCREEN_CHOICE:
        if not layout_chosen:
            return "No screen layout chosen for this recording."
    elif first_whole(views, region_name) is None:
        return "Choose a region: one of the items marked."
    if object_name not in names:
        return "Choose the object: one of the items marked."
    if object_name == region_name:
        return "Choose a different object."
    return ""


def size_note(views, region_name, known=True) -> str:
    """What the size part of the set-up says for the region chosen
    (`known`: "I know its real size" is chosen)."""
    if region_name == SCREEN_CHOICE:
        return ("Leave both blank to use the layout's units (screen "
                "pixels).")
    view = first_whole(views, region_name)
    if view is None:
        return ""
    if len(view.outline) == 4 and known:
        return ("Width is the top edge as outlined, from its top-left "
                "corner; height is the side.")
    if len(view.outline) == 4:
        return (f"Positions are in pixels of frame {view.frame}, where "
                "you outlined it.")
    return (f"It has {len(view.outline)} corners, so positions are in "
            f"pixels of frame {view.frame}, where you outlined it.")


def ticks(low, high, count=5) -> list:
    """About `count` round values (steps of 1, 2 or 5 times a power of
    ten) from low to high."""
    span = float(high) - float(low)
    if not np.isfinite(span) or span <= 0:
        return [float(low)]
    rough = span / max(count - 1, 1)
    power = 10 ** np.floor(np.log10(rough))
    step = min((s * power for s in (1, 2, 5, 10)),
               key=lambda s: abs(np.log(s / rough)))
    first = np.ceil(low / step) * step
    return [float(v) for v in np.arange(first, high + step * 1e-9, step)]


class PlotScale:
    """The region's units -> canvas pixels: the same scale both ways,
    y down, fitting the region's shape and every point placed (an
    object outside the region stays in view)."""

    def __init__(self, shape, points, width, height, margin=PLOT_MARGIN):
        everything = np.float64(np.vstack([
            np.float64(shape).reshape(-1, 2),
            np.float64(points).reshape(-1, 2)]))
        self.low = everything.min(axis=0)
        self.high = everything.max(axis=0)
        span = np.maximum(self.high - self.low, 1e-9)
        room = np.maximum([width - 2 * margin, height - 2 * margin], 1)
        self.scale = float(min(room / span))
        used = span * self.scale
        self.origin = (np.float64([width, height]) - used) / 2 \
            - self.low * self.scale

    def __call__(self, point) -> tuple:
        x, y = np.float64(point) * self.scale + self.origin
        return float(x), float(y)


def path_runs(rows) -> list:
    """The object's path as runs of placed frames, broken wherever a
    frame is not placed: [[(x, y, inside), ...], ...]."""
    runs, current = [], []
    for row in rows:
        if row.x is None:
            if current:
                runs.append(current)
            current = []
        else:
            current.append((row.x, row.y, bool(row.inside)))
    if current:
        runs.append(current)
    return runs


def marks(runs, scale) -> list:
    """(canvas x, canvas y, inside) for every point, once per canvas
    pixel and state: thousands of frames on one spot are drawn once."""
    seen, out = set(), []
    for run in runs:
        for x, y, inside in run:
            cx, cy = scale((x, y))
            key = (int(cx), int(cy), inside)
            if key not in seen:
                seen.add(key)
                out.append((cx, cy, inside))
    return out


LEGEND = ("Blue dot: inside the region. Orange square: outside. White "
          "ring: start. White triangle: end. A break in the line: not "
          "found there. One point per frame; points on the same spot are "
          "drawn once.")
POINT_NOTE = ("Position: the center of the object as seen, taken to lie "
              "flat on the region.")
