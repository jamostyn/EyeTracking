"""The eyes (gaze_items/eyes.py): the eye video's picture for a moment,
the outlines drawn on it from the data, and the pupil-size discs, on
made-up eye cameras whose answers are known (tests/synthetic.py)."""

import os
import shutil
import tempfile
import types
import unittest

import numpy as np

from gaze_items import eyes
from tests import synthetic

HALF = eyes.HALF_WIDTH


def _stand_in(folder):
    """What Eyes needs of a recording: where its phone files are and the
    time its scene video starts."""
    return types.SimpleNamespace(data_path=folder,
                                 zero_ns=synthetic.START_NS)


def _disc(picture, side):
    """(centre in that eye's half, radius) of the white disc seen in a
    made-up eye picture."""
    half = picture[2 * synthetic.BAR_ROWS:,
                   eyes.HALF_X[side]:eyes.HALF_X[side] + HALF, 1]
    ys, xs = np.nonzero(half > 190)
    return (np.float64([xs.mean(), ys.mean() + 2 * synthetic.BAR_ROWS]),
            np.sqrt(len(xs) / np.pi))


class TestEyes(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="gaze_items_eyes_")
        cls.folder = synthetic.write_eyes(os.path.join(cls.tmp, "all"))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _eyes(self, folder=None):
        found = eyes.Eyes(_stand_in(folder or self.folder))
        self.addCleanup(found.close)
        return found

    def test_a_point_lands_where_a_pinhole_camera_sees_it(self):
        """Catches the eye camera's place in the calibration read the
        other way round (scene to camera), its rotation transposed, and
        a point behind the camera drawn as if in front."""
        found = self._eyes()
        rng = np.random.default_rng(3)
        for side in eyes.SIDES:
            around = np.float64(synthetic.EYE_CENTRES[side]) + [0, 0, 13]
            points = around + rng.uniform(-8, 8, (20, 3))
            got = eyes.project(points, found.cameras[side])
            for point, pixel in zip(points, got):
                want, depth = synthetic.eye_pixel(side, point)
                self.assertGreater(depth, 0)
                self.assertLess(np.abs(pixel - want).max(), 1e-6)
        rotation, place = synthetic.eye_camera("left")
        behind = place - 20 * rotation[:, 2]
        self.assertTrue(np.isnan(
            eyes.project([behind], found.cameras["left"])).all())

    def test_the_pupil_outline_sits_on_the_pupil_in_the_video(self):
        """The point of the overlay. Catches the two eyes' halves
        swapped, one eye's data drawn for the other, the data taken from
        another moment than the picture, and the pupil drawn with its
        diameter as its radius."""
        found = self._eyes()
        self.assertTrue(found.can_overlay)
        for seconds in (0.1001, 0.6201, 1.2401):
            picture = found.picture(seconds)
            state = found.state(seconds)
            for side in eyes.SIDES:
                centre, radius = _disc(picture, side)
                ring = eyes.outlines(state[side], found.cameras[side])["pupil"]
                self.assertLess(
                    np.linalg.norm(ring.mean(axis=0) - centre), 2.0,
                    f"{side} eye at {seconds} s")
                widest = np.linalg.norm(ring - ring.mean(axis=0),
                                        axis=1).max()
                self.assertAlmostEqual(widest, radius, delta=0.12 * radius)
            # Drawn, each eye's outline is in its own half.
            for side, columns in (("left", slice(0, HALF)),
                                  ("right", slice(HALF, 2 * HALF))):
                blank = np.zeros_like(picture)
                eyes.draw_overlay(blank, {side: state[side]}, found.cameras)
                ys, xs = np.nonzero(blank.any(axis=2))
                self.assertGreater(len(xs), 20)
                self.assertTrue(((xs >= columns.start)
                                 & (xs < columns.stop)).all())
                centre, _ = _disc(picture, side)
                green = np.nonzero(blank[:, :, 1] > 200)
                self.assertLess(abs(green[1].mean() - eyes.HALF_X[side]
                                    - centre[0]), 3.0)

    def test_enlarged_pictures_get_enlarged_outlines(self):
        """Catches the overlay drawn at the small picture's scale on a
        picture that has been enlarged."""
        found = self._eyes()
        state = found.state(0.5)
        small = np.zeros((HALF, 2 * HALF, 3), np.uint8)
        large = np.zeros((2 * HALF, 4 * HALF, 3), np.uint8)
        eyes.draw_overlay(small, {"right": state["right"]}, found.cameras)
        eyes.draw_overlay(large, {"right": state["right"]}, found.cameras, 2.0)
        a = np.nonzero(small[:, :, 1] > 200)
        b = np.nonzero(large[:, :, 1] > 200)
        self.assertAlmostEqual(b[1].mean(), 2 * a[1].mean(), delta=2.0)
        self.assertAlmostEqual(b[0].mean(), 2 * a[0].mean(), delta=2.0)

    def test_lids_are_drawn_by_their_angles(self):
        """Catches a lid's angle taken with the wrong sign (the upper
        lid drawn below the lower), the lids drawn at another distance
        than the pupil, and lids drawn for a recording that has none."""
        found = self._eyes()
        eye = found.state(0.3)["left"]
        self.assertAlmostEqual(eye.lid_top, 0.45, places=5)
        self.assertAlmostEqual(eye.lid_bottom, -0.35, places=5)
        top, bottom = eyes.lid_arc(eye, eye.lid_top), eyes.lid_arc(
            eye, eye.lid_bottom)
        for arc in (top, bottom):
            self.assertTrue(np.allclose(
                np.linalg.norm(arc - eye.centre, axis=1),
                eyes.PUPIL_FROM_CENTRE_MM))
        middle = len(top) // 2
        # y is down: the upper lid's middle is the higher one, by the
        # sines of the two angles.
        self.assertAlmostEqual(
            (top[middle - 1:middle + 1].mean(axis=0) - eye.centre)[1],
            -eyes.PUPIL_FROM_CENTRE_MM * np.sin(0.45), delta=0.1)
        self.assertAlmostEqual(
            (bottom[middle - 1:middle + 1].mean(axis=0) - eye.centre)[1],
            eyes.PUPIL_FROM_CENTRE_MM * np.sin(0.35), delta=0.1)
        drawn = eyes.outlines(eye, found.cameras["left"])
        self.assertEqual(sorted(drawn), ["bottom", "pupil", "top"])
        # In the picture the pupil lies between the two lids.
        self.assertLess(drawn["top"][middle][1], drawn["pupil"][:, 1].mean())
        self.assertGreater(drawn["bottom"][middle][1],
                           drawn["pupil"][:, 1].mean())
        bare = synthetic.write_eyes(os.path.join(self.tmp, "no_lids"),
                                    seconds=0.2, video=False, lids=False)
        without = self._eyes(bare)
        self.assertTrue(without.has_state)
        self.assertFalse(without.has_lids)
        eye = without.state(0.1)["right"]
        self.assertIsNone(eye.lid_top)
        self.assertEqual(sorted(eyes.outlines(eye, without.cameras["right"])),
                         ["pupil"])

    def test_the_picture_shown_is_the_one_for_the_moment(self):
        """Catches reading on from the last picture landing one off,
        going back in time not going back, and a moment outside the eye
        video showing its first or last picture."""
        found = self._eyes()
        asked = (0.0, 0.0101, 0.0101, 0.0499, 0.3001, 0.3051, 1.2001, 0.2001,
                 0.2051, 1.4899, 0.7001)
        for seconds in asked:
            want = int(round(seconds * synthetic.EYE_HZ))
            self.assertEqual(found.picture_index(seconds), want)
            self.assertEqual(
                synthetic.eye_picture_number(found.picture(seconds)), want,
                f"asked for {seconds} s")
        last = (len(found.picture_times) - 1) / synthetic.EYE_HZ
        self.assertIsNotNone(found.picture(last + eyes.MAX_GAP_SECONDS - 0.002))
        self.assertIsNone(found.picture(last + eyes.MAX_GAP_SECONDS + 0.01))
        self.assertIsNone(found.picture(-eyes.MAX_GAP_SECONDS - 0.01))
        self.assertEqual(found.state(last + eyes.MAX_GAP_SECONDS + 0.01), {})

    def test_the_state_is_the_sample_nearest_the_moment(self):
        """Catches the sample before or after the nearest being used and
        the left and right eyes' numbers crossed."""
        found = self._eyes()
        for seconds in (0.1012, 0.1038, 0.9001):
            nearest = round(seconds * synthetic.EYE_HZ) / synthetic.EYE_HZ
            state = found.state(seconds)
            for side in eyes.SIDES:
                want = synthetic.eye_at(side, nearest)
                self.assertAlmostEqual(state[side].pupil_mm,
                                       want["pupil_mm"], places=4)
                self.assertTrue(np.allclose(state[side].axis, want["axis"],
                                            atol=1e-5))
                self.assertTrue(np.allclose(state[side].centre,
                                            want["centre"], atol=1e-4))

    def test_times_are_counted_from_the_scene_video_not_the_eye_video(self):
        """The eye files and the scene video do not start together.
        Catches the eye picture or sample for a moment being counted
        from the eye files' own start, which would show the eyes at the
        wrong moment."""
        early = synthetic.write_eyes(os.path.join(self.tmp, "early"),
                                     seconds=0.6, lead=0.1)
        found = self._eyes(early)
        self.assertAlmostEqual(found.picture_times[0], -0.1, places=6)
        self.assertEqual(
            synthetic.eye_picture_number(found.picture(0.0501)), 30)
        self.assertAlmostEqual(found.state(0.0501)["left"].pupil_mm,
                               synthetic.eye_at("left", 0.15)["pupil_mm"],
                               places=4)

    def test_what_is_missing_is_said_and_nothing_breaks(self):
        """Catches a recording without eye files (or with damaged ones)
        crashing the viewer or being offered boxes that show nothing."""
        empty = os.path.join(self.tmp, "empty")
        os.makedirs(empty)
        none = self._eyes(empty)
        self.assertFalse(none.has_video or none.has_state or none.can_overlay)
        for word in ("eye video", "eye-state", "calibration"):
            self.assertIn(word, none.why_not())
        self.assertIsNone(none.picture(0.1))
        self.assertEqual(none.state(0.1), {})
        self.assertIsNone(eyes.panel(none, 0.1, True, True, True))
        self.assertEqual(self._eyes().why_not(), "")
        # Eye state and video but no calibration: no overlay, the rest works.
        loose = synthetic.write_eyes(os.path.join(self.tmp, "loose"),
                                     seconds=0.2, calibration=False)
        found = self._eyes(loose)
        self.assertTrue(found.has_video and found.has_state)
        self.assertFalse(found.can_overlay)
        self.assertIn("calibration", found.why_not())
        plain = found.picture(0.1).copy()
        self.assertTrue((eyes.panel(found, 0.1, True, True, False)
                         == plain).all())
        # A state file cut short (still copying, or damaged) is not used.
        cut = synthetic.write_eyes(os.path.join(self.tmp, "cut"),
                                   seconds=0.2, video=False)
        with open(os.path.join(cut, "eye_state ps1.time"), "r+b") as f:
            f.truncate(8 * 20)
        self.assertFalse(self._eyes(cut).has_state)
        os.remove(os.path.join(cut, "eye_state.dtype"))
        self.assertFalse(self._eyes(cut).has_state)

    def test_pupil_discs_are_the_size_of_the_pupils(self):
        """Catches a disc drawn with the diameter as its radius, the
        eyes' discs on each other's sides, and a missing size drawn as a
        disc."""
        def dark(picture, columns):
            return int((picture[:, columns, 0] < 20).sum())

        left, right = slice(0, HALF), slice(HALF, 2 * HALF)
        for mm in (3.0, 6.0):
            eye = eyes.Eye(np.zeros(3), np.float64([0, 0, 1]), mm, None,
                           None, None)
            shown = eyes.pupil_picture({"left": eye})
            self.assertEqual(shown.shape, (eyes.PUPIL_HEIGHT, 2 * HALF, 3))
            # The disc's light edge takes about a pixel off the dark.
            self.assertAlmostEqual(np.sqrt(dark(shown, left) / np.pi),
                                   mm / 2 * eyes.PX_PER_MM, delta=2.0)
            self.assertEqual(dark(shown, right), 0)
            self.assertEqual(dark(eyes.pupil_picture({"right": eye}), left), 0)
        unknown = eyes.Eye(np.zeros(3), np.float64([0, 0, 1]), float("nan"),
                           None, None, None)
        self.assertEqual(dark(eyes.pupil_picture({"left": unknown}), left), 0)
        self.assertEqual(dark(eyes.pupil_picture({}), slice(0, 2 * HALF)), 0)
        # From the file: the left pupil is the smaller one early on.
        found = self._eyes()
        shown = eyes.pupil_picture(found.state(0.1))
        self.assertLess(dark(shown, left), 0.5 * dark(shown, right))

    def test_the_panel_shows_what_is_ticked(self):
        """Catches a box showing another box's picture, the overlay
        drawn without being asked for (or without the eyes), and the
        pupil discs needing the eye video."""
        found = self._eyes()
        self.assertIsNone(eyes.panel(found, 0.5, False, False, False))
        self.assertIsNone(eyes.panel(found, 0.5, False, True, False))
        plain = eyes.panel(found, 0.5, True, False, False)
        self.assertEqual(plain.shape, (HALF, 2 * HALF, 3))
        drawn = eyes.panel(found, 0.5, True, True, False)
        changed = (plain != drawn).any(axis=2)
        self.assertGreater(changed.sum(), 100)
        discs = eyes.panel(found, 0.5, False, False, True)
        self.assertEqual(discs.shape, (eyes.PUPIL_HEIGHT, 2 * HALF, 3))
        self.assertTrue((discs == eyes.pupil_picture(found.state(0.5))).all())
        both = eyes.panel(found, 0.5, True, False, True)
        self.assertEqual(both.shape, (HALF + eyes.PUPIL_HEIGHT, 2 * HALF, 3))
        self.assertTrue((both[:HALF] == plain).all())
        self.assertTrue((both[HALF:] == discs).all())
        # Past the end of the eye data: a dark picture, discs without a
        # size, not the last moment's.
        late = eyes.panel(found, 3.0, True, True, True)
        self.assertEqual(late.shape, both.shape)
        self.assertFalse(late[:HALF].any())


if __name__ == "__main__":
    unittest.main()
