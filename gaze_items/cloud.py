"""
What Pupil Cloud says about a recording, read from the csv files it
exports, to set beside what this program found. No window code.

Put the files Pupil Cloud gives (any of them, under any names, in
sub-folders or not) in a folder called `pupil_cloud` inside the
recording's folder. They are told apart by their columns:

  gaze            "timestamp [ns]", "gaze x [px]", "gaze y [px]": where
                  Pupil Cloud puts the gaze in the scene video, 200 a
                  second (its own working-out from the eye videos)
  AOI fixations   "aoi label", "fixation id": the fixations that landed
                  on an area of interest drawn in Pupil Cloud
  fixations       "fixation id", "start timestamp [ns]", "end timestamp
                  [ns]": when each fixation was. Not needed when the
                  recording holds the glasses' own list ("fixations
                  ps1.raw"): Pupil Cloud numbers the same fixations in
                  the same order, from 1 (checked on one recording: see
                  README)

A file may hold several recordings; only the rows whose "recording id"
is this recording's are used, and `Cloud.notes` says when a file had
none.

Which of Pupil Cloud's areas is which of this program's items is kept in
`pupil_cloud/aoi_pairs.json` ({"Laptop": "laptop"}); to begin with, the
ones with the same name (capitals aside) are paired.
"""

import collections
import csv
import json
import os

import numpy as np

from gaze_items import export, recording

FOLDER = "pupil_cloud"
PAIRS_NAME = "aoi_pairs.json"
GAZE_COLUMNS = (recording.STAMP_COLUMN, "gaze x [px]", "gaze y [px]")
AOI_COLUMNS = ("aoi label", "fixation id")
FIXATION_COLUMNS = ("fixation id", recording.START_COLUMN,
                    recording.END_COLUMN)
NONE = "none"               # in a comparison: on no area, on no item
NEAR_NS = 3_000_000         # samples this near in time are the same one


class CloudError(ValueError):
    pass


class Cloud:
    """One recording's rows of the Pupil Cloud files."""

    def __init__(self):
        self.gaze_ns = None     # (n,) the samples' timestamps, in order
        self.gaze_xy = None     # (n, 2) scene pixels
        self.aoi = {}           # fixation id -> the labels it landed on
        self.spans = {}         # fixation id -> (start ns, end ns)
        self.notes = []         # what a person should know

    @property
    def has_gaze(self) -> bool:
        return self.gaze_ns is not None and len(self.gaze_ns) > 0

    @property
    def has_aoi(self) -> bool:
        return bool(self.aoi)

    def labels(self) -> list:
        """The areas' names, in the order first met."""
        return list(dict.fromkeys(
            label for labels in self.aoi.values() for label in labels))


def folder(recording_path) -> str:
    return os.path.join(recording_path, FOLDER)


def files(recording_path) -> list:
    """The csv files in the recording's pupil_cloud folder, sub-folders
    included."""
    found = []
    for root, _dirs, names in os.walk(folder(recording_path)):
        found += [os.path.join(root, n) for n in sorted(names)
                  if n.lower().endswith(".csv")]
    return found


def _kind(header):
    """Which of the three files a header is, or None."""
    for kind, columns in (("gaze", GAZE_COLUMNS), ("aoi", AOI_COLUMNS),
                          ("fixations", FIXATION_COLUMNS)):
        if all(c in header for c in columns):
            return kind
    return None


def kinds(recording_path) -> set:
    """Which of "gaze", "aoi" and "fixations" the folder holds a file
    for, by the files' first lines only (quick; says nothing of whether
    this recording is in them)."""
    found = set()
    for path in files(recording_path):
        try:
            with open(path, newline="", encoding="utf-8-sig") as f:
                found.add(_kind(next(csv.reader(f), [])))
        except (OSError, UnicodeError):
            continue
    return found - {None}


_cache = {}     # (path, size, modified) -> a file's rows, by recording


