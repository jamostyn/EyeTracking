"""
Find the items to follow without anyone marking them.

The video is sampled every couple of seconds. On each sampled frame a
detector (detect.py) names the things it can see, and the items already
known are looked for (tracker.py). Then, for each thing detected:

  1. It lies on a known item that was FOUND in this frame (by its look):
     it is that item. If it is called the same kind, that CONFIRMS the
     item.
  2. It lies where a known item's SURROUNDINGS say that item should be,
     though what is there no longer looks like it: it is that item with a
     new look (a phone whose screen has lit up; a laptop whose lid has
     moved). This frame becomes another VIEW of it.
  3. Otherwise it is a NEW item, named by its kind and a number
     ("cell phone 2"), with this frame as its first view.

So a thing is known for the same thing by where it sits among its
surroundings, not only by how it looks. A thing that is carried about
has neither a fixed place nor a fixed look and turns up as new each time.

Two items of one kind that keep being found in the SAME place in the same
frames are one thing that was taken for two (its look changed while its
surroundings were hidden): at the end they are merged under the older
name (`merged`).

At the end an item is kept only if it was confirmed at least MIN_SEEN
times: the detector puts a name on things that are not there now and
then, and a hand-held thing glimpsed in passing is not an item to follow.
(An item first seen in the last few samples has had no chance and is
kept.)

What this cannot do: name anything the detector does not know; get the
name right every time (a tablet is a "laptop" to it, a wallet may be a
"cell phone"); or follow people, who are left out (SKIP_KINDS) because
the tracker follows things by their fixed appearance and a person has
none.
"""

import collections

import cv2

from gaze_items import detect, items, tracker

SAMPLE_SECONDS = 2.0
SKIP_KINDS = frozenset({"person"})
NEW_ITEM_SCORE = 0.5       # how sure the detector must be to start an item
MIN_SIDE_PX = 30           # smaller boxes have too little in them to learn
EDGE_MARGIN_PX = 6         # a box this near the picture's edge is cut off
SAME_PLACE = 0.6           # same kind: the smaller box this much inside
OTHER_NAME_IOU = 0.5       # another kind's box overlapping this much is
                           # the same thing under another name
MAX_VIEWS = 4              # views kept per item
# Confirmations an item needs to be kept. One: it was seen in at least
# two samples. Two was tried and dropped a real thing in view for only
# four seconds.
MIN_SEEN = 1
MERGE_TOGETHER = 2         # samples two same-kind items must coincide in
                           # to be merged into one
GRACE_SAMPLES = 3          # ... unless first seen this near the end

Found = collections.namedtuple("Found", "views report")


def usable(detection, size) -> bool:
    """Whether a detection can start or extend an item: a kind that can be
    followed, big enough, and wholly inside the picture."""
    x, y, w, h = detection.box
    return (detection.kind not in SKIP_KINDS
            and w >= MIN_SIDE_PX and h >= MIN_SIDE_PX
            and x >= EDGE_MARGIN_PX and y >= EDGE_MARGIN_PX
            and x + w <= size[0] - EDGE_MARGIN_PX
            and y + h <= size[1] - EDGE_MARGIN_PX)


def inside_share(a, b) -> float:
    """How much of the SMALLER of two boxes (x, y, w, h) lies inside the
    other. Unlike plain overlap it stays high when one box is a loose fit
    and the other a tight one round the same thing."""
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1 = min(a[0] + a[2], b[0] + b[2])
    y1 = min(a[1] + a[3], b[1] + b[3])
    shared = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    smaller = min(a[2] * a[3], b[2] * b[3])
    return shared / smaller if smaller > 0 else 0.0


def same_thing(box, kind, other_box, other_kind) -> bool:
    """Whether a detection and an item's box are one thing."""
    if kind == other_kind:
        return inside_share(box, other_box) >= SAME_PLACE
    return detect.iou(box, other_box) >= OTHER_NAME_IOU


def _bounds(quad) -> tuple:
    x0, y0 = quad.min(axis=0)
    x1, y1 = quad.max(axis=0)
    return float(x0), float(y0), float(x1 - x0), float(y1 - y0)


def sample_frames(rec, every_seconds=SAMPLE_SECONDS) -> list:
    """The frame numbers to look at: one every `every_seconds`, from the
    first frame on."""
    out, t = [], 0.0
    end = float(rec.frame_times[-1])
    while t <= end:
        frame = int(rec.frame_at(t))
        if not out or frame != out[-1]:
            out.append(frame)
        t += every_seconds
    return out


