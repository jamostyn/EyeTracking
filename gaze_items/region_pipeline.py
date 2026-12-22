"""
An object in a region, one recording start to finish: find the region
and the object in every frame, say where the object was in the region's
own units, and write the results (the set-up and the measuring are
region.py's).

The region and the object are items outlined once (items.json) and
followed by the item follower (`pipeline.follow`), or for a markers
region, found as screen mode finds its screen (`screen_pipeline`). The
region is followed by its FIRST whole view only: the follower keeps
that view's box carried uncut even where the region runs off the
picture (`Location.frame`), so its motion is known exactly; a region
with several views would not say which one was used. The object may
have any number of views. Frames an item is marked "not here"
(absent.py) give it no place, as in a tracking run.

The object's point is the centre of its outline as found (cut to the
picture, so an object half off the picture has the centre of the half
that shows: `object_in_view` says how much showed). It is taken to lie
on the region's surface: a tall object's centre sits above it, so on a
tilted view its place is a little off (a 2D limit).

Every frame of the video is searched, whatever the main window's Search
setting says: a skipped frame would be a missing row.

Written to region_output in the tracking instance's folder (formats:
docs/DATA_FORMATS.md):
  object_in_region.csv  one row per video frame
  run.json              what this run used: the set-up, its units, the
                        region's shape in those units, when it ran
  summary.txt
"""

import collections
import csv
import json
import os
import time

import cv2
import numpy as np

from gaze_items import (absent, items, onscreen, pipeline, recording, region,
                        screen, screen_pipeline, tracker)
from gaze_items.region import RegionError

OUTPUT_NAME = "region_output"
TABLE_NAME = "object_in_region.csv"
RUN_NAME = "run.json"
LOST = "lost"

COLUMNS = [recording.ID_COLUMN, recording.STAMP_COLUMN, "frame", "time_s",
           "region", "object", "kind", "units", "x", "y", "inside",
           "edge_distance", "region_found_by", "object_found_by",
           "object_in_view", "object_x_px", "object_y_px",
           "region_outline_px", "object_outline_px"]

# One frame: where the object was in the region's units (None when the
# region or the object was not found), how each was found, and both in
# the picture.
Row = collections.namedtuple(
    "Row", "frame time_s stamp x y inside edge region_by object_by in_view "
           "object_px region_outline object_outline")
RegionRun = collections.namedtuple(
    "RegionRun", "out_dir setup units shape rows summary when")


def _found_by(location) -> str:
    return LOST if location is None else location.method


def _views(views, setup) -> tuple:
    """(the region's first whole view or None for markers, the object's
    views), or RegionError."""
    def mine(name, what):
        found = [v for v in views if v.name == name]
        if not found:
            raise RegionError(f"No item called \"{name}\" is marked: outline "
                              f"the {what} in Objects mode first.")
        return found
    things = mine(setup.object, "object")
    if setup.kind == region.KIND_MARKERS:
        return None, things
    whole = [v for v in mine(setup.region, "region") if not v.partial]
    if not whole:
        raise RegionError(f"\"{setup.region}\" is marked only as partial: "
                          "outline the whole region once, on a frame that "
                          "shows all of it.")
    return whole[0], things


def _progress(progress, start, share, total):
    """A part of the run's progress: `share` of the bar from `start`."""
    if progress is None:
        return None
    return lambda n, t: progress(start + int(share * n / max(t, 1)), total)


def _by_markers(rec, setup, lens, progress) -> tuple:
    """(shape, Place per frame or None, how found per frame)."""
    path = screen_pipeline.layout_path(rec.path)
    if not os.path.exists(path):
        raise RegionError("No screen layout is chosen for this recording: "
                          "choose it first (Choose screen layout).")
    layout = screen.load(path)
    found = screen_pipeline.find_markers(rec, layout,
                                         _progress(progress, 0, 1000, 2000))
    placed = screen_pipeline.place(rec, layout, found, lens,
                                   _progress(progress, 0, 1000, 2000))
    if setup.width is None:
        scale, shape = (1.0, 1.0), region.rectangle(layout.width,
                                                    layout.height)
    else:
        scale = (setup.width / layout.width, setup.height / layout.height)
        shape = region.rectangle(setup.width, setup.height)
    places = [None if p.to_picture is None
              else region.markers_place(p.to_picture, layout, scale, lens)
              for p in placed]
    return shape, places, [p.method or LOST for p in placed]


