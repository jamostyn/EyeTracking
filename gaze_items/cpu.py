"""
How much of the computer a job takes, so the computer can still be used
while a video is tracked. Two things, both for the length of one job
(`eased`):

LOW PRIORITY, always. The system gives every other program the
processor first and the job takes what is left: nothing is lost on an
idle computer, and the job gives way on a busy one.
  - macOS: each thread of the job is put in the system's "utility"
    class. Only the job's threads: the window stays as it was. A thread
    does not pass its class to the threads it starts, so
    tracker.features_ahead calls `ease_thread` in each of its own;
    OpenCV's threads on macOS (Grand Central Dispatch) do take the class
    of the thread that asks.
  - Windows: the whole program is put in the "below normal" class and
    back afterwards. The whole program, because OpenCV's own threads
    there are not ours to change; the window is lowered with it (it only
    shows progress meanwhile).
  - Anything else (Linux): nothing is changed.
A class somebody already chose (lower or higher) is left alone. A
macOS thread with no class at all ("unspecified", 0: a program not
started from the desktop can have such) counts as normal: it is
lowered, and put back to the default class, there being no way to give
a thread no class again.

A CAP ON CORES, when asked for (`LEVELS`): all, half, or one. The cap
is on the frames whose features are found at once (`at_once`), and,
when it is less than all, OpenCV is told not to use threads of its own
(otherwise each of ours fans out again). The answers are the same at
every level; only the time differs.

The cap is the whole program's (OpenCV's thread count is), so it is
kept here and tracker.at_once asks for it. If the system refuses a
change, the job runs anyway.
"""

import contextlib
import ctypes
import os
import sys
import threading

import cv2

ALL, HALF, ONE = "all", "half", "one"
LEVELS = (ALL, HALF, ONE)
# What each level is called in the window.
LABELS = {ALL: "all cores", HALF: "half the cores", ONE: "one core"}
# Frames whose features are found at once, at most (measured on ten
# cores: 41 frames a second one at a time, 84 with eight; more gained
# little).
MOST_AT_ONCE = 8

LOW, NORMAL = "low", "normal"

_QOS_UTILITY = 0x11                  # macOS: below it is 0x09, background
_QOS_DEFAULT = 0x15                  # ... and 0 is "unspecified": no class
_BELOW_NORMAL, _NORMAL_CLASS, _IDLE = 0x4000, 0x20, 0x40      # Windows

_lock = threading.Lock()
_jobs = 0                # jobs inside `eased` now
_level = ALL             # the cap in force (ALL when no job is running)
_process_was = None      # Windows: the program's class before the job


def valid(level) -> str:
    """`level` if it is one of `LEVELS`, else ALL."""
    return level if level in LEVELS else ALL


