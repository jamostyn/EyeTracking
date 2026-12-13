"""
What is marked on a recording, and the arithmetic of marking it, with no
window code: the views (items.View) listed in the window, the shape being
clicked out, which frames hold views, and which corner of an outline a
click is on. window.py wires widgets to this.

REFERENCE FRAMES are the frames that hold views. An item's first view is
where it was found or marked; any later view of it is an ANGLE.

The views are KEPT in the order they were made (which is what makes one
"first") and LISTED in the order of their frames (`order`): the list
then reads like the video, however the angles came to be added.
"""

import numpy as np

from gaze_items import items, nodes, onscreen

FIRST_COLOUR = "#ffd24a"     # an item's first view, and shapes being drawn
ANGLE_COLOUR = "#4ecfc9"     # an angle added to an item
GRAB_RADIUS_PX = 9           # a press this near a corner (on screen) takes it
EDGE_RADIUS_PX = 6           # a right-click this near an edge adds a node
STRIP_PAD = 8                # the frames strip's margin either end, pixels

MIN_BOX_PX = 12          # a drag smaller than this (video pixels) is a slip
CLOSE_RADIUS_PX = 12     # a click this near the first dot (on screen) closes
DRAG_PX = 6              # the mouse moving less than this is a click


def is_drag(start, end) -> bool:
    """Whether the mouse went far enough between press and release (two
    positions on screen) to be a drag; less is a click."""
    return max(abs(end[0] - start[0]), abs(end[1] - start[1])) >= DRAG_PX


def box_outline(start, end):
    """The box dragged between two points (VIDEO pixels) as an outline,
    or None for one too small to be meant (a slip)."""
    x0, x1 = sorted((start[0], end[0]))
    y0, y1 = sorted((start[1], end[1]))
    if x1 - x0 < MIN_BOX_PX or y1 - y0 < MIN_BOX_PX:
        return None
    return items.box_quad(x0, y0, x1 - x0, y1 - y0)


def shape_outline(points):
    """A clicked-out shape (VIDEO pixels, in order round it) as an
    outline, or None for fewer than three dots or one too small to hold
    anything."""
    if len(points) < items.MIN_POINTS:
        return None
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    if max(xs) - min(xs) < MIN_BOX_PX or max(ys) - min(ys) < MIN_BOX_PX:
        return None
    return np.float32(points)


class Draft:
    """The outline being clicked out: its dots so far, in VIDEO pixels,
    in the order clicked."""

    def __init__(self):
        self.points = []

    def click(self, point, scale) -> bool:
        """Take a click at `point` (video pixels; `scale` is screen pixels
        per video pixel). A click on the first dot, once there are enough
        dots for a shape, CLOSES it: returns True and adds nothing.
        Anything else is one more dot."""
        if len(self.points) >= items.MIN_POINTS:
            first = self.points[0]
            away = ((point[0] - first[0]) ** 2
                    + (point[1] - first[1]) ** 2) ** 0.5 * scale
            if away <= CLOSE_RADIUS_PX:
                return True
        self.points.append((float(point[0]), float(point[1])))
        return False

    def undo(self) -> None:
        if self.points:
            self.points.pop()

    def clear(self) -> None:
        self.points = []