def _by_follower(setup, reference, located, lens) -> tuple:
    """(shape, Place per frame or None, how found per frame) of a region
    followed by its outline."""
    box = tracker.bounding_frame(reference)
    if setup.kind == region.KIND_CORNERS:
        order = region.clockwise_from_top_left(reference)
        shape = region.rectangle(setup.width, setup.height)
    else:
        shape = reference - reference.min(axis=0)
    places, by = [], []
    for here in located:
        seen = here.get(setup.region)
        by.append(_found_by(seen))
        if seen is None or seen.frame is None:
            places.append(None)
        elif setup.kind == region.KIND_CORNERS:
            motion = cv2.getPerspectiveTransform(
                box, np.float32(seen.frame))
            places.append(region.corners_place(
                region.carry(reference[order], motion), setup.width,
                setup.height, lens))
        else:
            places.append(region.outline_place(reference, box, seen.frame))
    return shape, places, by


def positions(rec, setup, views, lens, spans=(), progress=None) -> tuple:
    """(the units' name, the region's shape in them, a Row per frame)."""
    region_view, object_views = _views(views, setup)
    total = len(rec.frame_times)
    if setup.kind == region.KIND_MARKERS:
        shape, places, region_by = _by_markers(rec, setup, lens, progress)
        _names, located = pipeline.follow(
            rec, object_views, spans=spans,
            progress=_progress(progress, 1000, 1000, 2000))
        units = region.units_name(setup)
    else:
        kept = onscreen.bound([region_view], pipeline.video_size(
            rec.video_path))
        if onscreen.changed([region_view], kept):
            # Cut to the picture, it would no longer be the region's own
            # shape: a box measured short, corners moved.
            raise RegionError(f"\"{setup.region}\" runs off the picture on "
                              "the frame it is outlined on: outline it on a "
                              "frame that shows all of it.")
        reference = np.float32(region_view.outline)
        if setup.kind == region.KIND_CORNERS and len(reference) != 4:
            raise RegionError(
                f"\"{setup.region}\" has {len(reference)} corners; a region "
                "of known size needs exactly four. Outline it again with "
                "four corners, or choose No real size.")
        _names, located = pipeline.follow(
            rec, [region_view] + list(object_views), spans=spans,
            progress=_progress(progress, 0, 2000, 2000))
        shape, places, region_by = _by_follower(setup, reference, located,
                                                lens)
        units = region.units_name(setup, region_view.frame)
    rows = []
    for n in range(total):
        thing = located[n].get(setup.object)
        place = places[n]
        x = y = inside = edge = point = None
        if thing is not None:
            point = region.centre(thing.outline)
        if point is not None and place is not None:
            x, y = place.units(point)
            inside, edge = region.where((x, y), shape)
        rows.append(Row(
            n, float(rec.frame_times[n]), rec.frame_stamp(n), x, y, inside,
            edge, region_by[n], _found_by(thing),
            None if thing is None else float(thing.in_view), point,
            None if place is None else place.outline,
            None if thing is None else thing.outline))
    return units, shape, rows


def _share(part, whole) -> str:
    return f"{part:,} of {whole:,} ({100 * part / whole:.0f}%)"


def summary_lines(rows) -> list:
    """The run's result in a few lines: the one wording for the window
    and summary.txt. Missing stays missing: with nothing placed there is
    no share inside."""
    total = len(rows)
    placed = [r for r in rows if r.x is not None]
    region_lost = sum(r.region_by == LOST for r in rows)
    object_lost = sum(r.object_by == LOST for r in rows)
    if not total:
        return ["The video has no frames."]
    if not placed:
        lines = [f"Object not placed in any of {total:,} frames."]
    else:
        inside = sum(bool(r.inside) for r in placed)
        lines = [f"Object placed in {_share(len(placed), total)} frames.",
                 f"Inside the region in {_share(inside, len(placed))} "
                 "of those."]
    lines.append(f"Region not found in {region_lost:,} frames, object not "
                 f"found in {object_lost:,} (a frame can be both).")
    return lines


def summary_text(setup, units, rows) -> str:
    size = ("" if setup.width is None
            else f" {setup.width:g} x {setup.height:g} {units}.")
    return "\n".join([
        f"Region: {setup.region or region.MARKER_REGION} ({setup.kind})."
        f"{size}",
        f"Object: {setup.object}.",
        f"Positions in: {units}.",
        *summary_lines(rows)]) + "\n"


def _cell(value, digits=2) -> str:
    if value is None:
        return ""
    if isinstance(value, (bool, np.bool_)):
        return str(int(value))
    return f"{value:.{digits}f}"


def _outline(points) -> str:
    return "" if points is None else pipeline.outline_text(points)


def _replace(path, write) -> None:
    """Write a file beside, then rename it over the old one."""
    with open(path + ".new", "w", newline="", encoding="utf-8") as f:
        write(f)
    os.replace(path + ".new", path)