def cores(level=None, count=None) -> int:
    """How many cores a job may use at `level` (the one in force unless
    given), on a computer with `count` of them (this one's unless
    given)."""
    count = count or os.cpu_count() or 2
    level = _level if level is None else valid(level)
    if level == ONE:
        return 1
    if level == HALF:
        return max(1, count // 2)
    return count


def at_once(level=None, count=None) -> int:
    """How many frames to find features in at the same time: one for
    each core allowed but one (left for the fitting), `MOST_AT_ONCE` at
    most."""
    return max(1, min(MOST_AT_ONCE, cores(level, count) - 1))


# --- macOS: one thread's class ----------------------------------------------
def _mac():
    lib = ctypes.CDLL(None)
    lib.qos_class_self.restype = ctypes.c_uint
    lib.pthread_set_qos_class_self_np.argtypes = [ctypes.c_uint, ctypes.c_int]
    lib.pthread_set_qos_class_self_np.restype = ctypes.c_int
    return lib


def _thread_class():
    """This thread's class on macOS; None elsewhere or if it cannot be
    read."""
    if sys.platform != "darwin":
        return None
    try:
        return int(_mac().qos_class_self())
    except (OSError, AttributeError, ValueError):
        return None


def _set_thread_class(wanted) -> bool:
    try:
        return _mac().pthread_set_qos_class_self_np(int(wanted), 0) == 0
    except (OSError, AttributeError, ValueError, ctypes.ArgumentError):
        return False


def _lower_thread():
    """Put this thread in the utility class (macOS). Gives what it was,
    to put back; None if nothing was changed."""
    was = _thread_class()
    if was is None or 0 < was <= _QOS_UTILITY:  # not macOS, or low already
        return None
    return was if _set_thread_class(_QOS_UTILITY) else None


def ease_thread() -> None:
    """For a thread a job starts: lower it too, if a job is running. It
    is not put back (such a thread ends with the job)."""
    if _jobs:
        _lower_thread()


# --- Windows: the whole program's class -------------------------------------
def _windows():
    from ctypes import wintypes
    kernel = ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.GetPriorityClass.argtypes = [wintypes.HANDLE]
    kernel.GetPriorityClass.restype = wintypes.DWORD
    kernel.SetPriorityClass.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.SetPriorityClass.restype = wintypes.BOOL
    return kernel


def _process_class():
    """The program's class on Windows; None elsewhere or if it cannot
    be read."""
    if sys.platform != "win32":
        return None
    try:
        kernel = _windows()
        return int(kernel.GetPriorityClass(kernel.GetCurrentProcess())) or None
    except (OSError, AttributeError, ValueError):
        return None


def _set_process_class(wanted) -> bool:
    try:
        kernel = _windows()
        return bool(kernel.SetPriorityClass(kernel.GetCurrentProcess(),
                                            int(wanted)))
    except (OSError, AttributeError, ValueError, ctypes.ArgumentError):
        return False


def _lower_process():
    """Put the program in the below-normal class (Windows). Gives what
    it was, to put back; None if nothing was changed."""
    was = _process_class()
    if was != _NORMAL_CLASS:          # not Windows, or somebody's own choice
        return None
    return was if _set_process_class(_BELOW_NORMAL) else None


def priority():
    """LOW or NORMAL for the thread that asks, as the system has it;
    None where this module changes nothing (so nothing to say)."""
    thread, process = _thread_class(), _process_class()
    if thread is not None:
        return LOW if 0 < thread <= _QOS_UTILITY else NORMAL
    if process is not None:
        return LOW if process in (_BELOW_NORMAL, _IDLE) else NORMAL
    return None


def describe() -> str:
    """The classes as the system gives them, for the self-check's
    report and for a test that cannot start from normal."""
    thread, process = _thread_class(), _process_class()
    if thread is not None:
        return f"thread class {thread:#x}"
    if process is not None:
        return f"program class {process:#x}"
    return "no class on this system"


# --- one job ----------------------------------------------------------------
@contextlib.contextmanager
def eased(level=ALL):
    """Run a job inside this: at low priority, and on no more cores than
    `level` allows. Everything is put back afterwards, also if the job
    fails. A job started while another runs shares the first one's
    level."""
    global _jobs, _level, _process_was
    with _lock:
        _jobs += 1
        if _jobs == 1:
            _level = valid(level)
            if _level != ALL:
                # Ours are the only threads then. 0, not 1: both stop
                # OpenCV's threads (measured on macOS: one core busy
                # either way), but only after 0 does it also say so
                # (getNumThreads), which is what can be checked.
                cv2.setNumThreads(0)
            _process_was = _lower_process()
    thread_was = _lower_thread()
    try:
        yield
    finally:
        if thread_was is not None:
            _set_thread_class(thread_was or _QOS_DEFAULT)
        with _lock:
            _jobs -= 1
            if _jobs == 0:
                if _level != ALL:
                    cv2.setNumThreads(-1)  # OpenCV's own choice again
                if _process_was is not None:
                    _set_process_class(_process_was)
                _level, _process_was = ALL, None
