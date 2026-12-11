"""
Gaze corrected from a recording of the fixation screen.

The glasses' gaze can sit a little off where the eye really was, by
about the same amount everywhere. If the video shows a fixation run
(fixation.py), each dot is a moment when it is known where the eye was,
so the error can be measured and taken out of the whole recording.

How, for one recording (`for_recording`):
 1. Which run. The video is looked at once a second for markers
    (fixation_seen.py, once per recording); the numbers read say which
    saved run it shows (`find_run`), and between which frames. If they
    are a fixation screen's but no saved run has them, the summary says
    so: the run's file is on the computer that showed it.
 2. Which dot, when. In every frame of that stretch the markers place
    the run's screen in the picture, and the dot on show is the one of
    its ten places that is dark against its surround (`watch`). The
    timing therefore comes from the VIDEO: the computer that showed the
    dots and the glasses do not share a clock.
 3. Gaze against dot. For each dot, the gaze samples from 0.8 s after
    it appeared (the eye needs time to get there) until it went, beside
    where the dot was in the picture in each sample's frame
    (`dot_samples`). A dot the eye wandered on is left out
    (`dot_points`).
 4. The correction (`fit`). Two are tried: a SHIFT (the same few pixels
    everywhere) and a STRETCH (a shift that also scales and skews).
    Each is judged on dots it was not fitted to: leave one dot out, fit
    to the rest, see how far the corrected gaze lands from the left-out
    dot. The shift is used if that beats doing nothing; the stretch
    only if it clearly beats the shift, because away from the dots a
    stretch can go wrong where a shift cannot. If neither helps, the
    gaze is left alone.

Everything is done in the picture with the lens's bend undone (see
screen.py), so a shift is the same angle of gaze everywhere.

The result is kept in the recording folder (gaze_correction.json) and
used from then on; delete the file to have it worked out again, or set
its "kind" to "none" to switch the correction off. Where the screen was
in each frame is kept beside it for the viewer (fixation_seen.py).
"""

import collections
import json
import os

import cv2
import numpy as np

from gaze_items import fixation, fixation_seen, screen

FILE_NAME = "gaze_correction.json"
NONE, SHIFT, STRETCH = "none", "shift", "stretch"

MIN_SIGHTINGS = 2          # looks a marker must be read in to count
MARGIN_SECONDS = 1.5       # watched either side of where a run was seen
MIN_CONTRAST = 0.35        # a dot is this share darker than its surround
SETTLE_SECONDS = 0.8       # gaze ignored after a dot appears
MIN_SAMPLES = 40           # gaze samples a dot needs (0.2 s)
MAX_SPREAD_PX = 30.0       # a dot whose gaze strayed more is left out
MIN_DOTS = 4               # dots a shift needs
MIN_DOTS_STRETCH = 6       # dots a stretch needs
MIN_GAIN = 0.9             # a shift must leave at most this share of the
                           # error to be used ...
STRETCH_GAIN = 0.75        # ... and a stretch this share of the shift's

Correction = collections.namedtuple(
    "Correction", "kind matrix run dots before after note")
Correction.__doc__ = """kind: NONE, SHIFT or STRETCH. matrix: 2 x 3,
carries unbent picture pixels to corrected ones. run: the fixation run's
name ("" when the video shows a fixation screen whose run is not saved
here). dots: how many were usable. before, after: mean distance from
gaze to dot in picture pixels, uncorrected and corrected, the corrected
one measured on dots left out of the fit. note: why, when kind is
NONE."""

IDENTITY = ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0))
# The glasses' own gaze, in a results file whose gaze_x, gaze_y were
# corrected. A run that corrected nothing does not have them.
RAW_COLUMNS = ("raw_gaze_x", "raw_gaze_y")
Watched = collections.namedtuple("Watched", "frame to_picture dot")


# --- 1. which run -------------------------------------------------------------

def _reliable(seen) -> list:
    """The marker numbers read in enough looks to count."""
    counts = collections.Counter(m for found in seen.values() for m in found)
    return sorted(m for m, count in counts.items() if count >= MIN_SIGHTINGS)


def find_run(rec, runs, seen=None):
    """(run, first frame, last frame) for the saved fixation run this
    video shows, or None. The frames bound where it was seen, with a
    margin. `seen` is fixation_seen.markers(rec), read if not given."""
    if not runs:
        return None
    if seen is None:
        seen = fixation_seen.markers(rec)
    end = float(rec.frame_times[-1])
    run = fixation.matching(_reliable(seen), runs)
    if run is None:
        return None
    showing = [n for n, found in seen.items()
               if len(found & set(run.markers)) >= screen.MIN_MARKERS]
    if not showing:
        return None
    first = float(rec.frame_times[min(showing)]) - MARGIN_SECONDS
    last = float(rec.frame_times[max(showing)]) + MARGIN_SECONDS
    return (run, int(rec.frame_at(max(first, 0.0))),
            int(rec.frame_at(min(last, end))))


