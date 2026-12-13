"""
A screen that shows markers: find it in the scene video and turn gaze
into a position on the screen, in the screen's own pixels.

The screen shows AprilTag markers (family tag36h11) at known places. A
LAYOUT says where: the screen's size and each marker's black square, in
screen pixels. In every video frame the markers are looked for
(`MarkerFinder`); each one found gives four points whose place on the
screen and in the picture are both known, and from all of them the
transform between screen and picture is fitted (`fit`). Gaze goes
through it backwards (`to_screen`).

The lens. A wide scene camera bends straight lines, and a flat screen
only maps to the picture by one transform once that bend is undone. The
recording carries the camera's calibration (recording.py); with it,
marker corners and gaze are first moved to where an unbent camera would
have seen them (`Lens.undo`), and outlines are bent back for drawing
(`Lens.redo`). On the first real recording this brought the markers'
misfit to one flat screen from 3.0 to 2.0 pixels (median). Without a
calibration everything still works, less exactly.

Which way round a marker's corners come. The detector lists a marker's
four corners starting from the marker's OWN first corner. The gang
experiment draws the tags as the AprilTag reference pictures do, which
is half a turn from how OpenCV numbers them, so its markers come back
starting at their bottom-right (`CORNER_TURN` 2; on a real recording the
other three turns misfit by 53 to 75 pixels against 2.9). `best_turn`
measures this from the frames themselves, so a layout drawn the other
way round is read correctly too.

Layout files:
  screen_layout.json   {"screen": [width, height],
                        "markers": [{"id": 0, "black": [x, y, w, h]}, ...]}
  Experiment_Log.csv   a gang-experiment session's event log: its
                       "eye tracking: {...}" line holds the same facts.
"""

import collections
import csv
import json
import os

import cv2
import numpy as np

LAYOUT_NAME = "screen_layout.json"
GANGS_PREFIX = "eye tracking: "
CORNER_TURN = 2
MIN_MARKERS = 2            # markers a frame needs for the screen to be
                           # placed by them alone
MAX_MISFIT_PX = 8.0        # mean distance a marker corner may sit from
                           # the fitted transform (picture pixels)

Layout = collections.namedtuple("Layout", "width height markers surface")
Fit = collections.namedtuple("Fit", "to_picture markers misfit")


class LayoutError(ValueError):
    pass


def _layout(width, height, markers, surface=None) -> Layout:
    markers = {int(k): tuple(float(v) for v in box)
               for k, box in markers.items()}
    if not markers or width <= 0 or height <= 0:
        raise LayoutError("A screen layout needs the screen's size and at "
                          "least one marker.")
    if surface is None:                    # the box round the markers
        x0 = min(b[0] for b in markers.values())
        y0 = min(b[1] for b in markers.values())
        x1 = max(b[0] + b[2] for b in markers.values())
        y1 = max(b[1] + b[3] for b in markers.values())
        surface = (x0, y0, x1 - x0, y1 - y0)
    return Layout(float(width), float(height), markers,
                  tuple(float(v) for v in surface))


def from_data(data) -> Layout:
    """A layout from the contents of a screen_layout.json, or of a gang
    experiment's "eye tracking:" line (which says "window" for screen)."""
    try:
        width, height = data.get("screen") or data["window"]
        markers = {m["id"]: m["black"] for m in data["markers"]}
        return _layout(width, height, markers, data.get("surface"))
    except (KeyError, TypeError, ValueError) as e:
        if isinstance(e, LayoutError):
            raise
        raise LayoutError(
            f"This is not a screen layout ({e!r}). It needs \"screen\": "
            "[width, height] and \"markers\": [{\"id\": 0, \"black\": "
            "[x, y, w, h]}, ...].") from e


