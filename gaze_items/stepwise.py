"""
Tracking a video a step at a time, with no window code.

A long video takes a long time to track, and a mistake in the items
shows only at the end. Step by step, the video is cut into STEPS of
about a minute. Only the step being worked on is tracked; its results
are looked at, the items put right, and the step tracked again until it
is good; then the next. When enough of it has been seen to trust the
items, the whole video is tracked in one go.

What a step's run leaves (pipeline.run with `only`): the results folder
as ever, with that step's frames tracked afresh and every other frame
as earlier runs left it (nothing, for frames never tracked). So the
results are saved step by step, and a run that is stopped loses one
step at most.

An angle added while looking at a later step can change what an earlier
step would find; the earlier steps' results are not redone until the
whole video is tracked.

Which step is being worked on, and whether Track goes step by step at
all, is kept in stepwise.json in the folder the run works in (the
recording folder, or a tracking instance's):
  {"step": 2, "on": true}              step counted from 0

PACE turns "so many frames of so many, so long in" into the percentage
and the time left that the window shows while any run is going.
"""

import json
import os

import numpy as np

FILE_NAME = "stepwise.json"
STEP_SECONDS = 60.0
# A last step shorter than this is joined to the one before it: a few
# seconds are not worth a step of their own.
MIN_STEP_SECONDS = 15.0

WHOLE = "Whole video"
STEPS = "Step by step"
MODES = (WHOLE, STEPS)


def steps(frame_times, seconds=STEP_SECONDS, least=MIN_STEP_SECONDS) -> list:
    """The steps of a video as (first frame, one past the last frame),
    in order and with no frame left out: each `seconds` long, the last
    one whatever is left (joined to the one before if shorter than
    `least`). `frame_times` are each frame's seconds from the first."""
    times = np.asarray(frame_times, float)
    if not len(times):
        return []
    edges = [0]
    while True:
        cut = int(np.searchsorted(times, times[edges[-1]] + seconds))
        if cut >= len(times):
            break
        edges.append(cut)
    if len(edges) > 1 and times[-1] - times[edges[-1]] < least:
        edges.pop()
    return list(zip(edges, edges[1:] + [len(times)]))


def step_of(all_steps, frame) -> int:
    """The step a frame is in."""
    for k, (first, end) in enumerate(all_steps):
        if first <= frame < end:
            return k
    return max(len(all_steps) - 1, 0)


def clock(seconds) -> str:
    """Seconds as m:ss."""
    seconds = int(round(float(seconds)))
    return f"{seconds // 60}:{seconds % 60:02d}"


def label(all_steps, k, frame_times) -> str:
    """"Step 2 of 7 (1:00 to 2:00)" for step `k` (counted from 0)."""
    first, end = all_steps[k]
    return (f"Step {k + 1} of {len(all_steps)} "
            f"({clock(frame_times[first])} to {clock(frame_times[end - 1])})")


def load(folder, n_steps) -> tuple:
    """(the step being worked on in `folder`, counted from 0; whether
    Track goes step by step there). (0, False) with no file or one that
    cannot be read; the step is never past the last one."""
    try:
        with open(os.path.join(folder, FILE_NAME), encoding="utf-8") as f:
            kept = json.load(f)
        step, on = int(kept["step"]), kept.get("on") is True
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        step, on = 0, False
    return min(max(step, 0), max(n_steps - 1, 0)), on


def save(folder, step, on=True) -> None:
    with open(os.path.join(folder, FILE_NAME), "w", encoding="utf-8") as f:
        json.dump({"step": int(step), "on": bool(on)}, f)


def time_text(seconds) -> str:
    """A length of time to wait, roughly: "under a minute", "about 3
    min", "about 1 h 20 min"."""
    minutes = int(round(seconds / 60))
    if seconds < 50:
        return "under a minute"
    if minutes < 60:
        return f"about {max(minutes, 1)} min"
    return f"about {minutes // 60} h {minutes % 60:02d} min"


class Pace:
    """How far a run has got and how long it has left, from the
    (done, total) it reports as it goes. A run has several PASSES (the
    tracking, then writing the video): when `done` falls back, a new
    pass has begun, and the time left is worked out for that pass alone.
    Nothing is said about the time left until a pass has run for
    `settle` seconds and done some work: a guess from the first few
    frames is wild."""

    def __init__(self, now, settle=3.0):
        self._start = now
        self._last = -1
        self.settle = settle

    def text(self, done, total, now) -> str:
        """"42%  about 3 min left" for a report of `done` out of `total`
        at time `now` (seconds, on any steady clock)."""
        if done < self._last:                         # a new pass
            self._start = now
        self._last = done
        share = min(max(done / total, 0.0), 1.0) if total > 0 else 0.0
        said = f"{100 * share:.0f}%"
        elapsed = now - self._start
        if elapsed >= self.settle and done > 0 and total > done:
            left = elapsed * (total - done) / done
            said += f"  {time_text(left)} left"
        return said
