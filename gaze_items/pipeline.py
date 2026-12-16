"""
One recording, start to finish: follow the items through the video, match
the gaze against them, and write the results.

Written to the output folder:
  item_positions.csv  one row per item per frame: found or not, how, how
                      much of it is in the picture, how much what is
                      inside the outline looks like the item, and its
                      outline as "x,y x,y ..." (video pixels)
  gaze_items.csv      one row per gaze sample: time, frame, gaze position,
                      the item it is on (empty for none), and the number
                      of the blink it was taken in (empty outside blinks;
                      the column is there when the recording lists blinks)
  blinks.csv          one row per blink, as the glasses found them
                      (blinks.py); not written without a blink list
  looks.csv           one row per look: item, start, end, duration, and
                      how the item was mostly found during it
  summary.txt         per item: how much of the video it was in view, how
                      long and how often it was looked at, first look
  check_sheet.jpg     twelve frames with the outlines and the gaze drawn
                      on, to see at a glance whether the tracking is right
  run_history.json    (beside the results folder, not in it) one entry per
                      run: the views it had and what it found (runs.py)
  annotated.mp4       (if asked for) the whole video drawn the same way,
                      at most 960 pixels wide
                      gaze_x, gaze_y are corrected when the video shows a
                      fixation run (calibrate.py); raw_gaze_x, raw_gaze_y
                      then hold the glasses' own
A run of ONE STEP of the video (`only`, stepwise.py) tracks that step's
frames afresh and keeps every other frame as the results already there
have it, so the files are always of the whole video as far as it has
been tracked. Such a run adds nothing to the history, writes no
annotated video, and takes its check sheet from the step alone.
With NO ITEMS (none marked, no saved item chosen) the run still writes
all of it: the gaze, corrected if the video shows a fixation run, the
blinks, and the check sheet with the gaze drawn on. Nothing is looked
for in the video, so it is quick, and nothing is found for you: finding
items is asked for (the window's Find items, or the `find` command).
Times (time_s, start_s, end_s) are seconds from the video's first frame.
Every csv also carries the recording's id and the row's timestamp on the
recording's own clock, named as Pupil's exports name them ("recording
id", "timestamp [ns]"; a look has a start and an end), so its rows can
be matched to Pupil's files: a sample's timestamp is that gaze sample's
own, a frame's is that video frame's own.
"""

import collections
import csv
import os
import time

import cv2
import numpy as np

from gaze_items import (absent, blinks, calibrate, items, library, looks,
                        onscreen, recording, runs, speedlog, stepwise,
                        tracker)

METHOD_COLOURS = {tracker.METHOD_DIRECT: (60, 220, 60),      # BGR
                  tracker.METHOD_NEARBY: (0, 190, 255),
                  tracker.METHOD_FLOW: (255, 0, 255),
                  tracker.METHOD_DRAWN: (201, 207, 78)}    # the angles' teal
LOOKED_COLOUR = (0, 255, 255)
# An outline found some other way than the tracker's (body parts, in dev).
OTHER_COLOUR = (190, 190, 190)
SHEET_TILES = 12
# The annotated video is written no wider than this: at the camera's full
# 1600 x 1200 a two-minute video came to 195 MB.
VIDEO_MAX_WIDTH = 960

Result = collections.namedtuple(
    "Result", "out_dir names locations labels methods frames looks summary")


def read_frames(video_path, wanted):
    """{frame number: picture} for the frames `wanted`."""
    cap = cv2.VideoCapture(video_path)
    out = {}
    try:
        for n in sorted(set(wanted)):
            cap.set(cv2.CAP_PROP_POS_FRAMES, n)
            ok, frame = cap.read()
            if not ok:
                raise items.ItemsError(
                    f"The video has no frame {n} (an item is marked on it).")
            out[n] = frame
    finally:
        cap.release()
    return out


def video_size(video_path) -> tuple:
    """(width, height) of a video's pictures, in pixels."""
    cap = cv2.VideoCapture(video_path)
    try:
        return (int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)),
                int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)))
    finally:
        cap.release()