def discover(rec, detector, every_seconds=SAMPLE_SECONDS, progress=None,
             params=tracker.DEFAULTS) -> Found:
    """The views of every item found in a recording, and one line per
    item for the person (`report`: name, views, confirmations, kept).
    `detector.detect(frame)` returns detect.Detection."""
    # Samples are seconds apart: carrying an outline from one to the next
    # by optical flow would be a guess.
    track = tracker.Tracker([], {}, params._replace(max_flow_frames=0))
    views, kinds, confirmed, born, numbers = [], {}, {}, {}, {}
    together = collections.Counter()      # (older, newer) found as one
    wanted = sample_frames(rec, every_seconds)
    cap = cv2.VideoCapture(rec.video_path)
    try:
        for index, number in enumerate(wanted):
            cap.set(cv2.CAP_PROP_POS_FRAMES, number)
            ok, frame = cap.read()
            if not ok:
                continue
            size = (frame.shape[1], frame.shape[0])
            seen = track.update(frame) if track.names else {}
            located = {name: _bounds(loc.outline)
                       for name, loc in seen.items() if loc is not None}
            # Where the items NOT found by their look should be, going by
            # their surroundings.
            placed = {}
            for name in track.names:
                if name not in located:
                    quad = track.by_surroundings(name)
                    if quad is not None:
                        placed[name] = _bounds(quad)

            # Same-kind items found on top of each other in this frame.
            names_here = [n for n in track.names if n in located]
            for i, older in enumerate(names_here):
                for newer in names_here[i + 1:]:
                    if (kinds[older] == kinds[newer] and inside_share(
                            located[older], located[newer]) >= SAME_PLACE):
                        together[(older, newer)] += 1

            for found in detector.detect(frame):
                on = [name for name, box in located.items()
                      if same_thing(found.box, found.kind, box, kinds[name])]
                if on:                                     # rule 1
                    for name in on:
                        if kinds[name] == found.kind:
                            confirmed[name] += 1
                    continue
                there = next((name for name, box in placed.items()
                              if same_thing(found.box, found.kind, box,
                                            kinds[name])), None)
                if there is not None:                      # rule 2
                    if (kinds[there] == found.kind and usable(found, size)
                            and sum(v.name == there for v in views)
                            < MAX_VIEWS):
                        view = items.View(there, number,
                                          items.box_quad(*found.box))
                        views.append(view)
                        track.add(view, frame)
                        confirmed[there] += 1
                        located[there] = found.box
                        del placed[there]
                    continue
                if not usable(found, size) or found.score < NEW_ITEM_SCORE:
                    continue
                numbers[found.kind] = numbers.get(found.kind, 0) + 1   # rule 3
                name = f"{found.kind} {numbers[found.kind]}"
                view = items.View(name, number, items.box_quad(*found.box))
                views.append(view)
                track.add(view, frame)
                kinds[name], confirmed[name], born[name] = found.kind, 0, index
                located[name] = found.box
            if progress is not None:
                progress(index + 1, len(wanted))
    finally:
        cap.release()

    views, confirmed = merged(views, confirmed, together)
    kept = [name for name in confirmed
            if confirmed[name] >= MIN_SEEN
            or len(wanted) - 1 - born[name] < GRACE_SAMPLES]
    # Number what is kept 1, 2, 3 within each kind (the dropped ones
    # left gaps).
    renamed, counts = {}, collections.Counter()
    for name in confirmed:
        if name in kept:
            counts[kinds[name]] += 1
            renamed[name] = f"{kinds[name]} {counts[kinds[name]]}"
    report = [(renamed.get(name, name),
               sum(v.name == name for v in views), confirmed[name],
               name in kept) for name in confirmed]
    return Found([items.View(renamed[v.name], v.frame, v.outline)
                  for v in views if v.name in kept], report)


def merged(views, confirmed, together) -> tuple:
    """Fold each item into the older item it kept coinciding with
    (`together[(older, newer)]` >= MERGE_TOGETHER): its views become
    views of the older one, up to MAX_VIEWS, and its confirmations are
    added. Returns the new (views, confirmed)."""
    into = {}
    for (older, newer), count in sorted(together.items()):
        if count >= MERGE_TOGETHER and newer not in into:
            into[newer] = into.get(older, older)
    out_views, counts = [], collections.Counter()
    for view in views:
        name = into.get(view.name, view.name)
        if counts[name] < MAX_VIEWS:
            out_views.append(items.View(name, view.frame, view.outline))
            counts[name] += 1
    out_confirmed = {}
    for name, seen in confirmed.items():
        target = into.get(name, name)
        out_confirmed[target] = out_confirmed.get(target, 0) + seen
    return out_views, out_confirmed


def report_text(found: Found) -> str:
    kept = [r for r in found.report if r[3]]
    dropped = [r for r in found.report if not r[3]]
    lines = [f"Found {len(kept)} item{'s' if len(kept) != 1 else ''}:"]
    for name, n_views, seen, _kept in kept:
        lines.append(f"  {name}   (seen again {seen} time"
                     f"{'s' if seen != 1 else ''}; {n_views} view"
                     f"{'s' if n_views != 1 else ''})")
    if dropped:
        lines.append("Not seen again often enough, so left out: "
                     + ", ".join(r[0] for r in dropped))
    if not kept:
        lines.append("  none. The detector knows about 80 kinds of everyday "
                     "object; anything else has to be marked by hand.")
    return "\n".join(lines)


def find_and_save(rec, items_path, detector=None, progress=None) -> Found:
    """Discover a recording's items and write them to `items_path`.
    Raises detect.DetectError (no detector file) or items.ItemsError
    (nothing found)."""
    found = discover(rec, detector or detect.Detector(), progress=progress)
    if not found.views:
        raise items.ItemsError(report_text(found))
    items.save(items_path, found.views)
    return found
