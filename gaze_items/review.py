"""
Which outlines of a finished run deserve a second look, with no window
code.

Every outline a run draws was carried from one of the item's logged
views (items.py), so it should have a SHAPE like one of them: the same
corners, moved, turned and resized, a little bent by the new angle. An
outline whose shape is like none of them is probably wrong (in the runs
looked at, a corner had shot off, or the outline had folded up).

The measure (`misfit`): each outline is centred and brought to one size;
one is then turned onto the other as well as it will go; what is left is
the typical distance between matching corners, in units of the shape's
own radius. 0 is the same shape. On real runs a good outline was within
0.01 to 0.08 of one of its item's views, and every outline looked at
that was FLAG_MISFIT or more away was a mistake.

  to check        the shape is like no logged view of its item
  probably fixed  ... but an outline of this very shape has since been
                  corrected on another frame: the correction is a new
                  angle of the item, which the next Track will know, so
                  this frame likely comes right by itself

Corrected frames and frames marked "not here" are not flagged. Outlines
partly off the picture, or with a side along its edge, are not judged
(their shape is the edge's doing), nor those with a corner count no view
of the item has.

These are hints, never changes: nothing here alters an outline or a
result. A well-shaped outline in the WRONG PLACE is not caught.
"""

import collections

import numpy as np

from gaze_items import absent, onscreen

FLAG_MISFIT = 0.2       # this far from every logged shape: to check
SAME_MISFIT = 0.1       # this near a corrected mistake: probably fixed
MIN_IN_VIEW = 0.9       # outlines less in the picture are not judged
GAP_FRAMES = 5          # flagged frames this near are one stretch

CHECK = "to check"
FIXED = "probably fixed"

# A run of flagged frames of one item: `worst` is the frame in it whose
# outline is least like any logged shape.
Stretch = collections.namedtuple("Stretch", "name first last worst state")


def unit(outline) -> np.ndarray:
    """An outline's shape with its place and size taken out: its corners
    as complex numbers, centred, at a typical distance of 1 from the
    centre."""
    points = np.asarray(outline, dtype=float)
    z = points[:, 0] + 1j * points[:, 1]
    z = z - z.mean()
    return z / max(float(np.sqrt((np.abs(z) ** 2).mean())), 1e-9)


def _misfits(shapes, logged) -> np.ndarray:
    """For each of `shapes` (n, k) the least misfit to any of `logged`
    (v, k), both unit shapes with k corners. Turning one unit shape onto
    another as well as it will go leaves a mean squared corner distance
    of 2 - 2|sum(a * conj(b))| / k; the corners may start anywhere round
    the outline, so every starting corner is tried."""
    k = shapes.shape[1]
    best = np.zeros(len(shapes))
    for shift in range(k):
        agreement = np.abs(shapes @ np.conj(np.roll(logged, shift, axis=1)).T)
        best = np.maximum(best, agreement.max(axis=1))
    return np.sqrt(np.maximum(0.0, 2.0 - 2.0 * best / k))


def misfit(a, b) -> float:
    """How unlike two outlines' shapes are (0 the same); infinite when
    they have different numbers of corners."""
    if len(a) != len(b):
        return float("inf")
    return float(_misfits(unit(a)[None, :], unit(b)[None, :])[0])


def _by_count(outlines) -> dict:
    """{corner count: (n, k) unit shapes} of some outlines."""
    groups = collections.defaultdict(list)
    for outline in outlines:
        if len(outline) >= 3:
            groups[len(outline)].append(unit(outline))
    return {k: np.array(shapes) for k, shapes in groups.items()}


