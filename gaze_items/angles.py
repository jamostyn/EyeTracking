"""
Reference angles: teach the tracker how the items look from another side.

One view of a thing reaches only so far. Seen from 50 or 60 degrees round
it has changed too much to be recognised from a picture taken straight
on. The answer is more views of it (items.View, same name, another
frame), and this is the quick way to add them: pick a frame that shows
the things from a new angle and `add_angle` finds, in that frame, every
item it can from the views it has so far, and keeps each one's outline
there as a NEW view of that item. The tracker then has that angle to
work from too -- and from it can reach angles further round, so angles
can be added one after another, working outwards.

Whatever is in the frame and can be found is taken; whatever is not
found is reported, to be outlined by hand on that frame under the same
name if it matters.

A new view is only as good as the outline it was found with. The outline
is carried there by a flat transform, so for a solid thing it is a little
off, and the view learned from it a little off again: look at the frame
afterwards, and redraw any outline that does not sit on its item.
"""

import collections

from gaze_items import items, onscreen, pipeline, tracker

# An item partly outside the picture is not learned from here: there is
# too little of it to know the whole thing by. (Outline what shows of it
# by hand, and mark that view partial, if it matters.)
MIN_IN_VIEW = onscreen.MIN_IN_VIEW

Added = collections.namedtuple("Added", "views added missing already")


def add_angle(rec, views, frame_number, params=tracker.DEFAULTS,
              saved=((), {})) -> Added:
    """The views with frame `frame_number` added as a new view of every
    item found in it. Returns the new list of views, and the names of the
    items it was `added` for, the ones `missing` from the frame (not
    found, or mostly out of the picture), and the ones that `already`
    had a view on this frame (left as they are). `saved` is (views,
    pictures) of the recording's saved items (library.py): they are
    looked for too, and one found here gets this frame as a view of its
    own in this recording."""
    if not views and not saved[0]:
        raise items.ItemsError(
            "There are no items yet. Find or mark the items first, then "
            "add angles for them.")
    frame_number = int(frame_number)
    pictures = pipeline.read_frames(
        rec.video_path, [v.frame for v in views] + [frame_number])
    height, width = pictures[frame_number].shape[:2]
    views = onscreen.bound(views, (width, height))
    pictures.update(saved[1])
    # One frame on its own: there is no frame before it to carry from.
    try:
        track = tracker.Tracker(list(views) + list(saved[0]), pictures,
                                params._replace(max_flow_frames=0))
    except tracker.ReferenceError_ as e:
        raise items.ItemsError(str(e)) from e
    found = track.update(pictures[frame_number])
    already = {v.name for v in views if v.frame == frame_number}
    out, added, missing = list(views), [], []
    for name in track.names:
        if name in already:
            continue
        location = found[name]
        if location is None or location.in_view < MIN_IN_VIEW:
            missing.append(name)
            continue
        out.append(items.View(name, frame_number, location.outline))
        added.append(name)
    return Added(out, added, missing, sorted(already))


def report_text(result: Added, frame_number) -> str:
    lines = []
    if result.added:
        lines.append(f"Frame {frame_number} is now a reference angle for: "
                     + ", ".join(result.added) + ".")
        lines.append("Check each outline sits on its item; remove and "
                     "redraw any that does not.")
    else:
        lines.append(f"No item was found in frame {frame_number} that did "
                     "not already have it as an angle.")
    if result.missing:
        lines.append("")
        lines.append("Not found in this frame: " + ", ".join(result.missing)
                     + ". If one of them is in the picture, it looks too "
                     "different from here: outline it on this frame and "
                     "give it the same name, or first add an angle part "
                     "of the way round.")
    return "\n".join(lines)
