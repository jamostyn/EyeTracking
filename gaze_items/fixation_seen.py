"""
What a recording's video shows of a fixation screen, kept in the
recording folder so that it is worked out once and the viewer can show
it.

1. Which markers, when (`markers`): the video is looked at once a second
   for the marker numbers a fixation run can have. Kept as
   fixation_markers.json. calibrate.py links the video to a saved run by
   them; looking takes about a minute for half an hour of video, so it
   is done once per recording, whatever runs are saved later.

2. Where the screen was, frame by frame (`seen_in`, `write`, `read`):
   calibrate.py places the screen in every frame of the stretch that
   shows the run (`calibrate.watch`). Kept as fixation_screen.csv, for
   the viewer to outline the screen and ring the dot on show:

     frame     the video frame
     corners   the screen's four corners in picture pixels, "x,y x,y
               x,y x,y": top left, top right, bottom right, bottom left
     dot       which of the run's dots was on show (its place in the
               order, from 0); empty when none was
     dot_x, dot_y   where that dot was in the picture

   A frame the screen was not placed in has no row. The file is written
   even when the correction came to nothing: the screen was still seen.
"""

import collections
import csv
import json
import os

import cv2
import numpy as np

from gaze_items import fixation, screen

FILE_NAME = "fixation_screen.csv"
MARKERS_NAME = "fixation_markers.json"
HEADER = ("frame", "corners", "dot", "dot_x", "dot_y")
SAMPLE_SECONDS = 1.0       # how often the video is looked at for markers

Seen = collections.namedtuple("Seen", "corners dot place")
Seen.__doc__ = """One frame. corners: (4, 2) picture pixels. dot: the
dot on show (from 0) or None. place: where it was, (x, y), or None."""


def path_for(recording_path) -> str:
    return os.path.join(recording_path, FILE_NAME)


# --- 1. which markers, when ---------------------------------------------------

def _kept_markers(path, n_frames):
    """The kept {frame: marker numbers}, or None when there is none for
    a video of this length looked at this often, or it cannot be read."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        if (data["every_seconds"] != SAMPLE_SECONDS
                or data["video_frames"] != n_frames):
            return None
        return {int(frame): set(int(m) for m in numbers)
                for frame, numbers in data["seen"].items()}
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return None


def markers(rec) -> dict:
    """{frame: the marker numbers read in it}, for the frames looked at
    (one a second) that show a marker a fixation run can have. Read from
    the recording folder when kept there, else looked for in the video
    and kept."""
    path = os.path.join(rec.path, MARKERS_NAME)
    n_frames = len(rec.frame_times)
    seen = _kept_markers(path, n_frames)
    if seen is not None:
        return seen
    end = float(rec.frame_times[-1])
    frames = sorted(set(int(f) for f in rec.frame_at(
        np.arange(0.0, end + 1e-9, SAMPLE_SECONDS))))
    finder = screen.MarkerFinder()
    wanted = range(fixation.FIRST_ID, fixation.LAST_ID + 1)
    seen = {}
    cap = cv2.VideoCapture(rec.video_path)
    try:
        for n in frames:
            cap.set(cv2.CAP_PROP_POS_FRAMES, n)
            ok, frame = cap.read()
            if ok:
                found = set(finder.find(
                    cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), wanted))
                if found:
                    seen[n] = found
    finally:
        cap.release()
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"every_seconds": SAMPLE_SECONDS,
                       "video_frames": n_frames,
                       "seen": {str(n): sorted(found)
                                for n, found in seen.items()}}, f)
    except OSError:
        pass                   # a folder that cannot be written to:
    return seen                # looked for again next time


# --- 2. where the screen was --------------------------------------------------


def _in_picture(points, to_picture, lens) -> np.ndarray:
    """Screen pixels -> the picture's own pixels (lens bend put back)."""
    return lens.redo(cv2.perspectiveTransform(
        np.float32(points).reshape(-1, 1, 2), to_picture).reshape(-1, 2))


def seen_in(run, watched, lens) -> dict:
    """{frame: Seen} for what calibrate.watch saw of `run`."""
    edge = [(0, 0), (run.width, 0), (run.width, run.height),
            (0, run.height)]
    out = {}
    for w in watched:
        place = None
        if w.dot is not None:
            x, y = _in_picture([run.dots[w.dot]], w.to_picture, lens)[0]
            place = (float(x), float(y))
        out[int(w.frame)] = Seen(_in_picture(edge, w.to_picture, lens),
                                 w.dot, place)
    return out


def write(path, seen) -> None:
    """Keep `seen` ({frame: Seen}); an empty one is a file with no rows
    (looked for, and not there). Raises OSError."""
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(HEADER)
        for frame in sorted(seen):
            s = seen[frame]
            writer.writerow([
                frame, " ".join(f"{x:.1f},{y:.1f}" for x, y in s.corners),
                "" if s.dot is None else s.dot,
                "" if s.place is None else f"{s.place[0]:.1f}",
                "" if s.place is None else f"{s.place[1]:.1f}"])


def read(path) -> dict:
    """{frame: Seen} as kept; empty when there is no file or it cannot
    be read (the viewer then shows nothing, and the next Track writes
    it again)."""
    out = {}
    try:
        with open(path, newline="", encoding="utf-8") as f:
            for row in csv.DictReader(f):
                corners = np.float32([[float(v) for v in pair.split(",")]
                                      for pair in row["corners"].split()])
                if corners.shape != (4, 2):
                    raise ValueError(row["corners"])
                dot = int(row["dot"]) if row["dot"] else None
                place = ((float(row["dot_x"]), float(row["dot_y"]))
                         if dot is not None else None)
                out[int(row["frame"])] = Seen(corners, dot, place)
    except (OSError, KeyError, ValueError, TypeError):
        return {}
    return out