def load(path) -> Layout:
    """A layout from a screen_layout.json, or from a gang-experiment
    Experiment_Log.csv (a session run with Eye tracking ticked)."""
    try:
        if path.lower().endswith(".csv"):
            with open(path, newline="", encoding="utf-8") as f:
                for row in csv.DictReader(f):
                    value = row.get("log_value") or ""
                    if value.startswith(GANGS_PREFIX):
                        return from_data(json.loads(value[len(GANGS_PREFIX):]))
            raise LayoutError(
                f"{os.path.basename(path)} has no \"eye tracking:\" line: "
                "that session was not run with Eye tracking ticked, so it "
                "showed no markers.")
        with open(path, encoding="utf-8") as f:
            return from_data(json.load(f))
    except (OSError, ValueError) as e:
        if isinstance(e, LayoutError):
            raise
        raise LayoutError(f"Could not read {path}: {e}") from e


def save(path, layout: Layout) -> None:
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"screen": [layout.width, layout.height],
                   "markers": [{"id": i, "black": list(box)}
                               for i, box in sorted(layout.markers.items())],
                   "surface": list(layout.surface)}, f, indent=1)


def marker_corners(layout: Layout) -> dict:
    """{id: its black square's corners on the screen, clockwise from the
    top left}."""
    out = {}
    for marker, (x, y, w, h) in layout.markers.items():
        out[marker] = np.float32([[x, y], [x + w, y], [x + w, y + h],
                                  [x, y + h]])
    return out


def screen_corners(layout: Layout) -> np.ndarray:
    return np.float32([[0, 0], [layout.width, 0],
                       [layout.width, layout.height], [0, layout.height]])


class Lens:
    """The scene camera's bend, undone and redone. With no calibration
    both leave points as they are."""

    def __init__(self, camera_matrix=None, distortion=None):
        self.known = camera_matrix is not None and distortion is not None
        self.matrix = None if not self.known else np.float64(camera_matrix)
        self.coefficients = None if not self.known else np.float64(distortion)

    def undo(self, points) -> np.ndarray:
        """Picture pixels -> where an unbent camera would have put them."""
        points = np.float32(points).reshape(-1, 2)
        if not self.known or len(points) == 0:
            return points
        return cv2.undistortPoints(
            points.reshape(-1, 1, 2), self.matrix, self.coefficients,
            P=self.matrix).reshape(-1, 2)

    def redo(self, points) -> np.ndarray:
        """The inverse of `undo`: unbent pixels -> picture pixels."""
        points = np.float32(points).reshape(-1, 2)
        if not self.known or len(points) == 0:
            return points
        fx, fy = self.matrix[0, 0], self.matrix[1, 1]
        cx, cy = self.matrix[0, 2], self.matrix[1, 2]
        rays = np.float64([[(x - cx) / fx, (y - cy) / fy, 1.0]
                           for x, y in points])
        bent, _ = cv2.projectPoints(rays, np.zeros(3), np.zeros(3),
                                    self.matrix, self.coefficients)
        return np.float32(bent.reshape(-1, 2))


class MarkerFinder:
    """Finds tag36h11 markers in a gray picture. The settings are looser
    than OpenCV's defaults: on the first real recording the defaults read
    four or more of six markers in 64% of frames, these in 96%."""

    def __init__(self):
        settings = cv2.aruco.DetectorParameters()
        settings.adaptiveThreshWinSizeMin = 5
        settings.adaptiveThreshWinSizeMax = 45
        settings.adaptiveThreshWinSizeStep = 8
        settings.minMarkerPerimeterRate = 0.01
        settings.polygonalApproxAccuracyRate = 0.05
        settings.errorCorrectionRate = 0.8
        settings.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
        self.detector = cv2.aruco.ArucoDetector(
            cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11),
            settings)

    def find(self, gray, wanted=None) -> dict:
        """{marker id: its four corners in the picture, in the DETECTOR's
        order}. Only ids in `wanted` (if given) are kept."""
        corners, ids, _ = self.detector.detectMarkers(gray)
        if ids is None:
            return {}
        return {int(i): c.reshape(4, 2)
                for i, c in zip(ids.flatten(), corners)
                if wanted is None or int(i) in wanted}


