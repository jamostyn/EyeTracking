"""
The gaze of a finished run, written as one csv file in the form asked
for. No window code.

  fixations   one row per fixation, in order: when it started and ended,
              how long it lasted, where the eye rested, and what it was
              on. The fixations are the glasses' own (recording.py); what
              each was ON comes from this run.
  samples     one row per gaze sample (200 a second): its time, its
              position in the video, what it was on, and the number of
              the blink it was taken in (when the run has that column).
  looks       (objects only) one row per look at an item, in order. A
              look is an unbroken stretch of gaze on one item; it may
              hold several fixations.

"What it was on" is the item (objects) or the position on the screen in
the screen's own pixels (screen with markers). Positions are as the run
used them: if a fixation screen corrected the gaze, they are corrected.

Every row carries the recording's id and its timestamp on the
recording's own clock, in the columns Pupil's exports use ("recording
id", "timestamp [ns]"; "start timestamp [ns]" and "end timestamp [ns]"
for a fixation or a look), so the file can be matched to Pupil's row for
row. Times in seconds from the video's first frame are there as well.

Everything is read from the run's own files (gaze_items.csv or
screen_gaze.csv, looks.csv), so an export always agrees with what the
viewer shows.
"""

import collections
import csv
import os

import numpy as np

from gaze_items import blinks, calibrate, recording

FIXATIONS, SAMPLES, LOOKS = "fixations", "samples", "looks"
# (key, what the choice is called, one line saying what it holds)
FORMATS = (
    (FIXATIONS, "Fixations, in order",
     "One row per fixation: start, end, how long, where, and what it "
     "was on."),
    (SAMPLES, "Gaze position at every timestamp",
     "One row per gaze sample (200 a second): time, position, and what "
     "it was on."),
    (LOOKS, "Looks at items, in order",
     "One row per look at an item: which item, start, end, how long. "
     "Objects only."),
)
OBJECT_FILE, SCREEN_FILE, LOOKS_FILE = (
    "gaze_items.csv", "screen_gaze.csv", "looks.csv")


class ExportError(ValueError):
    pass


def formats(folder) -> list:
    """The FORMATS a results folder can give."""
    return [f for f in FORMATS
            if f[0] != LOOKS or os.path.exists(os.path.join(folder,
                                                            LOOKS_FILE))]


def default_name(rec_path, kind) -> str:
    return f"{os.path.basename(os.path.normpath(rec_path))}_{kind}.csv"


