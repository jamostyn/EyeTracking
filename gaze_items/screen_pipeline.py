"""
Screen mode, one recording start to finish: find the screen by its
markers in every frame, turn every gaze sample into a screen position,
and write the results.

How a frame's screen is placed, in order of preference:

  markers      two or more markers found and agreeing on one flat screen.
  tracked      fewer (the screen partly out of the picture, or blurred):
               the screen is followed by its look, as items are in
               objects mode (tracker.py), from a few frames where the
               markers placed it well.
  one marker   neither: a single marker's four corners. Rough -- a small
               error in them grows across the screen.
  (none)       the screen was not found; gaze in that frame has no screen
               position.

Written to the output folder (screen_output in the recording folder):
  screen_gaze.csv       one row per gaze sample: time, frame, gaze in the
                        picture, gaze ON THE SCREEN in screen pixels
                        (origin top left), whether that is on the screen,
                        how the frame's screen was placed, and the number
                        of the blink it was taken in (when the recording
                        lists blinks)
  blinks.csv            one row per blink, as the glasses found them
                        (blinks.py); not written without a blink list
  screen_positions.csv  one row per frame: how the screen was placed, how
                        many markers were found, how well they agreed, and
                        the screen's four corners in the picture
  gaze_positions_on_surface_Screen.csv
                        the same gaze in the form Neon Player exports
                        (position as a share of the box round the
                        markers), for software that reads that
  summary.txt, check_sheet.jpg, annotated.mp4 (if asked for)
Times are seconds from the video's first frame.
"""

import collections
import csv
import os

import cv2
import numpy as np

from gaze_items import (blinks, calibrate, items, looks, pipeline,
                        recording, results, screen)
from gaze_items import tracker

OUTPUT_NAME = "screen_output"
ITEM = "screen"
METHOD_MARKERS, METHOD_TRACKED = "markers", "tracked"
METHOD_ONE, METHOD_NONE = "one marker", ""
REFERENCE_VIEWS = 6          # frames the follower learns the screen from
REFERENCE_MIN_MARKERS = 4

Placed = collections.namedtuple("Placed", "to_picture method markers misfit")
NOT_PLACED = Placed(None, METHOD_NONE, 0, None)

ScreenRun = collections.namedtuple(
    "ScreenRun", "out_dir layout placed screen_xy on_screen summary")


def layout_path(recording_path) -> str:
    return os.path.join(recording_path, screen.LAYOUT_NAME)


def find_markers(rec, layout, progress=None) -> list:
    """Per frame: {marker id: corners}, for the markers in the layout."""
    finder = screen.MarkerFinder()
    cap = cv2.VideoCapture(rec.video_path)
    total, out = len(rec.frame_times), []
    try:
        for n in range(total):
            ok, frame = cap.read()
            out.append(finder.find(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY),
                                   layout.markers) if ok else {})
            if progress is not None and n % 30 == 0:
                progress(n, 2 * total)
    finally:
        cap.release()
    return out


def reference_frames(placed, count=REFERENCE_VIEWS) -> list:
    """Frames to learn the screen's look from: well placed by several
    markers, spread through the video."""
    good = [n for n, p in enumerate(placed)
            if p.method == METHOD_MARKERS
            and p.markers >= REFERENCE_MIN_MARKERS]
    if len(good) <= count:
        return good
    return [good[int(i * (len(good) - 1) / (count - 1))] for i in range(count)]


