"""
Where recordings are kept: an Inbox to drop the phone's folders into,
and Recordings, one tidy folder per recording that this program keeps
track of and adds its own files to.

  <home>/Inbox/                  drop a recording's folder here, as it
                                 comes off the phone (any name; folders
                                 inside folders are looked through)
  <home>/Recordings/
      2026-12-02_13-47-31_Jack_dd0c658f/     start, wearer, start of id
          neon/                  the phone's folder, exactly as dropped;
                                 this program never writes in it
          recording.json         a card: id, wearer, start, length, what
                                 the folder was called, when it came in
          items.json, gaze_items_output/, ...   what this program adds
          tracking_instances/    later goes at the same recording, each
                                 with its own items and results
                                 (instances.py)

`scan` looks through the Inbox and MOVES every recording it finds into
Recordings (`bring_in`). Nothing is copied twice or overwritten: a
recording whose id is already in Recordings is left in the Inbox and
said so, and so is a folder that is still being copied or is not a
whole recording. Files this program wrote earlier in a dropped folder
(items, results) are lifted out beside "neon", so earlier work comes
along.

A folder put in Recordings by hand, without "neon" and without a card,
still opens and is listed (recording.py reads both layouts).

<home> is settings.FILES unless another folder is given.
"""

import collections
import glob
import json
import os
import re
import shutil
import time

from gaze_items import (__version__, absent, calibrate, fixation_seen,
                        instances, library, pipeline, recording, results,
                        runs, screen, screen_pipeline, settings, stepwise)

INBOX_NAME, RECORDINGS_NAME = "Inbox", "Recordings"
CARD_NAME = "recording.json"
MAX_DEPTH = 3              # folders inside folders looked through
SETTLE_SECONDS = 10.0      # a folder changed more recently than this may
                           # still be copying
# What this program itself writes in a recording folder: lifted out of a
# dropped folder so that "neon" holds the phone's files only.
OWN_NAMES = (pipeline.ITEMS_NAME, library.USE_NAME, screen.LAYOUT_NAME,
             calibrate.FILE_NAME, fixation_seen.FILE_NAME,
             fixation_seen.MARKERS_NAME, results.OUTPUT_NAME,
             screen_pipeline.OUTPUT_NAME, instances.FOLDER_NAME,
             absent.FILE_NAME, runs.FILE_NAME, stepwise.FILE_NAME)
# Files a whole recording has (recording.load needs them).
NEEDED = (recording.SCENE_VIDEO, "Neon Scene Camera v1 ps*.time",
          "gaze ps*.raw", "gaze ps*.time")

Entry = collections.namedtuple(
    "Entry", "path name recording_id wearer start_ns seconds tracked")
Entry.__doc__ = """One recording in Recordings. start_ns: when it began
(nanoseconds since 1970) or None; seconds: its length or None; tracked:
whether it has results."""
Scan = collections.namedtuple("Scan", "brought_in left")
Scan.__doc__ = """brought_in: [Entry]. left: [(folder, why)] for what
was found in the Inbox and not moved."""


class CatalogError(ValueError):
    pass


def inbox(home=None) -> str:
    return os.path.join(home or settings.FILES, INBOX_NAME)


def recordings(home=None) -> str:
    return os.path.join(home or settings.FILES, RECORDINGS_NAME)


def prepare(home=None) -> None:
    """Make the two folders if they are not there."""
    try:
        os.makedirs(inbox(home), exist_ok=True)
        os.makedirs(recordings(home), exist_ok=True)
    except OSError as e:
        raise CatalogError(
            f"The Inbox and Recordings folders could not be made in "
            f"{home or settings.FILES}: {e}") from e


# --- what is in Recordings ------------------------------------------------------

def _entry(path) -> Entry:
    data = recording.data_folder(path)
    info = recording.info(data)
    duration = info.get("duration")
    # Tracked: any tracking instance has results, or screen mode has.
    tracked = instances.tracked(path) or os.path.isdir(
        os.path.join(path, screen_pipeline.OUTPUT_NAME))
    return Entry(path, os.path.basename(os.path.normpath(path)),
                 str(info.get("recording_id", "")),
                 str(info.get("wearer_name", "")),
                 info.get("start_time") if isinstance(
                     info.get("start_time"), int) else None,
                 duration / 1e9 if isinstance(duration, (int, float))
                 else None, tracked)


def is_recording(folder) -> bool:
    """Whether a folder holds a whole recording's files."""
    data = recording.data_folder(folder)
    return all(glob.glob(os.path.join(data, pattern)) for pattern in NEEDED)


def entries(home=None) -> list:
    """Every recording in Recordings, newest first (those with no known
    start last, by name)."""
    folder = recordings(home)
    try:
        names = sorted(os.listdir(folder))
    except OSError:
        return []
    found = [_entry(os.path.join(folder, name)) for name in names
             if os.path.isdir(os.path.join(folder, name))
             and is_recording(os.path.join(folder, name))]
    return sorted(found, key=lambda e: (e.start_ns is None,
                                        -(e.start_ns or 0), e.name))


# --- bringing recordings in -----------------------------------------------------

