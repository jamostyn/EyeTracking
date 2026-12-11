"""
Find each item in each video frame.

An item is known by its VIEWS (items.View): its outline on a reference
frame. An item can have any number of views -- the same thing from
several angles -- and every one of them is tried on every frame; the
view that fits best is the one used. From each view two sets of SIFT
features are kept: those ON the item, and those in its NEIGHBOURHOOD
(the item and what lies around it). For a new frame the item is looked
for in this order, and the first that succeeds is used:

  direct   the item's own features are matched to the frame and a
           perspective transform fitted (RANSAC). The outline is the
           reference outline carried through it. Best: it follows the item
           itself, wherever it has moved to.
  nearby   too few of the item's own features matched (a plain or small
           item, or one partly covered): the neighbourhood's features are
           matched instead. Right as long as the item has not moved
           relative to what surrounds it.
  flow     neither matched, but the item was found in the previous frame:
           points on and round it are followed from that frame to this one
           (optical flow) and the outline moved with them. At most
           `max_flow_frames` in a row, so a guess does not drift for long.

A nearby or flow outline is a deduction -- "it should be here" -- so it is
CHECKED: the picture inside it must look like the item (`likeness`, the
correlation of the two pictures brought to the same shape, at least
`min_likeness`). That is what turns "the phone is under a hand" and "the
laptop has been picked up" into not found, instead of an outline round
whatever is there now. A direct find needs no check: the item's own
features were just seen.

Otherwise the item is NOT FOUND in the frame: out of view, covered, moved
and unrecognisable, or too blurred. That is an answer, not an error --
nothing is guessed.

A found outline also says how much of it lies inside the picture
(`in_view`): an item half off the edge is still found, by the half that
shows.

An outline is any closed shape of three or more points. It is carried
into each frame by the fitted transform, point by point, so its shape is
right for a flat thing seen from a new angle and only roughly right for a
solid one (see README, "What it cannot do"). The upright box round the
reference outline is carried with it (`Location.frame`); the appearance
check looks inside that box, counting only the pixels inside the outline.

Why not one transform for the whole scene: a desk, a screen standing on
it and a wall are different planes, and the head moves between them, so
no single transform puts all of them in the right place.

Finding a frame's features is most of the work (four fifths of a run's
time, measured) and owes nothing to the frame before, so `features_ahead`
finds them for several frames at once, in other threads, while this
thread fits the frames one after another as before. The features are
the same either way, so the answers are too.

While those threads run, Python's clearing-out of unreachable objects
(gc) is not left to start by itself: it starts in whichever thread
happens to be making objects, so it would start in those threads, and a
window (Tk) object cleared away in a thread other than its own stops
the whole program ("Tcl_AsyncDelete: async handler deleted by the wrong
thread": the tests' windows did exactly that). It is run from the
calling thread instead, every `COLLECT_EVERY` pictures -- the thread it
ran in before there were other threads.
"""

import collections
import concurrent.futures
import contextlib
import gc
import time

import cv2
import numpy as np

from gaze_items import cpu, speedlog

# Where an item is in one frame. `outline` is its shape there (n, 2);
# `frame` is the four corners of the upright box round its reference
# outline, carried the same way -- what the appearance check and the next
# frame's flow work from (None when read back from a file).
Location = collections.namedtuple(
    "Location", "outline method inliers in_view likeness frame",
    defaults=(None,))

Params = collections.namedtuple("Params", [
    "scale",              # frames are searched at this share of full size
    "max_features",       # SIFT features kept per frame
    "ratio",              # Lowe's ratio test: best match vs second best
    "ransac_px",          # how far a match may sit from the fitted transform
    "min_direct",         # matches agreeing with the transform, item's own
    "min_nearby",         # ... and the neighbourhood's
    "near_expand",        # neighbourhood = outline grown by this x its size
    "near_min_px",        # ... and at least this many pixels each way
    "max_flow_frames",    # frames in a row an item may be carried by flow
    "min_flow_points",
    "min_likeness",       # a nearby or flow outline must look this much
                          # like the item (correlation, -1 to 1)
])
# min_likeness 0.35: on the first recording tried (2 Dec 2026, eight items,
# 114 s) right outlines scored 0.8 and up, and outlines left behind by an
# item that had been covered or moved scored 0.06 to 0.21.
DEFAULTS = Params(scale=0.5, max_features=6000, ratio=0.75, ransac_px=4.0,
                  min_direct=10, min_nearby=14, near_expand=0.75,
                  near_min_px=120, max_flow_frames=15, min_flow_points=8,
                  min_likeness=0.35)

