"""The fixation screen, and gaze corrected from a recording of it: the
run and its picture, linking a video to its run, reading the dots'
timing from the video, the fit, and the corrected gaze reaching the
results files. Nothing here puts a window on the screen."""

import csv
import os
import shutil
import tempfile
import unittest
from unittest import mock

import cv2
import numpy as np

from gaze_items import (calibrate, correction_bar, export, fixation,
                        fixation_seen, fixation_window, items, pipeline,
                        recording, results, screen, screen_pipeline,
                        settings, viewer, window)
from tests import screen_scene, slow, synthetic
from tests.test_editing import _life_size

SCREEN = (screen_scene.WIDTH, screen_scene.HEIGHT)
WRONG = np.float32([25.0, -18.0])      # how far off the made-up gaze is


def _run(seed=3, name="run-a", dots=None, **timing):
    """A run; `dots` keeps only its first few dots (a shorter film)."""
    timing = {"dot_seconds": 1.5, "lead_seconds": 0.5, **timing}
    run = fixation.new_run(*SCREEN, rng=np.random.default_rng(seed),
                           name=name, **timing)
    return run if dots is None else run._replace(dots=run.dots[:dots])


def _table(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class _Film:
    """The fixation screen as the glasses' camera would film it, the
    head drifting a little: a frame at a time, so the whole film is
    never held in memory."""

    def __init__(self, run):
        self.run = run
        self.count = int(fixation.total_seconds(run) * synthetic.FPS)
        self.transforms = [screen_scene.to_frame(
            shift=(10 * np.sin(n / 40), 6 * np.cos(n / 55)),
            angle_deg=4 * np.sin(n / 90)) for n in range(self.count)]
        self._pictures = {dot: fixation.picture(run, dot)
                          for dot in [None, *range(len(run.dots))]}

    def __len__(self):
        return self.count

    def __iter__(self):
        for n, transform in enumerate(self.transforms):
            dot = fixation.dot_at(self.run, n / synthetic.FPS)
            yield screen_scene.frame(self._pictures[dot], transform)

    def gaze(self, wrong, rng, hz=200.0):
        """(gaze as the glasses report it, where the eye really was).
        The eye stays where it was for half a second after each dot
        appears, as eyes do, then sits on the dot."""
        run = self.run
        centre = (run.width / 2, run.height / 2)
        reported, truth = [], []
        for i in range(int(fixation.total_seconds(run) * hz)):
            t = i / hz
            n = min(int(t * synthetic.FPS), self.count - 1)
            dot = fixation.dot_at(run, t)
            place = centre if dot is None else run.dots[dot]
            if dot is not None and (
                    t - run.lead_seconds - dot * run.dot_seconds < 0.5):
                place = centre if dot == 0 else run.dots[dot - 1]
            true = screen_scene.in_frame([place], self.transforms[n])[0]
            truth.append(true)
            reported.append(wrong(true) + rng.normal(0, 1.5, 2))
        return np.float32(reported), np.float32(truth)


class TestTheRun(unittest.TestCase):
    def test_a_run_is_ten_dots_of_four_seconds_with_its_own_six_markers(self):
        """Catches the wrong number of dots or seconds, a dot shown
        twice, marker numbers the gang experiment's screen uses, two runs
        sharing their markers (a video could not then be linked to one),
        and a dot hidden behind a marker."""
        self.assertEqual((fixation.DOTS, fixation.DOT_SECONDS), (10, 4.0))
        for size in ((1280, 800), (1920, 1080), (1440, 900)):
            run = fixation.new_run(*size, rng=np.random.default_rng(1))
            self.assertEqual(fixation.total_seconds(run), 43.0)
            self.assertEqual(len(run.markers), 6)
            self.assertTrue(all(10 <= n <= 586 for n in run.markers))
            self.assertEqual(len(set(run.dots)), 10)
            self.assertTrue(set(run.dots) <= set(fixation.grid(*size)))
            reach = fixation.dot_radius(run) * 2.5
            for x, y in run.dots:
                for bx, by, bw, bh in run.markers.values():
                    cell = bw / 8                  # the white round the tag
                    clear = (x + reach < bx - cell or x - reach > bx + bw + cell
                             or y + reach < by - cell
                             or y - reach > by + bh + cell)
                    self.assertTrue(clear, (size, (x, y)))
        rng = np.random.default_rng(0)
        used = set()
        for _ in range(200):
            used |= set(fixation.new_run(1280, 800, rng=rng).markers)
        self.assertGreaterEqual(min(used), 10)     # 0-5: the gang screen
        self.assertGreater(len(used), 400)
        a = fixation.new_run(1280, 800, rng=np.random.default_rng(1))
        b = fixation.new_run(1280, 800, rng=np.random.default_rng(2))
        self.assertLess(len(set(a.markers) & set(b.markers)), 3)
        self.assertNotEqual(a.dots, b.dots)       # the order is random too
        with self.assertRaises(fixation.FixationError):
            fixation.new_run(200, 100)

    def test_which_dot_is_on_show_when(self):
        """Catches the first dot coming up during the lead-in, a dot
        staying a tick too long, and a dot after the last."""
        run = fixation.new_run(1280, 800, rng=np.random.default_rng(1))
        self.assertIsNone(fixation.dot_at(run, 0.0))
        self.assertIsNone(fixation.dot_at(run, 2.99))
        self.assertEqual(fixation.dot_at(run, 3.0), 0)
        self.assertEqual(fixation.dot_at(run, 6.99), 0)
        self.assertEqual(fixation.dot_at(run, 7.0), 1)
        self.assertEqual(fixation.dot_at(run, 42.99), 9)
        self.assertIsNone(fixation.dot_at(run, 43.0))

    def test_the_picture_shows_the_runs_markers_where_its_layout_says(self):
        """The picture is what is shown and the layout is what the video
        is read by: they must agree. Catches a marker drawn with another
        number, in another place or the other way up, and the dot drawn
        at the wrong place or when none is asked for."""
        run = _run()
        shown = fixation.picture(run, 4)
        self.assertEqual(shown.shape, (800, 1280, 3))
        # As a camera sees it: with something round the screen (a marker
        # touching the very edge of a picture is not read).
        seen = cv2.copyMakeBorder(cv2.cvtColor(shown, cv2.COLOR_BGR2GRAY),
                                  40, 40, 40, 40, cv2.BORDER_CONSTANT,
                                  value=90)
        found = screen.MarkerFinder().find(seen)
        self.assertEqual(set(found), set(run.markers))
        fitted = screen.fit(found, fixation.layout(run), screen.Lens())
        self.assertLess(fitted.misfit, 1.0)
        self.assertLess(np.abs(
            fitted.to_picture / fitted.to_picture[2, 2]
            - [[1, 0, 40], [0, 1, 40], [0, 0, 1]]).max(), 0.5)
        x, y = (int(v) for v in run.dots[4])
        half = int(fixation.dot_radius(run) * 0.6)
        self.assertLess(shown[y + half, x].max(), 40)           # the dot
        self.assertGreater(shown[y, x].min(), 150)              # its hole
        bare = fixation.picture(run)
        self.assertGreater(bare[y + half, x].min(), 150)
        other = (int(v) for v in run.dots[5])
        ox, oy = other
        self.assertGreater(shown[oy + half, ox].min(), 150)

    def test_runs_are_kept_and_a_video_is_linked_by_its_markers(self):
        """Catches a run coming back changed, one damaged file hiding
        the rest, a video linked to a run on one shared marker (a
        misread), and the wrong one of two runs being picked."""
        folder = tempfile.mkdtemp(prefix="gaze_items_runs_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        a, b = _run(3, "run-a"), _run(4, "run-b")
        a = a._replace(shown=[1.5, 3.0], finished=True)
        for run in (a, b):
            fixation.save(run, folder)
        with open(os.path.join(folder, "broken.json"), "w") as f:
            f.write("{not json")
        back = fixation.saved(folder)
        self.assertEqual([r.name for r in back], ["run-a", "run-b"])
        self.assertEqual(back[0], a)
        self.assertEqual(fixation.saved(os.path.join(folder, "none")), [])
        ids_a, ids_b = sorted(a.markers), sorted(b.markers)
        self.assertEqual(fixation.matching(ids_b[:4], back).name, "run-b")
        self.assertEqual(
            fixation.matching(ids_a[:3] + ids_b[:2], back).name, "run-a")
        self.assertEqual(
            fixation.matching(ids_a[:3] + ids_b[:5], back).name, "run-b")
        self.assertIsNone(fixation.matching(ids_a[:2] + [0, 1, 2], back))
        self.assertIsNone(fixation.matching([], back))


class TestTheFit(unittest.TestCase):
    """The correction worked out from one point per dot; no video."""

    def setUp(self):
        self.rng = np.random.default_rng(7)
        self.target = np.float64([[x, y] for y in (150, 300, 450)
                                  for x in (200, 330, 470, 600)][:10])

    def _noise(self, scale=0.6):
        return self.rng.normal(0, scale, self.target.shape)

    def test_a_steady_offset_is_taken_out_as_a_shift(self):
        """Catches the shift going the wrong way, and a stretch being
        preferred when a plain shift does as well."""
        gaze = self.target + [25, -18] + self._noise()
        fitted = calibrate.fit(gaze, self.target, "r")
        self.assertEqual(fitted.kind, calibrate.SHIFT)
        self.assertAlmostEqual(fitted.matrix[0][2], -25, delta=1)
        self.assertAlmostEqual(fitted.matrix[1][2], 18, delta=1)
        self.assertAlmostEqual(fitted.before, np.hypot(25, 18), delta=1)
        self.assertLess(fitted.after, 2.0)
        self.assertEqual((fitted.run, fitted.dots), ("r", 10))
        fixed = calibrate.apply(fitted, gaze, screen.Lens())
        self.assertLess(np.linalg.norm(fixed - self.target, axis=1).max(), 3)

    def test_an_error_that_grows_across_the_picture_gets_a_stretch(self):
        """Catches the stretch never being used, and being used with too
        few dots to judge it (five)."""
        centre = np.float64([400, 300])
        gaze = (centre + 1.10 * (self.target - centre) + [12, -7]
                + self._noise())
        fitted = calibrate.fit(gaze, self.target)
        self.assertEqual(fitted.kind, calibrate.STRETCH)
        self.assertLess(fitted.after, 2.5)
        fixed = calibrate.apply(fitted, gaze, screen.Lens())
        self.assertLess(np.linalg.norm(fixed - self.target, axis=1).max(), 3)
        spread = [0, 3, 5, 8, 9]                  # five, well apart
        few = calibrate.fit(gaze[spread], self.target[spread])
        self.assertNotEqual(few.kind, calibrate.STRETCH)

    def test_gaze_that_is_already_right_is_left_alone(self):
        """A correction fitted to noise makes things worse. Catches one
        being applied when it does not bring the gaze nearer to dots it
        was not fitted to, one fitted to three dots, and a correction of
        kind none still moving the gaze."""
        gaze = self.target + self._noise(2.0)
        fitted = calibrate.fit(gaze, self.target, "r")
        self.assertEqual(fitted.kind, calibrate.NONE)
        self.assertIn("did not bring the gaze nearer", fitted.note)
        np.testing.assert_array_equal(
            calibrate.apply(fitted, gaze, screen.Lens()), np.float32(gaze))
        # Six dots and nothing but noise: a stretch has enough freedom
        # to fit the noise of the dots it is given, and looks good on
        # them. Judged on dots left out, it does not.
        for seed in range(5):
            noisy = self.target[:6] + np.random.default_rng(seed).normal(
                0, 2.0, (6, 2))
            self.assertEqual(calibrate.fit(noisy, self.target[:6]).kind,
                             calibrate.NONE, seed)
        three = calibrate.fit(self.target[:3] + [25, -18], self.target[:3])
        self.assertEqual(three.kind, calibrate.NONE)
        self.assertIn("only 3", three.note)
        moved = three._replace(matrix=((1, 0, 50), (0, 1, 50)))
        np.testing.assert_array_equal(
            calibrate.apply(moved, gaze, screen.Lens()), np.float32(gaze))
        self.assertIsNotNone(calibrate.describe(None))

    def test_a_dot_the_eye_wandered_on_is_left_out(self):
        """Catches glances away dragging a dot's point off, a dot with a
        wandering eye or too few samples being used, and the points
        coming back in the wrong pairing."""
        rng = self.rng
        dot = np.float32([300, 200])

        def looked(count, offset, spread=1.0):
            target = np.tile(dot, (count, 1))
            return (np.float32(target + offset + rng.normal(0, spread,
                                                            (count, 2))),
                    np.float32(target))

        steady = looked(200, (25, -18))
        steady[0][:40] += (150, 90)                 # a glance away
        samples = {0: steady, 1: looked(200, (25, -18), spread=80.0),
                   2: looked(20, (25, -18)), 3: looked(200, (10, 5))}
        gaze, target = calibrate.dot_points(samples)
        self.assertEqual(len(gaze), 2)
        np.testing.assert_allclose(gaze[0] - target[0], (25, -18), atol=0.5)
        np.testing.assert_allclose(gaze[1] - target[1], (10, 5), atol=0.5)

    def test_a_kept_correction_comes_back_and_a_damaged_one_does_not(self):
        """Catches the kept file losing the shift, and a damaged or
        hand-edited file stopping Track instead of being worked out
        again."""
        folder = tempfile.mkdtemp(prefix="gaze_items_corr_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        path = calibrate.path_for(folder)
        kept = calibrate.Correction(calibrate.SHIFT,
                                    ((1.0, 0.0, -25.0), (0.0, 1.0, 18.0)),
                                    "run-a", 9, 30.8, 1.9, "")
        calibrate.save(kept, path)
        self.assertEqual(calibrate.load(path), kept)
        for damaged in ("{", '{"kind": "sideways", "matrix": [[1,0,0],[0,1,0]]}',
                        '{"kind": "shift", "matrix": [[1,0],[0,1]]}'):
            with open(path, "w") as f:
                f.write(damaged)
            self.assertIsNone(calibrate.load(path))
        self.assertIsNone(calibrate.load(os.path.join(folder, "no.json")))


class TestFromAVideo(unittest.TestCase):
    """A made-up recording of a fixation run, the gaze 25 pixels right
    and 18 up of where the eye was. Five dots (8 s): the fewest that
    leave a fit judged on dots it was not fitted to, and half the
    video of a full run's ten, which took 25 s to look through."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="gaze_items_fix_")
        cls.runs = os.path.join(cls.tmp, "runs")
        cls.fix = _run(3, "run-a", dots=5)
        fixation.save(cls.fix, cls.runs)
        fixation.save(_run(4, "run-b"), cls.runs)       # not in the video
        cls.film = _Film(cls.fix)
        gaze, cls.truth = cls.film.gaze(lambda p: p + WRONG,
                                        np.random.default_rng(11))
        cls.folder = synthetic.write_recording(
            os.path.join(cls.tmp, "rec"), cls.film, gaze)
        cls.rec = recording.load(cls.folder)
        cls.lens = screen.Lens()
        cls.found = calibrate.find_run(cls.rec, fixation.saved(cls.runs))
        cls.watched = calibrate.watch(cls.rec, cls.fix, cls.found[1],
                                      cls.found[2], cls.lens)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def test_the_video_is_linked_to_the_run_it_shows(self):
        """Catches the other saved run being picked, and only part of the
        showing being watched (dots at the start or end lost)."""
        run, first, last = self.found
        self.assertEqual(run.name, "run-a")
        self.assertEqual(first, 0)
        # The video is only looked at once a second to find the run; the
        # stretch watched must still reach the last dot's last frame.
        self.assertGreaterEqual(last, len(self.film) - 2)

    def test_each_dot_is_seen_in_the_video_when_it_was_shown(self):
        """The timing comes from the video. Catches a dot read as its
        neighbour, the markers-only lead-in read as a dot, and dots
        appearing early or late by more than a couple of frames."""
        seen = {}
        for w in self.watched:
            if w.dot is not None:
                seen.setdefault(w.dot, []).append(w.frame)
        self.assertEqual(sorted(seen), list(range(len(self.fix.dots))))
        for dot, frames in seen.items():
            onset = (self.fix.lead_seconds
                     + dot * self.fix.dot_seconds) * synthetic.FPS
            self.assertAlmostEqual(min(frames), onset, delta=2)
            self.assertAlmostEqual(max(frames),
                                   onset + 1.5 * synthetic.FPS - 1, delta=2)
        lead = [w for w in self.watched if w.frame < 12]
        self.assertTrue(lead)
        self.assertTrue(all(w.dot is None for w in lead))
        # Only the stretch asked for is watched (a fixation screen late
        # in a long video must not cost a look at every frame before it).
        late = calibrate.watch(self.rec, self.fix, 200, 215, self.lens)
        self.assertEqual([w.frame for w in late], list(range(200, 216)))

    def test_a_small_blurred_dot_is_still_read(self):
        """A screen far from the camera, out of focus: the dot is two
        pixels across in the picture. Catches the dot being looked for
        beside where it is, which a big sharp dot forgives."""
        rng = np.random.default_rng(0)
        layout, finder = fixation.layout(self.fix), screen.MarkerFinder()
        for dot in [None, *range(len(self.fix.dots))]:
            transform = screen_scene.to_frame(
                shift=(rng.uniform(-40, 40), rng.uniform(-30, 30)),
                angle_deg=rng.uniform(-20, 20), scale=0.18)
            frame = cv2.GaussianBlur(screen_scene.frame(
                fixation.picture(self.fix, dot), transform), (0, 0), 1.0)
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            fitted = screen.fit(finder.find(gray, layout.markers), layout,
                                self.lens)
            self.assertIsNotNone(fitted, dot)
            self.assertEqual(calibrate.dot_on_show(
                gray, self.fix, fitted.to_picture, self.lens), dot)

    def test_gaze_is_only_counted_once_the_eye_has_settled(self):
        """For half a second after a dot appears the eye is still on the
        last one. Catches that gaze being compared with the new dot, and
        the dot's place not following the head."""
        samples = calibrate.dot_samples(self.rec, self.fix, self.watched,
                                        self.lens)
        self.assertEqual(sorted(samples), list(range(len(self.fix.dots))))
        for dot, (gaze, target) in samples.items():
            self.assertGreater(len(gaze), 100)
            self.assertLess(len(gaze), 150)             # 0.7 s of 1.5
            off = np.linalg.norm(gaze - target - WRONG, axis=1)
            self.assertLess(np.percentile(off, 95), 6.0, dot)
        unsettled = calibrate.dot_samples(self.rec, self.fix, self.watched,
                                          self.lens, settle=0.0)
        gaze, target = unsettled[3]
        self.assertGreater(
            np.linalg.norm(gaze - target - WRONG, axis=1).max(), 40)

    def test_gaze_with_the_glasses_off_is_not_compared_with_a_dot(self):
        """With the glasses off the gaze file still holds numbers, and
        they mean nothing. Catches them being counted as looking at the
        dot."""
        rec = recording.load(self.folder)
        whole = calibrate.dot_samples(rec, self.fix, self.watched,
                                      self.lens)[2]
        # The third dot is on from 3.5 to 5 s; the glasses come off for
        # the last 0.4 s of it and the numbers go wild.
        off = (rec.gaze_times >= 4.6) & (rec.gaze_times < 5.0)
        rec.worn = rec.worn.copy()
        rec.worn[off] = False
        rec.gaze_xy = rec.gaze_xy.copy()
        rec.gaze_xy[off] += 300
        gaze, target = calibrate.dot_samples(rec, self.fix, self.watched,
                                             self.lens)[2]
        self.assertLess(len(gaze), len(whole[0]) - 60)
        self.assertGreater(len(gaze), 40)
        self.assertLess(
            np.linalg.norm(gaze - target - WRONG, axis=1).max(), 12)

    def test_the_recording_gets_its_correction_and_keeps_it(self):
        """The whole way: video in, corrected gaze out. Catches the gaze
        ending no nearer the truth, the correction not being kept (a
        second Track would work it all out again), and a recording that
        shows no fixation screen being given one."""
        fitted = calibrate.for_recording(self.rec, self.runs)
        self.assertEqual((fitted.kind, fitted.run, fitted.dots),
                         (calibrate.SHIFT, "run-a", 5))
        self.assertAlmostEqual(fitted.matrix[0][2], -WRONG[0], delta=1.5)
        self.assertAlmostEqual(fitted.matrix[1][2], -WRONG[1], delta=1.5)
        self.assertAlmostEqual(fitted.before, np.hypot(*WRONG), delta=2)
        self.assertLess(fitted.after, 3.0)
        self.assertTrue(os.path.exists(calibrate.path_for(self.folder)))
        # ... and where the screen was, for the viewer.
        self.assertEqual(
            sorted(fixation_seen.read(fixation_seen.path_for(self.folder))),
            [w.frame for w in self.watched])
        with mock.patch.object(calibrate, "find_run",
                               side_effect=AssertionError("worked out again")):
            self.assertEqual(calibrate.for_recording(self.rec, self.runs),
                             fitted)
        rec = recording.load(self.folder)
        raw = rec.gaze_xy.copy()
        self.assertTrue(calibrate.correct(rec, fitted))
        np.testing.assert_array_equal(rec.raw_gaze_xy, raw)
        settled = slice(400, 500)                       # on the second dot
        self.assertGreater(np.linalg.norm(
            raw[settled] - self.truth[settled], axis=1).mean(), 25)
        self.assertLess(np.linalg.norm(
            rec.gaze_xy[settled] - self.truth[settled], axis=1).mean(), 4)
        self.assertIn("shifted by (-2", calibrate.describe(fitted))

        desk = synthetic.desk()
        plain = recording.load(synthetic.write_recording(
            os.path.join(self.tmp, "plain"),
            [synthetic.frame_of(desk, synthetic.view_of())] * 60,
            np.full((400, 2), 400.0)))
        self.assertIsNone(calibrate.for_recording(plain, self.runs))
        self.assertFalse(os.path.exists(calibrate.path_for(plain.path)))
        self.assertFalse(calibrate.correct(plain, None))
        self.assertIsNone(plain.raw_gaze_xy)


@slow
class TestSeenInTheVideo(TestFromAVideo):
    """What is kept of the fixation screen in the video, and the viewer
    showing it. The same made-up recording (made once: this class adds
    tests to that one's, and is the one the suite runs)."""

    def _fresh(self):
        """The recording as if never tracked: no kept correction, no
        kept places of the screen. (The marker sightings stay.)"""
        for path in (calibrate.path_for(self.folder),
                     fixation_seen.path_for(self.folder)):
            if os.path.exists(path):
                os.remove(path)

    def _corners(self, n):
        return screen_scene.in_frame(
            [(0, 0), (SCREEN[0], 0), SCREEN, (0, SCREEN[1])],
            self.film.transforms[n])

    def test_the_video_is_looked_through_for_markers_once(self):
        """Looking through half an hour of video takes over a minute and
        was done at every Track of a recording with nothing kept.
        Catches it being done again once kept, what was kept for another
        video being used, and the run not being found from what was
        kept."""
        path = os.path.join(self.folder, fixation_seen.MARKERS_NAME)
        seen = fixation_seen.markers(self.rec)       # kept by the set-up
        self.assertTrue(os.path.exists(path))
        self.assertEqual(set().union(*seen.values()), set(self.fix.markers))
        with mock.patch.object(fixation_seen.cv2, "VideoCapture",
                               side_effect=AssertionError("looked again")):
            self.assertEqual(fixation_seen.markers(self.rec), seen)
            self.assertEqual(calibrate.find_run(
                self.rec, fixation.saved(self.runs)), self.found)
        with open(path, "w", encoding="utf-8") as f:     # another video's
            f.write('{"every_seconds": 1.0, "video_frames": 7, "seen": {}}')
        self.assertEqual(fixation_seen.markers(self.rec), seen)
        with open(path, "w", encoding="utf-8") as f:
            f.write("{not json")
        self.assertEqual(fixation_seen.markers(self.rec), seen)

    def test_where_the_screen_was_is_kept_frame_by_frame(self):
        """Catches the screen's edge kept somewhere other than where the
        video shows it, the dot on show kept as another dot or at
        another place, a dot kept while none was on show, and the file
        not coming back as written (or a damaged one stopping the
        viewer)."""
        seen = fixation_seen.seen_in(self.fix, self.watched, self.lens)
        self.assertEqual(sorted(seen), [w.frame for w in self.watched])
        for n in (5, 40, 200, 230):                  # 5: before any dot
            dot = fixation.dot_at(self.fix, n / synthetic.FPS)
            np.testing.assert_allclose(seen[n].corners, self._corners(n),
                                       atol=3)
            self.assertEqual(seen[n].dot, dot)
            if dot is None:
                self.assertIsNone(seen[n].place)
            else:
                np.testing.assert_allclose(
                    seen[n].place, screen_scene.in_frame(
                        [self.fix.dots[dot]], self.film.transforms[n])[0],
                    atol=3)
        self.assertIsNone(seen[5].dot)
        path = os.path.join(self.tmp, "seen.csv")
        fixation_seen.write(path, seen)
        back = fixation_seen.read(path)
        self.assertEqual(sorted(back), sorted(seen))
        for n in (5, 200):
            np.testing.assert_allclose(back[n].corners, seen[n].corners,
                                       atol=0.06)
            self.assertEqual(back[n].dot, seen[n].dot)
        np.testing.assert_allclose(back[200].place, seen[200].place,
                                   atol=0.06)
        self.assertEqual(fixation_seen.read(path + ".none"), {})
        for damaged in ("12,not corners,,,\n",
                        '12,"1.0,2.0 3.0,4.0 5.0,6.0",,,\n'):   # 3 corners
            fixation_seen.write(path, seen)
            with open(path, "a", encoding="utf-8") as f:
                f.write(damaged)
            self.assertEqual(fixation_seen.read(path), {}, damaged)

    def test_a_correction_kept_before_gets_the_screens_places_added(self):
        """A correction kept by an earlier version has no places of the
        screen beside it. Catches the viewer never getting them for such
        a recording, the kept correction being worked out again (it may
        have been switched off by hand), and the video being looked
        through when the kept correction's run is not saved here."""
        self._fresh()
        self.addCleanup(self._fresh)
        kept = SHIFT_BACK._replace(run="run-a")
        calibrate.save(kept, calibrate.path_for(self.folder))
        with mock.patch.object(calibrate, "watch",
                               return_value=self.watched) as watch:
            self.assertEqual(calibrate.for_recording(self.rec, self.runs),
                             kept)
            self.assertEqual(calibrate.for_recording(self.rec, self.runs),
                             kept)
        self.assertEqual(watch.call_count, 1)        # the second: all kept
        self.assertEqual(calibrate.load(calibrate.path_for(self.folder)),
                         kept)
        self.assertEqual(
            sorted(fixation_seen.read(fixation_seen.path_for(self.folder))),
            [w.frame for w in self.watched])

        self._fresh()
        gone = kept._replace(run="run-gone")
        calibrate.save(gone, calibrate.path_for(self.folder))
        with mock.patch.object(fixation_seen, "markers",
                               side_effect=AssertionError("looked")):
            self.assertEqual(calibrate.for_recording(self.rec, self.runs),
                             gone)

    def test_a_fixation_screen_whose_run_is_not_saved_here_is_named(self):
        """The run's file stays on the computer that showed the dots.
        Catches a video that plainly shows a fixation screen being
        reported as showing none (so nobody knows to copy the file), and
        that answer being kept, so that copying the file later changes
        nothing."""
        self._fresh()
        self.addCleanup(self._fresh)
        nowhere = os.path.join(self.tmp, "no_runs_here")
        got = calibrate.for_recording(self.rec, nowhere)
        self.assertEqual((got.kind, got.run), (calibrate.NONE, ""))
        said = calibrate.describe(got)
        self.assertTrue(said.startswith(
            "Gaze correction: none. The video shows a fixation screen "
            "(markers " + ", ".join(str(m) for m in sorted(self.fix.markers))
            + ") whose run is not saved on this computer"), said)
        self.assertIn(nowhere, said)
        self.assertFalse(os.path.exists(calibrate.path_for(self.folder)))
        self.assertFalse(calibrate.correct(recording.load(self.folder), got))
        with mock.patch.object(calibrate, "watch",
                               return_value=self.watched):
            self.assertEqual(
                calibrate.for_recording(self.rec, self.runs).kind,
                calibrate.SHIFT)
        self.assertIn("shows no fixation screen", calibrate.describe(None))
        # Two markers are not a fixation screen (a run needs three of
        # its six), nor is a marker read in one look only (a misread).
        two = {0: {12, 40}, 30: {12}, 60: {40, 77}}
        self.assertIsNone(calibrate._unsaved(two, nowhere))
        self.assertIsNotNone(calibrate._unsaved({**two, 90: {77}}, nowhere))

    # --- in the viewer ----------------------------------------------------------
    def _tracked(self):
        """The recording tracked with no items at all, as the first real one was:
        the results as the viewer reads them."""
        self._fresh()
        self.addCleanup(self._fresh)
        with mock.patch.object(calibrate, "watch",
                               return_value=self.watched):
            done = pipeline.run(
                self.folder, out_dir=os.path.join(self.tmp, "out"),
                library_folder=os.path.join(self.tmp, "lib"),
                fixation_folder=self.runs)
        self.assertEqual(done.names, [])
        return results.load(self.folder, done.out_dir)

    def _viewer(self, loaded):
        import tkinter as tk
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display available for tkinter")
        root.withdraw()
        self.addCleanup(root.destroy)
        v = viewer.Viewer(root, loaded)
        v.win.withdraw()
        _life_size(v.canvas)
        self.addCleanup(lambda: v.win.winfo_exists() and v.close())
        v.show_frame(0)
        return v

    def _drawn(self, v, frame):
        """(rings, outlines) drawn on a frame's picture: each ring
        (centre, colour), each outline (its corners, colour). The
        gaze's own red ring is among the rings: tell them by colour."""
        rings, outlines = [], []
        real = correction_bar.cv2.circle, correction_bar.cv2.polylines

        def circle(picture, centre, radius, colour, *more, **named):
            rings.append((centre, tuple(colour)))
            return real[0](picture, centre, radius, colour, *more, **named)

        def polylines(picture, shapes, closed, colour, *more, **named):
            outlines.append((shapes[0], tuple(colour)))
            return real[1](picture, shapes, closed, colour, *more, **named)

        with mock.patch.object(correction_bar.cv2, "circle", circle), \
                mock.patch.object(correction_bar.cv2, "polylines",
                                  polylines):
            v.show_frame(frame)
        return rings, outlines

    def test_the_viewer_shows_the_original_gaze_beside_the_corrected(self):
        """Asked for: "the option to view the original and the corrected one
        on the video". Frame 67: the eye is settled on the second dot.
        Catches the glasses' own gaze not reaching the viewer, the ring
        drawn without the box ticked (or not with it), drawn at the
        corrected gaze, or at another frame's; the row missing, or not
        saying what the correction was; and the box left tickable for a
        run that corrected nothing."""
        loaded = self._tracked()
        truth = self.truth[450]                      # a sample of frame 67
        np.testing.assert_allclose(loaded.points[67], truth, atol=4)
        np.testing.assert_allclose(loaded.raw_points[67], truth + WRONG,
                                   atol=3)
        v = self._viewer(loaded)
        bar = v.correction_bar
        self.assertEqual(bar.frame.winfo_manager(), "pack")
        self.assertIn("Gaze corrected: shifted by (-2", bar.text)
        self.assertIn("fixation run run-a", bar.text)
        original = [c for c, colour in self._drawn(v, 67)[0]
                    if colour == correction_bar.ORIGINAL_BGR]
        self.assertEqual(original, [])
        bar.original_box.invoke()
        (x, y), = [c for c, colour in self._drawn(v, 67)[0]
                   if colour == correction_bar.ORIGINAL_BGR]
        np.testing.assert_allclose((x, y), truth + WRONG, atol=3)
        (x2, y2), = [c for c, colour in self._drawn(v, 200)[0]
                     if colour == correction_bar.ORIGINAL_BGR]
        self.assertGreater(abs(x2 - x) + abs(y2 - y), 40)   # another dot

        # A run that corrected nothing: nothing to tick, and no ring.
        loaded.raw_points = None
        plain = self._viewer(loaded).correction_bar
        self.assertEqual(plain.frame.winfo_manager(), "pack")   # it was seen
        self.assertEqual(str(plain.original_box.cget("state")), "disabled")
        self.assertIsNone(plain.original(67))
        with mock.patch.object(fixation_seen, "read", return_value={}):
            self.assertEqual(
                self._viewer(loaded).correction_bar.frame.winfo_manager(),
                "")                                  # and no screen: no row

    def test_the_viewer_outlines_the_fixation_screen_while_it_is_in_view(self):
        """Asked for: "when the fixation screen is in view, it should be
        clear in the viewer that is being detected. like highlight the
        edges of the screen". Catches no outline, one somewhere other
        than the screen's edge, the dot on show not ringed (or a ring
        with no dot on show), the row not saying it, and any of it shown
        on a frame the screen was not found in."""
        v = self._viewer(self._tracked())
        bar = v.correction_bar
        rings, outlines = self._drawn(v, 200)
        (edge, colour), = outlines
        self.assertEqual(colour, correction_bar.SCREEN_BGR)
        np.testing.assert_allclose(edge, self._corners(200), atol=3)
        dot = fixation.dot_at(self.fix, 200 / synthetic.FPS)
        (ring,), = [[c] for c, colour in rings
                    if colour == correction_bar.SCREEN_BGR]
        np.testing.assert_allclose(ring, screen_scene.in_frame(
            [self.fix.dots[dot]], self.film.transforms[200])[0], atol=3)
        self.assertEqual(bar.seen_var.get(),
                         f"Fixation screen in view: dot {dot + 1}")
        rings, outlines = self._drawn(v, 5)          # before the first dot
        self.assertEqual(len(outlines), 1)
        self.assertEqual([c for c, colour in rings
                          if colour == correction_bar.SCREEN_BGR], [])
        self.assertEqual(bar.seen_var.get(), "Fixation screen in view")
        del bar.seen[150]                            # not found in this one
        rings, outlines = self._drawn(v, 150)
        self.assertEqual(outlines, [])
        self.assertEqual([c for c, colour in rings
                          if colour == correction_bar.SCREEN_BGR], [])
        self.assertEqual(bar.seen_var.get(), "")


del TestFromAVideo        # its tests run once, as TestSeenInTheVideo's


SHIFT_BACK = calibrate.Correction(
    calibrate.SHIFT, ((1.0, 0.0, -160.0), (0.0, 1.0, 0.0)), "run-a", 10,
    160.0, 2.0, "")


class TestInTheResults(unittest.TestCase):
    """A recording's correction reaching what Track writes."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="gaze_items_fixres_")
        cls.none = os.path.join(cls.tmp, "no_runs")
        # Objects: the eye is on the card; the glasses say 160 px right
        # of it, on nothing.
        view = synthetic.view_of()
        cls.card = synthetic.true_quad("card", view).mean(axis=0)
        cls.raw = cls.card + np.float32([160, 0])
        cls.folder = synthetic.write_recording(
            os.path.join(cls.tmp, "rec"),
            [synthetic.frame_of(synthetic.desk(), view)] * 30,
            np.tile(cls.raw, (200, 1)))
        synthetic.write_fixations(cls.folder, ((0.1, 0.6),))
        cls.items_path = os.path.join(cls.tmp, "items.json")
        items.save(cls.items_path, [
            items.View("card", 0, synthetic.true_quad("card", view)),
            items.View("blank", 0, synthetic.true_quad("blank", view))])

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _track(self, corrected, out):
        path = calibrate.path_for(self.folder)
        if corrected:
            calibrate.save(SHIFT_BACK, path)
        elif os.path.exists(path):
            os.remove(path)
        return pipeline.run(self.folder, self.items_path,
                            out_dir=os.path.join(self.tmp, out),
                            library_folder=os.path.join(self.tmp, "lib"),
                            fixation_folder=self.none)

    def test_corrected_gaze_decides_what_was_looked_at(self):
        """Catches the correction being worked out but the looks, the
        files or the exports still using the glasses' own gaze, the raw
        position being lost, and raw columns turning up (equal to the
        gaze) in a run that corrected nothing."""
        done = self._track(True, "with")
        rows = _table(os.path.join(done.out_dir, export.OBJECT_FILE))
        self.assertEqual({r["item"] for r in rows}, {"card"})
        self.assertAlmostEqual(float(rows[50]["gaze_x"]), self.card[0],
                               delta=0.2)
        self.assertAlmostEqual(float(rows[50]["raw_gaze_x"]), self.raw[0],
                               delta=0.2)
        self.assertAlmostEqual(float(rows[50]["raw_gaze_y"]), self.raw[1],
                               delta=0.2)
        self.assertEqual([l.item for l in done.looks], ["card"])
        self.assertIn("Gaze correction: shifted by (-160.0, +0.0)",
                      done.summary)
        shown = results.load(self.folder, done.out_dir)
        np.testing.assert_allclose(shown.points[5], self.card, atol=0.2)
        np.testing.assert_allclose(shown.raw_points[5], self.raw, atol=0.2)
        out = os.path.join(self.tmp, "out.csv")
        export.write(self.folder, done.out_dir, export.SAMPLES, out)
        sample = _table(out)[50]
        self.assertAlmostEqual(float(sample["gaze_x"]), self.card[0],
                               delta=0.2)
        self.assertAlmostEqual(float(sample["raw_gaze_x"]), self.raw[0],
                               delta=0.2)
        export.write(self.folder, done.out_dir, export.FIXATIONS, out)
        fix = _table(out)[0]
        self.assertEqual(fix["item"], "card")
        self.assertAlmostEqual(float(fix["gaze_x"]), self.card[0], delta=0.2)

        plain = self._track(False, "without")
        rows = _table(os.path.join(plain.out_dir, export.OBJECT_FILE))
        self.assertEqual({r["item"] for r in rows}, {""})
        self.assertNotIn("raw_gaze_x", rows[0])
        self.assertIn("Gaze correction: none", plain.summary)
        self.assertIsNone(results.load(self.folder,
                                       plain.out_dir).raw_points)
        export.write(self.folder, plain.out_dir, export.SAMPLES, out)
        self.assertNotIn("raw_gaze_x", _table(out)[0])

    def test_track_looks_for_a_fixation_run_among_the_saved_ones(self):
        """Catches Track not looking at all, or looking in another
        folder than the one the fixation screen saves to."""
        runs = os.path.join(self.tmp, "runs")
        fixation.save(_run(5, "run-c"), runs)
        path = calibrate.path_for(self.folder)
        if os.path.exists(path):
            os.remove(path)
        asked = []
        with mock.patch.object(
                calibrate, "find_run",
                side_effect=lambda rec, saved, _seen: asked.append(saved)):
            pipeline.run(self.folder, self.items_path,
                         out_dir=os.path.join(self.tmp, "asked"),
                         library_folder=os.path.join(self.tmp, "lib"),
                         fixation_folder=runs)
        self.assertEqual([[r.name for r in saved] for saved in asked],
                         [["run-c"]])

    @slow
    def test_a_screen_runs_positions_use_the_corrected_gaze(self):
        """Catches screen mode placing the glasses' own gaze on the
        screen (40 px out, 100 screen pixels here) while saying it was
        corrected, and its Neon Player file disagreeing with it."""
        spot = (700.0, 300.0)
        transform = screen_scene.to_frame()
        true = screen_scene.in_frame([spot], transform)[0]
        folder = synthetic.write_recording(
            os.path.join(self.tmp, "screen_rec"),
            [screen_scene.frame(screen_scene.picture(), transform)] * 30,
            np.tile(true + np.float32([40, -30]), (200, 1)),
            recording_id=synthetic.RECORDING_ID)
        layout = screen_scene.layout()
        screen.save(screen_pipeline.layout_path(folder), layout)
        calibrate.save(SHIFT_BACK._replace(
            matrix=((1.0, 0.0, -40.0), (0.0, 1.0, 30.0))),
            calibrate.path_for(folder))
        done = screen_pipeline.run(folder, fixation_folder=self.none)
        row = _table(os.path.join(done.out_dir, export.SCREEN_FILE))[50]
        self.assertAlmostEqual(float(row["screen_x"]), spot[0], delta=4)
        self.assertAlmostEqual(float(row["screen_y"]), spot[1], delta=4)
        self.assertAlmostEqual(float(row["gaze_x"]), true[0], delta=0.2)
        self.assertAlmostEqual(float(row["raw_gaze_x"]), true[0] + 40,
                               delta=0.2)
        self.assertIn("Gaze correction: shifted by (-40.0, +30.0)",
                      done.summary)
        shown = screen_pipeline.load(folder)
        self.assertAlmostEqual(shown.raw_points[5][0], true[0] + 40,
                               delta=0.2)
        self.assertAlmostEqual(shown.points[5][0], true[0], delta=0.2)
        player = _table(os.path.join(
            done.out_dir, screen_pipeline.PLAYER_EXPORT_NAME))[50]
        sx, _, sw, _ = layout.surface
        self.assertAlmostEqual(
            float(player["gaze position on surface x [normalized]"]),
            (spot[0] - sx) / sw, delta=0.01)

        runs = os.path.join(self.tmp, "screen_runs")
        fixation.save(_run(6, "run-d"), runs)
        os.remove(calibrate.path_for(folder))
        asked = []
        with mock.patch.object(
                calibrate, "find_run",
                side_effect=lambda rec, saved, _seen: asked.append(saved)):
            plain = screen_pipeline.run(folder, fixation_folder=runs)
        self.assertEqual([[r.name for r in saved] for saved in asked],
                         [["run-d"]])
        self.assertIn("Gaze correction: none", plain.summary)
        self.assertNotIn("raw_gaze_x", _table(os.path.join(
            plain.out_dir, export.SCREEN_FILE))[0])
        self.assertIsNone(screen_pipeline.load(folder).raw_points)
        # The task's own screen has markers too (0 to 5): they are not a
        # fixation screen's, and must not be reported as one.
        self.assertEqual(fixation_seen.markers(recording.load(folder)), {})
        self.assertIn("shows no fixation screen", plain.summary)

class _Clock:
    def __init__(self):
        self.now = 1000.0

    def __call__(self):
        return self.now


class TestTheWindows(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display available for tkinter")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.tmp = tempfile.mkdtemp(prefix="gaze_items_fixwin_")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        saved_path = settings.PATH
        settings.PATH = os.path.join(self.tmp, "settings.json")
        self.addCleanup(lambda: setattr(settings, "PATH", saved_path))

    def _shown(self, run):
        clock, done = _Clock(), []
        shown = fixation_window.FixationWindow(
            self.root, lambda r, finished, problem: done.append(
                (r, finished, problem)),
            folder=self.tmp, clock=clock, show=False,
            new_run=lambda width, height: run)
        return shown, clock, done

    def test_the_dots_come_up_in_order_and_the_run_is_kept(self):
        """Catches the run not being saved until the end (a showing that
        is interrupted could not be linked to its recording), a dot
        skipped or shown out of order, and the finished run losing its
        times."""
        run = _run()
        shown, clock, done = self._shown(run)
        shown.begin(SCREEN)
        self.assertIsNone(shown.showing)
        self.assertEqual([(r.name, r.finished)
                          for r in fixation.saved(self.tmp)],
                         [("run-a", False)])
        order = []
        for step in range(38):                      # to 14.8 s of 15.5
            clock.now = 1000.0 + step * 0.4
            shown.tick()
            order.append(shown.showing)
        self.assertEqual([d for i, d in enumerate(order)
                          if i == 0 or d != order[i - 1]],
                         [None, *range(10)])
        self.assertEqual(done, [])
        clock.now = 1000.0 + fixation.total_seconds(run)
        shown.tick()
        self.assertEqual([(r.name, f, p) for r, f, p in done],
                         [("run-a", True, "")])
        kept = fixation.saved(self.tmp)[0]
        self.assertTrue(kept.finished)
        self.assertEqual(len(kept.shown), 10)
        self.assertAlmostEqual(kept.shown[1] - kept.shown[0], 1.6, delta=0.41)
        shown.tick()                                # after it has closed
        self.assertEqual(len(done), 1)

    def test_escape_abandons_and_says_so(self):
        """Catches an abandoned showing being kept as a finished one, and
        the caller being told twice."""
        shown, clock, done = self._shown(_run())
        shown.begin(SCREEN)
        clock.now = 1000.0 + 0.5 + 1.5 * 2 + 0.1    # the third dot
        shown.tick()
        shown.abandon()
        shown.abandon()
        self.assertEqual([f for _, f, _ in done], [False])
        kept = fixation.saved(self.tmp)[0]
        self.assertFalse(kept.finished)
        self.assertEqual(len(kept.shown), 1)

    def test_the_run_is_made_for_the_size_the_window_ends_up(self):
        """Going full screen takes a moment, and the window can end up
        smaller than the screen. Catches the run being made for the size
        the window had while still growing (markers cut off or floating
        inside), a wait that never ends, and a screen too small for the
        dots leaving a blank window up."""
        clock, done, sizes = _Clock(), [], [(200, 200), (900, 500),
                                            (1512, 945), (1512, 945)]
        shown = fixation_window.FixationWindow(
            self.root, lambda *told: done.append(told), folder=self.tmp,
            clock=clock, show=False, size=lambda: sizes.pop(0))
        shown._settle()
        shown._settle()
        shown._settle()
        self.assertIsNone(shown.run)
        shown._settle()
        self.assertEqual((shown.run.width, shown.run.height), (1512, 945))
        self.assertEqual(fixation.saved(self.tmp)[0].width, 1512)
        shown.abandon()

        never = [(n, n) for n in range(500, 540)]
        restless = fixation_window.FixationWindow(
            self.root, None, folder=self.tmp, clock=clock, show=False,
            size=lambda: never.pop(0))
        for _ in range(14):
            if restless.run is None:
                restless._settle()
        self.assertIsNotNone(restless.run)
        restless.abandon()

        small = fixation_window.FixationWindow(
            self.root, lambda *told: done.append(told), folder=self.tmp,
            clock=clock, show=False, size=lambda: (300, 200))
        small._settle()
        small._settle()
        self.assertTrue(small.closed)
        self.assertEqual(done[-1][:2], (None, False))
        self.assertIn("too small", done[-1][2])

    def test_the_main_windows_button_shows_a_run_made_for_this_screen(self):
        """Catches the button doing nothing, the screen coming up when
        Cancel was pressed, the runs being saved where Track does not
        look, and the window saying nothing afterwards (or hiding that
        the run could not be saved)."""
        made, answers, errors = [], [False, True], []

        class Fake:
            def __init__(self, parent, on_done, folder=None, **kwargs):
                made.append((on_done, folder, self))
                self.started = False

            def start(self):
                self.started = True

        w = window.Window(self.root, restore=False)
        w.fixation_folder = self.tmp
        with mock.patch.object(window.fixation_window, "FixationWindow",
                               Fake), \
                mock.patch.object(window.messagebox, "askokcancel",
                                  lambda *a, **k: answers.pop(0)), \
                mock.patch.object(window.messagebox, "showerror",
                                  lambda *a, **k: errors.append(a)):
            w.fixation_screen()
            self.assertEqual(made, [])              # Cancel
            w.fixation_screen()
            on_done, folder, fake = made[0]
            self.assertTrue(fake.started)
            self.assertEqual(folder, self.tmp)
            run = _run()
            on_done(run._replace(finished=True), True, "")
            self.assertIn(run.name, w.status_var.get())
            self.assertIn("shown", w.status_var.get())
            on_done(run, False, "")
            self.assertIn("stopped", w.status_var.get())
            self.assertEqual(errors, [])
            on_done(None, False, "could not be saved")
            self.assertEqual(errors[0][1], "could not be saved")
            self.assertIn("not shown", w.status_var.get())

    def test_track_looks_where_the_fixation_screen_saved_its_run(self):
        """The button saves runs in the window's fixation folder; Track
        must look for them there, in both modes. Catches Track looking
        in the default place while the runs are somewhere else (no
        recording would then ever be corrected)."""
        w = window.Window(self.root, restore=False)
        w.fixation_folder = self.tmp
        with mock.patch.object(window.pipeline, "run") as objects, \
                mock.patch.object(window.screen_pipeline, "run") as screens:
            w._work("rec", "items.json", False)
            w._screen_work("rec", False)
        self.assertEqual(objects.call_args.kwargs["fixation_folder"],
                         self.tmp)
        self.assertEqual(screens.call_args.kwargs["fixation_folder"],
                         self.tmp)


if __name__ == "__main__":
    unittest.main()