def _safe(text) -> str:
    """Text fit for a folder name on any system."""
    return re.sub(r"[^A-Za-z0-9]+", "-", str(text)).strip("-")


def folder_name(info, fallback) -> str:
    """What a recording's folder is called in Recordings: when it began
    (this computer's clock time), who wore the glasses, and the start of
    its id. Parts the phone did not give are left out; with none of
    them, the dropped folder's own name."""
    parts = []
    start = info.get("start_time")
    if isinstance(start, int):
        parts.append(time.strftime("%Y-%m-%d_%H-%M-%S",
                                   time.localtime(start / 1e9)))
    if _safe(info.get("wearer_name", "")):
        parts.append(_safe(info["wearer_name"]))
    if _safe(info.get("recording_id", "")):
        parts.append(_safe(info["recording_id"])[:8])
    return "_".join(parts) or _safe(fallback) or "recording"


def _newest_change(folder) -> float:
    newest = os.path.getmtime(folder)
    for root, _dirs, files in os.walk(folder):
        for name in files:
            try:
                newest = max(newest, os.path.getmtime(os.path.join(root,
                                                                   name)))
            except OSError:
                pass
    return newest


def found_in_inbox(home=None) -> list:
    """The folders in the Inbox that hold a recording's video, however
    deep (to MAX_DEPTH); a recording's own subfolders are not looked
    into."""
    out = []

    def look(folder, depth):
        try:
            names = sorted(os.listdir(folder))
        except OSError:
            return
        for name in names:
            path = os.path.join(folder, name)
            if not os.path.isdir(path) or name.startswith("."):
                continue
            if glob.glob(os.path.join(recording.data_folder(path),
                                      recording.SCENE_VIDEO)):
                out.append(path)
            elif depth < MAX_DEPTH:
                look(path, depth + 1)

    look(inbox(home), 1)
    return out


def bring_in(folder, home=None, now=None) -> Entry:
    """Move one dropped folder into Recordings. Raises CatalogError,
    having moved nothing, when it should stay where it is."""
    now = time.time() if now is None else now
    if not is_recording(folder):
        raise CatalogError(
            "not a whole recording (the scene video, its timestamps or "
            "the gaze files are missing); if it is still copying, scan "
            "again when it has finished")
    if now - _newest_change(folder) < SETTLE_SECONDS:
        raise CatalogError("changed in the last few seconds, so it may "
                           "still be copying; scan again in a moment")
    data = recording.data_folder(folder)
    info = recording.info(data)
    have = {e.recording_id: e for e in entries(home) if e.recording_id}
    if info.get("recording_id") and str(info["recording_id"]) in have:
        raise CatalogError(
            "already in Recordings as "
            f"{have[str(info['recording_id'])].name}")
    dropped = os.path.basename(os.path.normpath(folder))
    target = os.path.join(recordings(home), folder_name(info, dropped))
    if os.path.exists(target):
        raise CatalogError(f"Recordings already has a folder called "
                           f"{os.path.basename(target)}")
    made = False
    try:
        os.makedirs(recordings(home), exist_ok=True)
        os.mkdir(target)
        made = True
        raw = os.path.join(target, recording.RAW_FOLDER)
        if data == folder:
            shutil.move(folder, raw)
        else:                       # already in this layout: move it whole
            os.rmdir(target)
            made = False
            shutil.move(folder, target)
        for name in OWN_NAMES:      # earlier work comes out beside "neon"
            if os.path.exists(os.path.join(raw, name)):
                shutil.move(os.path.join(raw, name),
                            os.path.join(target, name))
        with open(os.path.join(target, CARD_NAME), "w",
                  encoding="utf-8") as f:
            json.dump({"recording_id": info.get("recording_id"),
                       "wearer": info.get("wearer_name"),
                       "start_time_ns": info.get("start_time"),
                       "duration_ns": info.get("duration"),
                       "module_serial_number":
                           info.get("module_serial_number"),
                       "companion_app_version": info.get("app_version"),
                       "dropped_as": dropped,
                       "brought_in": time.strftime(
                           "%Y-%m-%d %H:%M:%S", time.localtime(now)),
                       "by_version": __version__}, f, indent=1)
    except OSError as e:
        if made and os.path.isdir(target) and not os.listdir(target):
            os.rmdir(target)
        raise CatalogError(f"could not be moved: {e}") from e
    return _entry(target)


def scan(home=None, now=None) -> Scan:
    """Bring in everything new in the Inbox."""
    prepare(home)
    brought, left = [], []
    for folder in found_in_inbox(home):
        try:
            brought.append(bring_in(folder, home, now))
        except CatalogError as e:
            left.append((folder, str(e)))
    return Scan(brought, left)


def report(result) -> str:
    """What a scan did, in a sentence or two."""
    if not result.brought_in and not result.left:
        return "Nothing new in the Inbox."
    lines = []
    if result.brought_in:
        count = len(result.brought_in)
        lines.append(f"{count} recording{'s' if count != 1 else ''} "
                     "brought in: "
                     + ", ".join(e.name for e in result.brought_in) + ".")
    for folder, why in result.left:
        lines.append(f"Left in the Inbox: "
                     f"{os.path.basename(os.path.normpath(folder))} ({why}).")
    return "\n".join(lines)