def follow(rec, views, params=tracker.DEFAULTS, every=1, progress=None,
           saved=((), {}), spans=(), only=None, workers=None):
    """Every frame's {name: Location or None}. With `every` > 1 only each
    `every`-th frame is searched and the frames between reuse its answer
    (faster; outlines up to `every` - 1 frames stale). `saved` is (views,
    pictures) from the library (library.py), followed as well; one with
    the name of an item in `views` is another view of that item. `spans`
    (absent.py) are the frames an item is known not to be in: it has no
    outline there, and is not carried on from them. Outlines are cut to
    the picture (onscreen.py), the views' own first. `only` (first
    frame, one past the last) follows just those frames: every other
    frame has nothing found in it, and `progress` counts within them.
    The frames' features are found several frames at once, ahead of the
    fitting (tracker.features_ahead, in `workers` threads); the answers
    are the same as one at a time. With nothing to follow the video is
    not read at all: every frame has nothing in it."""
    total = len(rec.frame_times)
    if not views and not saved[0]:
        return [], [{} for _ in range(total)]
    try:
        pictures = read_frames(rec.video_path, [v.frame for v in views])
        if pictures:
            height, width = next(iter(pictures.values())).shape[:2]
            views = onscreen.bound(views, (width, height))
        pictures.update(saved[1])
        track = tracker.Tracker(list(views) + list(saved[0]), pictures,
                                params)
    except tracker.ReferenceError_ as e:
        raise items.ItemsError(str(e)) from e
    cap = cv2.VideoCapture(rec.video_path)
    first, end = (0, total) if only is None else only
    nothing = {name: None for name in track.names}
    out, current = [dict(nothing) for _ in range(first)], dict(nothing)
    try:
        # Read on to the step rather than jump to it: in a real video a
        # jump to a frame number can land a frame late (measured: one
        # late from frame 137 on in a 31-minute recording), and reading
        # on without decoding is quick (about 1,500 frames a second).
        for _ in range(first):
            if not cap.grab():
                break

        def pictures():
            # (frame number, was there a picture), and the picture when
            # it is one to search.
            for n in range(first, end):
                began = time.perf_counter()
                ok, frame = cap.read()
                speedlog.add("reading the video",
                             time.perf_counter() - began)
                yield (n, ok), (frame if ok and (n - first) % every == 0
                                else None)

        for (n, ok), frame, ready in tracker.features_ahead(
                pictures(), params, workers):
            if not ok:                 # fewer pictures than timestamps
                out.append(dict(nothing))
                continue
            if frame is not None:
                began = time.perf_counter()
                current = track.update(frame, ready)
                speedlog.add("fitting the views", time.perf_counter() - began)
                for name in absent.names_at(spans, n):
                    track.forget(name)
            out.append(absent.hide(current, spans, n))
            if (n - first) % 30 == 0:
                speedlog.frames(n - first, end - first)
                if progress is not None:
                    progress(n - first, end - first)
    finally:
        cap.release()
    out += [dict(nothing) for _ in range(total - end)]
    return track.names, out


def draw(frame, locations, gaze_point=None, looked=None):
    """Draw one frame's outlines (coloured by how each was found; the item
    being looked at in yellow and thick) and the gaze point, in place."""
    for name, location in locations.items():
        if location is None:
            continue
        is_looked = name == looked
        colour = (LOOKED_COLOUR if is_looked else
                  METHOD_COLOURS.get(location.method, OTHER_COLOUR))
        quad = np.int32(np.round(location.outline))
        cv2.polylines(frame, [quad], True, colour, 6 if is_looked else 2)
        corner = quad[np.argmin(quad.sum(axis=1))]
        cv2.putText(frame, name, (int(corner[0]) + 4, int(corner[1]) - 8),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.8, colour, 2, cv2.LINE_AA)
    if gaze_point is not None:
        centre = (int(round(gaze_point[0])), int(round(gaze_point[1])))
        cv2.circle(frame, centre, 22, (0, 0, 255), 4)
        cv2.circle(frame, centre, 4, (0, 0, 255), -1)
    return frame