# --- 2. which dot, when -------------------------------------------------------

def _contrast(gray, centre, radius) -> float:
    """How much darker the disc at `centre` is than the ring round it, as
    a share of the ring's brightness. 0 when it is not all in the
    picture."""
    cx, cy = float(centre[0]), float(centre[1])
    reach = 2.4 * radius
    x0, y0 = int(np.floor(cx - reach)), int(np.floor(cy - reach))
    x1, y1 = int(np.ceil(cx + reach)) + 1, int(np.ceil(cy + reach)) + 1
    if x0 < 0 or y0 < 0 or x1 > gray.shape[1] or y1 > gray.shape[0]:
        return 0.0
    patch = gray[y0:y1, x0:x1].astype(np.float32)
    ys, xs = np.mgrid[y0:y1, x0:x1]
    away = np.hypot(xs - cx, ys - cy)
    inside = patch[away <= 0.6 * radius]
    ring = patch[(away >= 1.6 * radius) & (away <= 2.4 * radius)]
    if inside.size == 0 or ring.size == 0 or ring.mean() < 1.0:
        return 0.0
    return float((ring.mean() - inside.mean()) / ring.mean())


def dot_on_show(gray, run, to_picture, lens):
    """Which of the run's dots is on show in this frame (its place in
    the order), or None."""
    centres = np.float32(run.dots)
    edges = centres + np.float32([fixation.dot_radius(run), 0.0])
    carried = lens.redo(cv2.perspectiveTransform(
        np.vstack([centres, edges]).reshape(-1, 1, 2),
        to_picture).reshape(-1, 2))
    here, rims = carried[:len(centres)], carried[len(centres):]
    contrasts = [_contrast(gray, c, float(np.linalg.norm(rim - c)))
                 for c, rim in zip(here, rims)]
    best = int(np.argmax(contrasts))
    return best if contrasts[best] >= MIN_CONTRAST else None


def watch(rec, run, first, last, lens, progress=None) -> list:
    """A Watched for every frame from `first` to `last` in which the
    markers place the run's screen."""
    layout = fixation.layout(run)
    finder = screen.MarkerFinder()
    out = []
    cap = cv2.VideoCapture(rec.video_path)
    try:
        for n in range(last + 1):          # frames are counted, not sought:
            if not cap.grab():             # seeking can land a frame out
                break
            if n < first:
                continue
            ok, frame = cap.retrieve()
            if not ok:
                continue
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            fitted = screen.fit(finder.find(gray, layout.markers), layout,
                                lens)
            if fitted is not None:
                out.append(Watched(n, fitted.to_picture, dot_on_show(
                    gray, run, fitted.to_picture, lens)))
            if progress is not None and n % 30 == 0:
                progress(n, last + 1)
    finally:
        cap.release()
    return out


# --- 3. gaze against dot ------------------------------------------------------

def dot_samples(rec, run, watched, lens, settle=SETTLE_SECONDS) -> dict:
    """{dot: (gaze, target)}: for each dot seen, the gaze samples taken
    while it was on show and settled on, and where the dot was in the
    picture in each sample's frame. Both (n, 2), unbent picture pixels."""
    by_frame = {w.frame: w for w in watched if w.dot is not None}
    onset = {}
    for w in watched:
        if w.dot is not None:
            t = float(rec.frame_times[w.frame])
            onset[w.dot] = min(onset.get(w.dot, t), t)
    frames = rec.frame_at(rec.gaze_times)
    gaze, target = collections.defaultdict(list), collections.defaultdict(list)
    for i, frame in enumerate(frames):
        w = by_frame.get(int(frame))
        if (w is None or not rec.worn[i]
                or not np.all(np.isfinite(rec.gaze_xy[i]))
                or rec.gaze_times[i] < onset[w.dot] + settle):
            continue
        gaze[w.dot].append(rec.gaze_xy[i])
        target[w.dot].append(cv2.perspectiveTransform(
            np.float32(run.dots[w.dot]).reshape(1, 1, 2),
            w.to_picture).reshape(2))
    return {dot: (lens.undo(gaze[dot]), np.float32(target[dot]))
            for dot in gaze}