def _rows(path) -> tuple:
    """(kind, {recording id: the file's rows for it}); the rows are the
    wanted columns only, as text. Kept until the file changes: the gaze
    file of one recording is 500,000 lines."""
    stat = os.stat(path)
    key = (path, stat.st_size, stat.st_mtime_ns)
    if key not in _cache:
        with open(path, newline="", encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            header = next(reader, [])
            kind = _kind(header)
            by_recording = collections.defaultdict(list)
            if kind is not None:
                columns = {"gaze": GAZE_COLUMNS, "aoi": AOI_COLUMNS,
                           "fixations": FIXATION_COLUMNS}[kind]
                at = [header.index(c) for c in columns]
                who = (header.index(recording.ID_COLUMN)
                       if recording.ID_COLUMN in header else None)
                for row in reader:
                    if len(row) <= max(at):
                        continue                    # a short line
                    by_recording[row[who] if who is not None else ""].append(
                        [row[i] for i in at])
        for old in [k for k in _cache if k[0] == path]:
            del _cache[old]
        _cache[key] = (kind, dict(by_recording))
    return _cache[key]


def load(rec):
    """What the recording's pupil_cloud folder says about it, or None
    when there is no such folder or nothing in it is one of Pupil
    Cloud's files. Raises CloudError when a file cannot be read."""
    cloud, found = Cloud(), False
    for path in files(rec.path):
        name = os.path.relpath(path, folder(rec.path))
        try:
            kind, by_recording = _rows(path)
            if kind is None:
                continue
            found = True
            # A file with no "recording id" column is taken as this one's.
            rows = by_recording.get(rec.recording_id,
                                    by_recording.get("", []))
            if not rows:
                others = len(by_recording)
                cloud.notes.append(
                    f"{name} has nothing for this recording (it holds "
                    f"{others} other recording{'s' if others != 1 else ''}).")
                continue
            if kind == "gaze":
                stamps = np.array([int(r[0]) for r in rows], np.int64)
                xy = np.array([[float(r[1] or "nan"), float(r[2] or "nan")]
                               for r in rows])
                order = np.argsort(stamps, kind="stable")
                cloud.gaze_ns, cloud.gaze_xy = stamps[order], xy[order]
            elif kind == "aoi":
                for label, number in rows:
                    here = cloud.aoi.setdefault(int(number), [])
                    if label not in here:
                        here.append(label)
            else:
                for number, start, end in rows:
                    cloud.spans[int(number)] = (int(start), int(end))
        except (OSError, UnicodeError, ValueError, IndexError) as e:
            raise CloudError(
                f"The Pupil Cloud file {name} cannot be read: {e!r}.") from e
    return cloud if found else None


# --- frame by frame ----------------------------------------------------------
def frame_points(rec, cloud) -> list:
    """For each video frame, where Pupil Cloud puts the gaze: the mean
    of its samples taken during that frame, or None."""
    points = [None] * len(rec.frame_times)
    if not cloud.has_gaze:
        return points
    seconds = (cloud.gaze_ns - rec.zero_ns) / 1e9
    good = ~np.isnan(cloud.gaze_xy).any(axis=1)
    # A sample from before the first frame or after the last belongs to
    # no frame.
    good &= (seconds >= rec.frame_times[0] - 0.5) \
        & (seconds <= rec.frame_times[-1] + 0.5)
    frames = rec.frame_at(seconds[good])
    sums = np.zeros((len(points), 2))
    counts = np.zeros(len(points))
    np.add.at(sums, frames, cloud.gaze_xy[good])
    np.add.at(counts, frames, 1)
    for frame in np.flatnonzero(counts):
        points[frame] = tuple(sums[frame] / counts[frame])
    return points


def fixation_seconds(rec, cloud) -> dict:
    """{fixation id: (start, end)} in seconds from the first frame, for
    the fixations Pupil Cloud put on an area: from its own fixations
    file when the folder has one, else from the glasses' own list, which
    it numbers from 1. Raises recording.RecordingError when there is
    neither."""
    if cloud.spans:
        return {n: ((start - rec.zero_ns) / 1e9, (end - rec.zero_ns) / 1e9)
                for n, (start, end) in cloud.spans.items() if n in cloud.aoi}
    own = recording.fixations(rec)
    return {n: (own[n - 1].start, own[n - 1].end)
            for n in cloud.aoi if 1 <= n <= len(own)}


def timeline(rec, cloud) -> dict:
    """{area: [(start, end), ...]} in seconds: its fixations, in order."""
    out = {label: [] for label in cloud.labels()}
    for number, span in sorted(fixation_seconds(rec, cloud).items(),
                               key=lambda item: item[1]):
        for label in cloud.aoi[number]:
            out[label].append(span)
    return out


def frame_areas(rec, cloud) -> list:
    """For each video frame, the areas Pupil Cloud says the eye is
    resting on (a tuple of names; empty between its fixations and off
    every area)."""
    out = [()] * len(rec.frame_times)
    for label, spans in timeline(rec, cloud).items():
        for start, end in spans:
            first, last = (int(f) for f in rec.frame_at([start, end]))
            for frame in range(first, last + 1):
                if label not in out[frame]:
                    out[frame] = out[frame] + (label,)
    return out


# --- which area is which item ------------------------------------------------
def default_pairs(labels, names) -> dict:
    """{area: item} for the areas whose name is an item's, capitals and
    outer spaces aside."""
    by_name = {name.strip().lower(): name for name in names}
    return {label: by_name[label.strip().lower()] for label in labels
            if label.strip().lower() in by_name}


def load_pairs(recording_path, labels, names) -> dict:
    """The pairs kept for the recording, for the areas and items there
    are now; the same-name pairs for any area nothing was kept for."""
    pairs = default_pairs(labels, names)
    try:
        with open(os.path.join(folder(recording_path), PAIRS_NAME),
                  encoding="utf-8") as f:
            kept = json.load(f)
        for label, name in kept.items():
            if label in labels:
                if name in names:
                    pairs[label] = name
                else:               # paired with nothing, or an item gone
                    pairs.pop(label, None)
    except (OSError, ValueError, AttributeError):
        pass
    return pairs


def save_pairs(recording_path, labels, pairs) -> None:
    """Keep the pairs; an area paired with nothing is kept as such, so
    it is not paired by name again."""
    with open(os.path.join(folder(recording_path), PAIRS_NAME), "w",
              encoding="utf-8") as f:
        json.dump({label: pairs.get(label) for label in labels}, f, indent=1)


# --- the comparison ------------------------------------------------------------
# One fixation in both: what this program's run says it was on, the
# areas Pupil Cloud put it on, and the items those are paired with.
Row = collections.namedtuple(
    "Row", "fixation start end item areas paired same")

Comparison = collections.namedtuple(
    "Comparison", "rows table seconds gaze notes")


def gaze_gap(rec, cloud):
    """How far Pupil Cloud's gaze is from the recording's own, sample
    for sample (each of the recording's samples against Pupil Cloud's
    nearest in time, within 3 ms): (samples matched, of how many, the
    median distance in pixels, the distance 95 in 100 are within). None
    without both."""
    if not cloud.has_gaze or rec.gaze_ns is None or not len(rec.gaze_ns):
        return None
    own = np.asarray(rec.gaze_ns, np.int64)
    at = np.clip(np.searchsorted(cloud.gaze_ns, own), 1,
                 len(cloud.gaze_ns) - 1)
    nearer = np.where(np.abs(cloud.gaze_ns[at - 1] - own)
                      <= np.abs(cloud.gaze_ns[at] - own), at - 1, at)
    theirs = cloud.gaze_xy[nearer]
    ours = rec.raw_gaze_xy if rec.raw_gaze_xy is not None else rec.gaze_xy
    matched = (np.abs(cloud.gaze_ns[nearer] - own) <= NEAR_NS) \
        & ~np.isnan(theirs).any(axis=1) & np.asarray(rec.worn, bool)
    if not matched.any():
        return 0, len(own), None, None
    apart = np.linalg.norm(theirs[matched] - np.asarray(ours)[matched],
                           axis=1)
    return (int(matched.sum()), len(own), float(np.median(apart)),
            float(np.percentile(apart, 95)))


def compare(rec, out_dir, cloud, pairs, first=None, last=None) -> Comparison:
    """Every fixation of the run in `out_dir` beside Pupil Cloud's
    answer for it. `first`, `last`: only fixations wholly inside these
    seconds. Raises export.ExportError or recording.RecordingError when
    the run or the fixations are not there."""
    header, table = export.fixation_table(rec, out_dir)
    if "item" not in header:
        raise export.ExportError(
            "Pupil Cloud's areas can be set beside items only: this is a "
            "screen run.")
    rows = []
    counts, seconds = collections.Counter(), collections.Counter()
    for line in table:
        row = dict(zip(header, line))
        number = int(row["fixation"])
        start, end = float(row["start_s"]), float(row["end_s"])
        if (first is not None and start < first) or \
                (last is not None and end > last):
            continue
        # The same number is the same fixation (see the top of the file).
        areas = tuple(cloud.aoi.get(number, ()))
        paired = tuple(dict.fromkeys(pairs[a] for a in areas if a in pairs))
        item = row["item"]
        same = (item in paired) if item else not paired
        rows.append(Row(number, start, end, item, areas, paired, same))
        theirs = (" + ".join(paired) if paired else
                  "(" + " + ".join(areas) + ")" if areas else NONE)
        counts[(theirs, item or NONE)] += 1
        seconds[(theirs, item or NONE)] += end - start
    return Comparison(rows, counts, seconds, gaze_gap(rec, cloud),
                      list(cloud.notes))


def report(comparison, pairs) -> str:
    """The comparison in words and a small table."""
    rows = comparison.rows
    lines = []
    if rows:
        same = sum(r.same for r in rows)
        lines.append(f"Fixations compared: {len(rows)}. The same answer "
                     f"from both: {same} ({100 * same / len(rows):.0f}%).")
        lines.append("")
        lines.append(f"{'Pupil Cloud':24s} {'This program':24s} "
                     f"{'fixations':>9s} {'seconds':>9s}")
        for (theirs, ours), count in sorted(comparison.table.items()):
            lines.append(f"{theirs[:24]:24s} {ours[:24]:24s} {count:9d} "
                         f"{comparison.seconds[(theirs, ours)]:9.1f}")
        lines.append("")
        lines.append("Paired: " + (", ".join(
            f"{area} = {item}" for area, item in pairs.items())
            or "nothing") + ". An area in brackets is paired with no item.")
    else:
        lines.append("No fixations to compare.")
    if comparison.gaze is not None:
        matched, total, median, most = comparison.gaze
        lines.append("")
        lines.append(
            f"Gaze position: no sample of Pupil Cloud's is within 3 ms of "
            "one of the recording's." if not matched else
            f"Gaze position: {matched} of the recording's {total} samples "
            f"have one of Pupil Cloud's within 3 ms. Pupil Cloud's is "
            f"{median:.1f} pixels away at the middle, within {most:.1f} "
            "for 95 in 100.")
    lines += [""] * bool(comparison.notes) + comparison.notes
    return "\n".join(lines)


def write(comparison, path) -> int:
    """The comparison, one row per fixation, as a csv file; the number
    of rows. Raises CloudError when it cannot be written."""
    try:
        with open(path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["fixation", "start_s", "end_s", "item",
                             "pupil_cloud_aoi", "paired_item", "same"])
            for r in comparison.rows:
                writer.writerow([r.fixation, f"{r.start:.4f}", f"{r.end:.4f}",
                                 r.item, " + ".join(r.areas),
                                 " + ".join(r.paired), int(r.same)])
    except OSError as e:
        raise CloudError(f"Could not write {path}: {e}") from e
    return len(comparison.rows)
