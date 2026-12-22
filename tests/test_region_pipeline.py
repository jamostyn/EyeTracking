"""An object's place inside a region, in the region's own units, per
video frame (gaze_items/region.py, region_pipeline.py), on made-up videos with known
answers: a flat patterned region on the made-up desk with a flat
patterned object lying on it, filmed by a camera that tilts and moves
(each frame's desk-to-picture transform is known), and the made-up
marker screen (tests/screen_scene.py) with an object shown on it.

The tolerance was fixed before the first run: a position is right when
it is within 1% of the region's longer side of the true one, in the
region's own units (4 mm on a 400 x 300 mm region; 0.52 cm on the
marked screen said to be 52 x 30 cm)."""

import contextlib
import csv
import io
import os
import shutil
import unittest

import cv2
import numpy as np

from gaze_items import (__main__, items, recording, region, region_pipeline, screen,
                        screen_pipeline)
from tests import screen_scene, synthetic

TOLERANCE_SHARE = 0.01

# The desk scene (desk pixels). The region is a patterned rectangle
# 600 x 450 desk pixels, said to be 400 x 300 mm (1.5 desk pixels a mm).
REGION = (250, 200, 600, 450)
REAL = (400.0, 300.0)
OBJECT = (130, 96)                     # the object's size, desk pixels
FRAMES = 40
HIDDEN = range(12, 16)                 # the object is not there
DARK = range(30, 33)                   # the camera sees nothing
# Shares round the region's rectangle for the five-cornered region.
FIVE = ((0, 0), (1, 0), (1, 0.7), (0.7, 1), (0, 1))


def object_centre(n):
    """Where the object's centre is on the desk in frame n: from the
    region's middle out past its left edge, then back in."""
    x = 600 - 450 * n / 27 if n <= 27 else 150 + 30 * (n - 27)
    return float(x), 420.0


def camera(n):
    """Frame n's desk-to-picture transform: the camera tilts from side
    to side (up to 12 degrees), drifts, and follows the object to the
    left, so that the region's right edge runs off the picture there.
    On frame 0 it shows the whole region (outlined there)."""
    follow = (600 - object_centre(n)[0]) / 450
    return synthetic.view_from_side(
        12 * np.sin(2 * np.pi * n / FRAMES),
        shift=(50 - 110 * follow, -25 + 15 * np.cos(n / 7)))


def _desk_with(n) -> np.ndarray:
    picture = synthetic.desk()
    x, y, w, h = REGION
    picture[y:y + h, x:x + w] = synthetic._pattern(
        np.random.default_rng(31), w, h)
    if n not in HIDDEN:
        cx, cy = object_centre(n)
        ow, oh = OBJECT
        x0, y0 = int(round(cx - ow / 2)), int(round(cy - oh / 2))
        thing = synthetic._pattern(np.random.default_rng(57), ow, oh)
        cv2.rectangle(thing, (0, 0), (ow - 1, oh - 1), (20, 20, 160), 4)
        picture[y0:y0 + oh, x0:x0 + ow] = thing
    return picture


def _in_picture(points, n) -> np.ndarray:
    return cv2.perspectiveTransform(
        np.float32(points).reshape(-1, 1, 2), camera(n)).reshape(-1, 2)


def _region_points(shares):
    x, y, w, h = REGION
    return [[x + a * w, y + d * h] for a, d in shares]


def _object_box(n):
    cx, cy = object_centre(n)
    ow, oh = OBJECT
    return [[cx - ow / 2, cy - oh / 2], [cx + ow / 2, cy - oh / 2],
            [cx + ow / 2, cy + oh / 2], [cx - ow / 2, cy + oh / 2]]


def _build_desk(folder) -> None:
    frames = []
    for n in range(FRAMES):
        if n in DARK:
            frames.append(np.full((synthetic.FRAME[1], synthetic.FRAME[0], 3),
                                  25, np.uint8))
        else:
            frames.append(synthetic.frame_of(_desk_with(n), camera(n)))
    synthetic.write_recording(folder, frames, np.zeros((60, 2)),
                              recording_id="made-up-region")


def _write_items(folder, region_outline) -> None:
    views = [items.View("table", 0, np.float32(region_outline)),
             items.View("cup", 0, _in_picture(_object_box(0), 0))]
    items.save(os.path.join(folder, "items.json"), views)


def _time_file(folder) -> str:
    return os.path.join(folder, "Neon Scene Camera v1 ps1.time")


def _stamps(folder) -> np.ndarray:
    """The frames' own timestamps, read straight from the file."""
    return np.fromfile(_time_file(folder), "<i8")


