"""
Tracking instances: several separate goes at one recording. Each has
its own items (with their angles), its own choice of saved items, and
its own results, so one can be started afresh without losing another.
No window code.

On disk, in the recording folder:

  items.json, saved_items.json, gaze_items_output/
        the FIRST instance ("Tracking 1"): where these have always
        been, so recordings from before there were instances, and the
        command line, work unchanged
  tracking_instances/
      instances.json        the order they were made in, and the one
                            last worked on
      Tracking 2/           one folder per later instance, holding the
                            same three things

All instances share the recording itself, its gaze correction
(gaze_correction.json) and everything screen mode writes: none of those
come from marking items.

A folder put in tracking_instances by hand is an instance too (listed
after the ones made here). Nothing here deletes an instance.
"""

import json
import os
import re

from gaze_items import pipeline, results

FOLDER_NAME = "tracking_instances"
INDEX_NAME = "instances.json"
FIRST = "Tracking 1"
# A name is a folder's name: letters, digits, spaces and - _ . only,
# starting with a letter or digit, not ending in a dot (Windows).
_NAME = re.compile(r"[A-Za-z0-9][A-Za-z0-9 _.-]*")
MAX_NAME = 60


class InstanceError(ValueError):
    pass


def _home(recording_path) -> str:
    return os.path.join(recording_path, FOLDER_NAME)


def _index(recording_path) -> dict:
    """What instances.json holds: {"order": [names], "current": name}.
    Empty when there is none or it cannot be read."""
    try:
        with open(os.path.join(_home(recording_path), INDEX_NAME),
                  encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _write_index(recording_path, order, current) -> None:
    try:
        with open(os.path.join(_home(recording_path), INDEX_NAME), "w",
                  encoding="utf-8") as f:
            json.dump({"order": list(order), "current": current}, f, indent=1)
    except OSError as e:
        raise InstanceError(
            f"The list of tracking instances could not be saved: {e}") from e


def names(recording_path) -> list:
    """Every instance of a recording: the first, then the rest in the
    order they were made (any the list does not know, by name, last)."""
    try:
        folders = sorted(
            name for name in os.listdir(_home(recording_path))
            if os.path.isdir(os.path.join(_home(recording_path), name))
            and not name.startswith(".") and name != FIRST)
    except OSError:
        folders = []
    order = _index(recording_path).get("order", [])
    order = [n for n in order if n in folders] if isinstance(order, list) \
        else []
    return [FIRST] + order + [n for n in folders if n not in order]


def folder(recording_path, name) -> str:
    """Where an instance keeps its items, its choice of saved items and
    its results: the recording folder itself for the first."""
    if name == FIRST:
        return recording_path
    return os.path.join(_home(recording_path), name)


def items_path(recording_path, name) -> str:
    return os.path.join(folder(recording_path, name), pipeline.ITEMS_NAME)


def results_folder(recording_path, name) -> str:
    return os.path.join(folder(recording_path, name), results.OUTPUT_NAME)


def current(recording_path) -> str:
    """The instance last worked on; the first if none is remembered or
    the one remembered has gone."""
    remembered = _index(recording_path).get("current")
    return remembered if remembered in names(recording_path) else FIRST


def choose(recording_path, name) -> None:
    """Remember `name` as the instance being worked on."""
    have = names(recording_path)
    if name not in have:
        raise InstanceError(f"There is no tracking instance called {name}.")
    if len(have) > 1:                # with only the first, nothing to keep
        _write_index(recording_path, have[1:], name)


def next_name(recording_path) -> str:
    """A name not yet used: "Tracking 2", "Tracking 3", ..."""
    taken = {n.lower() for n in names(recording_path)}
    number = len(taken) + 1
    while f"tracking {number}" in taken:
        number += 1
    return f"Tracking {number}"


def create(recording_path, name) -> str:
    """Make a new, empty instance: no items, no saved items chosen, no
    results. Returns its name as kept (spaces tidied). Raises
    InstanceError, having made nothing, for a name that cannot be a
    folder's or is already used (capitals aside)."""
    name = " ".join(str(name or "").split())
    if not name:
        raise InstanceError("A tracking instance needs a name.")
    if (not _NAME.fullmatch(name) or name.endswith(".")
            or len(name) > MAX_NAME):
        raise InstanceError(
            "A tracking instance's name is also a folder's name: use "
            "letters, digits, spaces, - and _ only (60 at most), starting "
            "with a letter or a digit.")
    have = names(recording_path)
    if name.lower() in {n.lower() for n in have}:
        raise InstanceError(
            f"There is already a tracking instance called {name}.")
    try:
        os.makedirs(os.path.join(_home(recording_path), name))
    except OSError as e:
        raise InstanceError(
            f"The tracking instance could not be made: {e}") from e
    _write_index(recording_path, have[1:] + [name], current(recording_path))
    return name


def tracked(recording_path) -> bool:
    """Whether any instance has a results folder."""
    return any(os.path.isdir(results_folder(recording_path, name))
               for name in names(recording_path))