def write_table(path, rec, setup, units, rows) -> None:
    def write(f):
        writer = csv.writer(f)
        writer.writerow(COLUMNS)
        for r in rows:
            writer.writerow([
                rec.recording_id, r.stamp, r.frame, f"{r.time_s:.4f}",
                setup.region or region.MARKER_REGION, setup.object,
                setup.kind, units, _cell(r.x), _cell(r.y), _cell(r.inside),
                _cell(r.edge), r.region_by, r.object_by,
                _cell(r.in_view, 3),
                "" if r.object_px is None else f"{r.object_px[0]:.1f}",
                "" if r.object_px is None else f"{r.object_px[1]:.1f}",
                _outline(r.region_outline), _outline(r.object_outline)])
    _replace(path, write)


def run(recording_path, folder=None, progress=None) -> RegionRun:
    """Find the region and the object in every frame and write where the
    object was in the region. `folder`: the tracking instance's (its
    items.json and region.json); the recording folder if not given.
    Raises RegionError, items.ItemsError, recording.RecordingError or
    screen.LayoutError with a message a person can act on."""
    rec = recording.load(recording_path)
    folder = folder or rec.path
    setup = region.load_setup(folder)
    items_file = os.path.join(folder, pipeline.ITEMS_NAME)
    if not os.path.exists(items_file):
        raise RegionError("No items are marked on this recording: outline "
                          "the region and the object in Objects mode first.")
    views = items.load(items_file)
    try:
        spans = absent.load(absent.path_beside(items_file))
    except absent.AbsentError as e:
        raise items.ItemsError(str(e)) from e
    lens = screen.Lens(rec.camera_matrix, rec.distortion)
    units, shape, rows = positions(rec, setup, views, lens, spans, progress)
    out_dir = os.path.join(folder, OUTPUT_NAME)
    summary = summary_text(setup, units, rows)
    when = time.strftime("%Y-%m-%d %H:%M")
    try:
        try:
            os.mkdir(out_dir)        # never brings back a folder gone
        except FileExistsError:
            pass
        write_table(os.path.join(out_dir, TABLE_NAME), rec, setup, units,
                    rows)
        _replace(os.path.join(out_dir, RUN_NAME), lambda f: json.dump(
            {"v": region.VERSION, "setup": setup._asdict(), "units": units,
             "shape": np.round(np.float64(shape), 3).tolist(),
             "when": when}, f, indent=1))
        _replace(os.path.join(out_dir, "summary.txt"),
                 lambda f: f.write(summary))
    except OSError as e:
        raise RegionError(f"The results could not be written: {e.strerror}."
                          " Is the folder still there, and the table not "
                          "open in another program?") from e
    return RegionRun(out_dir, setup, units, shape, rows, summary, when)


# --- reading a run back, for the window -------------------------------------------

def _number(text):
    return None if text == "" else float(text)


def load(folder) -> RegionRun:
    """The last run in a tracking instance's folder, or None if there is
    none; RegionError if it cannot be read."""
    out_dir = os.path.join(folder, OUTPUT_NAME)
    if not os.path.exists(os.path.join(out_dir, RUN_NAME)):
        return None
    try:
        with open(os.path.join(out_dir, RUN_NAME), encoding="utf-8") as f:
            about = json.load(f)
        if int(about.get("v", 1)) > region.VERSION:
            raise RegionError("These results were made by a newer version "
                              "of Gaze Items.")
        setup = region.Setup(**{k: about["setup"].get(k)
                                for k in region.Setup._fields})
        rows = []
        with open(os.path.join(out_dir, TABLE_NAME), newline="",
                  encoding="utf-8") as f:
            for row in csv.DictReader(f):
                x = _number(row["x"])
                rows.append(Row(
                    int(row["frame"]), float(row["time_s"]),
                    int(row[recording.STAMP_COLUMN]), x,
                    _number(row["y"]),
                    None if row["inside"] == "" else row["inside"] == "1",
                    _number(row["edge_distance"]), row["region_found_by"],
                    row["object_found_by"], _number(row["object_in_view"]),
                    None, None, None))
    except (OSError, ValueError, KeyError, TypeError) as e:
        if isinstance(e, RegionError):
            raise
        raise RegionError(f"The last results here cannot be read "
                          f"({type(e).__name__}). Find in every frame "
                          "again.") from e
    return RegionRun(out_dir, setup, about["units"],
                     np.float32(about["shape"]), rows,
                     summary_text(setup, about["units"], rows),
                     about.get("when", ""))
