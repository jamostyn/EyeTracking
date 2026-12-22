"""Test suite for Gaze Items.

Run from the project folder:

    python -m unittest discover -s tests -t .

IMPORTANT: this file runs before any test imports the app. Do not import
`gaze_items` above these lines. It does four things:

1. Points the app's data folder (GAZE_ITEMS_DATA, gaze_items/settings.py) at
   a throwaway folder, so no test can read or change the person's
   recordings, saved items, runs, settings or log. The example data kept in
   the project folder is never touched by a test run.
2. In a development checkout (marked by a LOCK.md file at its top), keeps
   every temporary file under .scratch/gaze-tests/ there. Elsewhere (GitHub's
   machines, a plain copy) the system temp folder is used.
3. In an agent sandbox (env SANDBOX_RUNTIME) starting the window
   toolkit crashes Python, and macOS then shows a "Python quit
   unexpectedly" window. There, a test that tries to start a window is
   skipped ("needs window") instead; the same tests run on a real Mac and on
   GitHub (dev-tests branch).
4. Once the window toolkit is loaded, frees leftover window objects on the
   main thread before any thread starts (a Mac or Windows run aborts when
   another thread frees them).
"""

import atexit
import faulthandler
import os
import shutil
import tempfile
import unittest

_TOP = os.path.dirname(os.path.dirname(os.path.dirname(
    os.path.dirname(os.path.abspath(__file__)))))
if os.path.isfile(os.path.join(_TOP, "LOCK.md")):
    _SCRATCH = os.path.join(_TOP, ".scratch", "gaze-tests")
    os.makedirs(_SCRATCH, exist_ok=True)
    tempfile.tempdir = _SCRATCH
    # One maths thread in a development checkout. Set here, before numpy or OpenCV is imported,
    # so no test command needs settings typed in front of it. GitHub keeps its own.
    os.environ["OMP_NUM_THREADS"] = "1"
    os.environ["OPENCV_FOR_THREADS_NUM"] = "1"

DATA_FOLDER = tempfile.mkdtemp(prefix="gaze-items-data-")
os.environ["GAZE_ITEMS_DATA"] = DATA_FOLDER
atexit.register(shutil.rmtree, DATA_FOLDER, ignore_errors=True)

# A crash that kills Python outright (Windows reports exit code 3) prints
# where it was. A test that gets stuck would otherwise hang silently: after
# 2 minutes in one test, the place it is stuck at is printed and Python
# stops (exit code 1). The time starts again at every test (the whole suite
# takes minutes; no single test should take 2).
STUCK_AFTER_S = 120
faulthandler.enable()
faulthandler.dump_traceback_later(STUCK_AFTER_S, exit=True)   # covers the imports
atexit.register(faulthandler.cancel_dump_traceback_later)
_run_test = unittest.TestCase.run


def _run_with_fresh_time(test, result=None):
    faulthandler.dump_traceback_later(STUCK_AFTER_S, exit=True)
    return _run_test(test, result)


unittest.TestCase.run = _run_with_fresh_time

# Tk window objects left by earlier tests are freed by whichever thread happens to run Python's
# garbage collector. If that is a background thread (the clipboard's Mac writer, a tracking job),
# Tcl aborts the whole run: "async handler deleted by the wrong thread" (exit code 3 on Windows,
# 134 on a Mac). So once Tk is loaded, every thread start first frees them on the main thread.
import gc  # noqa: E402
import sys  # noqa: E402
import threading  # noqa: E402

_start_thread = threading.Thread.start


def _start_after_freeing_windows(thread):
    if "tkinter" in sys.modules and threading.current_thread() is threading.main_thread():
        gc.collect()
    return _start_thread(thread)


threading.Thread.start = _start_after_freeing_windows

IN_SANDBOX = bool(os.environ.get("SANDBOX_RUNTIME"))
if IN_SANDBOX:
    import _tkinter

    def _no_window_here(*_args, **_kwargs):
        raise unittest.SkipTest("needs window: not started in the agent sandbox")

    # Every way to start Tk (tkinter.Tk, tkinter.Tcl) goes through this one call.
    _tkinter.create = _no_window_here

# A test or class whose set-up or run takes over 2 s is marked @slow: it runs
# in the full suite and on GitHub, and is skipped when GAZE_SKIP_SLOW is set (the affected tier:
# `python3 tools/affected_tests.py` prints the command with it). A marked class skips its set-up too.
slow = unittest.skipIf(bool(os.environ.get("GAZE_SKIP_SLOW")),
                       "slow: skipped in affected runs")