def _pairs(found, layout, lens, turn):
    """(points on the screen, the same points in the unbent picture) for
    the markers found."""
    on_screen = marker_corners(layout)
    ids = [i for i in found if i in on_screen]
    if not ids:
        return np.zeros((0, 2), np.float32), np.zeros((0, 2), np.float32)
    screen = np.vstack([on_screen[i] for i in ids])
    picture = np.vstack([np.roll(found[i], -turn, axis=0) for i in ids])
    return screen, lens.undo(picture)


def fit(found, layout, lens, turn=CORNER_TURN, min_markers=MIN_MARKERS):
    """The transform from screen pixels to (unbent) picture pixels given
    by the markers found in one frame, or None when there are too few or
    they do not agree on one flat screen."""
    screen, picture = _pairs(found, layout, lens, turn)
    markers = len(screen) // 4
    if markers < max(1, min_markers):
        return None
    if markers == 1:
        transform = cv2.getPerspectiveTransform(screen, picture)
    else:
        transform, _ = cv2.findHomography(screen, picture, cv2.RANSAC, 4.0)
    if transform is None:
        return None
    carried = cv2.perspectiveTransform(
        screen.reshape(-1, 1, 2), transform).reshape(-1, 2)
    misfit = float(np.linalg.norm(carried - picture, axis=1).mean())
    if misfit > MAX_MISFIT_PX:
        return None
    return Fit(transform, markers, misfit)


def best_turn(found_frames, layout, lens) -> int:
    """Which of the four ways round the markers' corners come, judged
    from frames with several markers: the turn that lets them agree on a
    flat screen. CORNER_TURN when there is nothing to judge by."""
    totals = np.zeros(4)
    judged = 0
    for found in found_frames:
        if len(found) < 3:
            continue
        for turn in range(4):
            screen, picture = _pairs(found, layout, lens, turn)
            transform, _ = cv2.findHomography(screen, picture, 0)
            if transform is None:
                totals[turn] += 1e6
                continue
            carried = cv2.perspectiveTransform(
                screen.reshape(-1, 1, 2), transform).reshape(-1, 2)
            totals[turn] += np.linalg.norm(carried - picture, axis=1).mean()
        judged += 1
        if judged >= 20:
            break
    return int(np.argmin(totals)) if judged else CORNER_TURN


def from_outline(outline, layout, lens) -> np.ndarray:
    """The screen-to-picture transform given the screen's four corners in
    the picture (as a follower found them), clockwise from the top
    left."""
    return cv2.getPerspectiveTransform(screen_corners(layout),
                                       lens.undo(outline))


def to_screen(points, to_picture, lens) -> np.ndarray:
    """Picture pixels (gaze) -> screen pixels, origin top left."""
    points = np.float32(points).reshape(-1, 2)
    if len(points) == 0:
        return points
    return cv2.perspectiveTransform(
        lens.undo(points).reshape(-1, 1, 2),
        np.linalg.inv(to_picture)).reshape(-1, 2)


def outline(to_picture, layout, lens, per_edge=8) -> np.ndarray:
    """The screen's edge in the picture, for drawing: several points
    along each side, bent as the lens bends them (a straight side is a
    slight curve in the picture)."""
    corners = screen_corners(layout)
    points = []
    for i in range(4):
        a, b = corners[i], corners[(i + 1) % 4]
        for k in range(per_edge):
            points.append(a + (b - a) * k / per_edge)
    carried = cv2.perspectiveTransform(
        np.float32(points).reshape(-1, 1, 2), to_picture).reshape(-1, 2)
    return lens.redo(carried)


def on_screen(screen_xy, layout) -> np.ndarray:
    xy = np.float32(screen_xy).reshape(-1, 2)
    return ((xy[:, 0] >= 0) & (xy[:, 0] <= layout.width)
            & (xy[:, 1] >= 0) & (xy[:, 1] <= layout.height))
