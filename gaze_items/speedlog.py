"""
A speed log: what a job did with the computer, written down as it went,
for working out afterwards why it was slow on some computer. Off unless
asked for (a tick box in the window, `--speed-log FILE` on the command
line). One text file a job; the person sends it, somebody reads it.

What is in it:
  - the computer (computer.describe), the app and OpenCV versions, and
    whatever the job says about itself (`about`: what kind of job, the
    cores it may use, its priority);
  - notes the work adds as it learns them (`note`): the video's size
    and length, how many items and views, which frames are searched;
  - a line every `INTERVAL` seconds: the stage the work is at (`stage`),
    the frames done (`frames`) and how many a second since the last
    line, how many cores this program kept busy, how busy the whole
    computer was (every program together), and the most memory this
    program has held;
  - at the end, the seconds each stage took and the seconds of work of
    each kind (`add`: finding features, fitting, reading the video ...),
    which are summed over threads and so can exceed the time on the
    clock.

Reading it: this program's cores against the whole computer's busy
share says whether something else had the processor; few cores busy on
an idle computer says it was waiting (a slow disk, the video); the
kinds of work say whether it was the frames (features) or the number of
views (fitting).

NOTHING ABOUT THE PERSON: no file names, no folders, no item names. The
work says counts and sizes only.

The lines are written as they come, so a job that hangs or is closed
still leaves its log. A log that cannot be written never stops the job.

One job at a time is logged (the window runs one at a time): `stage`,
`frames`, `note` and `add` go to the log that is open, and do nothing
when none is.
"""

import collections
import contextlib
import datetime
import os
import threading
import time

from gaze_items import computer, settings

INTERVAL = 5.0                 # seconds between lines
FOLDER_NAME = "Speed logs"
COLUMNS = ("seconds", "stage", "frames done", "of", "frames a second",
           "cores this program kept busy", "whole computer busy (%)",
           "most memory (GB)")

_current = None                # the Recorder a job has open, or None


def folder(home=None) -> str:
    """Where the window keeps speed logs: beside the person's Inbox and
    Recordings (settings.FILES unless `home` is given)."""
    return os.path.join(home or settings.FILES, FOLDER_NAME)


def new_path(home=None, now=None) -> str:
    """A file name for a log started now."""
    now = now or datetime.datetime.now()
    return os.path.join(folder(home),
                        now.strftime("speed_log_%Y-%m-%d_%H-%M-%S.txt"))


def _cell(value, form="{:.1f}") -> str:
    return "" if value is None else form.format(value)


