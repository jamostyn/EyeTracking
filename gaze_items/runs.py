"""
The history of runs: for each Track, the set of views it had (the items
and their angles) and what came of it. No window code.

Adding angles is how tracking is made better, and each one costs a
little work. The history shows what each set of angles bought: "with
these, each item was found in this much of the video". When more angles
stop moving the numbers, more of them will not help.

Kept in run_history.json in the folder a run works in (the recording
folder, or a tracking instance's), one entry per run, oldest first:

  {"runs": [{"when": "2026-12-08 14:03:22",
             "items": [...],            the views, as in items.json
             "saved": ["mug"],          saved items looked for as well
             "not_here": [["mug", 120, 310]],
             "frames": 1806,
             "gaze_on_item": 0.41,      share of gaze samples on an item
             "results": [{"name": "phone", "found": 0.83,
                          "seconds": 12.4, "looks": 31,
                          "by": {"direct": 0.9, "flow": 0.1}}]}]}

A run with exactly the views, saved items and "not here" spans of the
run before it replaces that entry rather than adding one: it is the same
set, measured again.

The numbers say how much was FOUND, not how much was right: a wrong
outline counts as found. Look at the results as well.
"""

import collections
import datetime
import json
import os

from gaze_items import items

FILE_NAME = "run_history.json"
MEAN = "All items (mean)"


class RunsError(ValueError):
    pass


def path_in(folder) -> str:
    return os.path.join(folder, FILE_NAME)


def load(folder) -> list:
    """The runs recorded in `folder`, oldest first; none with no file.
    Raises RunsError for a file that cannot be read."""
    path = path_in(folder)
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as f:
            runs = json.load(f)["runs"]
        for run in runs:                      # each must hold these
            run["when"], run["items"], run["results"]
        return runs
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise RunsError(f"Could not read {path}: {e!r}.") from e


def _same_set(a, b) -> bool:
    return all(a.get(key) == b.get(key)
               for key in ("items", "saved", "not_here"))


def record(folder, views, saved_names, spans, item_rows, n_frames,
           gaze_on_item, when=None) -> dict:
    """Add a run to the history in `folder` and return its entry.
    `item_rows` are pipeline.item_rows; `spans` the "not here" spans
    (absent.py). A history that cannot be read is set aside (renamed
    with ".unreadable") and a new one begun, so one bad file does not
    cost every later run its place."""
    when = when or datetime.datetime.now()
    entry = {
        "when": when.strftime("%Y-%m-%d %H:%M:%S"),
        "items": items.as_data(views)["items"],
        "saved": sorted(saved_names),
        "not_here": [[s.name, int(s.first), int(s.last)] for s in spans],
        "frames": int(n_frames),
        "gaze_on_item": round(float(gaze_on_item), 4),
        "results": [{"name": name, "found": round(float(found), 4),
                     "seconds": round(float(seconds), 3),
                     "looks": int(count),
                     "by": {m: round(float(s), 3) for m, s in how.items()}}
                    for name, found, seconds, count, _first, how
                    in item_rows],
    }
    path = path_in(folder)
    try:
        runs = load(folder)
    except RunsError:
        os.replace(path, path + ".unreadable")
        runs = []
    if runs and _same_set(runs[-1], entry):
        runs[-1] = entry
    else:
        runs.append(entry)
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"runs": runs}, f, indent=1)
    return entry


def angles(run) -> list:
    """(item, frame, partial) of every view a run had, in frame order."""
    return sorted(((e["name"], int(e["frame"]), bool(e.get("partial")))
                   for e in run["items"]), key=lambda v: (v[1], v[0]))


def found(run):
    """The mean, over a run's items, of the share of frames each was
    found in; None for a run with no items."""
    shares = [r["found"] for r in run["results"]]
    return sum(shares) / len(shares) if shares else None


def _frames_text(views) -> str:
    frames = sorted({frame for _name, frame, _partial in views})
    return ("frame " if len(frames) == 1 else "frames ") + ", ".join(
        str(f) for f in frames)


def change(previous, run) -> str:
    """What a run's set of views has that the one before it had not, in
    words: the views added and taken away (by item and frame), or that
    only outlines were redrawn."""
    if previous is None:
        return "first run"
    before = {(n, f) for n, f, _p in angles(previous)}
    now = {(n, f) for n, f, _p in angles(run)}
    added = [(n, f, False) for n, f in now - before]
    removed = [(n, f, False) for n, f in before - now]
    said = []
    if added:
        said.append(f"+{len(added)} ({_frames_text(added)})")
    if removed:
        said.append(f"−{len(removed)} ({_frames_text(removed)})")
    if said:
        return ", ".join(said)
    if previous["items"] != run["items"]:
        return "outlines changed"
    if previous.get("not_here") != run.get("not_here"):
        return "\"not here\" changed"
    return "saved items changed"


def table(runs) -> list:
    """One row per run, oldest first: (number from 1, when, views, what
    changed since the run before, mean share of frames found or None,
    share of gaze on an item, seconds looked at items, looks)."""
    rows = []
    for i, run in enumerate(runs):
        rows.append((
            i + 1, run["when"], len(run["items"]),
            change(runs[i - 1] if i else None, run), found(run),
            run.get("gaze_on_item"),
            sum(r["seconds"] for r in run["results"]),
            sum(r["looks"] for r in run["results"])))
    return rows


def series(runs) -> dict:
    """{line name: [share of frames found per run, or None where the run
    did not have that item]}: MEAN first, then every item in the order
    first seen."""
    out = collections.OrderedDict()
    out[MEAN] = [found(run) for run in runs]
    for run in runs:
        for result in run["results"]:
            out.setdefault(result["name"], [None] * len(runs))
    for i, run in enumerate(runs):
        for result in run["results"]:
            out[result["name"]][i] = result["found"]
    return out


def item_table(runs, index) -> list:
    """One row per item of run `index`: (name, share found, change in
    that share since the run before or None if it was not in it, seconds
    looked at, looks, how it was found as text)."""
    earlier = ({r["name"]: r["found"] for r in runs[index - 1]["results"]}
               if index else {})
    rows = []
    for r in runs[index]["results"]:
        before = earlier.get(r["name"])
        rows.append((
            r["name"], r["found"],
            None if before is None else r["found"] - before,
            r["seconds"], r["looks"],
            ", ".join(f"{m} {100 * s:.0f}%" for m, s in r["by"].items())))
    return rows


def axis(values, pad=0.03, least=0.1) -> tuple:
    """(low, high) for an axis showing shares between 0 and 1: just
    round the values there are, not from 0, so small changes from run to
    run can be seen; at least `least` tall, and never outside 0 to 1."""
    known = [v for v in values if v is not None]
    if not known:
        return 0.0, 1.0
    low, high = min(known) - pad, max(known) + pad
    if high - low < least:
        middle = (low + high) / 2
        low, high = middle - least / 2, middle + least / 2
    if low < 0:
        low, high = 0.0, high - low
    if high > 1:
        low, high = low - (high - 1), 1.0
    return max(low, 0.0), min(high, 1.0)
