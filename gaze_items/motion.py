"""
Frames likely to show the items from a new side, from the glasses' own
movement data. No window code.

The glasses record how the head is turned about 100 times a second
(imu ps*.raw: a turn rate from the gyroscope, and the head's orientation
as a quaternion). A frame is SUGGESTED when
  - the head has been still for a moment there (turning slower than
    STILL_DEG_S for SETTLE_S seconds: a frame taken mid-turn is blurred
    and makes a poor angle), and
  - the head is turned at least APART_DEG away from where it was at
    every suggestion before it.
So the suggestions are the first settled frame at each new way the head
has pointed, in the order they come. One is ANSWERED, and no longer
offered, once a frame within APART_DEG of it holds a view.

What this cannot see: the wearer walking round a thing without turning
the head (the orientation does not change), and the thing itself being
turned or moved.

The file's fields are read from the recording's own imu.dtype, or by
_LAYOUT (as the Companion app wrote it in 2026) without one.
"""

import ast
import glob
import os

import numpy as np

STILL_DEG_S = 20.0         # the head counts as still below this turn rate
SETTLE_S = 0.2             # ...for this long up to the frame
APART_DEG = 10.0           # how far apart two suggestions' orientations are

_LAYOUT = ([("timestamp_ns", "int64")]
           + [(f"gyro_{axis}", "float32") for axis in "xyz"]
           + [(f"accel_{axis}", "float32") for axis in "xyz"]
           + [(f"quaternion_{part}", "float32") for part in "wxyz"])


class MotionError(ValueError):
    pass


def read(rec):
    """(each sample's seconds from the first video frame, its turn rate
    in degrees a second, its orientation as a unit quaternion (n, 4)),
    or None when the recording has no movement file. Raises MotionError
    when the file cannot be read."""
    found = sorted(glob.glob(os.path.join(rec.data_path, "imu ps*.raw")))
    if not found:
        return None
    layout = _LAYOUT
    try:
        with open(os.path.join(rec.data_path, "imu.dtype"),
                  encoding="utf-8") as f:
            layout = [tuple(field) for field in ast.literal_eval(f.read())]
    except (OSError, ValueError, SyntaxError):
        pass
    try:
        rows = np.concatenate([np.fromfile(path, dtype=np.dtype(layout))
                               for path in found])
        seconds = (rows["timestamp_ns"] - rec.zero_ns) / 1e9
        rate = np.linalg.norm(np.stack(
            [rows[f"gyro_{axis}"] for axis in "xyz"], axis=1), axis=1)
        turned = np.stack([rows[f"quaternion_{part}"] for part in "wxyz"],
                          axis=1).astype(float)
    except (TypeError, ValueError, KeyError, OSError) as e:
        raise MotionError(
            f"The movement file in {rec.path} cannot be read: {e!r}.") from e
    length = np.linalg.norm(turned, axis=1)
    good = length > 0.5                    # a row of zeros is no orientation
    if not good.any():
        return None
    return (seconds[good], rate[good].astype(float),
            turned[good] / length[good, None])


def angle_between(a, b):
    """Degrees between orientations (unit quaternions; either may be an
    array of them)."""
    dot = np.abs(np.sum(np.asarray(a) * np.asarray(b), axis=-1))
    return 2 * np.degrees(np.arccos(np.clip(dot, 0.0, 1.0)))


class Suggestions:
    """The suggested frames of one video, and what each frame's head
    orientation was (to tell which suggestions are answered)."""

    def __init__(self, frames, orientations):
        self.frames = [int(f) for f in frames]     # in order
        self._at = np.asarray(orientations, float)  # one row per frame

    def open(self, taken=(), apart=APART_DEG) -> list:
        """The suggestions still worth a look: those at least `apart`
        degrees from every frame in `taken` (the frames that already
        hold a view)."""
        taken = [f for f in taken
                 if isinstance(f, (int, np.integer)) and 0 <= f < len(self._at)]
        if not taken:
            return list(self.frames)
        there = self._at[taken]
        return [f for f in self.frames
                if angle_between(there, self._at[f]).min() >= apart]


def suggest(frame_times, seconds, rate, turned, apart=APART_DEG,
            still=STILL_DEG_S, settle=SETTLE_S) -> Suggestions:
    """The suggestions for a video whose frames were taken at
    `frame_times`, from the movement samples read()."""
    frame_times = np.asarray(frame_times, float)
    if not len(frame_times) or not len(seconds):
        return Suggestions([], np.zeros((len(frame_times), 4)))
    # Each frame's sample: the last one taken at or before it.
    sample = np.clip(np.searchsorted(seconds, frame_times, side="right") - 1,
                     0, len(seconds) - 1)
    # The fastest the head turned in the `settle` seconds up to a sample.
    per_second = (len(seconds) - 1) / max(seconds[-1] - seconds[0], 1e-9)
    window = max(int(round(settle * per_second)), 1)
    padded = np.concatenate([np.full(window - 1, rate[0]), rate])
    fastest = np.lib.stride_tricks.sliding_window_view(
        padded, window).max(axis=1)
    at = turned[sample]
    chosen = []
    for frame in np.flatnonzero(fastest[sample] < still):
        if not chosen or angle_between(at[chosen], at[frame]).min() >= apart:
            chosen.append(int(frame))
    return Suggestions(chosen, at)


def for_recording(rec):
    """A recording's Suggestions, or None when it has no movement data.
    Raises MotionError when the data cannot be read."""
    data = read(rec)
    if data is None:
        return None
    return suggest(rec.frame_times, *data)


def step(frames, frame, delta):
    """The next (`delta` 1) or previous (-1) of `frames` from `frame`,
    or None when there is none that way."""
    if delta > 0:
        later = [f for f in frames if f > frame]
        return later[0] if later else None
    earlier = [f for f in frames if f < frame]
    return earlier[-1] if earlier else None
