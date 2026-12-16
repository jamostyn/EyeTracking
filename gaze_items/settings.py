"""
Where the app's files live, and what it remembers between launches.

Remembered: the recording that was open, the frame it was on, and which
mode it was in, in one small JSON file (settings.json). A missing or
damaged file means nothing is remembered; it is never an error.

One setting can move all of it: the DATA FOLDER (`data_folder`), named by
the environment variable GAZE_ITEMS_DATA or, from the source, by the first
line of `data_folder.local.txt` in the project folder (git-ignored). When
set, DATA and FILES below are both that folder, so everything a person
makes (recordings, saved items, runs, settings, the log, the speed log)
lives outside the code. Tests set it to a throwaway folder.

Three places (`locations`, `files_home`):
  BUNDLE  the app's own files, read only: the detector model.
  DATA    where the app may write: settings.json and its log.
  FILES   where the person's recordings live: the Inbox they drop
          folders into and the Recordings the app keeps (catalog.py).
Run from the source folder, both are that folder. In a built app (the
download people double-click) the bundle is inside the app, which may
sit somewhere it cannot write, so DATA is the user's own application
data folder (out of sight) and FILES is "Gaze Items" in their Documents
(in sight: they drop recordings there).
"""

import json
import os
import sys

PROJECT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
APP_NAME = "Gaze Items"
DATA_ENV = "GAZE_ITEMS_DATA"
DATA_FILE = "data_folder.local.txt"


def data_folder(env=None):
    """The folder the person chose for everything the app makes, or None.
    `env` stands in for the running system: given, only it is consulted
    (the file is read only for the real run)."""
    real = env is None
    chosen = (os.environ if real else env).get(DATA_ENV, "").strip()
    if not chosen and real:
        try:
            with open(os.path.join(PROJECT, DATA_FILE),
                      encoding="utf-8") as f:
                chosen = f.readline().strip()
        except OSError:
            pass
    return os.path.abspath(os.path.expanduser(chosen)) if chosen else None


def locations(frozen=None, bundle=None, platform=None, env=None,
              home=None) -> tuple:
    """(BUNDLE, DATA). The arguments stand in for the running system, so
    the rule can be checked for a built app on either system from here."""
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    chosen = data_folder(env)
    if not frozen:
        return PROJECT, chosen or PROJECT
    bundle = bundle or getattr(sys, "_MEIPASS", PROJECT)
    platform = platform or sys.platform
    env = os.environ if env is None else env
    home = home or os.path.expanduser("~")
    if chosen:
        data = chosen
    elif platform == "darwin":
        data = os.path.join(home, "Library", "Application Support", APP_NAME)
    elif platform.startswith("win"):
        data = os.path.join(env.get("APPDATA")
                            or os.path.join(home, "AppData", "Roaming"),
                            APP_NAME)
    else:
        data = os.path.join(home, ".gaze_items")
    return bundle, data


def files_home(frozen=None, home=None, env=None) -> str:
    """FILES; the arguments stand in for the running system."""
    frozen = getattr(sys, "frozen", False) if frozen is None else frozen
    chosen = data_folder(env)
    if chosen:
        return chosen
    if not frozen:
        return PROJECT
    return os.path.join(home or os.path.expanduser("~"), "Documents",
                        APP_NAME)


BUNDLE, DATA = locations()
FILES = files_home()
PATH = os.path.join(DATA, "settings.json")

MODE_OBJECTS, MODE_SCREEN = "objects", "screen"
# The modes a remembered "mode" may be; anything else opens in Objects. Dev
# features add theirs at start-up (add_mode), so a released copy opens a
# dev mode's setting in Objects.
MODES = [MODE_OBJECTS, MODE_SCREEN]
# "cores": how much of the computer a job may take (cpu.LEVELS; cpu.py
# reads anything else as all of it). "every": which frames a run searches
# (pipeline.SEARCH_CHOICES; the window reads anything else as every one).
DEFAULTS = {"last_recording": None, "last_frame": 0, "mode": MODE_OBJECTS,
            "cores": "all", "every": 1}


def add_mode(mode) -> None:
    if mode not in MODES:
        MODES.append(mode)


def load(path=None) -> dict:
    values = dict(DEFAULTS)
    try:
        with open(path or PATH, encoding="utf-8") as f:
            stored = json.load(f)
        if isinstance(stored, dict):
            values.update({k: stored[k] for k in DEFAULTS if k in stored})
    except (OSError, ValueError):
        pass
    if values["mode"] not in MODES:
        values["mode"] = MODE_OBJECTS
    return values


def save(values, path=None) -> None:
    """Keep `values` (merged over what is stored). Failing to write is
    not worth interrupting anyone for: the app just forgets."""
    merged = load(path)
    merged.update({k: v for k, v in values.items() if k in DEFAULTS})
    try:
        os.makedirs(os.path.dirname(path or PATH), exist_ok=True)
        tmp = (path or PATH) + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(merged, f, indent=1)
        os.replace(tmp, path or PATH)
    except OSError:
        pass