def _gaze_per_frame(rec, labels, frames):
    """For each video frame: (mean gaze point or None, the item most of
    that frame's samples are on or None)."""
    points = [None] * len(rec.frame_times)
    looked = [None] * len(rec.frame_times)
    by_frame = collections.defaultdict(list)
    for i, frame in enumerate(frames):
        if labels[i] != looks.NO_GAZE:
            by_frame[int(frame)].append(i)
    for frame, indices in by_frame.items():
        points[frame] = rec.gaze_xy[indices].mean(axis=0)
        names = collections.Counter(labels[i] for i in indices)
        top = names.most_common(1)[0][0]
        looked[frame] = top or None
    return points, looked


def outline_text(outline) -> str:
    """An outline as one cell of a csv: "x,y x,y x,y ..." in video
    pixels, in order round the shape."""
    return " ".join(f"{x:.1f},{y:.1f}" for x, y in outline)


def outline_from_text(text) -> np.ndarray:
    return np.float32([[float(v) for v in pair.split(",")]
                       for pair in text.split()])


def positions_from_rows(rows, n_frames, size=None) -> tuple:
    """(names in the order met, per frame {name: Location or None}) from
    the rows of an item_positions.csv, for a video of `n_frames`. With
    `size` (the picture's width, height) the outlines are cut to the
    picture, as a run now leaves them. Raises KeyError, ValueError or
    IndexError when the rows do not fit."""
    names, locations = [], [dict() for _ in range(n_frames)]
    for row in rows:
        name, frame = row["item"], int(row["frame"])
        if frame < 0:
            raise IndexError(frame)
        if name not in names:
            names.append(name)
        location = None
        if row["found"] == "1":
            location = tracker.Location(
                outline_from_text(row["outline"]), row["method"],
                int(row["matches"] or 0), float(row["in_view"] or 0),
                float(row["likeness"] or 0))
            if size is not None:
                location = tracker.on_screen(location, size)
        locations[frame][name] = location
    for frame_locations in locations:              # frames the rows lack
        for name in names:
            frame_locations.setdefault(name, None)
    return names, locations


def keep_earlier(out_dir, names, locations, only, size=None) -> list:
    """For a run of one step: `locations` with every frame outside
    `only` as the results already in `out_dir` have it. An item those
    results do not know, and every frame when there are none (or they do
    not fit this video), has nothing found there."""
    first, end = only
    try:
        with open(os.path.join(out_dir, "item_positions.csv"), newline="",
                  encoding="utf-8") as f:
            _, earlier = positions_from_rows(csv.DictReader(f),
                                             len(locations), size)
    except (OSError, KeyError, ValueError, IndexError):
        return locations
    return [found if first <= n < end
            else {name: earlier[n].get(name) for name in names}
            for n, found in enumerate(locations)]


def _write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)


def item_rows(names, locations, look_list) -> list:
    """Per item, in the order marked: (name, share of frames it was found
    in, seconds looked at, number of looks, first look's start or None,
    {method: share of the frames it was found in})."""
    n_frames = max(len(locations), 1)
    by_item = {name: (s, c, first)
               for name, s, c, first in looks.totals(look_list)}
    rows = []
    for name in names:
        found = [loc[name] for loc in locations if loc[name] is not None]
        how = collections.Counter(l.method for l in found)
        seconds, count, first = by_item.get(name, (0.0, 0, None))
        rows.append((name, len(found) / n_frames, seconds, count, first,
                     {m: n / len(found) for m, n in how.most_common()}))
    return rows


def gaze_on_item(labels) -> float:
    """The share of the gaze samples taken with the glasses on that are
    on an item."""
    worn = [l for l in labels if l != looks.NO_GAZE]
    return sum(1 for l in worn if l) / max(len(worn), 1)