METHOD_DIRECT, METHOD_NEARBY, METHOD_FLOW = "direct", "nearby", "flow"
# Never the tracker's own: an outline drawn by hand in the results viewer
# on a frame where the run had none for that item (adjust.py).
METHOD_DRAWN = "drawn"


class ReferenceError_(ValueError):
    """An item is marked where its reference frame does not show it."""


def to_gray(frame):
    return frame if frame.ndim == 2 else cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)


def features(gray, params=DEFAULTS):
    """SIFT keypoint positions (n, 2) in FULL-size pixels and their
    descriptors (n, 128), found on the frame shrunk by `params.scale`."""
    small = gray if params.scale == 1.0 else cv2.resize(
        gray, None, fx=params.scale, fy=params.scale,
        interpolation=cv2.INTER_AREA)
    sift = cv2.SIFT_create(nfeatures=params.max_features)
    keypoints, descriptors = sift.detectAndCompute(small, None)
    if descriptors is None:
        return np.zeros((0, 2), np.float32), np.zeros((0, 128), np.float32)
    points = np.float32([k.pt for k in keypoints]) / params.scale
    return points, descriptors


def at_once() -> int:
    """How many frames to find features in at the same time: cpu.py's
    answer (a core each but one, eight at most, fewer when the person
    has asked for the job to keep to fewer cores)."""
    return cpu.at_once()


def _features_of(picture, params):
    began = time.perf_counter()
    found = features(to_gray(picture), params)
    speedlog.add("finding features", time.perf_counter() - began)
    return found


COLLECT_EVERY = 300     # pictures between clearings-out (about 5 s)


@contextlib.contextmanager
def _clearing_out_here():
    """No clearing-out of unreachable objects starts by itself inside
    this block (see the top of the file); it is left as it was found
    afterwards."""
    was_on = gc.isenabled()
    gc.disable()
    try:
        yield
    finally:
        if was_on:
            gc.enable()


def features_ahead(pictures, params=DEFAULTS, workers=None):
    """`pictures` gives (key, picture or None) in order; this gives
    (key, picture, the picture's `features`) in the same order, None for
    no picture. The features of the pictures to come are found
    meanwhile, in `workers` other threads (`at_once()` unless given). At
    most 2 x `workers` pictures are held at a time: a video is never
    read whole into memory. A failure in a thread is raised here, at
    that picture's turn. A job kept to one core (cpu.py) gets no other
    thread at all, unless `workers` asks for some: each picture's
    features are found here, at its turn."""
    if workers is None and cpu.cores() == 1:
        for key, picture in pictures:
            yield key, picture, (None if picture is None
                                 else _features_of(picture, params))
        return
    workers = workers or at_once()
    waiting = collections.deque()       # (key, picture, its features to be)
    given = 0

    def first():
        nonlocal given
        key, picture, job = waiting.popleft()
        found = job.result() if job is not None else None
        given += 1
        if given % COLLECT_EVERY == 0:
            gc.collect()                # here, never in the other threads
        return key, picture, found

    # Each thread takes the job's low priority (cpu.py): on macOS a
    # thread does not get it from the thread that starts it.
    with _clearing_out_here(), \
            concurrent.futures.ThreadPoolExecutor(
                workers, initializer=cpu.ease_thread) as pool:
        try:
            for key, picture in pictures:
                waiting.append((key, picture, None if picture is None else
                                pool.submit(_features_of, picture, params)))
                if len(waiting) >= 2 * workers:
                    yield first()
            while waiting:
                yield first()
        finally:                        # stopped early: start no more
            for _key, _picture, job in waiting:
                if job is not None:
                    job.cancel()