class Recorder:
    """One job's log. `clock`, `cpu_clock` and `readings` stand in for
    the system in the tests."""

    def __init__(self, path, about, clock=time.perf_counter,
                 cpu_clock=time.process_time, readings=computer):
        self.path, self.about = path, dict(about)
        self._clock, self._cpu_clock, self._readings = (
            clock, cpu_clock, readings)
        self._lock = threading.Lock()
        self._file = None
        self._stage, self._frames = "", (0, 0)
        self._stages = collections.OrderedDict()      # name -> seconds
        self._work = collections.OrderedDict()        # kind -> seconds
        self._start = self._stage_since = self._last = clock()
        self._last_cpu, self._last_ticks = cpu_clock(), readings.busy_ticks()
        self._last_frames = 0
        self._stop = threading.Event()
        self._thread = None

    # --- writing ---------------------------------------------------------
    def _write(self, text) -> None:
        """One line, on the disk at once. A failure ends the log, not
        the job."""
        if self._file is None:
            return
        try:
            self._file.write(text + "\n")
            self._file.flush()
        except (OSError, ValueError):
            self._file = None

    def open(self, interval=INTERVAL) -> None:
        """Start the log, and a line every `interval` seconds (none by
        themselves if `interval` is None: `sample` is then called by
        hand)."""
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            self._file = open(self.path, "w", encoding="utf-8")
        except OSError:
            self._file = None
        import cv2
        from gaze_items import __version__
        self._write("Gaze Items speed log")
        self._write("written: " + datetime.datetime.now().strftime(
            "%Y-%m-%d %H:%M:%S"))
        self._write(f"app: Gaze Items {__version__}; OpenCV {cv2.__version__}"
                    f" ({cv2.getNumThreads()} threads of its own)")
        self._write("computer: " + self._readings.describe())
        for key, value in self.about.items():
            self._write(f"{key}: {value}")
        self._write("")
        self._write("\t".join(COLUMNS))
        if interval is not None:
            self._thread = threading.Thread(
                target=self._keep_sampling, args=(interval,), daemon=True)
            self._thread.start()

    def _keep_sampling(self, interval) -> None:
        while not self._stop.wait(interval):
            self.sample()

    def sample(self) -> None:
        """One line: where the job stands and what it took since the
        last line."""
        with self._lock:
            now, cpu = self._clock(), self._cpu_clock()
            ticks = self._readings.busy_ticks()
            passed = now - self._last
            done, total = self._frames
            share = self._readings.busy_share(self._last_ticks, ticks)
            memory = self._readings.most_memory()
            line = "\t".join([
                f"{now - self._start:.0f}", self._stage, str(done),
                str(total),
                _cell((done - self._last_frames) / passed
                      if passed > 0 and done >= self._last_frames else None),
                _cell((cpu - self._last_cpu) / passed if passed > 0
                      else None),
                _cell(None if share is None else 100 * share, "{:.0f}"),
                _cell(None if memory is None else memory / 1e9, "{:.2f}")])
            self._last, self._last_cpu, self._last_ticks = now, cpu, ticks
            self._last_frames = done
            self._write(line)

    def close(self) -> None:
        """The last line and the sums; the file is closed."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2.0)
        self.sample()
        with self._lock:
            self._close_stage()
            self._write("")
            self._write(f"in all: {self._clock() - self._start:.1f} s")
            self._write("stages (seconds on the clock): " + "; ".join(
                f"{name} {seconds:.1f}"
                for name, seconds in self._stages.items()))
            self._write(
                "work (seconds, summed over threads): " + "; ".join(
                    f"{kind} {seconds:.1f}"
                    for kind, seconds in self._work.items()))
            if self._file is not None:
                try:
                    self._file.close()
                except OSError:
                    pass
                self._file = None

    # --- what the work tells it --------------------------------------------
    def _close_stage(self) -> None:
        now = self._clock()
        if self._stage:
            self._stages[self._stage] = (self._stages.get(self._stage, 0.0)
                                         + now - self._stage_since)
        self._stage_since = now

    def stage(self, name) -> None:
        with self._lock:
            self._close_stage()
            self._stage, self._frames, self._last_frames = name, (0, 0), 0

    def frames(self, done, total) -> None:
        self._frames = (int(done), int(total))

    def note(self, key, text) -> None:
        with self._lock:
            self._write(f"# {key}: {text}")

    def add(self, kind, seconds) -> None:
        with self._lock:
            self._work[kind] = self._work.get(kind, 0.0) + seconds


@contextlib.contextmanager
def recording(path, about=None, interval=INTERVAL, **system):
    """Keep a speed log of the job run inside this, in the file `path`;
    with no `path`, nothing is kept. `about` ({what: text}) heads the
    log. Gives the Recorder (None when nothing is kept)."""
    global _current
    if not path or _current is not None:      # none wanted, or one is open
        yield None
        return
    recorder = Recorder(path, about or {}, **system)
    recorder.open(interval)
    _current = recorder
    try:
        yield recorder
    finally:
        _current = None
        recorder.close()


def on() -> bool:
    return _current is not None


def stage(name) -> None:
    """The work has reached the stage `name`."""
    recorder = _current
    if recorder is not None:
        recorder.stage(name)


def frames(done, total) -> None:
    """`done` of the stage's `total` frames are done."""
    recorder = _current
    if recorder is not None:
        recorder.frames(done, total)


def note(key, text) -> None:
    """Something the work has learnt about the job: counts and sizes,
    never names."""
    recorder = _current
    if recorder is not None:
        recorder.note(key, text)


def add(kind, seconds) -> None:
    """`seconds` more of work of one `kind` (from any thread)."""
    recorder = _current
    if recorder is not None:
        recorder.add(kind, seconds)
