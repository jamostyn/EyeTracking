"""
The corners (nodes) of an outline: which one a point is on, which edge
it is on, and the outline with a node added or taken away. Plain
geometry, in whatever pixels the outline is in; used by both the main
window (marking.py) and the results viewer (adjust.py).
"""

import numpy as np

from gaze_items.items import MIN_POINTS


def nearest_node(outline, point, radius):
    """The index of the outline's node nearest `point`, if within
    `radius`; else None."""
    outline = np.float32(outline)
    away = np.linalg.norm(outline - np.float32(point), axis=1)
    index = int(np.argmin(away))
    return index if away[index] <= radius else None


def nearest_edge(outline, point, radius):
    """(index, place): the edge nearest `point`, if within `radius` -- the
    edge from node `index` - 1 to node `index` (so a node put in at
    `index` sits between them) and the place on it nearest the point.
    None if no edge is that near."""
    outline = np.float32(outline)
    point = np.float32(point)
    best = None
    for i in range(len(outline)):
        a, b = outline[i - 1], outline[i]
        along = b - a
        length = float(np.dot(along, along))
        share = 0.0 if length == 0 else float(
            np.clip(np.dot(point - a, along) / length, 0.0, 1.0))
        place = a + share * along
        away = float(np.linalg.norm(point - place))
        if away <= radius and (best is None or away < best[0]):
            best = (away, i if i else len(outline), place)
    return None if best is None else (best[1], (float(best[2][0]),
                                                float(best[2][1])))


def with_node(outline, index, place) -> np.ndarray:
    """The outline with a node at `place` put in before node `index`."""
    return np.insert(np.float32(outline), index,
                     np.float32(place), axis=0)


def without_node(outline, index):
    """The outline with node `index` taken out, or None if that would
    leave fewer than a shape needs."""
    outline = np.float32(outline)
    if len(outline) <= MIN_POINTS:
        return None
    return np.delete(outline, index, axis=0)


def edited(outline, point, node_radius, edge_radius):
    """What a right-click at `point` does to an outline: on a node, the
    outline without it; on an edge, the outline with a node there; else
    None (as it is when the node cannot be spared)."""
    index = nearest_node(outline, point, node_radius)
    if index is not None:
        return without_node(outline, index)
    edge = nearest_edge(outline, point, edge_radius)
    return None if edge is None else with_node(outline, *edge)


def hint(outline, point, node_radius, edge_radius):
    """What a right-click at `point` WOULD do, for showing under the
    pointer: ("remove", the node's place), ("add", the place on the
    edge), or None."""
    index = nearest_node(outline, point, node_radius)
    if index is not None:
        if len(outline) <= MIN_POINTS:
            return None
        return "remove", (float(outline[index][0]), float(outline[index][1]))
    edge = nearest_edge(outline, point, edge_radius)
    return None if edge is None else ("add", edge[1])


def pick(outlines, point, node_radius, edge_radius):
    """Among several outlines ({key: outline}), the one a right-click at
    `point` acts on: (key, "remove" or "add", the place). A node in reach
    comes before any edge; of two in reach, the nearer."""
    best = None
    for key, outline in outlines.items():
        found = hint(outline, point, node_radius, edge_radius)
        if found is None:
            continue
        kind, place = found
        away = ((place[0] - point[0]) ** 2 + (place[1] - point[1]) ** 2) ** 0.5
        rank = (kind != "remove", away)
        if best is None or rank < best[0]:
            best = (rank, (key, kind, place))
    return None if best is None else best[1]