def polygon_area(quad) -> float:
    x, y = quad[:, 0], quad[:, 1]
    return 0.5 * abs(float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1))))


# A corner this near the picture's edge (pixels) is taken to be ON it
# when an outline is cut for show: a side lying along the edge comes back
# from a transform a hair inside at one end and a hair outside at the
# other, and cutting that as it stands would leave a stray corner where
# it crosses.
EDGE_SNAP = 0.5


def clipped(outline, size, snap=0.0) -> np.ndarray:
    """The part of an outline inside a picture of `size` (width, height),
    as an outline: each of the picture's four edges cuts off what lies
    beyond it (Sutherland-Hodgman). Works for outlines that are not
    convex; (0, 2) when nothing is left. Corners within `snap` pixels
    of an edge are put on it first."""
    w, h = size
    points = [tuple(map(float, p)) for p in outline]
    if snap:
        points = [tuple(limit if abs(value - limit) <= snap else value
                        for value, limit in ((x, 0.0 if x < w / 2 else w),
                                             (y, 0.0 if y < h / 2 else h)))
                  for x, y in points]
    # (axis, limit, keep the side where coordinate <= limit?)
    for axis, limit, below in ((0, 0.0, False), (0, float(w), True),
                               (1, 0.0, False), (1, float(h), True)):
        kept = []
        for i, here in enumerate(points):
            before = points[i - 1]
            here_in = here[axis] <= limit if below else here[axis] >= limit
            before_in = (before[axis] <= limit if below
                         else before[axis] >= limit)
            if here_in != before_in:            # the edge crosses the cut
                t = (limit - before[axis]) / (here[axis] - before[axis])
                crossing = [before[0] + t * (here[0] - before[0]),
                            before[1] + t * (here[1] - before[1])]
                crossing[axis] = limit          # exactly on it, not a hair off
                kept.append(tuple(crossing))
            if here_in:
                kept.append(here)
        points = kept
        if not points:
            break
    return np.float32(points).reshape(-1, 2)


def share_in_view(outline, size) -> float:
    """The share of an outline's area that lies inside a picture of
    `size` (width, height); 0 when it is wholly outside."""
    area = polygon_area(np.float32(outline))
    if area <= 0:
        return 0.0
    inside = clipped(outline, size)
    return float(min(1.0, polygon_area(inside) / area)) if len(inside) else 0.0


def bounding_frame(outline) -> np.ndarray:
    """The four corners of the upright box round an outline."""
    x0, y0 = np.float32(outline).min(axis=0)
    x1, y1 = np.float32(outline).max(axis=0)
    return np.float32([[x0, y0], [x1, y0], [x1, y1], [x0, y1]])


_PATCH = 48
_PATCH_SQUARE = np.float32([[0, 0], [_PATCH, 0], [_PATCH, _PATCH], [0, _PATCH]])


def patch(gray, quad):
    """The picture inside a four-cornered frame, pulled to a small square
    and softened: what `likeness` compares."""
    square = cv2.warpPerspective(
        gray, cv2.getPerspectiveTransform(np.float32(quad), _PATCH_SQUARE),
        (_PATCH, _PATCH), flags=cv2.INTER_AREA)
    return cv2.GaussianBlur(square, (0, 0), 1.5).astype(np.float32)


def patch_mask(outline, frame) -> np.ndarray:
    """Which pixels of a patch taken from `frame` lie inside `outline`:
    for a shape that does not fill its box, the corners of the box show
    the background, which must not count for or against the item."""
    to_patch = cv2.getPerspectiveTransform(np.float32(frame), _PATCH_SQUARE)
    inside = cv2.perspectiveTransform(
        np.float32(outline).reshape(-1, 1, 2), to_patch)
    mask = np.zeros((_PATCH, _PATCH), np.uint8)
    cv2.fillPoly(mask, [np.int32(np.round(inside))], 1)
    return mask.astype(bool)


