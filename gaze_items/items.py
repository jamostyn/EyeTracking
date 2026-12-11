"""
The items to follow: each a name and its outline on one frame of the
video (the REFERENCE frame for that view of it). An item can have several
views -- the same name marked on several frames -- for something that
looks different from another side or that changes (a screen).

An outline is any closed shape: three or more points in order round it,
in video pixels. It need not be convex (an L-shaped thing is fine), but
its edges must not cross.

A view can be PARTIAL: its outline holds only the part of the item that
was in the picture on that frame (the rest was off the edge, or behind
something). A partial view still helps find the item, but its outline is
not the whole item's, so it is used only where no whole view of the item
is recognised (tracker.py).

items.json:
  {"items": [{"name": "phone", "frame": 426,
              "box": [1225, 790, 215, 220]},            x, y, width, height
             {"name": "mug", "frame": 426,
              "points": [[480, 300], [560, 290], [600, 360], [540, 420],
                         [470, 380]]},
             {"name": "mug", "frame": 900, "partial": true,
              "points": [[0, 310], [70, 300], [90, 380], [0, 400]]}]}
"box" is a shorthand for the four corners of an upright rectangle.
"partial" is left out of a view that is not partial.
"""

import collections
import json

import numpy as np

# One view of an item: where its outline is on which frame.
View = collections.namedtuple("View", "name frame outline partial",
                              defaults=(False,))

MIN_POINTS = 3


class ItemsError(ValueError):
    pass


def box_quad(x, y, w, h) -> np.ndarray:
    return np.float32([[x, y], [x + w, y], [x + w, y + h], [x, y + h]])


def parse(data) -> list:
    """The views in an items.json's contents, in file order."""
    views = []
    for i, entry in enumerate(data.get("items", [])):
        try:
            name = str(entry["name"]).strip()
            frame = int(entry["frame"])
            if "box" in entry:
                quad = box_quad(*(float(v) for v in entry["box"]))
            else:
                quad = np.float32(entry["points"])
                if quad.ndim != 2 or quad.shape[1:] != (2,):
                    raise ValueError("points must be [x, y] pairs")
        except (KeyError, TypeError, ValueError) as e:
            raise ItemsError(f"Item {i + 1} cannot be read: {e!r}. Each "
                             "needs a name, a frame, and a box or four "
                             "points.") from e
        if not name or len(quad) < MIN_POINTS:
            raise ItemsError(f"Item {i + 1} needs a name and an outline of "
                             "at least three points.")
        views.append(View(name, frame, quad,
                          entry.get("partial") is True))
    if not views:
        raise ItemsError("No items are defined.")
    return views


def load(path) -> list:
    try:
        with open(path, encoding="utf-8") as f:
            return parse(json.load(f))
    except (OSError, ValueError) as e:
        if isinstance(e, ItemsError):
            raise
        raise ItemsError(f"Could not read {path}: {e}") from e


def as_data(views) -> dict:
    """The views as an items.json's contents (what `parse` reads)."""
    entries = []
    for v in views:
        entry = {"name": v.name, "frame": int(v.frame),
                 "points": [[round(float(x), 1), round(float(y), 1)]
                            for x, y in v.outline]}
        if v.partial:
            entry["partial"] = True
        entries.append(entry)
    return {"items": entries}


def save(path, views) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump(as_data(views), f, indent=1)


def names(views) -> list:
    """Item names in first-seen order."""
    return list(dict.fromkeys(v.name for v in views))