def summary_text(rec, names, locations, labels, look_list) -> str:
    n_frames = len(locations)
    length = float(rec.frame_times[-1]) if n_frames else 0.0
    worn = [l for l in labels if l != looks.NO_GAZE]
    lines = [
        f"Recording: {rec.path}",
        f"Video: {n_frames} frames, {length:.1f} s.  Gaze: {len(labels)} "
        f"samples, {len(worn)} with the glasses on.",
    ]
    if not names:                  # no items: no table about them
        return "\n".join(lines) + "\n"
    lines += [
        f"Gaze on a marked item: {100 * gaze_on_item(labels):.0f}% "
        "of samples; the rest was on nothing marked, or on an item that "
        "was not found in that frame.",
        "",
        f"{'Item':24s} {'in view':>8s} {'looked at':>10s} {'looks':>6s} "
        f"{'first look':>11s}   found by",
    ]
    for name, in_view, seconds, count, first, how in item_rows(
            names, locations, look_list):
        lines.append(
            f"{name[:24]:24s} {100 * in_view:7.0f}% "
            f"{seconds:9.2f}s {count:6d} "
            + (f"{first:10.2f}s" if first is not None else f"{'-':>11s}")
            + "   " + ", ".join(f"{m} {100 * share:.0f}%"
                                for m, share in how.items()))
    lines += [
        "",
        "in view: share of frames the item was found in. An item not "
        "found is out of the picture, covered, moved, or blurred; looks "
        "at it then cannot be counted.",
        "found by: direct = by the item's own appearance; nearby = by what "
        "surrounds it, checked against its appearance; flow = carried "
        "from the frame before.",
    ]
    return "\n".join(lines) + "\n"


ITEMS_NAME = "items.json"
# Which frames a run may search (`every`): the choices offered, and what
# each is called, in the window and in the summary.
SEARCH_CHOICES = (1, 2, 3)


def search_text(every) -> str:
    """ "every frame", "every 2nd frame", "every 3rd frame"."""
    every = int(every)
    if every <= 1:
        return "every frame"
    ordinal = {2: "2nd", 3: "3rd"}.get(every, f"{every}th")
    return f"every {ordinal} frame"


def search_note(every, frame_seconds) -> str:
    """What the summary says of a run that searched fewer frames."""
    stale = every - 1
    return (f"Searched {search_text(every)}: the frames between use the "
            f"outlines of the last one searched, up to {stale} frame"
            f"{'' if stale == 1 else 's'} "
            f"({1000 * stale * frame_seconds:.0f} ms) old. Tried on real "
            "recordings: with a few large items next to nothing changed "
            "(under 2 in 100 gaze samples); with many small items close "
            "together about 1 in 5 changed, mostly to the item next door. "
            "For those, search every frame.")


def write_tables(rec, out_dir, locations, margin_px=looks.MARGIN_PX):
    """Match the gaze to what was found in each frame (`locations`: per
    frame {name: Location or None}) and write item_positions.csv,
    gaze_items.csv, blinks.csv and looks.csv into `out_dir`. Returns
    (labels, methods, frames, looks, blinks). Shared by every mode whose
    "items" are outlines per frame (objects; body, in dev)."""
    labels, methods, frames = looks.assign(rec, locations, margin_px)
    look_list = looks.looks(rec.gaze_times, labels, methods)
    blink_list = blinks.read(rec)
    in_blink = blinks.sample_cells(blink_list, rec)

    _write_csv(
        os.path.join(out_dir, "item_positions.csv"),
        [recording.ID_COLUMN, recording.STAMP_COLUMN, "frame", "time_s",
         "item", "found", "method", "matches", "in_view", "likeness",
         "outline"],
        ([rec.recording_id, rec.frame_stamp(n), n,
          f"{rec.frame_times[n]:.4f}", name, int(loc is not None),
          loc.method if loc else "", loc.inliers if loc else "",
          f"{loc.in_view:.2f}" if loc else "",
          f"{loc.likeness:.2f}" if loc else "",
          outline_text(loc.outline) if loc else ""]
         for n, frame_locations in enumerate(locations)
         for name, loc in frame_locations.items()))
    _write_csv(
        os.path.join(out_dir, "gaze_items.csv"),
        [recording.ID_COLUMN, recording.STAMP_COLUMN, "time_s", "frame",
         "gaze_x", "gaze_y", "worn", "item", *blinks.columns(blink_list),
         *calibrate.raw_columns(rec)],
        ([rec.recording_id, rec.sample_ns(i), f"{t:.4f}", int(frame),
          f"{x:.1f}", f"{y:.1f}", int(label != looks.NO_GAZE),
          "" if label == looks.NO_GAZE else label, *in_blink[i],
          *calibrate.raw_cells(rec, i)]
         for i, (t, frame, (x, y), label) in enumerate(zip(
             rec.gaze_times, frames, rec.gaze_xy, labels))))
    blinks.write(out_dir, rec, blink_list)
    _write_csv(
        os.path.join(out_dir, "looks.csv"),
        [recording.ID_COLUMN, recording.START_COLUMN, recording.END_COLUMN,
         "item", "start_s", "end_s", "duration_s", "samples", "found_by"],
        # A look starts and ends on a sample, so these are those samples'
        # own timestamps.
        ([rec.recording_id, rec.ns_at(l.start), rec.ns_at(l.end), l.item,
          f"{l.start:.3f}", f"{l.end:.3f}", f"{l.end - l.start:.3f}",
          l.samples,
          max(l.methods, key=l.methods.get) if l.methods else ""]
         for l in look_list))
    return labels, methods, frames, look_list, blink_list


