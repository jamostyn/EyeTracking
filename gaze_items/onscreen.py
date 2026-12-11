"""
Keeping outlines inside the picture, with no window code.

An item that runs off the edge of a frame has an outline that would run
off it too. A corner out there cannot be seen or taken hold of, so
outlines are held to the picture everywhere: one that would leave it is
cut along the edge (it lies flat against that edge), a corner being
dragged stops at the edge, and a whole outline being moved stops when
its first corner reaches one.

A view whose outline had to be cut by more than a sliver shows only part
of its item, and is marked PARTIAL (items.py) so the tracker does not
take that part for the whole thing. So is a NEW view whose outline has a
side lying along the picture's edge (`at_edge`): that is what an item
running off the picture looks like once it has been cut. Either can be
changed back in the main window's list.
"""

import numpy as np

from gaze_items import tracker

# An outline with less than this share of itself in the picture shows
# only part of its item: not learned as a new angle (angles.py), and
# marked partial where it is kept as a view.
MIN_IN_VIEW = 0.9


def held(point, size) -> tuple:
    """A point (VIDEO pixels) moved to the nearest place in a picture of
    `size` (width, height); itself if it is inside, or with no size."""
    if size is None:
        return float(point[0]), float(point[1])
    return (min(max(float(point[0]), 0.0), float(size[0])),
            min(max(float(point[1]), 0.0), float(size[1])))


def at_edge(outline, size, slack=0.5) -> bool:
    """Whether a side of an outline lies along an edge of a picture of
    `size`: two corners next to each other both on the same edge (within
    `slack` pixels). One corner touching an edge is not that."""
    if size is None:
        return False
    points = np.float32(outline)
    for axis, limit in ((0, 0.0), (0, float(size[0])),
                        (1, 0.0), (1, float(size[1]))):
        on = np.abs(points[:, axis] - limit) <= slack
        if np.any(on & np.roll(on, -1)):
            return True
    return False


def cut(outline, size):
    """An outline cut to the picture, or None when nothing of it is
    inside."""
    inside = tracker.clipped(outline, size, tracker.EDGE_SNAP)
    if len(inside) < 3 or tracker.polygon_area(inside) <= 0:
        return None
    return np.float32(inside)


def moved(outline, offset, size) -> np.ndarray:
    """An outline moved by `offset` (dx, dy), but no further than keeps
    every corner in the picture. With no size it moves freely."""
    outline = np.float32(outline)
    dx, dy = float(offset[0]), float(offset[1])
    if size is not None:
        low, high = outline.min(axis=0), outline.max(axis=0)
        # An outline already wider than the picture cannot be held in
        # it: then it does not move that way at all.
        dx = (min(max(dx, -low[0]), size[0] - high[0])
              if -low[0] <= size[0] - high[0] else 0.0)
        dy = (min(max(dy, -low[1]), size[1] - high[1])
              if -low[1] <= size[1] - high[1] else 0.0)
    return outline + np.float32([dx, dy])


def bound(views, size) -> list:
    """The views with every outline cut to a picture of `size`. One that
    lost more than a sliver to the cut (under MIN_IN_VIEW of it was in
    the picture) is marked partial. A view wholly outside the picture is
    left as it is: there is nothing to keep, and the tracker says so
    when asked to learn it. Views on something other than a frame of the
    video (saved items, with pictures of their own) are not touched."""
    out = []
    for view in views:
        outline = np.float32(view.outline)
        inside = cut(outline, size) if isinstance(view.frame, int) else None
        if inside is None or (len(inside) == len(outline)
                              and np.array_equal(inside, outline)):
            out.append(view)
            continue
        whole = tracker.share_in_view(outline, size) >= MIN_IN_VIEW
        out.append(view._replace(outline=inside,
                                 partial=view.partial or not whole))
    return out


def changed(before, after) -> bool:
    """Whether `bound` altered anything."""
    return any(a is not b for a, b in zip(before, after))