def _read(folder) -> list:
    path = os.path.join(folder, region_pipeline.OUTPUT_NAME, region_pipeline.TABLE_NAME)
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class _Scene(unittest.TestCase):
    def _copy(self, kind, build):
        folder, _ = synthetic.copy_of(kind, build)
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        return folder

    def assert_placed(self, rows, truth, longer, edge_of):
        """Every frame placed is within the tolerance and right about
        inside; `truth(n)` is (x, y) or None where nothing can be placed;
        returns the frames placed."""
        tolerance = TOLERANCE_SHARE * longer
        placed = []
        for row in rows:
            n = int(row["frame"])
            expected = truth(n)
            if expected is None:
                self.assertEqual((row["x"], row["y"], row["inside"]),
                                 ("", "", ""), f"frame {n} placed: {row}")
                continue
            if row["x"] == "":
                continue
            placed.append(n)
            x, y = float(row["x"]), float(row["y"])
            off = float(np.hypot(x - expected[0], y - expected[1]))
            self.assertLess(off, tolerance,
                            f"frame {n}: ({x:.1f}, {y:.1f}) against "
                            f"({expected[0]:.1f}, {expected[1]:.1f})")
            edge = edge_of(expected)
            if abs(edge) > tolerance:
                self.assertEqual(row["inside"], "1" if edge > 0 else "0",
                                 f"frame {n} inside, edge {edge:.1f}")
                self.assertAlmostEqual(float(row["edge_distance"]), edge,
                                       delta=tolerance)
        return placed


class TestOnTheDesk(_Scene):
    """A region of known size, and any outline, on a tilting camera."""

    def visible(self, n):
        return n not in HIDDEN and n not in DARK

    def test_a_four_cornered_region_gives_true_distances_on_it(self):
        """The corners as first outlined, carried into each frame, undo
        the camera's tilt: positions within 1% of the region's size,
        inside right as the object leaves and comes back, hidden and
        dark frames blank. The corners are outlined starting at the
        bottom right and going the other way round, as a person may.
        Where the camera follows the object left, the region runs off
        the picture.
        Catches corners taken in the order drawn (width and height
        swapped, mirrored), the region's outline cut to the picture
        being used as its corners (it runs off the right edge), the
        object or region carried on where it is not, and a wrong time
        or timestamp."""
        folder = self._copy("region_desk", _build_desk)
        x, y, w, h = REGION
        drawn = _in_picture([[x + w, y + h], [x + w, y], [x, y],
                             [x, y + h]], 0)
        _write_items(folder, drawn)
        region.save_setup(folder, region.Setup(
            "table", "cup", region.KIND_CORNERS, REAL[0], REAL[1], "mm"))
        region_pipeline.run(folder)
        rows = _read(folder)
        self.assertEqual(len(rows), FRAMES)
        mm = REAL[0] / w

        def truth(n):
            if not self.visible(n):
                return None
            cx, cy = object_centre(n)
            return (cx - x) * mm, (cy - y) * mm

        def edge_of(point):
            return region.where(point, region.rectangle(*REAL))[1]

        placed = self.assert_placed(rows, truth, max(REAL), edge_of)
        visible = [n for n in range(FRAMES) if self.visible(n)]
        self.assertGreaterEqual(len(placed), 0.9 * len(visible), placed)
        self.assertTrue(any(rows[n]["inside"] == "0" for n in placed))
        self.assertTrue(any(rows[n]["inside"] == "1" for n in placed))
        for n in HIDDEN:
            self.assertEqual(rows[n]["object_found_by"], region_pipeline.LOST)
            self.assertNotEqual(rows[n]["region_found_by"], region_pipeline.LOST)
        for n in DARK:
            self.assertEqual((rows[n]["region_found_by"],
                              rows[n]["object_found_by"]),
                             (region_pipeline.LOST, region_pipeline.LOST))
        self.assertEqual(rows[1]["units"], "mm")
        stamps = _stamps(folder)
        for n in range(FRAMES):
            self.assertEqual(int(rows[n][recording.STAMP_COLUMN]), stamps[n])
            self.assertAlmostEqual(float(rows[n]["time_s"]),
                                   (stamps[n] - stamps[0]) / 1e9, places=4)

    def test_any_outline_gives_places_on_the_frame_it_was_outlined_on(self):
        """A five-cornered region: each place is where the object would
        be on frame 0, from the top left of the box round the outline.
        Catches the motion applied the wrong way round, the origin left
        out, inside judged against a box instead of the shape, and the
        last result not reading back as it was written."""
        folder = self._copy("region_desk", _build_desk)
        # The frames' clock with a 0.2 s gap before frame 20, and three
        # timestamps more than the video has pictures (a cut-short video).
        stamps = _stamps(folder)
        stamps[20:] += 200_000_000
        extra = stamps[-1] + np.arange(1, 4) * 33_333_333
        np.concatenate([stamps, extra]).astype("<i8").tofile(_time_file(folder))
        outline = _in_picture(_region_points(FIVE), 0)
        _write_items(folder, outline)
        region.save_setup(folder, region.Setup(
            "table", "cup", region.KIND_OUTLINE))
        made = region_pipeline.run(folder)
        rows = _read(folder)
        again = region_pipeline.load(folder)      # what the box shows later
        self.assertEqual((again.units, again.setup), (made.units, made.setup))
        np.testing.assert_allclose(again.shape, made.shape, atol=1e-3)
        self.assertEqual([(r.x is None, r.inside, r.object_by) for r in again.rows],
                         [(r.x is None, r.inside, r.object_by) for r in made.rows])
        self.assertEqual(len(rows), FRAMES + 3)
        self.assertAlmostEqual(float(rows[20]["time_s"])
                               - float(rows[19]["time_s"]),
                               (stamps[20] - stamps[19]) / 1e9, places=4)
        for row, stamp in zip(rows[FRAMES:], extra):
            self.assertEqual(int(row[recording.STAMP_COLUMN]), int(stamp))
            self.assertEqual(row["object_found_by"], region_pipeline.LOST)
        origin = outline.min(axis=0)
        shape = outline - origin

        def truth(n):
            if n >= FRAMES or not self.visible(n):
                return None
            return tuple(_in_picture([object_centre(n)], 0)[0] - origin)

        placed = self.assert_placed(
            rows, truth, float(np.ptp(outline, axis=0).max()),
            lambda point: region.where(point, shape)[1])
        self.assertGreaterEqual(len(placed), 0.9 * (FRAMES - len(HIDDEN)
                                                   - len(DARK)))
        self.assertEqual(rows[0]["units"], "px of frame 0")


