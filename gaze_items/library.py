"""
Saved items: things to look for in more than one recording. No window
code.

An item marked in one recording is known only there: its views point at
frames of that video. SAVING it copies each of its views -- the frame's
picture and the outline on it -- into a library folder on this computer,
under the item's name. Saving an item of the same name from another
recording ADDS that recording's views to it, so one saved item can hold
angles from several videos. Any recording can then be told to look for
chosen saved items (`choose`); Track follows them beside the recording's
own items, and a recording's own item with the same name is the same
item, known from both.

On disk (`FOLDER`, in the app's data folder):
  <item>/item.json   {"name": "mug",
                      "views": [{"picture": "001.jpg", "points": [[x, y],
                                 ...], "source": <recording>, "frame": 426}]}
  <item>/001.jpg     the whole frame that view was marked on
In a recording folder, `saved_items.json` ({"use": ["mug", ...]}) lists
the saved items that recording looks for.

A saved view handed to the tracker is an items.View whose `frame` is a
text key ("saved:mug/001.jpg") instead of a frame number; its picture
comes from here rather than from the video.
"""

import json
import os
import re
import shutil

import cv2
import numpy as np

from gaze_items import items, settings

FOLDER = os.path.join(settings.DATA, "saved_items")
ITEM_FILE = "item.json"
USE_NAME = "saved_items.json"
KEY_PREFIX = "saved:"
JPEG_QUALITY = 95


class LibraryError(items.ItemsError):
    pass


def source_of(rec) -> str:
    """What a recording is called in the library: its own id, or its
    folder's name when it has none."""
    return rec.recording_id or os.path.basename(os.path.normpath(rec.path))


def is_saved(view) -> bool:
    """Whether a view's picture comes from the library, not the video."""
    return isinstance(view.frame, str)


def _read(folder) -> dict:
    """{item name: (its folder, its item.json contents)}."""
    out = {}
    if not os.path.isdir(folder):
        return out
    for entry in sorted(os.listdir(folder)):
        try:
            with open(os.path.join(folder, entry, ITEM_FILE),
                      encoding="utf-8") as f:
                data = json.load(f)
            out[str(data["name"])] = (os.path.join(folder, entry), data)
        except (OSError, ValueError, KeyError, TypeError):
            continue                      # not an item folder
    return out


def rows(folder=None) -> list:
    """(name, number of views, the recordings they came from) for every
    saved item, by name."""
    return [(name, len(data["views"]),
             sorted({str(v.get("source", "")) for v in data["views"]}))
            for name, (_where, data) in sorted(_read(folder or FOLDER).items())]


def names(folder=None) -> list:
    return [row[0] for row in rows(folder)]