def likeness(a, b, mask=None) -> float:
    """How alike two patches are, -1 to 1: their correlation once each
    one's average brightness is taken off (so a dimmer room does not
    count as a different item). With `mask`, only those pixels count."""
    if mask is not None:
        if mask.sum() < 16:                    # too little to judge by
            return 0.0
        a, b = a[mask], b[mask]
    a = a - a.mean()
    b = b - b.mean()
    scale = float(np.sqrt((a * a).sum() * (b * b).sum()))
    return float((a * b).sum() / scale) if scale > 0 else 0.0


def sane(quad, ref_quad) -> bool:
    """Whether a transformed outline is a believable view of the item:
    still convex, not turned inside out, and neither a speck nor a blow-up
    of the reference outline. A bad fit usually fails one of these."""
    if not np.all(np.isfinite(quad)):
        return False
    if not cv2.isContourConvex(np.float32(quad).reshape(-1, 1, 2)):
        return False
    ref_area, area = polygon_area(ref_quad), polygon_area(quad)
    if ref_area <= 0 or not 0.04 <= area / ref_area <= 25.0:
        return False

    # Same way round (a mirror image means the fit flipped the plane).
    def signed(q):
        x, y = q[:, 0], q[:, 1]
        return float(np.dot(x, np.roll(y, -1)) - np.dot(y, np.roll(x, -1)))
    return signed(quad) * signed(ref_quad) > 0


def on_screen(location, size):
    """A Location with its outline cut to a picture of `size` (width,
    height): where an item runs off the picture its outline lies flat
    along that edge, so every corner is in the picture and can be
    reached. None for None, or when nothing of it is in the picture.
    `in_view` still says how much of the WHOLE outline was in the
    picture."""
    if location is None:
        return None
    cut = clipped(location.outline, size, EDGE_SNAP)
    if len(cut) < 3 or polygon_area(cut) <= 0:
        return None
    return location._replace(outline=cut)


class _View:
    """One reference view of an item, ready for matching."""

    def __init__(self, view, gray, params, frame_features=None):
        self.outline = np.float32(view.outline)
        # Only the part of the item in the picture (items.py): tried
        # after the item's whole views.
        self.partial = bool(getattr(view, "partial", False))
        self.frame = bounding_frame(self.outline)
        size = (gray.shape[1], gray.shape[0])
        if share_in_view(self.outline, size) < 0.5:
            raise ReferenceError_(
                f"\"{view.name}\" is marked on frame {view.frame} at a "
                "place that is mostly outside the picture, so there is "
                "nothing there to learn it from. Mark it on a frame that "
                "shows it.")
        points, descriptors = (frame_features if frame_features is not None
                               else features(gray, params))
        inside = np.array([cv2.pointPolygonTest(self.outline, (float(x), float(y)),
                                                False) >= 0
                           for x, y in points], bool)
        x0, y0 = self.outline.min(axis=0)
        x1, y1 = self.outline.max(axis=0)
        grow_x = max(params.near_min_px, params.near_expand * (x1 - x0))
        grow_y = max(params.near_min_px, params.near_expand * (y1 - y0))
        near = ((points[:, 0] >= x0 - grow_x) & (points[:, 0] <= x1 + grow_x)
                & (points[:, 1] >= y0 - grow_y) & (points[:, 1] <= y1 + grow_y))
        self.own = (points[inside], descriptors[inside])
        self.near = (points[near], descriptors[near])
        self.patch = patch(gray, self.frame)
        self.mask = patch_mask(self.outline, self.frame)

    def carried(self, transform) -> tuple:
        """(outline, frame) of this view as a perspective transform puts
        them in another picture."""
        def move(points):
            return cv2.perspectiveTransform(
                points.reshape(-1, 1, 2), transform).reshape(-1, 2)
        return move(self.outline), move(self.frame)


