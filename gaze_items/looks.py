"""
From "where each item is in each frame" and "where the eye was" to "which
item was looked at, when".

A gaze sample is ON an item when it falls inside the item's outline in
the frame on show at that moment, or within `margin_px` of it (gaze is
never exact). Inside two outlines at once -- a phone lying on a book --
it goes to the smaller. A LOOK is an unbroken run of samples on one item
lasting at least `min_seconds`; a gap between samples longer than
`max_gap` ends it. Samples taken with the glasses off are no gaze at all.
"""

import collections

import cv2
import numpy as np

# 1600 pixels across about 103 degrees: roughly 15 pixels a degree on
# Neon's scene camera. 25 px is about a degree and a half of slack.
MARGIN_PX = 25.0
MIN_LOOK_SECONDS = 0.06
MAX_SAMPLE_GAP = 0.1

NOTHING = ""            # gaze, but on no item that was found
NO_GAZE = "(no gaze)"   # glasses off

Look = collections.namedtuple("Look", "item start end samples methods")


def item_at(point, locations, margin_px=MARGIN_PX):
    """The name of the item a gaze point is on, among one frame's
    `locations` ({name: Location or None}), or NOTHING."""
    x, y = float(point[0]), float(point[1])
    inside, near = [], []
    for name, location in locations.items():
        if location is None:
            continue
        quad = np.float32(location.outline).reshape(-1, 1, 2)
        distance = cv2.pointPolygonTest(quad, (x, y), True)   # + inside
        if distance >= 0:
            inside.append((cv2.contourArea(quad), name))
        elif -distance <= margin_px:
            near.append((-distance, name))
    if inside:
        return min(inside)[1]
    return min(near)[1] if near else NOTHING


def assign(recording, locations_by_frame, margin_px=MARGIN_PX):
    """For every gaze sample: (item name or NOTHING or NO_GAZE, how that
    item was found in its frame or ""). `locations_by_frame[i]` is frame
    i's {name: Location or None}."""
    frames = recording.frame_at(recording.gaze_times)
    labels, methods = [], []
    for point, worn, frame in zip(recording.gaze_xy, recording.worn, frames):
        if not worn:
            labels.append(NO_GAZE)
            methods.append("")
            continue
        locations = locations_by_frame[int(frame)]
        name = item_at(point, locations, margin_px)
        labels.append(name)
        methods.append(locations[name].method if name else "")
    return labels, methods, frames


def looks(times, labels, methods=None, min_seconds=MIN_LOOK_SECONDS,
          max_gap=MAX_SAMPLE_GAP) -> list:
    """The looks, in order. `methods`, if given, are tallied per look so
    each says how its item was found while it was looked at."""
    out, run = [], None        # run: [item, start, end, n, Counter]

    def close():
        if run is not None and run[2] - run[1] >= min_seconds:
            out.append(Look(run[0], run[1], run[2], run[3], dict(run[4])))

    for i, (t, label) in enumerate(zip(times, labels)):
        t = float(t)
        on_item = label not in (NOTHING, NO_GAZE)
        if run is not None and (label != run[0] or t - run[2] > max_gap):
            close()
            run = None
        if on_item:
            if run is None:
                run = [label, t, t, 0, collections.Counter()]
            run[2], run[3] = t, run[3] + 1
            if methods is not None and methods[i]:
                run[4][methods[i]] += 1
    close()
    return out


def totals(look_list) -> list:
    """(item, seconds looked at, number of looks, first look's start) per
    item looked at, most-looked-at first."""
    by_item = collections.OrderedDict()
    for look in look_list:
        seconds, count, first = by_item.get(look.item, (0.0, 0, look.start))
        by_item[look.item] = (seconds + look.end - look.start, count + 1,
                              min(first, look.start))
    return sorted(((name, *v) for name, v in by_item.items()),
                  key=lambda r: -r[1])