NO_ITEMS = ("No items: none was marked and no saved item was chosen, so "
            "this run has the gaze, the blinks and the gaze correction "
            "only. To know what was looked at, mark items (or press Find "
            "items), then Track again.")


def run(recording_path, items_path=None, out_dir=None, video=False, every=1,
        margin_px=looks.MARGIN_PX, params=tracker.DEFAULTS,
        progress=None, library_folder=None,
        fixation_folder=None, work_folder=None, only=None) -> Result:
    """Track, match, write. `work_folder` is where the items file, the
    choice of saved items and the results folder are kept: the recording
    folder unless given (a later tracking instance's, instances.py).
    `items_path` defaults to items.json there, `out_dir` to
    gaze_items_output there. The saved items chosen (library.py) are
    followed too. With no items file and no saved item chosen the run
    has no items: the gaze files are written all the same, and nothing
    is found for you (finding is discover.py's, when asked for). Raises
    recording.RecordingError or items.ItemsError with a message a person
    can act on. If the video shows a saved fixation
    run, the gaze is corrected from it first (calibrate.py). The frames
    an item is marked "not here" (absent.py, not_here.json beside the
    items file) give it no outline. The run is added to the history in
    the work folder (runs.py). `only` (first frame, one past the last)
    tracks one step of the video (stepwise.py): the other frames stay
    as the results already there have them, nothing is added to the
    history and no annotated video is written."""
    rec = recording.load(recording_path)
    speedlog.stage("looking for a fixation screen")
    correction = calibrate.for_recording(rec, fixation_folder, progress)
    calibrate.correct(rec, correction)
    work_folder = work_folder or rec.path
    items_path = items_path or os.path.join(work_folder, ITEMS_NAME)
    views = items.load(items_path) if os.path.exists(items_path) else []
    saved = library.for_recording(rec, views, library_folder, work_folder)
    out_dir = out_dir or os.path.join(work_folder, "gaze_items_output")
    os.makedirs(out_dir, exist_ok=True)

    try:
        spans = absent.load(absent.path_beside(items_path))
    except absent.AbsentError as e:
        raise items.ItemsError(str(e)) from e
    speedlog.note("video", "{} x {}, {} frames, {:.0f} s".format(
        *video_size(rec.video_path), len(rec.frame_times),
        float(rec.frame_times[-1]) if len(rec.frame_times) else 0.0))
    speedlog.note("items", f"{len(views)} views marked, {len(saved[0])} "
                           "saved views chosen")
    speedlog.note("searched", search_text(every) + (
        "" if only is None else f"; frames {only[0]} to {only[1] - 1} only"))
    speedlog.stage("following the items")
    names, locations = follow(rec, views, params, every, progress, saved,
                              spans, only)
    speedlog.note("followed", f"{len(names)} items")
    speedlog.stage("gaze onto items, and the tables")
    if only is not None:
        locations = keep_earlier(out_dir, names, locations, only,
                                 video_size(rec.video_path))
    labels, methods, frames, look_list, blink_list = write_tables(
        rec, out_dir, locations, margin_px)
    summary = summary_text(rec, names, locations, labels, look_list)
    if not names:
        summary += ("\n" + NO_ITEMS + "\n")
    elif every > 1:
        frame_seconds = (float(rec.frame_times[-1])
                         / max(len(rec.frame_times) - 1, 1))
        summary += "\n" + search_note(every, frame_seconds) + "\n"
    if saved[0]:
        summary += ("\nSaved items looked for (from the library): "
                    + ", ".join(items.names(saved[0])) + ".\n")
    if spans:
        summary += ("\nMarked \"not here\" (no outline, no looks, in those "
                    "frames): " + ", ".join(
                        f"{s.name} {s.first}-{s.last}" for s in spans)
                    + ".\n")
    if only is not None:
        summary += (
            f"\nThis run tracked frames {only[0]} to {only[1] - 1} only ("
            f"{stepwise.clock(rec.frame_times[only[0]])} to "
            f"{stepwise.clock(rec.frame_times[only[1] - 1])}). Every other "
            "frame is as earlier runs left it; a frame never tracked has "
            "nothing found in it, so the figures above are low until the "
            "whole video is tracked.\n")
    summary += "\n" + calibrate.describe(correction) + "\n"
    summary += blinks.describe(
        blink_list, float(rec.frame_times[-1]) if len(rec.frame_times)
        else 0.0) + "\n"
    try:
        if only is None:           # a step's figures are not a run's
            runs.record(work_folder, onscreen.bound(views, video_size(
                rec.video_path)), items.names(saved[0]), spans,
                item_rows(names, locations, look_list), len(locations),
                gaze_on_item(labels))
    except OSError as e:           # the results matter more than the log
        summary += f"\nThe run history could not be written: {e}\n"
    with open(os.path.join(out_dir, "summary.txt"), "w",
              encoding="utf-8") as f:
        f.write(summary)

    points, looked = _gaze_per_frame(rec, labels, frames)
    speedlog.stage("the check sheet")
    _write_sheet(rec, locations, points, looked,
                 os.path.join(out_dir, "check_sheet.jpg"), only)
    speedlog.stage("writing the annotated video" if video and only is None
                   else "")
    if video and only is None:
        _write_video(rec, locations, points, looked,
                     os.path.join(out_dir, "annotated.mp4"), progress)
    return Result(out_dir, names, locations, labels, methods, frames,
                  look_list, summary)