def dot_points(samples) -> tuple:
    """(gaze, target): one point per usable dot, each (n, 2). A dot needs
    enough samples and a steady eye; samples far from the dot's usual
    offset (a glance away, a blink's edge) are dropped first."""
    gaze, target = [], []
    for dot in sorted(samples):
        g, t = samples[dot]
        if len(g) < MIN_SAMPLES:
            continue
        offset = t - g
        away = np.linalg.norm(offset - np.median(offset, axis=0), axis=1)
        spread = float(np.median(away))
        if spread > MAX_SPREAD_PX:
            continue
        keep = away <= max(3.0 * spread, 3.0)
        gaze.append(g[keep].mean(axis=0))
        target.append(t[keep].mean(axis=0))
    return (np.float64(gaze).reshape(-1, 2), np.float64(target).reshape(-1, 2))


# --- 4. the correction --------------------------------------------------------

def _solve(kind, gaze, target) -> np.ndarray:
    if kind == SHIFT:
        matrix = np.float64(IDENTITY)
        matrix[:, 2] = (target - gaze).mean(axis=0)
        return matrix
    design = np.hstack([gaze, np.ones((len(gaze), 1))])
    solved, *_ = np.linalg.lstsq(design, target, rcond=None)
    return solved.T


def _carry(matrix, points) -> np.ndarray:
    matrix = np.float64(matrix)
    return np.float64(points) @ matrix[:, :2].T + matrix[:, 2]


def _left_out_error(kind, gaze, target) -> float:
    """Mean distance from corrected gaze to dot, each dot corrected by a
    fit to the OTHER dots."""
    errors = []
    for k in range(len(gaze)):
        others = np.arange(len(gaze)) != k
        matrix = _solve(kind, gaze[others], target[others])
        errors.append(np.linalg.norm(_carry(matrix, gaze[k:k + 1])[0]
                                     - target[k]))
    return float(np.mean(errors))


def fit(gaze, target, run_name="") -> Correction:
    """The correction that one point per dot (`dot_points`) supports."""
    dots = len(gaze)
    if dots < MIN_DOTS:
        return Correction(
            NONE, IDENTITY, run_name, dots, None, None,
            f"only {dots} of its dots gave steady gaze to compare; "
            f"{MIN_DOTS} are needed")
    before = float(np.linalg.norm(target - gaze, axis=1).mean())
    kind, after = NONE, before
    shifted = _left_out_error(SHIFT, gaze, target)
    if shifted <= MIN_GAIN * before:
        kind, after = SHIFT, shifted
    if dots >= MIN_DOTS_STRETCH:
        stretched = _left_out_error(STRETCH, gaze, target)
        if stretched <= STRETCH_GAIN * min(after, shifted):
            kind, after = STRETCH, stretched
    if kind == NONE:
        return Correction(
            NONE, IDENTITY, run_name, dots, before, before,
            "correcting did not bring the gaze nearer to dots left out of "
            f"the fit (it was {before:.1f} pixels off them, and "
            f"{shifted:.1f} with a shift)")
    matrix = _solve(kind, gaze, target)
    return Correction(kind, tuple(tuple(float(v) for v in row)
                                  for row in matrix),
                      run_name, dots, before, after, "")


def apply(correction, xy, lens) -> np.ndarray:
    """Gaze (picture pixels) with the correction applied."""
    xy = np.float32(xy).reshape(-1, 2)
    if correction is None or correction.kind == NONE or len(xy) == 0:
        return xy
    out = xy.copy()
    real = np.all(np.isfinite(xy), axis=1)
    if real.any():
        out[real] = lens.redo(_carry(correction.matrix, lens.undo(xy[real])))
    return out


# --- keeping it, and using it -------------------------------------------------

def path_for(recording_path) -> str:
    return os.path.join(recording_path, FILE_NAME)


def save(correction, path) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"kind": correction.kind,
                   "matrix": [list(row) for row in correction.matrix],
                   "run": correction.run, "dots": correction.dots,
                   "error_before_px": correction.before,
                   "error_after_px": correction.after,
                   "note": correction.note}, f, indent=1)


