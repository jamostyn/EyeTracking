"""
Batch: track several recordings in one go, looking for the same saved
items in each. No window code.

Each recording is tracked in a tracking instance of its own called
"Batch" (instances.py), made the first time, so a batch never writes
over the items or results of work done on that recording by hand. That
instance is told to look for the saved items chosen (library.py) and is
made the one the recording opens on, so afterwards each recording is
opened and looked at as any other.

An outline corrected or an angle added in one recording's Batch
instance is kept in that instance's own items.json: the next batch (or
Track) uses it for that recording and for no other.

One recording failing (a damaged file, a saved item that cannot be
read) does not stop the rest: its reason is kept in its Outcome.
"""

import collections
import os

from gaze_items import instances, library, pipeline

INSTANCE = "Batch"

Outcome = collections.namedtuple("Outcome", "path result problem")
Outcome.__doc__ = """One recording of a batch: its folder, the run's
pipeline.Result (None if it failed) and why it failed ("" if not)."""


class BatchError(ValueError):
    pass


def prepare(recording_path, saved_names) -> str:
    """Get a recording's Batch instance ready: made if it is not there,
    told to look for `saved_names`, and made the instance the recording
    opens on. Returns its folder. Raises instances.InstanceError or
    OSError."""
    if INSTANCE not in instances.names(recording_path):
        instances.create(recording_path, INSTANCE)
    folder = instances.folder(recording_path, INSTANCE)
    library.choose(folder, saved_names)
    instances.choose(recording_path, INSTANCE)
    return folder


def run(recording_paths, saved_names, progress=None, video=False,
        library_folder=None, fixation_folder=None, track=pipeline.run,
        every=1) -> list:
    """Track each recording for the saved items named; one Outcome per
    recording, in the order given. `progress(index, done, total)` is
    called as recording `index` (from 0) goes. `every`: which frames
    are searched (pipeline.run). Raises BatchError when there is nothing
    to do it with."""
    recording_paths = list(dict.fromkeys(recording_paths))
    saved_names = list(dict.fromkeys(saved_names))
    if not recording_paths:
        raise BatchError("Choose at least one recording.")
    if not saved_names:
        raise BatchError(
            "Choose at least one saved item: a batch looks for saved items "
            "(save an item from a recording with \"Save to library…\").")
    outcomes = []
    for index, path in enumerate(recording_paths):
        report = (None if progress is None else
                  lambda done, total, index=index: progress(index, done, total))
        try:
            folder = prepare(path, saved_names)
            result = track(
                path, instances.items_path(path, INSTANCE), video=video,
                work_folder=folder, library_folder=library_folder,
                fixation_folder=fixation_folder, progress=report,
                every=every)
            outcomes.append(Outcome(path, result, ""))
        except Exception as e:      # this recording's; the rest still run
            outcomes.append(Outcome(path, None, str(e) or repr(e)))
    return outcomes


def report(outcomes) -> str:
    """What a batch did, a line per recording."""
    lines = []
    for outcome in outcomes:
        name = os.path.basename(os.path.normpath(outcome.path))
        if outcome.result is None:
            lines.append(f"{name}: NOT tracked. {outcome.problem}")
            continue
        rows = pipeline.item_rows(outcome.result.names,
                                  outcome.result.locations,
                                  outcome.result.looks)
        lines.append(f"{name}: " + (", ".join(
            f"{item} in view {100 * share:.0f}%, {count} look"
            f"{'s' if count != 1 else ''}"
            for item, share, _seconds, count, _first, _how in rows)
            or "no items"))
    done = sum(1 for o in outcomes if o.result is not None)
    return (f"{done} of {len(outcomes)} recording"
            f"{'s' if len(outcomes) != 1 else ''} tracked, each in its "
            f"\"{INSTANCE}\" tracking instance.\n\n" + "\n".join(lines))
