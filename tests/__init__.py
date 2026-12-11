"""Test suite for Gaze Items.

Run from the project folder:

    python -m unittest discover -s tests -t .

IMPORTANT: this file runs before any test imports the app. Do not import
`gaze_items` above these lines. It does three things:

1. Points the app's data folder (GAZE_ITEMS_DATA, gaze_items/settings.py) at
   a throwaway folder, so no test can read or change the person's
   recordings, saved items, runs, settings or log. The example data kept in
   the project folder is never touched by a test run.
2. Inside the workspace, keeps every temporary file under
   <workspace>/.scratch/gaze-tests/ (workspace rule). Elsewhere (GitHub's
   machines, a plain copy) the system temp folder is used.
3. In Claude's agent sandbox (env SANDBOX_RUNTIME) starting the window
   toolkit crashes Python, and macOS then shows a "Python quit
   unexpectedly" window. There, a test that tries to start a window is
   skipped ("needs window") instead; the same tests run on Jack's Mac and on
   GitHub (dev-tests branch).
"""

import atexit
import faulthandler
import os
import shutil
import tempfile
import unittest

_WORKSPACE = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
if os.path.isfile(os.path.join(_WORKSPACE, "LOCK.md")):
    _SCRATCH = os.path.join(_WORKSPACE, ".scratch", "gaze-tests")
    os.makedirs(_SCRATCH, exist_ok=True)
    tempfile.tempdir = _SCRATCH

DATA_FOLDER = tempfile.mkdtemp(prefix="gaze-items-data-")
os.environ["GAZE_ITEMS_DATA"] = DATA_FOLDER
atexit.register(shutil.rmtree, DATA_FOLDER, ignore_errors=True)

# A crash that kills Python outright (Windows reports exit code 3) prints
# where it was; a stuck test is stopped after 15 minutes (the whole suite
# takes minutes, not more).
faulthandler.enable()
faulthandler.dump_traceback_later(900, exit=True)
atexit.register(faulthandler.cancel_dump_traceback_later)

IN_SANDBOX = bool(os.environ.get("SANDBOX_RUNTIME"))
if IN_SANDBOX:
    import _tkinter

    def _no_window_here(*_args, **_kwargs):
        raise unittest.SkipTest("needs window: not started in the agent sandbox")

    # Every way to start Tk (tkinter.Tk, tkinter.Tcl) goes through this one call.
    _tkinter.create = _no_window_here