class Review:
    def __init__(self, locations, size=None, least_in_view=MIN_IN_VIEW):
        """`locations`: the run's, per frame {name: Location or None}.
        `size`: the picture's (width, height), when known."""
        self.locations = locations
        self.flags = {}          # (frame, name) -> misfit, FLAG_MISFIT up
        self.states = {}         # (frame, name) -> CHECK or FIXED
        self.stretches = []      # Stretch, in frame order
        # The outlines that can be judged, per item and corner count.
        found = collections.defaultdict(lambda: ([], []))
        for frame, here in enumerate(locations):
            for name, location in here.items():
                if (location is not None and len(location.outline) >= 3
                        and location.in_view >= least_in_view
                        and not onscreen.at_edge(location.outline, size)):
                    frames, shapes = found[(name, len(location.outline))]
                    frames.append(frame)
                    shapes.append(unit(location.outline))
        self._found = {key: (frames, np.array(shapes))
                       for key, (frames, shapes) in found.items()}

    def update(self, views, spans=(), limit=FLAG_MISFIT, same=SAME_MISFIT,
               gap=GAP_FRAMES) -> None:
        """Judge the run against `views` (items.View: every shape logged
        now, corrections made since the run among them) and the "not
        here" `spans` there are now."""
        logged = collections.defaultdict(list)
        for view in views:
            logged[view.name].append(view.outline)
        corrected = {(view.frame, view.name) for view in views}
        self.flags, self.states = {}, {}
        for (name, k), (frames, shapes) in self._found.items():
            known = _by_count(logged.get(name, ())).get(k)
            if known is None:
                continue
            # The run's outlines on the frames that now have a view of
            # this item: where they were wrong, the mistakes corrected.
            mistakes = _by_count(
                self.locations[f][name].outline for f in frames
                if (f, name) in corrected).get(k)
            away = _misfits(shapes, known)
            near = (_misfits(shapes, mistakes) if mistakes is not None
                    else np.full(len(frames), np.inf))
            for frame, far, like in zip(frames, away, near):
                if (far < limit or (frame, name) in corrected
                        or absent.covering(spans, name, frame) is not None):
                    continue
                self.flags[(frame, name)] = float(far)
                self.states[(frame, name)] = FIXED if like <= same else CHECK
        self.stretches = self._stretches(gap)

    def _stretches(self, gap) -> list:
        out = []
        for name in sorted({name for _f, name in self.states}):
            frames = sorted(f for f, n in self.states if n == name)
            run = [frames[0]]
            for frame in frames[1:] + [None]:
                if (frame is not None and frame - run[-1] <= gap
                        and self.states[(frame, name)]
                        == self.states[(run[0], name)]):
                    run.append(frame)
                    continue
                out.append(Stretch(
                    name, run[0], run[-1],
                    max(run, key=lambda f: self.flags[(f, name)]),
                    self.states[(run[0], name)]))
                run = [frame]
        return sorted(out, key=lambda s: (s.first, s.name))

    def on_frame(self, frame) -> dict:
        """{name: CHECK or FIXED} for the outlines flagged on `frame`."""
        return {name: state for (f, name), state in self.states.items()
                if f == frame}

    def frames(self, state=CHECK) -> list:
        """The frame to go to for each stretch in `state` (its worst),
        in order."""
        return sorted({s.worst for s in self.stretches if s.state == state})

    def text(self) -> str:
        """How many stretches there are of each kind; "" with none."""
        check = sum(s.state == CHECK for s in self.stretches)
        fixed = len(self.stretches) - check
        said = []
        if check:
            said.append(f"{check} stretch{'es' if check != 1 else ''} "
                        "to check")
        if fixed:
            said.append(f"{fixed} probably fixed")
        return ", ".join(said)

    def frame_text(self, frame) -> str:
        """What to say about the frame on show; "" when nothing on it is
        flagged."""
        here = self.on_frame(frame)
        said = []
        check = sorted(n for n, s in here.items() if s == CHECK)
        fixed = sorted(n for n, s in here.items() if s == FIXED)
        if check:
            said.append("Check: " + ", ".join(check)
                        + " (shape unlike its angles)")
        if fixed:
            said.append("Probably fixed by a correction: "
                        + ", ".join(fixed))
        return ".  ".join(said)