def sheet_frames(n_frames, only=None) -> list:
    """The frames the check sheet shows: spread evenly over the video,
    or over the step `only` (first frame, one past the last)."""
    first, end = (0, n_frames) if only is None else only
    return [first + int((k + 0.5) * (end - first) / SHEET_TILES)
            for k in range(SHEET_TILES)]


def _write_sheet(rec, locations, points, looked, path, only=None,
                 extra=None):
    """`extra(picture, frame number)`, if given, draws more on each tile
    first (a body run's skeleton)."""
    wanted = sheet_frames(len(locations), only)
    pictures = read_frames(rec.video_path, wanted)
    tiles = []
    for n in wanted:
        if extra is not None:
            extra(pictures[n], n)
        frame = draw(pictures[n], locations[n], points[n], looked[n])
        cv2.putText(frame, f"frame {n}   {rec.frame_times[n]:.1f} s",
                    (16, 44), cv2.FONT_HERSHEY_SIMPLEX, 1.2,
                    (255, 255, 255), 3, cv2.LINE_AA)
        tiles.append(cv2.resize(frame, (640, int(640 * frame.shape[0]
                                                 / frame.shape[1]))))
    rows = [np.hstack(tiles[i:i + 4]) for i in range(0, SHEET_TILES, 4)]
    cv2.imwrite(path, np.vstack(rows))


def _write_video(rec, locations, points, looked, path, progress=None):
    cap = cv2.VideoCapture(rec.video_path)
    total = len(locations)
    fps = (total - 1) / max(float(rec.frame_times[-1]), 1e-9)
    writer = None
    try:
        for n in range(total):
            ok, frame = cap.read()
            if not ok:
                break
            if writer is None:
                h, w = frame.shape[:2]
                shrink = min(1.0, VIDEO_MAX_WIDTH / w)
                size = (int(w * shrink), int(h * shrink))
                writer = cv2.VideoWriter(
                    path, cv2.VideoWriter_fourcc(*"mp4v"), fps, size)
            drawn = draw(frame, locations[n], points[n], looked[n])
            writer.write(drawn if shrink == 1.0 else cv2.resize(
                drawn, size, interpolation=cv2.INTER_AREA))
            if n % 30 == 0:
                speedlog.frames(n, total)
                if progress is not None:
                    progress(n, total)
    finally:
        cap.release()
        if writer is not None:
            writer.release()