class Marking:
    """The views marked so far and the picture-to-canvas arithmetic.
    `size` is the picture's (width, height), if known: a shape marked
    with a side along its edge starts as a partial view (onscreen.py)."""

    def __init__(self, views=(), size=None):
        self.views = list(views)
        self.size = size

    def add_box(self, name, frame, start, end) -> bool:
        """Add a view from a drag between two points in VIDEO pixels.
        False (and nothing added) for a nameless or too-small box."""
        return self._add(name, frame, box_outline(start, end))

    def _add(self, name, frame, outline) -> bool:
        name = (name or "").strip()
        if not name or outline is None:
            return False
        self.views.append(items.View(
            name, int(frame), outline, onscreen.at_edge(outline, self.size)))
        return True

    def add_outline(self, name, frame, points) -> bool:
        """Add a view from a clicked-out shape (VIDEO pixels, in order
        round it). False (and nothing added) for a nameless shape, fewer
        than three dots, or one too small to hold anything."""
        return self._add(name, frame, shape_outline(points))

    def remove(self, index) -> None:
        if 0 <= index < len(self.views):
            del self.views[index]

    def rename(self, index, name) -> bool:
        """Give every view of the item at `index` a new name. A name
        already in use joins the two items into one. False for an empty
        name."""
        name = (name or "").strip()
        if not name or not 0 <= index < len(self.views):
            return False
        old = self.views[index].name
        self.views = [v._replace(name=name) if v.name == old else v
                      for v in self.views]
        return True

    def set_partial(self, index, partial) -> bool:
        """Say whether the view at `index` shows only part of its item
        (items.py). False if there is no such view."""
        if not 0 <= index < len(self.views):
            return False
        self.views[index] = self.views[index]._replace(partial=bool(partial))
        return True

    def on_frame(self, frame) -> list:
        return [v for v in self.views if v.frame == frame]

    def order(self) -> list:
        """The views' indexes in the order they are listed: by frame,
        and within a frame as they were made. Row `r` of the list is
        view `order()[r]`."""
        return sorted(range(len(self.views)),
                      key=lambda i: (self.views[i].frame, i))

    def rows(self) -> list:
        """One line per view, in the order of `order`. An item's first
        view is where it was found or marked; its later ones are angles
        added to it; a partial one says so."""
        out = []
        for i in self.order():
            v = self.views[i]
            kind = [word for word, said in (("partial", v.partial),
                                            ("angle", self.is_angle(i)))
                    if said]
            out.append(f"{v.name}   ({' '.join(kind)}, frame {v.frame})"
                       if kind else f"{v.name}   (frame {v.frame})")
        return out

    def is_angle(self, index) -> bool:
        """Whether the view at `index` is an angle: not the first view of
        its item."""
        name = self.views[index].name
        return any(v.name == name for v in self.views[:index])

    def reference_frames(self) -> list:
        """(frame, first views on it, angles on it) for every frame that
        holds a view, in frame order."""
        counts = {}
        for i, view in enumerate(self.views):
            first, extra = counts.get(view.frame, (0, 0))
            counts[view.frame] = ((first, extra + 1) if self.is_angle(i)
                                  else (first + 1, extra))
        return [(frame, *counts[frame]) for frame in sorted(counts)]

    def step_reference(self, frame, delta):
        """The next (`delta` 1) or previous (-1) reference frame from
        `frame`, or None when there is none that way."""
        frames = [f for f, _first, _extra in self.reference_frames()]
        if delta > 0:
            later = [f for f in frames if f > frame]
            return later[0] if later else None
        earlier = [f for f in frames if f < frame]
        return earlier[-1] if earlier else None

    def strip_target(self, x, n_frames, width, reach=GRAB_RADIUS_PX,
                     also=()) -> int:
        """The frame a click at `x` on the frames strip goes to: the
        reference frame whose tick is within `reach` pixels (the nearest,
        if several); else the nearest of the frames `also` ticked there
        (the suggested ones) within `reach`; else that place in the
        video. In a long video a pixel is many frames, so without this
        a click on a tick would land beside the frame it marks."""
        for frames in ([frame for frame, _first, _extra
                        in self.reference_frames()], also):
            near = [(abs(strip_x(frame, n_frames, width) - x), frame)
                    for frame in frames]
            if near and min(near)[0] <= reach:
                return min(near)[1]
        return strip_frame(x, n_frames, width)

    def grab(self, frame, point, radius):
        """(view index, corner index) of the outline corner on `frame`
        nearest `point` (VIDEO pixels), if one is within `radius`; else
        None."""
        best, best_distance = None, radius
        for i, view in enumerate(self.views):
            if view.frame != frame:
                continue
            for j, (x, y) in enumerate(view.outline):
                distance = ((x - point[0]) ** 2 + (y - point[1]) ** 2) ** 0.5
                if distance <= best_distance:
                    best, best_distance = (i, j), distance
        return best

    def move_corner(self, view_index, corner_index, point) -> None:
        """Put one corner of a view's outline at `point` (VIDEO pixels)."""
        view = self.views[view_index]
        outline = np.float32(view.outline).copy()
        outline[corner_index] = (float(point[0]), float(point[1]))
        self.views[view_index] = view._replace(outline=outline)

    def _outlines(self, frame) -> dict:
        return {i: v.outline for i, v in enumerate(self.views)
                if v.frame == frame}

    def node_hint(self, frame, point, node_radius, edge_radius):
        """What a right-click at `point` (VIDEO pixels) on `frame` would
        do: ("remove" or "add", the place), or None."""
        found = nodes.pick(self._outlines(frame), point, node_radius,
                           edge_radius)
        return None if found is None else found[1:]

    def edit_node(self, frame, point, node_radius, edge_radius) -> bool:
        """A right-click at `point` on `frame`: on a node of an outline
        there, that node is removed; on an edge, a node is added at that
        place between the edge's two nodes. False if it is on neither, or
        the outline has no node to spare."""
        found = nodes.pick(self._outlines(frame), point, node_radius,
                           edge_radius)
        if found is None:
            return False
        view = self.views[found[0]]
        self.views[found[0]] = view._replace(
            outline=nodes.edited(view.outline, point, node_radius,
                                 edge_radius))
        return True

    def remove_angle(self, frame) -> list:
        """Take back the angles on `frame`: every view there of an item
        that has a view on some other frame too. An item's only view is
        never removed this way (that would delete the item). Returns the
        names whose angle was removed."""
        elsewhere = {v.name for v in self.views if v.frame != frame}
        removed = [v.name for v in self.views
                   if v.frame == frame and v.name in elsewhere]
        self.views = [v for v in self.views
                      if not (v.frame == frame and v.name in elsewhere)]
        return removed


def fit(picture_size, canvas_size) -> float:
    """The scale at which a picture fits a canvas, whole."""
    return min(canvas_size[0] / picture_size[0],
               canvas_size[1] / picture_size[1])


def to_video(point, scale, size=None) -> tuple:
    """A canvas position as video pixels (the picture sits at the canvas's
    top-left corner). Given the picture's `size` (width, height), a
    position beside the picture is the nearest place in it, so nothing
    can be put or dragged off its edge."""
    return onscreen.held((point[0] / scale, point[1] / scale), size)


def strip_x(frame, n_frames, width) -> float:
    """Where a frame sits along the frames strip, `width` pixels wide."""
    span = max(width - 2 * STRIP_PAD, 1)
    return STRIP_PAD + span * frame / max(n_frames - 1, 1)


def strip_frame(x, n_frames, width) -> int:
    """The frame a click at `x` on the strip means (strip_x's inverse,
    held to the video)."""
    span = max(width - 2 * STRIP_PAD, 1)
    share = min(max((x - STRIP_PAD) / span, 0.0), 1.0)
    return int(round(share * max(n_frames - 1, 0)))


def same_views(a, b) -> bool:
    """Whether two lists of views are the same marking."""
    return len(a) == len(b) and all(
        x.name == y.name and x.frame == y.frame and x.partial == y.partial
        and np.array_equal(x.outline, y.outline) for x, y in zip(a, b))