def place(rec, layout, found, lens, progress=None) -> list:
    """Every frame's Placed."""
    turn = screen.best_turn(found, layout, lens)
    placed = []
    for markers in found:
        fitted = screen.fit(markers, layout, lens, turn)
        placed.append(Placed(fitted.to_picture, METHOD_MARKERS,
                             fitted.markers, fitted.misfit)
                      if fitted else NOT_PLACED)
    missing = [n for n, p in enumerate(placed) if p.to_picture is None]
    references = reference_frames(placed)
    if missing and references:
        pictures = pipeline.read_frames(rec.video_path, references)
        views = [items.View(ITEM, n, lens.redo(cv2.perspectiveTransform(
            screen.screen_corners(layout).reshape(-1, 1, 2),
            placed[n].to_picture).reshape(-1, 2))) for n in references]
        # Gaps are scattered frames, not a run: nothing to carry from.
        follower = tracker.Tracker(
            views, pictures, tracker.DEFAULTS._replace(max_flow_frames=0))
        cap = cv2.VideoCapture(rec.video_path)
        wanted = set(missing)
        try:
            for n in range(len(placed)):
                if not cap.grab():
                    break
                if n in wanted:
                    ok, frame = cap.retrieve()
                    location = follower.update(frame)[ITEM] if ok else None
                    if location is not None:
                        placed[n] = Placed(
                            screen.from_outline(location.outline, layout,
                                                lens),
                            METHOD_TRACKED, len(found[n]), None)
                if progress is not None and n % 30 == 0:
                    progress(len(placed) + n, 2 * len(placed))
        finally:
            cap.release()
    for n, p in enumerate(placed):                 # last resort
        if p.to_picture is None and len(found[n]) == 1:
            fitted = screen.fit(found[n], layout, lens, turn, min_markers=1)
            if fitted:
                placed[n] = Placed(fitted.to_picture, METHOD_ONE, 1,
                                   fitted.misfit)
    return placed


def map_gaze(rec, layout, placed, lens) -> tuple:
    """(screen position per gaze sample, NaN where the screen was not
    placed; whether each is on the screen; each sample's frame)."""
    frames = rec.frame_at(rec.gaze_times)
    xy = np.full((len(frames), 2), np.nan, np.float32)
    by_frame = collections.defaultdict(list)
    for i, frame in enumerate(frames):
        by_frame[int(frame)].append(i)
    for frame, indices in by_frame.items():
        if placed[frame].to_picture is not None:
            xy[indices] = screen.to_screen(rec.gaze_xy[indices],
                                           placed[frame].to_picture, lens)
    known = ~np.isnan(xy[:, 0])
    on = np.zeros(len(frames), bool)
    on[known] = screen.on_screen(xy[known], layout)
    return xy, on & rec.worn, frames


def locations(layout, placed, lens) -> list:
    """Each frame's screen as an item location, for drawing and for the
    viewer: {"screen": tracker.Location or None}."""
    out = []
    for p in placed:
        if p.to_picture is None:
            out.append({ITEM: None})
            continue
        edge = screen.outline(p.to_picture, layout, lens)
        out.append({ITEM: tracker.Location(
            edge, tracker.METHOD_DIRECT if p.method == METHOD_MARKERS
            else tracker.METHOD_NEARBY, p.markers, 1.0, 1.0)})
    return out


def summary_text(rec, layout, placed, xy, on) -> str:
    total = max(len(placed), 1)
    how = collections.Counter(p.method for p in placed)
    worn = int(rec.worn.sum())
    known = int((~np.isnan(xy[:, 0]) & rec.worn).sum())
    misfits = [p.misfit for p in placed if p.misfit is not None
               and p.method == METHOD_MARKERS]
    lines = [
        f"Recording: {rec.path}",
        f"Screen: {layout.width:.0f} x {layout.height:.0f} pixels, "
        f"{len(layout.markers)} markers.  Lens calibration: "
        f"{'used' if rec.camera_matrix is not None else 'none in the recording'}.",
        f"Video: {len(placed)} frames, {float(rec.frame_times[-1]):.1f} s.",
        "",
        "How the screen was placed, by share of frames:",
        f"  by its markers        {100 * how[METHOD_MARKERS] / total:5.1f}%",
        f"  followed by its look  {100 * how[METHOD_TRACKED] / total:5.1f}%",
        f"  by one marker (rough) {100 * how[METHOD_ONE] / total:5.1f}%",
        f"  not found             {100 * how[METHOD_NONE] / total:5.1f}%",
    ]
    if misfits:
        lines.append(f"Markers agreed on one flat screen to within "
                     f"{float(np.median(misfits)):.1f} picture pixels "
                     "(median over frames).")
    lines += [
        "",
        f"Gaze: {len(xy)} samples, {worn} with the glasses on.",
        f"  with a screen position  {known} "
        f"({100 * known / max(worn, 1):.0f}%)",
        f"  on the screen           {int(on.sum())} "
        f"({100 * int(on.sum()) / max(worn, 1):.0f}%)",
    ]
    return "\n".join(lines) + "\n"