def _read(folder, name) -> list:
    try:
        with open(os.path.join(folder, name), newline="",
                  encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except OSError as e:
        raise ExportError(
            f"Nothing to export: {name} is not in {folder}. Run Track on "
            "this recording first.") from e


def _samples(folder) -> tuple:
    """(rows of the run's per-sample file, True for a screen run)."""
    on_screen = os.path.exists(os.path.join(folder, SCREEN_FILE))
    return _read(folder, SCREEN_FILE if on_screen else OBJECT_FILE), on_screen


def sample_table(rec, folder) -> tuple:
    """(header, rows) with one row per gaze sample."""
    rows, on_screen = _samples(folder)
    if len(rows) != len(rec.gaze_times):
        raise ExportError(
            f"The results in {folder} hold {len(rows)} samples and the "
            f"recording {len(rec.gaze_times)}. Run Track again.")
    extra = (["screen_x", "screen_y", "on_screen"] if on_screen
             else ["item"])
    # A run whose gaze was corrected also holds the glasses' own, and a
    # run on a recording that lists blinks says which blink a sample is in.
    extra += [c for c in (blinks.ID_COLUMN, *calibrate.RAW_COLUMNS)
              if rows and c in rows[0]]
    header = [recording.ID_COLUMN, recording.STAMP_COLUMN, "time_s", "frame",
              "gaze_x", "gaze_y", "worn", *extra]
    return header, [[rec.recording_id, rec.sample_ns(i), r["time_s"],
                     r["frame"], r["gaze_x"], r["gaze_y"], r["worn"],
                     *(r[c] for c in extra)]
                    for i, r in enumerate(rows)]


def fixation_table(rec, folder) -> tuple:
    """(header, rows) with one row per fixation. Its position is the mean
    of this run's samples during it (so it is corrected if they are); what
    it was on is what most of those samples were on -- for a screen, the
    middle (median) position on the screen."""
    rows, on_screen = _samples(folder)
    times = np.array([float(r["time_s"]) for r in rows])
    worn = np.array([r["worn"] == "1" for r in rows])
    xy = np.array([[float(r["gaze_x"]), float(r["gaze_y"])] for r in rows])
    extra = (["screen_x", "screen_y", "on_screen"] if on_screen
             else ["item"])
    header = [recording.ID_COLUMN, "fixation", recording.START_COLUMN,
              recording.END_COLUMN, "start_s", "end_s", "duration_s",
              "gaze_x", "gaze_y", *extra]
    out = []
    for n, fix in enumerate(recording.fixations(rec), start=1):
        first = int(np.searchsorted(times, fix.start - 1e-6, side="left"))
        last = int(np.searchsorted(times, fix.end + 1e-6, side="right"))
        inside = [i for i in range(first, last) if worn[i]]
        x, y = (xy[inside].mean(axis=0) if inside else (fix.x, fix.y))
        if not on_screen:
            names = collections.Counter(rows[i]["item"] for i in inside)
            what = [names.most_common(1)[0][0] if names else ""]
        else:
            placed = [(float(rows[i]["screen_x"]), float(rows[i]["screen_y"]))
                      for i in inside if rows[i]["screen_x"] != ""]
            on = sum(rows[i]["on_screen"] == "1" for i in inside)
            what = (["", "", 0] if not placed else
                    [f"{np.median([p[0] for p in placed]):.1f}",
                     f"{np.median([p[1] for p in placed]):.1f}",
                     int(2 * on > len(inside))])
        out.append([rec.recording_id, n, fix.start_ns, fix.end_ns,
                    f"{fix.start:.4f}", f"{fix.end:.4f}",
                    f"{fix.end - fix.start:.4f}", f"{x:.1f}", f"{y:.1f}",
                    *what])
    return header, out


def look_table(rec, folder) -> tuple:
    if not os.path.exists(os.path.join(folder, LOOKS_FILE)):
        raise ExportError(
            "Looks at items are for the Objects mode. A screen run has "
            "positions on the screen instead: export the fixations or the "
            "samples.")
    header = [recording.ID_COLUMN, "look", recording.START_COLUMN,
              recording.END_COLUMN, "item", "start_s", "end_s", "duration_s"]
    out = []
    for n, r in enumerate(_read(folder, LOOKS_FILE), start=1):
        # A run made before the looks file carried timestamps: the
        # seconds are to the millisecond there, so these are too.
        start = r.get(recording.START_COLUMN) or rec.ns_at(r["start_s"])
        end = r.get(recording.END_COLUMN) or rec.ns_at(r["end_s"])
        out.append([rec.recording_id, n, start, end, r["item"],
                    r["start_s"], r["end_s"], r["duration_s"]])
    return header, out


def write(recording_path, folder, kind, out_path) -> int:
    """Write the export `kind` of the run in `folder` to `out_path`;
    returns the number of rows. Raises ExportError or
    recording.RecordingError with a message a person can act on."""
    if kind not in (FIXATIONS, SAMPLES, LOOKS):
        raise ExportError(f"\"{kind}\" is not an export. Choose one of: "
                          + ", ".join(f[0] for f in FORMATS) + ".")
    rec = recording.load(recording_path)
    if kind == LOOKS:
        header, rows = look_table(rec, folder)
    elif kind == FIXATIONS:
        header, rows = fixation_table(rec, folder)
    else:
        header, rows = sample_table(rec, folder)
    try:
        with open(out_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(header)
            writer.writerows(rows)
    except OSError as e:
        raise ExportError(f"Could not write {out_path}: {e}") from e
    return len(rows)