def _fit(ref_points, ref_desc, points, desc, params, matcher):
    """(transform, matches agreeing with it) from one set of reference
    features to a frame's, or (None, 0)."""
    if len(ref_desc) < 4 or len(desc) < 4:
        return None, 0
    pairs = matcher.knnMatch(ref_desc, desc, k=2)
    good = [p[0] for p in pairs
            if len(p) == 2 and p[0].distance < params.ratio * p[1].distance]
    if len(good) < 4:
        return None, 0
    src = np.float32([ref_points[m.queryIdx] for m in good]).reshape(-1, 1, 2)
    dst = np.float32([points[m.trainIdx] for m in good]).reshape(-1, 1, 2)
    transform, agree = cv2.findHomography(src, dst, cv2.RANSAC,
                                          params.ransac_px)
    if transform is None:
        return None, 0
    return transform, int(agree.sum())


class Tracker:
    """Follows every item through frames given in order.

    `views` are items.View; `reference_frames` maps a frame number to that
    frame's picture (colour or gray) for every frame a view names."""

    def __init__(self, views, reference_frames, params=DEFAULTS):
        self.params = params
        self.matcher = cv2.BFMatcher(cv2.NORM_L2)
        self.names = []
        self.views = {}
        # A reference frame's features, worked out once however many
        # items are marked on it (twelve items found on one frame would
        # otherwise search that frame twelve times).
        self._reference_features = {}
        grays = {n: to_gray(f) for n, f in reference_frames.items()}
        for v in views:
            self.add(v, grays[v.frame])
        self._previous_gray = None
        self._previous = {}                 # name -> Location
        self._flow_run = {}                 # name -> frames carried by flow
        self._last_features = None          # the last frame's (points, desc)

    def add(self, view, picture) -> None:
        """Take on one more view -- of a new item, or another view of one
        already followed -- learned from `picture`, its reference frame."""
        gray = to_gray(picture)
        if view.frame not in self._reference_features:
            self._reference_features[view.frame] = features(gray, self.params)
        learned = _View(view, gray, self.params,
                        self._reference_features[view.frame])
        if view.name not in self.views:
            self.names.append(view.name)
            self.views[view.name] = []
        self.views[view.name].append(learned)

    def forget(self, name) -> None:
        """Drop where an item was in the last frame, so the next frame
        does not carry it on from there: for a frame where it is known
        NOT to be (absent.py)."""
        self._previous.pop(name, None)
        self._flow_run.pop(name, None)

    def by_surroundings(self, name):
        """Where an item's SURROUNDINGS put it in the frame last given to
        `update`, as an outline, whether or not what is there looks like
        the item; None if its surroundings were not recognised. This is
        the "nearby" step without its appearance check: it answers "is
        this the place where that item was", which is how a thing that
        has changed its look (a phone whose screen has lit up) is known
        for the same thing."""
        if self._last_features is None:
            return None
        points, desc = self._last_features
        best = None
        for view in self.views.get(name, ()):
            transform, agree = _fit(*view.near, points, desc, self.params,
                                    self.matcher)
            if transform is None or agree < self.params.min_nearby:
                continue
            outline, frame = view.carried(transform)
            if sane(frame, view.frame) and (best is None or agree > best[1]):
                best = (outline, agree)
        return best[0] if best else None

    def _likeness(self, name, gray, frame) -> float:
        """How much the picture inside a carried `frame` looks like the
        item, by its best-matching view (each judged inside its own
        outline)."""
        try:
            seen = patch(gray, frame)
        except cv2.error:
            return -1.0
        return max(likeness(seen, view.patch, view.mask)
                   for view in self.views[name])

    def _match(self, name, points, desc, gray):
        """The best direct or nearby location of an item in a frame's
        features, as (outline, matches, method, likeness, frame), or
        None. Each way of finding tries the item's whole views first and
        its partial ones only if none of those fits: a partial view's
        outline is only part of the item."""
        best = None
        for method, minimum, partial in (
                (METHOD_DIRECT, self.params.min_direct, False),
                (METHOD_DIRECT, self.params.min_direct, True),
                (METHOD_NEARBY, self.params.min_nearby, False),
                (METHOD_NEARBY, self.params.min_nearby, True)):
            for view in self.views[name]:
                if view.partial != partial:
                    continue
                ref_points, ref_desc = (view.own if method == METHOD_DIRECT
                                        else view.near)
                transform, agree = _fit(ref_points, ref_desc, points, desc,
                                        self.params, self.matcher)
                if transform is None or agree < minimum:
                    continue
                outline, frame = view.carried(transform)
                if not sane(frame, view.frame):
                    continue
                alike = self._likeness(name, gray, frame)
                if (method == METHOD_NEARBY
                        and alike < self.params.min_likeness):
                    continue
                if best is None or agree > best[1]:
                    best = (outline, agree, method, alike, frame)
            if best is not None:
                return best
        return None

    def _flow(self, name, gray):
        """Carry an item's outline from the previous frame to this one by
        following points on and round it, as (outline, points agreeing,
        likeness, frame); None if that cannot be done or what is there
        now does not look like the item."""
        last = self._previous.get(name)
        if (last is None or self._previous_gray is None
                or self._flow_run.get(name, 0) >= self.params.max_flow_frames):
            return None
        quad = last.outline
        if last.frame is None:
            return None
        x0, y0 = quad.min(axis=0) - 40
        x1, y1 = quad.max(axis=0) + 40
        h, w = gray.shape
        x0, y0 = int(max(0, x0)), int(max(0, y0))
        x1, y1 = int(min(w, x1)), int(min(h, y1))
        if x1 - x0 < 8 or y1 - y0 < 8:
            return None
        mask = np.zeros_like(gray)
        mask[y0:y1, x0:x1] = 255
        start = cv2.goodFeaturesToTrack(self._previous_gray, 200, 0.01, 5,
                                        mask=mask)
        if start is None or len(start) < self.params.min_flow_points:
            return None
        moved, found, _ = cv2.calcOpticalFlowPyrLK(self._previous_gray, gray,
                                                   start, None)
        keep = found.ravel() == 1
        if keep.sum() < self.params.min_flow_points:
            return None
        transform, agree = cv2.estimateAffinePartial2D(
            start[keep], moved[keep], method=cv2.RANSAC,
            ransacReprojThreshold=3.0)
        if transform is None or agree.sum() < self.params.min_flow_points:
            return None
        new = cv2.transform(quad.reshape(-1, 1, 2), transform).reshape(-1, 2)
        frame = cv2.transform(last.frame.reshape(-1, 1, 2),
                              transform).reshape(-1, 2)
        alike = self._likeness(name, gray, frame)
        if alike < self.params.min_likeness:
            return None
        return new, int(agree.sum()), alike, frame

    def update(self, frame, ready=None) -> dict:
        """{name: Location or None} for the next frame in order. Each
        outline is cut to the picture (`on_screen`); the whole outline is
        kept here to carry on from. `ready`: the frame's `features`, when
        they were found already (`features_ahead`)."""
        gray = to_gray(frame)
        size = (gray.shape[1], gray.shape[0])
        points, desc = (ready if ready is not None
                        else features(gray, self.params))
        self._last_features = (points, desc)
        found = {}
        for name in self.names:
            location = None
            matched = self._match(name, points, desc, gray)
            if matched is not None:
                quad, agree, method, alike, frame_box = matched
                location = Location(quad, method, agree,
                                    share_in_view(quad, size), alike,
                                    frame_box)
                self._flow_run[name] = 0
            else:
                carried = self._flow(name, gray)
                if carried is not None:
                    quad, agree, alike, frame_box = carried
                    location = Location(quad, METHOD_FLOW, agree,
                                        share_in_view(quad, size), alike,
                                        frame_box)
                    self._flow_run[name] = self._flow_run.get(name, 0) + 1
            found[name] = location
        self._previous_gray = gray
        self._previous = {n: l for n, l in found.items() if l is not None}
        return {name: on_screen(location, size)
                for name, location in found.items()}
