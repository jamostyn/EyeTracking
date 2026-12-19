"""
A finished run, read back from its output folder for the viewer: where
every item was in every frame, where the gaze was, the looks, and the
per-item totals. No window code here.

Everything comes from the files pipeline.py wrote (item_positions.csv,
gaze_items.csv, looks.csv) plus the recording itself for the video and
the frame times, so a run made last week opens the same as one made now.
"""

import bisect
import collections
import csv
import os

import numpy as np

from gaze_items import calibrate, looks, pipeline, recording

OUTPUT_NAME = "gaze_items_output"
NEEDED = ("item_positions.csv", "gaze_items.csv", "looks.csv")


class ResultsError(ValueError):
    pass


class Results:
    def __init__(self, rec, out_dir, names, locations, points, looked,
                 look_list):
        self.rec = rec
        self.out_dir = out_dir
        self.names = names
        self.locations = locations        # per frame: {name: Location|None}
        self.points = points              # per frame: gaze (x, y) or None
        self.looked = looked              # per frame: item looked at or None
        self.looks = look_list            # looks.Look, in time order
        self.item_rows = pipeline.item_rows(names, locations, look_list)
        self._starts = [l.start for l in look_list]
        self.screen = None                # screen mode: a ScreenView
        self.body = None                  # body mode (dev): a BodyView
        # Per frame: the glasses' own gaze (x, y) or None, when the run
        # corrected the gaze (calibrate.py); None when it did not.
        self.raw_points = None

    @property
    def n_frames(self) -> int:
        return len(self.locations)

    def look_at(self, seconds):
        """The index of the look going on at `seconds`, or None."""
        i = bisect.bisect_right(self._starts, seconds) - 1
        if i >= 0 and self.looks[i].start <= seconds <= self.looks[i].end:
            return i
        return None

    def step_look(self, seconds, delta, slack=0.1):
        """The index of the look to go to from `seconds`: forwards
        (`delta` 1), the next to start; backwards (-1), the start of the
        one going on -- or, within `slack` seconds of its start, the one
        before it, so pressing Back twice goes back two. None at the
        ends."""
        if delta > 0:
            i = bisect.bisect_right(self._starts, seconds + 1e-6)
            return i if i < len(self.looks) else None
        i = bisect.bisect_right(self._starts, seconds + 1e-6) - 1
        if i >= 0 and seconds - self._starts[i] <= slack:
            i -= 1
        return i if i >= 0 else None

    def in_view(self, frame) -> list:
        """(name, how it was found) for the items found in a frame."""
        return [(name, loc.method)
                for name, loc in self.locations[frame].items()
                if loc is not None]

    def timeline(self) -> dict:
        """{item: [(start, end), ...]} of its looks, every item present."""
        out = {name: [] for name in self.names}
        for look in self.looks:
            out.setdefault(look.item, []).append((look.start, look.end))
        return out


def folder_for(recording_path, out_dir=None) -> str:
    return out_dir or os.path.join(recording_path, OUTPUT_NAME)


def exists(recording_path, out_dir=None) -> bool:
    folder = folder_for(recording_path, out_dir)
    return all(os.path.exists(os.path.join(folder, n)) for n in NEEDED)


def _rows(folder, name):
    try:
        with open(os.path.join(folder, name), newline="",
                  encoding="utf-8") as f:
            return list(csv.DictReader(f))
    except OSError as e:
        raise ResultsError(
            f"No results to show: {name} is missing from {folder}. Run "
            "Track on this recording first.") from e


class RawGaze:
    """The glasses' own gaze per frame, gathered from the rows of a
    results file as they are read (gaze_items.csv or screen mode's):
    the mean of each frame's samples taken with the glasses on."""

    def __init__(self):
        self._sums = collections.defaultdict(lambda: [0.0, 0.0, 0])

    def add(self, frame, row) -> None:
        x, y = (row.get(name) for name in calibrate.RAW_COLUMNS)
        if x and y:
            total = self._sums[frame]
            total[0] += float(x)
            total[1] += float(y)
            total[2] += 1

    def points(self, n_frames):
        """Per frame (x, y) or None; None when the file had no raw gaze
        at all (a run that corrected nothing)."""
        if not self._sums:
            return None
        out = [None] * n_frames
        for frame, (x, y, n) in self._sums.items():
            out[frame] = (x / n, y / n)
        return out


def load(recording_path, out_dir=None) -> Results:
    """Raises ResultsError (no run yet, or its files do not fit the
    recording) or recording.RecordingError."""
    rec = recording.load(recording_path)
    folder = folder_for(recording_path, out_dir)
    n_frames = len(rec.frame_times)
    # Runs made before outlines were held to the picture have corners
    # off its edge, which cannot be reached: cut them as a run now would.
    size = pipeline.video_size(rec.video_path)
    try:
        names, locations = pipeline.positions_from_rows(
            _rows(folder, "item_positions.csv"), n_frames, size)

        sums = collections.defaultdict(lambda: [0.0, 0.0, 0])
        on = collections.defaultdict(collections.Counter)
        raw = RawGaze()
        for row in _rows(folder, "gaze_items.csv"):
            if row["worn"] != "1":
                continue
            frame = int(row["frame"])
            raw.add(frame, row)
            total = sums[frame]
            total[0] += float(row["gaze_x"])
            total[1] += float(row["gaze_y"])
            total[2] += 1
            on[frame][row["item"]] += 1
        points, looked = [None] * n_frames, [None] * n_frames
        for frame, (x, y, n) in sums.items():
            points[frame] = (x / n, y / n)
            looked[frame] = on[frame].most_common(1)[0][0] or None

        look_list = [
            looks.Look(row["item"], float(row["start_s"]),
                       float(row["end_s"]), int(row["samples"]),
                       {row["found_by"]: int(row["samples"])}
                       if row["found_by"] else {})
            for row in _rows(folder, "looks.csv")]
        raw_points = raw.points(n_frames)
    except (KeyError, ValueError, IndexError) as e:
        raise ResultsError(
            f"The results in {folder} do not fit this recording ({e!r}). "
            "Run Track again.") from e
    loaded = Results(rec, folder, names, locations, points, looked,
                     look_list)
    loaded.raw_points = raw_points
    return loaded