def run(recording_path, layout_file=None, out_dir=None, video=False,
        progress=None, fixation_folder=None) -> ScreenRun:
    """Place the screen, map the gaze, write the files. Raises
    recording.RecordingError or screen.LayoutError with a message a
    person can act on. If the video shows a saved fixation run, the gaze
    is corrected from it first (calibrate.py)."""
    rec = recording.load(recording_path)
    layout_file = layout_file or layout_path(rec.path)
    if not os.path.exists(layout_file):
        raise screen.LayoutError(
            "This recording has no screen layout yet. Choose the layout "
            "first: the session's Experiment_Log.csv, or a "
            "screen_layout.json.")
    layout = screen.load(layout_file)
    out_dir = out_dir or os.path.join(rec.path, OUTPUT_NAME)
    os.makedirs(out_dir, exist_ok=True)
    lens = screen.Lens(rec.camera_matrix, rec.distortion)
    correction = calibrate.for_recording(rec, fixation_folder, progress)
    calibrate.correct(rec, correction)

    found = find_markers(rec, layout, progress)
    placed = place(rec, layout, found, lens, progress)
    xy, on, frames = map_gaze(rec, layout, placed, lens)
    blink_list = blinks.read(rec)
    in_blink = blinks.sample_cells(blink_list, rec)

    def cell(value):
        return "" if np.isnan(value) else f"{value:.1f}"

    with open(os.path.join(out_dir, "screen_gaze.csv"), "w", newline="",
              encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([recording.ID_COLUMN, recording.STAMP_COLUMN,
                         "time_s", "frame", "gaze_x", "gaze_y", "worn",
                         "screen_x", "screen_y", "on_screen", "placed_by",
                         *blinks.columns(blink_list),
                         *calibrate.raw_columns(rec)])
        for i, t in enumerate(rec.gaze_times):
            writer.writerow([
                rec.recording_id, rec.sample_ns(i),
                f"{t:.4f}", int(frames[i]), f"{rec.gaze_xy[i][0]:.1f}",
                f"{rec.gaze_xy[i][1]:.1f}", int(rec.worn[i]),
                cell(xy[i][0]), cell(xy[i][1]), int(on[i]),
                placed[int(frames[i])].method, *in_blink[i],
                *calibrate.raw_cells(rec, i)])
    blinks.write(out_dir, rec, blink_list)
    with open(os.path.join(out_dir, "screen_positions.csv"), "w", newline="",
              encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([recording.ID_COLUMN, recording.STAMP_COLUMN,
                         "frame", "time_s", "placed_by", "markers",
                         "misfit_px", "corners"])
        for n, p in enumerate(placed):
            corners = "" if p.to_picture is None else pipeline.outline_text(
                lens.redo(cv2.perspectiveTransform(
                    screen.screen_corners(layout).reshape(-1, 1, 2),
                    p.to_picture).reshape(-1, 2)))
            writer.writerow([rec.recording_id, rec.frame_stamp(n), n,
                             f"{rec.frame_times[n]:.4f}", p.method,
                             p.markers,
                             "" if p.misfit is None else f"{p.misfit:.2f}",
                             corners])
    write_player_export(rec, layout, xy, on,
                        os.path.join(out_dir, PLAYER_EXPORT_NAME))
    summary = (summary_text(rec, layout, placed, xy, on) + "\n"
               + calibrate.describe(correction) + "\n"
               + blinks.describe(
                   blink_list, float(rec.frame_times[-1])
                   if len(rec.frame_times) else 0.0) + "\n")
    with open(os.path.join(out_dir, "summary.txt"), "w",
              encoding="utf-8") as f:
        f.write(summary)

    drawn = locations(layout, placed, lens)
    labels = [looks.NO_GAZE if not rec.worn[i] else (ITEM if on[i] else "")
              for i in range(len(on))]
    points, looked = pipeline._gaze_per_frame(rec, labels, frames)
    pipeline._write_sheet(rec, drawn, points, looked,
                          os.path.join(out_dir, "check_sheet.jpg"))
    if video:
        pipeline._write_video(rec, drawn, points, looked,
                              os.path.join(out_dir, "annotated.mp4"),
                              progress)
    return ScreenRun(out_dir, layout, placed, xy, on, summary)


PLAYER_EXPORT_NAME = "gaze_positions_on_surface_Screen.csv"


def write_player_export(rec, layout, xy, on, path) -> None:
    """The gaze as Neon Player's surface tracker writes it: position as a
    share of the SURFACE -- the box round the markers' black squares,
    (0, 0) its top left -- with the samples' own timestamps. Samples with
    no screen position are left out, as Neon Player leaves them out."""
    sx, sy, sw, sh = layout.surface
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([recording.ID_COLUMN, recording.STAMP_COLUMN,
                         "gaze detected on surface",
                         "gaze position on surface x [normalized]",
                         "gaze position on surface y [normalized]"])
        for i in range(len(xy)):
            if np.isnan(xy[i][0]) or not rec.worn[i]:
                continue
            x, y = (xy[i][0] - sx) / sw, (xy[i][1] - sy) / sh
            writer.writerow([rec.recording_id, rec.sample_ns(i),
                             bool(0 <= x <= 1 and 0 <= y <= 1), x, y])


# --- reading a run back, for the viewer -------------------------------------------

class ScreenView:
    """What the viewer needs beyond the picture: the layout, and where
    on the screen the gaze was in each frame."""

    def __init__(self, layout, points):
        self.layout = layout
        self.points = points          # per frame: (x, y) screen px or None


def exists(recording_path, out_dir=None) -> bool:
    folder = out_dir or os.path.join(recording_path, OUTPUT_NAME)
    return all(os.path.exists(os.path.join(folder, name))
               for name in ("screen_gaze.csv", "screen_positions.csv"))


def load(recording_path, out_dir=None) -> results.Results:
    """A screen run as the viewer's Results (one item, "screen"), with
    `.screen` (ScreenView) added. Raises results.ResultsError."""
    rec = recording.load(recording_path)
    folder = out_dir or os.path.join(recording_path, OUTPUT_NAME)
    n_frames = len(rec.frame_times)
    try:
        layout = screen.load(layout_path(rec.path))
        drawn = [{ITEM: None} for _ in range(n_frames)]
        for row in results._rows(folder, "screen_positions.csv"):
            if row["corners"]:
                drawn[int(row["frame"])] = {ITEM: tracker.Location(
                    pipeline.outline_from_text(row["corners"]),
                    tracker.METHOD_DIRECT
                    if row["placed_by"] == METHOD_MARKERS
                    else tracker.METHOD_NEARBY, int(row["markers"] or 0),
                    1.0, 1.0)}
        sums = collections.defaultdict(lambda: [0.0, 0.0, 0, 0.0, 0.0, 0, 0])
        times, labels = [], []
        raw = results.RawGaze()
        for row in results._rows(folder, "screen_gaze.csv"):
            worn = row["worn"] == "1"
            times.append(float(row["time_s"]))
            labels.append(looks.NO_GAZE if not worn
                          else (ITEM if row["on_screen"] == "1" else ""))
            if not worn:
                continue
            raw.add(int(row["frame"]), row)
            total = sums[int(row["frame"])]
            total[0] += float(row["gaze_x"])
            total[1] += float(row["gaze_y"])
            total[2] += 1
            total[6] += row["on_screen"] == "1"
            if row["screen_x"]:
                total[3] += float(row["screen_x"])
                total[4] += float(row["screen_y"])
                total[5] += 1
        raw_points = raw.points(n_frames)
    except (KeyError, ValueError, IndexError, screen.LayoutError) as e:
        raise results.ResultsError(
            f"The screen results in {folder} cannot be read ({e!r}). Run "
            "Track again.") from e
    points, looked = [None] * n_frames, [None] * n_frames
    on_screen = [None] * n_frames
    for frame, (x, y, n, sx, sy, sn, on) in sums.items():
        points[frame] = (x / n, y / n)
        looked[frame] = ITEM if on * 2 >= n else None
        if sn:
            on_screen[frame] = (sx / sn, sy / sn)
    loaded = results.Results(rec, folder, [ITEM], drawn, points, looked,
                             looks.looks(times, labels))
    loaded.screen = ScreenView(layout, on_screen)
    loaded.raw_points = raw_points
    return loaded