def _write_picture(path, picture) -> None:
    # Not cv2.imwrite: it cannot write to a path with accents on Windows.
    ok, data = cv2.imencode(".jpg", picture,
                            [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    if not ok:
        raise LibraryError(f"Could not store a picture for {path}.")
    with open(path, "wb") as f:
        f.write(data.tobytes())


def _read_picture(path):
    try:
        with open(path, "rb") as f:
            picture = cv2.imdecode(np.frombuffer(f.read(), np.uint8),
                                   cv2.IMREAD_COLOR)
    except OSError:
        picture = None
    if picture is None:
        raise LibraryError(f"A saved item's picture cannot be read: {path}.")
    return picture


def save_item(name, views, pictures, source, folder=None) -> tuple:
    """Add `views` (items.View on frames of one recording, whose pictures
    are `pictures` {frame: picture}) to the saved item `name`, making it
    if it is new. A view already saved from the same recording and frame
    is replaced (its outline may have been corrected). Returns (views
    added, views replaced)."""
    name = (name or "").strip()
    if not name or not views:
        raise LibraryError("A saved item needs a name and at least one "
                           "outline.")
    folder = folder or FOLDER
    saved = _read(folder)
    if name in saved:
        where, data = saved[name]
    else:
        base = re.sub(r"[^\w\- ]", "_", name).strip() or "item"
        where, n = os.path.join(folder, base), 1
        while os.path.exists(where):
            n += 1
            where = os.path.join(folder, f"{base} {n}")
        data = {"name": name, "views": []}
    try:
        os.makedirs(where, exist_ok=True)
        added = replaced = 0
        for view in views:
            entry = next((v for v in data["views"]
                          if v.get("source") == source
                          and v.get("frame") == int(view.frame)), None)
            if entry is None:
                used = {v["picture"] for v in data["views"]}
                number = len(used) + 1
                while f"{number:03d}.jpg" in used:
                    number += 1
                entry = {"picture": f"{number:03d}.jpg", "source": source,
                         "frame": int(view.frame)}
                data["views"].append(entry)
                added += 1
            else:
                replaced += 1
            entry["points"] = [[round(float(x), 1), round(float(y), 1)]
                               for x, y in view.outline]
            _write_picture(os.path.join(where, entry["picture"]),
                           pictures[view.frame])
        with open(os.path.join(where, ITEM_FILE), "w",
                  encoding="utf-8") as f:
            json.dump(data, f, indent=1)
    except OSError as e:
        raise LibraryError(f"Could not save \"{name}\" in {folder}: {e}") from e
    return added, replaced


def remove(name, folder=None) -> bool:
    """Delete a saved item from the library. False if it was not there."""
    saved = _read(folder or FOLDER)
    if name not in saved:
        return False
    shutil.rmtree(saved[name][0], ignore_errors=True)
    return True


def load(wanted, folder=None, skip=()) -> tuple:
    """(views, pictures) of the saved items named in `wanted`, for the
    tracker: each view's `frame` is a key into `pictures`. `skip` holds
    (source, name, frame) of views not to bring: the ones a recording
    already has as its own. Raises LibraryError for a name that is not in
    the library, or a saved item that cannot be read."""
    saved = _read(folder or FOLDER)
    views, pictures = [], {}
    for name in wanted:
        if name not in saved:
            raise LibraryError(
                f"This recording is set to look for the saved item "
                f"\"{name}\", which is no longer in the library. Open "
                "Saved items… and untick it, or save it again.")
        where, data = saved[name]
        try:
            for entry in data["views"]:
                if (entry.get("source"), name, entry.get("frame")) in skip:
                    continue
                key = f"{KEY_PREFIX}{name}/{entry['picture']}"
                outline = np.float32(entry["points"])
                if outline.ndim != 2 or len(outline) < items.MIN_POINTS:
                    raise ValueError("an outline needs three points")
                pictures[key] = _read_picture(
                    os.path.join(where, entry["picture"]))
                views.append(items.View(name, key, outline))
        except (KeyError, TypeError, ValueError) as e:
            if isinstance(e, LibraryError):
                raise
            raise LibraryError(
                f"The saved item \"{name}\" cannot be read ({e!r}).") from e
    return views, pictures


def chosen(recording_path) -> list:
    """The saved items a recording looks for (none if it has no list).
    `recording_path` is the folder the list is kept in: the recording
    folder, or a later tracking instance's own (instances.py)."""
    try:
        with open(os.path.join(recording_path, USE_NAME),
                  encoding="utf-8") as f:
            return [str(n) for n in json.load(f).get("use", [])]
    except (OSError, ValueError, AttributeError, TypeError):
        return []


def choose(recording_path, wanted) -> None:
    """Set the saved items a recording looks for."""
    path = os.path.join(recording_path, USE_NAME)
    wanted = list(dict.fromkeys(wanted))
    if not wanted:
        if os.path.exists(path):
            os.remove(path)
        return
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"use": wanted}, f, indent=1)


def for_recording(rec, own_views, folder=None, chosen_in=None) -> tuple:
    """(views, pictures) of the saved items this recording looks for,
    leaving out the views that were saved FROM this recording and are
    still among its own (they would be learned twice). `chosen_in`: the
    folder the choice is kept in, when not the recording folder (a later
    tracking instance's, instances.py)."""
    source = source_of(rec)
    skip = {(source, v.name, int(v.frame)) for v in own_views
            if not is_saved(v)}
    return load(chosen(chosen_in or rec.path), folder, skip)