def load(path):
    """The kept correction, or None when there is none or it cannot be
    read (it is then worked out again)."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        matrix = tuple(tuple(float(v) for v in row) for row in data["matrix"])
        if (data["kind"] not in (NONE, SHIFT, STRETCH)
                or len(matrix) != 2 or any(len(row) != 3 for row in matrix)):
            return None
        return Correction(data["kind"], matrix, str(data.get("run", "")),
                          int(data.get("dots", 0)),
                          data.get("error_before_px"),
                          data.get("error_after_px"),
                          str(data.get("note", "")))
    except (OSError, ValueError, KeyError, TypeError):
        return None


def _unsaved(seen, runs_folder):
    """What to say of a video that shows no SAVED run: None when it
    shows no fixation screen at all; when its markers are a fixation
    screen's, a Correction of kind NONE whose note says where the run's
    file is to be had. It is not kept: the next Track looks again."""
    numbers = _reliable(seen)
    if len(numbers) < fixation.MIN_SHARED:
        return None
    return Correction(
        NONE, IDENTITY, "", 0, None, None,
        "The video shows a fixation screen (markers "
        + ", ".join(str(n) for n in numbers) + ") whose run is not saved "
        "on this computer, so the gaze could not be compared with its "
        "dots. Copy that run's file from the fixation_runs folder of the "
        f"computer that showed it into {runs_folder or fixation.FOLDER}, "
        "then Track again.")


def for_recording(rec, runs_folder=None, progress=None):
    """This recording's correction: the kept one, else worked out from
    the fixation run its video shows and kept. None when the video shows
    no fixation screen; kind NONE with a note when it shows one that
    cannot be used. Where the screen was in each frame is kept for the
    viewer (fixation_seen.py); a correction kept before that was done
    has it added, and is itself left as it is."""
    path = path_for(rec.path)
    seen_path = fixation_seen.path_for(rec.path)
    kept = load(path)
    if kept is not None and os.path.exists(seen_path):
        return kept
    runs = fixation.saved(runs_folder)
    if kept is not None:
        runs = [run for run in runs if run.name == kept.run]
    markers = fixation_seen.markers(rec) if runs or kept is None else {}
    found = find_run(rec, runs, markers)
    if found is None:
        return kept if kept is not None else _unsaved(markers, runs_folder)
    run, first, last = found
    lens = screen.Lens(rec.camera_matrix, rec.distortion)
    watched = watch(rec, run, first, last, lens, progress)
    try:
        fixation_seen.write(seen_path,
                            fixation_seen.seen_in(run, watched, lens))
    except OSError:
        pass                       # the viewer then outlines nothing
    if kept is not None:
        return kept
    gaze, target = dot_points(dot_samples(rec, run, watched, lens))
    correction = fit(gaze, target, run.name)
    try:
        save(correction, path)
    except OSError:
        pass                       # a recording folder that cannot be
    return correction              # written to: worked out again next time


def correct(rec, correction) -> bool:
    """Put the corrected gaze in `rec` (keeping the glasses' own as
    rec.raw_gaze_xy); whether anything was changed."""
    if correction is None or correction.kind == NONE:
        return False
    rec.raw_gaze_xy = rec.gaze_xy
    rec.gaze_xy = apply(correction, rec.gaze_xy,
                        screen.Lens(rec.camera_matrix, rec.distortion))
    return True


def raw_columns(rec) -> list:
    """The extra column names a results file of this recording needs."""
    return [] if rec.raw_gaze_xy is None else list(RAW_COLUMNS)


def raw_cells(rec, index) -> list:
    """Sample `index`'s cells for those columns."""
    if rec.raw_gaze_xy is None:
        return []
    return [f"{value:.1f}" for value in rec.raw_gaze_xy[index]]


def _what(correction) -> str:
    matrix = np.float64(correction.matrix)
    return (f"shifted by ({matrix[0, 2]:+.1f}, {matrix[1, 2]:+.1f}) picture "
            "pixels" if correction.kind == SHIFT
            else "shifted and stretched")


def short(correction, corrected) -> str:
    """One line for the viewer. `corrected`: whether the run on show
    wrote corrected gaze; `correction` is the recording's kept one (or
    None), which a run made before it was kept, or after it was deleted,
    need not match."""
    if corrected:
        if correction is None or correction.kind == NONE:
            return "Gaze corrected in this run."
        return (f"Gaze corrected: {_what(correction)} (fixation run "
                f"{correction.run}: {correction.before:.0f} to "
                f"{correction.after:.0f} pixels from its dots).")
    if correction is not None and correction.kind == NONE and correction.run:
        return (f"Gaze not corrected: fixation run {correction.run} was "
                f"seen, but {correction.note}.")
    return "Gaze not corrected."


def describe(correction) -> str:
    """The summary's lines about the correction."""
    if correction is None:
        return "Gaze correction: none. The video shows no fixation screen."
    if correction.kind == NONE and not correction.run:
        return "Gaze correction: none. " + correction.note
    if correction.kind == NONE:
        return (f"Gaze correction: none. The video shows fixation run "
                f"{correction.run}, but {correction.note}.")
    what = _what(correction)
    return (f"Gaze correction: {what}, from fixation run {correction.run} "
            f"({correction.dots} dots).\n"
            f"  Gaze was {correction.before:.1f} picture pixels from the "
            f"dots; corrected, {correction.after:.1f} (measured on dots "
            "left out of the fit).\n"
            "  The files' gaze_x, gaze_y are corrected; raw_gaze_x, "
            "raw_gaze_y are the glasses' own.")
