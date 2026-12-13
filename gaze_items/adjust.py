"""
Correcting outlines in the results viewer, with no window code.

A finished run shows where it put every item in every frame. Where one
is plainly wrong, its outline can be dragged right on that frame: by a
corner, or the whole shape by its inside. Each corrected outline is kept
as one more VIEW of that item on that frame -- an angle (items.py) --
in the recording's items.json, so the next Track learns the item from
that frame too. If the item already has a view on that frame, that view
is corrected rather than doubled.

A shape can also be DRAWN on a frame and named (`add`). It is kept the
same way, as a view on that frame: a new name makes a new item, which
the next Track looks for through the whole video; the name of an item
the run did not find in that frame gives that item an angle there; the
name of an item the run did find there replaces its outline, like any
correction.

An outline that is NOT of its item at all -- the run put it on something
else, or where the item used to be -- can be marked "not here"
(`not_here`), for one frame or a run of them. Those are kept as spans
(absent.py) beside the items file; the outline goes from the picture at
once, and the next Track gives the item no outline there.

Nothing can be dragged or drawn off the picture (onscreen.py). The
viewer says which of the outlines kept show only PART of their item
(one with a side along the picture's edge): those become partial views
(items.py).

The run on show does not change until Track is run again: its looks were
worked out from the outlines as they were.
"""

import os

import cv2
import numpy as np

from gaze_items import absent, items, nodes, onscreen, tracker

WHOLE = None        # the "corner" of a grab on an outline's inside


