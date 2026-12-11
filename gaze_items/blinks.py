"""
Blinks, beside this program's results.

The blinks are the glasses' own: the Companion app works them out from
how far the eyelids are open and writes them with the recording
(recording.blinks). This program does not detect blinks itself; it reads
that list, and

  - writes it as blinks.csv in the results folder, one row per blink,
    under the column names Pupil's own exports use ("recording id",
    "blink id", "start timestamp [ns]", "end timestamp [ns]",
    "duration [ms]"), with the start and end in seconds as well;
  - gives every gaze sample taken during a blink that blink's number, in
    a "blink id" column of the per-sample file (empty outside blinks),
    so samples in a blink can be set aside;
  - says how many there were in summary.txt.

A recording without a blink list (an older app, or eye state switched
off on the phone) gets none of the three, and summary.txt says so.

Checked on real recordings, 3 Dec 2026 (see the README): every listed
blink looked at in the eye video shows the eyes closing, and the deepest
dips of the eyelids that are not listed are not blinks.
"""

import collections
import csv
import os

import numpy as np

from gaze_items import recording

FILE_NAME = "blinks.csv"
ID_COLUMN = "blink id"                  # as Pupil's exports call it
DURATION_COLUMN = "duration [ms]"

Found = collections.namedtuple("Found", "blinks problem")
Found.__doc__ = """blinks: [recording.Blink] in time order, or None when
the recording gives no list. problem: why not, when its file is there
but cannot be read ("" otherwise)."""


def read(rec) -> Found:
    """The recording's blinks. A blink file that cannot be read is not
    an error here: tracking goes on without blinks, and says so."""
    try:
        found = recording.blinks(rec)
    except recording.RecordingError as e:
        return Found(None, str(e))
    if found is not None:
        found = sorted(found, key=lambda b: b.start_ns)
    return Found(found, "")


def ids(blinks, sample_ns) -> np.ndarray:
    """For each timestamp, the number of the blink it falls in (1 for
    the first; the start and end count as in), 0 for none."""
    stamps = np.asarray(sample_ns, dtype=np.int64)
    out = np.zeros(len(stamps), dtype=np.int64)
    if not blinks or not len(stamps):
        return out
    starts = np.array([b.start_ns for b in blinks], dtype=np.int64)
    ends = np.array([b.end_ns for b in blinks], dtype=np.int64)
    last = np.searchsorted(starts, stamps, side="right") - 1
    inside = (last >= 0) & (stamps <= ends[np.maximum(last, 0)])
    out[inside] = last[inside] + 1
    return out


def columns(found) -> list:
    """The extra column of a per-sample file: none without a list."""
    return [ID_COLUMN] if found.blinks is not None else []


def sample_cells(found, rec) -> list:
    """Per gaze sample, the cells for `columns`: the blink's number, or
    an empty cell outside blinks."""
    if found.blinks is None:
        return [[] for _ in rec.gaze_times]
    stamps = [rec.sample_ns(i) for i in range(len(rec.gaze_times))]
    return [[int(n) if n else ""] for n in ids(found.blinks, stamps)]


def write(out_dir, rec, found):
    """Write blinks.csv; returns its path, or None without a list (a
    blinks.csv left by an earlier run is then removed)."""
    path = os.path.join(out_dir, FILE_NAME)
    if found.blinks is None:
        if os.path.exists(path):
            os.remove(path)
        return None
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow([recording.ID_COLUMN, ID_COLUMN,
                         recording.START_COLUMN, recording.END_COLUMN,
                         DURATION_COLUMN, "start_s", "end_s"])
        for n, blink in enumerate(found.blinks, start=1):
            writer.writerow([
                rec.recording_id, n, blink.start_ns, blink.end_ns,
                f"{(blink.end_ns - blink.start_ns) / 1e6:.0f}",
                f"{blink.start:.4f}", f"{blink.end:.4f}"])
    return path


def describe(found, seconds) -> str:
    """One line for summary.txt; `seconds` is the video's length."""
    if found.problem:
        return "Blinks: not used. " + found.problem
    if found.blinks is None:
        return ("Blinks: this recording has no blink list (the Companion "
                "app writes one when eye state is on).")
    count = len(found.blinks)
    if not count:
        return "Blinks: none, by the glasses' own blink detector."
    rate = f", {60 * count / seconds:.1f} a minute" if seconds > 0 else ""
    return (f"Blinks: {count}{rate}, by the glasses' own blink detector; "
            f"listed in {FILE_NAME}.")


def at(blinks, seconds):
    """The index of the blink going on at `seconds`, or None."""
    for n, blink in enumerate(blinks or ()):
        if blink.start <= seconds <= blink.end:
            return n
    return None