SCREEN_FRAMES = 24
SCREEN_OBJECT = (300, 220)             # screen pixels


def screen_object_centre(n):
    return 640.0 - 300 * n / SCREEN_FRAMES, 400.0 + 120 * np.sin(n / 6)


def screen_camera(n):
    return screen_scene.to_frame(shift=(10 * np.sin(n / 4), 0.0),
                                 angle_deg=20 * np.sin(n / 8))


def _build_screen(folder) -> None:
    frames = []
    thing = synthetic._pattern(np.random.default_rng(77), *SCREEN_OBJECT)
    for n in range(SCREEN_FRAMES):
        shown = screen_scene.picture()
        cx, cy = screen_object_centre(n)
        x0 = int(round(cx - SCREEN_OBJECT[0] / 2))
        y0 = int(round(cy - SCREEN_OBJECT[1] / 2))
        shown[y0:y0 + SCREEN_OBJECT[1], x0:x0 + SCREEN_OBJECT[0]] = thing
        frames.append(screen_scene.frame(shown, screen_camera(n)))
    synthetic.write_recording(folder, frames, np.zeros((40, 2)))
    screen.save(screen_pipeline.layout_path(folder), screen_scene.layout())


class TestOnAMarkedScreen(_Scene):
    def test_a_box_found_by_markers_gives_places_in_its_real_size(self):
        """The screen found by its markers; the object shown on it,
        followed; places scaled from the layout's pixels to the real
        size typed (52 x 30 cm: not the layout's shape, so each axis has
        its own scale); run from the command line. Catches
        the scale left out or put on the wrong axis, the lens or transform
        used the wrong way, and the command not reaching the run."""
        folder = self._copy("region_screen", _build_screen)
        cx, cy = screen_object_centre(0)
        ow, oh = SCREEN_OBJECT
        box = [[cx - ow / 2, cy - oh / 2], [cx + ow / 2, cy - oh / 2],
               [cx + ow / 2, cy + oh / 2], [cx - ow / 2, cy + oh / 2]]
        items.save(os.path.join(folder, "items.json"), [
            items.View("cup", 0, screen_scene.in_frame(box, screen_camera(0)))])
        region.save_setup(folder, region.Setup(
            None, "cup", region.KIND_MARKERS, 52.0, 30.0, "cm"))
        with contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(__main__.main(["region", folder]), 0)
        rows = _read(folder)
        def truth(n):
            x, y = screen_object_centre(n)
            return x * 52.0 / screen_scene.WIDTH, y * 30.0 / screen_scene.HEIGHT

        placed = self.assert_placed(
            rows, truth, 52.0,
            lambda p: region.where(p, region.rectangle(52.0, 30.0))[1])
        self.assertGreaterEqual(len(placed), 0.9 * SCREEN_FRAMES)
        self.assertEqual(rows[0]["region"], region.MARKER_REGION)
        self.assertEqual(rows[0]["region_found_by"],
                         screen_pipeline.METHOD_MARKERS)