class Adjustments:
    def __init__(self, size=None, spans=()):
        """`size`: the picture's (width, height), which outlines are
        held to. `spans`: the "not here" spans there already are."""
        self.size = size
        self.changed = {}        # (frame, name) -> corrected outline
        self.absent = list(spans)   # absent.Span: where items are not
        self._before = {}        # (frame, name) -> the view's outline as
                                 # it was in items.json, if it had one

    def count(self) -> int:
        return len(self.changed)

    def state(self) -> tuple:
        """Everything set here, as one thing Undo can go back to."""
        return dict(self.changed), tuple(self.absent)

    def restore(self, state) -> None:
        self.changed, self.absent = dict(state[0]), list(state[1])

    def not_here(self, name, first, last) -> None:
        """Mark `name` as not in the picture from frame `first` to
        `last`. Corrections of it in those frames go: there is nothing
        there to correct."""
        self.absent = absent.add(self.absent, name, first, last)
        for key in [k for k in self.changed if k[1] == name
                    and absent.covering(self.absent, name, k[0])]:
            del self.changed[key]

    def bring_back(self, name, frame) -> bool:
        """Take back the whole "not here" span covering `frame` for
        `name`. False if there was none."""
        if absent.covering(self.absent, name, frame) is None:
            return False
        self.absent = absent.without_span(self.absent, name, frame)
        return True

    def absent_here(self, frame) -> list:
        """The spans that cover `frame`."""
        return [s for s in self.absent if s.first <= frame <= s.last]

    def on_frame(self, frame) -> list:
        return [name for f, name in self.changed if f == frame]

    def shown(self, frame, locations) -> dict:
        """A frame's {name: Location or None} with the corrected outlines
        in place of the run's, and the shapes drawn there where the run
        had nothing."""
        out = dict(locations)
        for name in self.on_frame(frame):
            outline = self.changed[(frame, name)]
            if out.get(name) is not None:
                out[name] = out[name]._replace(outline=outline)
            else:
                out[name] = tracker.Location(
                    outline, tracker.METHOD_DRAWN, 0, 1.0, 1.0)
        return absent.hide(out, self.absent, frame)

    def add(self, frame, name, outline) -> bool:
        """Keep a shape drawn on `frame` as `name`'s outline there (VIDEO
        pixels). False, and nothing kept, with no name or no outline."""
        name = (name or "").strip()
        if not name or outline is None:
            return False
        # Drawn here, so it IS here, whatever was said before.
        self.absent = absent.without_frame(self.absent, name, frame)
        self.changed[(frame, name)] = np.float32(outline)
        return True

    def drawn(self, names) -> int:
        """How many of the outlines kept are of items the run does not
        have (`names` are the run's): new items, drawn here."""
        return len({name for _frame, name in self.changed
                    if name not in names})

    def grab(self, frame, locations, point, radius):
        """What a press at `point` (VIDEO pixels) takes hold of on
        `frame`: (name, corner index) for the nearest outline corner
        within `radius`; else (name, WHOLE) for the smallest outline the
        point is inside; else None."""
        best, best_distance, inside = None, radius, []
        for name, location in self.shown(frame, locations).items():
            if location is None:
                continue
            outline = np.float32(location.outline)
            for j, (x, y) in enumerate(outline):
                distance = ((x - point[0]) ** 2 + (y - point[1]) ** 2) ** 0.5
                if distance <= best_distance:
                    best, best_distance = (name, j), distance
            shape = outline.reshape(-1, 1, 2)
            if cv2.pointPolygonTest(shape, (float(point[0]),
                                            float(point[1])), False) >= 0:
                inside.append((cv2.contourArea(shape), name))
        if best is not None:
            return best
        return (min(inside)[1], WHOLE) if inside else None

    def drag(self, frame, name, corner, start_outline, origin, point):
        """Correct an outline being dragged: `start_outline` is how it
        was when the press came, at `origin`; the mouse is now at `point`
        (all VIDEO pixels). A corner goes to the mouse; a WHOLE outline
        moves by as much as the mouse has. Neither leaves the picture:
        a corner stops at its edge, a whole outline when its first
        corner gets there."""
        outline = np.float32(start_outline).copy()
        if corner is WHOLE:
            outline = onscreen.moved(outline, (point[0] - origin[0],
                                               point[1] - origin[1]),
                                     self.size)
        else:
            outline[corner] = onscreen.held(point, self.size)
        self.changed[(frame, name)] = outline

    def _outlines(self, frame, locations) -> dict:
        return {name: location.outline for name, location
                in self.shown(frame, locations).items()
                if location is not None}

    def node_hint(self, frame, locations, point, node_radius, edge_radius):
        """What a right-click at `point` (VIDEO pixels) would do:
        ("remove" or "add", the place), or None."""
        found = nodes.pick(self._outlines(frame, locations), point,
                           node_radius, edge_radius)
        return None if found is None else found[1:]

    def edit_node(self, frame, locations, point, node_radius,
                  edge_radius) -> bool:
        """A right-click at `point`: removes the node it is on, or adds
        one on the edge it is on; the outline is then a correction like
        any other. False if it is on neither."""
        outlines = self._outlines(frame, locations)
        found = nodes.pick(outlines, point, node_radius, edge_radius)
        if found is None:
            return False
        self.changed[(frame, found[0])] = nodes.edited(
            outlines[found[0]], point, node_radius, edge_radius)
        return True

    def undo(self, frame) -> list:
        """Take back the corrections on `frame`; the names they were
        for."""
        names = self.on_frame(frame)
        for name in names:
            del self.changed[(frame, name)]
        return names

    def views(self, base, partial=()) -> list:
        """`base` (the views in items.json now) with every correction in:
        the item's view on that frame corrected if it has one, else a new
        view added after the rest. A correction taken back puts a
        corrected view back as it was, or removes the one that was
        added. `partial` holds the (frame, name) whose NEW view shows
        only part of the item; a view there already keeps what it
        says."""
        out = []
        for view in base:
            key = (view.frame, view.name)
            if key in self.changed:
                self._before.setdefault(key, np.float32(view.outline))
                out.append(view._replace(outline=self.changed[key]))
            elif key in self._before:               # taken back
                if self._before[key] is not None:
                    out.append(view._replace(outline=self._before[key]))
            else:
                out.append(view)
        have = {(v.frame, v.name) for v in out}
        for (frame, name), outline in self.changed.items():
            if (frame, name) not in have:
                self._before.setdefault((frame, name), None)
                out.append(items.View(name, frame, outline,
                                      (frame, name) in partial))
        for key in [k for k in self._before if k not in self.changed]:
            del self._before[key]
        return out

    def save(self, path, partial=()) -> list:
        """Write the corrections into the items file at `path`, and the
        "not here" spans beside it; returns the views written. If
        nothing is left (the only views were added here and have been
        taken back) the file is removed. `partial`: see `views`."""
        try:
            base = items.load(path) if os.path.exists(path) else []
        except items.ItemsError:
            base = []
        views = self.views(base, partial)
        if views:
            items.save(path, views)
        elif os.path.exists(path):
            os.remove(path)
        absent.save(absent.path_beside(path), self.absent)
        return views


def same_changes(a, b) -> bool:
    """Whether two sets of corrections ({(frame, name): outline}) are the
    same."""
    return a.keys() == b.keys() and all(
        np.array_equal(a[key], b[key]) for key in a)


def same_state(a, b) -> bool:
    """Whether two of Adjustments.state() are the same."""
    return same_changes(a[0], b[0]) and a[1] == b[1]
