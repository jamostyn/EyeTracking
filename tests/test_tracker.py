"""The tracker against a made-up desk with known answers (tests/synthetic):
does it put each item's outline where the item is, and say "not found"
when the item is out of the picture, covered, or gone."""

import gc
import threading
import time
import unittest

import numpy as np

from gaze_items import items, tracker
from tests import synthetic


def _views(names=("card", "blank"), transform=None):
    transform = synthetic.view_of() if transform is None else transform
    return [items.View(n, 0, synthetic.true_quad(n, transform)) for n in names]


def _corner_error(location, truth) -> float:
    return float(np.linalg.norm(location.outline - truth, axis=1).max())


def _shown_error(location, truth) -> float:
    """How far a found outline is from the part of the true one that is
    in the picture (the tracker cuts outlines to the picture)."""
    return synthetic.corner_gap(
        location.outline, tracker.clipped(truth, synthetic.FRAME))


class TestFinding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.desk = synthetic.desk()
        cls.reference = synthetic.frame_of(cls.desk, synthetic.view_of())

    def _tracker(self, names=("card", "blank"), **params):
        return tracker.Tracker(
            _views(names), {0: self.reference},
            tracker.DEFAULTS._replace(**params))

    def test_an_item_is_outlined_where_it_is_after_the_head_moves(self):
        """The camera shifts, turns and moves closer. Catches the outline
        staying where it was on the reference frame, or being carried
        through the wrong transform."""
        moved = synthetic.view_of(shift=(60, -40), turn_deg=12, zoom=1.15)
        found = self._tracker().update(
            synthetic.frame_of(self.desk, moved))
        card = found["card"]
        self.assertEqual(card.method, tracker.METHOD_DIRECT)
        self.assertLess(_corner_error(card, synthetic.true_quad("card", moved)),
                        4.0)
        self.assertGreater(
            np.linalg.norm(card.outline - synthetic.true_quad(
                "card", synthetic.view_of()), axis=1).min(), 20.0)
        self.assertAlmostEqual(card.in_view, 1.0, places=2)

    def test_a_plain_item_is_found_by_what_surrounds_it(self):
        """A grey square has almost no features of its own. Catches plain
        items never being found once the head has moved."""
        moved = synthetic.view_of(shift=(40, 30), turn_deg=-8)
        blank = self._tracker().update(
            synthetic.frame_of(self.desk, moved))["blank"]
        self.assertIsNotNone(blank)
        self.assertEqual(blank.method, tracker.METHOD_NEARBY)
        self.assertLess(_corner_error(
            blank, synthetic.true_quad("blank", moved)), 6.0)

    def test_an_item_out_of_the_picture_is_not_found(self):
        """Asked for: "sometimes not all items will be in the screen". The head
        turns until the card is far outside the frame while the note is
        still in it. Catches an outline being reported for something the
        camera cannot see, and one missing item hiding the others."""
        away = synthetic.view_of(shift=(650, 150))
        # The note is marked on a second reference frame: the first does
        # not show it.
        there = synthetic.view_of(shift=(600, 100))
        track = tracker.Tracker(
            _views(("card",)) + [items.View(
                "note", 1, synthetic.true_quad("note", there))],
            {0: self.reference, 1: synthetic.frame_of(self.desk, there)})
        found = track.update(synthetic.frame_of(self.desk, away))
        self.assertIsNone(found["card"])
        self.assertIsNotNone(found["note"])
        self.assertLess(_shown_error(
            found["note"], synthetic.true_quad("note", away)), 4.0)

    def test_an_item_half_off_the_edge_is_found_and_says_how_much_shows(self):
        """Catches a partly visible item being dropped, `in_view`
        not telling the part that shows from the whole, and (Asked for: "the
        AOI should be flat against the edge") its outline running off
        the picture, where its corners cannot be reached."""
        edge = synthetic.view_of(shift=(310, 0))
        card = self._tracker().update(
            synthetic.frame_of(self.desk, edge))["card"]
        self.assertIsNotNone(card)
        truth = synthetic.true_quad("card", edge)
        self.assertLess(truth[:, 0].min(), -50)       # off the left edge
        self.assertLess(_shown_error(card, truth), 6.0)
        self.assertGreaterEqual(card.outline[:, 0].min(), 0.0)
        # Flat against the edge: two corners ON it, not just near it.
        self.assertEqual(int((card.outline[:, 0] == 0.0).sum()), 2)
        expected = tracker.share_in_view(truth, synthetic.FRAME)
        self.assertTrue(0.2 < expected < 0.8, expected)
        self.assertAlmostEqual(card.in_view, expected, delta=0.05)

    def test_an_outline_lying_along_the_edge_gains_no_corner_when_found(self):
        """A view whose top side lies along the picture's edge (an item
        cut by it) is carried into a frame a hair inside at one end and
        a hair outside at the other. Catches the cut leaving a stray
        corner where that side crosses the edge: one more on every
        run, each to be removed by hand."""
        here = synthetic.view_of(shift=(650, 150))
        frame = synthetic.frame_of(self.desk, here)
        cut = tracker.clipped(synthetic.true_shape(
            "note", synthetic.CUT_CORNER, here), synthetic.FRAME)
        self.assertEqual(len(cut), 5)
        self.assertEqual(int((cut[:, 1] == 0.0).sum()), 2)
        note = tracker.Tracker([items.View("note", 0, cut)],
                               {0: frame}).update(frame)["note"]
        self.assertEqual(len(note.outline), 5)
        self.assertLess(synthetic.corner_gap(note.outline, cut), 1.0)

    def test_a_covered_item_is_not_found_rather_than_outlined_where_it_was(self):
        """A hand over the item: its surroundings still match, so the
        tracker could say "it is here". Looking at the hand is not looking
        at the item. Catches the appearance check being dropped -- which
        the second half shows would leave an outline round the hand."""
        moved = synthetic.view_of(shift=(30, 20), turn_deg=5)
        covered = synthetic.frame_of(synthetic.desk(covered=("card",)), moved)
        self.assertIsNone(self._tracker().update(covered)["card"])
        unchecked = self._tracker(min_likeness=-1.0).update(covered)["card"]
        self.assertIsNotNone(unchecked)
        self.assertEqual(unchecked.method, tracker.METHOD_NEARBY)

    def test_an_item_taken_away_is_not_found(self):
        """Catches an item that is no longer there being reported from its
        surroundings alone."""
        moved = synthetic.view_of(shift=(-30, 10))
        gone = synthetic.frame_of(synthetic.desk(absent=("card",)), moved)
        self.assertIsNone(self._tracker().update(gone)["card"])

    def test_an_item_marked_where_the_frame_does_not_show_it_is_refused(self):
        """The note is off the right of the reference frame. Marking it
        there teaches the tracker nothing, and it would simply never be
        found. Catches that passing silently."""
        with self.assertRaises(tracker.ReferenceError_) as caught:
            self._tracker(("card", "note"))
        self.assertIn("note", str(caught.exception))

    def test_a_second_view_finds_what_the_first_cannot(self):
        """An item marked on two frames is found from whichever fits.
        Here the first 'view' is a wrong outline over bare desk far from
        the card; the second is right. Catches only the first view of an
        item being used."""
        moved = synthetic.view_of(shift=(20, 20), turn_deg=6)
        wrong = items.View("card", 0, items.box_quad(20, 20, 60, 40))
        right = _views(("card",))[0]
        track = tracker.Tracker([wrong, right], {0: self.reference})
        card = track.update(synthetic.frame_of(self.desk, moved))["card"]
        self.assertIsNotNone(card)
        self.assertLess(_corner_error(
            card, synthetic.true_quad("card", moved)), 4.0)


class TestShapes(unittest.TestCase):
    """Outlines that are not four-cornered boxes."""

    @classmethod
    def setUpClass(cls):
        cls.desk = synthetic.desk()
        cls.reference = synthetic.frame_of(cls.desk, synthetic.view_of())

    def _track(self, shares):
        view = items.View("card", 0, synthetic.true_shape(
            "card", shares, synthetic.view_of()))
        return tracker.Tracker([view], {0: self.reference})

    def test_a_drawn_shape_keeps_its_shape_as_the_head_moves(self):
        """An L drawn round part of the card: six corners, not convex.
        Catches the shape being squared off to a box, losing or
        reordering its corners, or being refused for not being convex."""
        moved = synthetic.view_of(shift=(50, -30), turn_deg=10, zoom=1.1)
        found = self._track(synthetic.ELL).update(
            synthetic.frame_of(self.desk, moved))["card"]
        self.assertIsNotNone(found)
        truth = synthetic.true_shape("card", synthetic.ELL, moved)
        self.assertEqual(found.outline.shape, truth.shape)
        self.assertLess(np.linalg.norm(found.outline - truth, axis=1).max(),
                        4.0)
        self.assertEqual(found.frame.shape, (4, 2))

    def test_only_what_is_inside_the_shape_is_the_item(self):
        """The point of drawing a shape instead of a box: what lies in the
        box's corners but outside the shape is background. Here the card's
        cut-off corner is painted over; the item itself is untouched, so
        it must still be found, and found by its own features. Catches
        the background in the box's corner counting as part of the item
        (it would then be judged covered, or learned as part of it)."""
        moved = synthetic.view_of(shift=(30, 20), turn_deg=5)
        desk = synthetic.desk()
        x, y, w, h = synthetic.ITEMS["card"]
        corner = np.int32([[x + w, y + int(0.62 * h)], [x + w, y + h],
                           [x + int(0.62 * w), y + h]])
        import cv2
        cv2.fillPoly(desk, [corner], (150, 170, 215))
        track = self._track(synthetic.CUT_CORNER)
        own = len(track.views["card"][0].own[0])
        boxed = tracker.Tracker(
            [items.View("card", 0, synthetic.true_quad(
                "card", synthetic.view_of()))], {0: self.reference})
        self.assertLess(own, len(boxed.views["card"][0].own[0]))
        found = track.update(synthetic.frame_of(desk, moved))["card"]
        self.assertIsNotNone(found)
        self.assertGreater(found.likeness, 0.8)

    def test_a_change_beside_a_shape_is_not_a_change_to_the_item(self):
        """An L drawn on the plain square, which is found by its
        surroundings and so must pass the appearance check. Something is
        then put down in the corner the L leaves out. Catches the check
        looking at the whole box round the shape: the newcomer would make
        the item 'not look like itself' and it would be reported as not
        found."""
        import cv2
        moved = synthetic.view_of(shift=(20, 15), turn_deg=4)
        desk = synthetic.desk()
        x, y, w, h = synthetic.ITEMS["blank"]
        rng = np.random.default_rng(11)
        for _ in range(60):                      # clutter in the top right
            cx = int(x + w * rng.uniform(0.45, 0.98))
            cy = int(y + h * rng.uniform(0.02, 0.55))
            cv2.circle(desk, (cx, cy), int(rng.integers(3, 9)),
                       tuple(int(c) for c in rng.integers(0, 255, 3)), -1)
        view = items.View("blank", 0, synthetic.true_shape(
            "blank", synthetic.ELL, synthetic.view_of()))
        found = tracker.Tracker([view], {0: self.reference}).update(
            synthetic.frame_of(desk, moved))["blank"]
        self.assertIsNotNone(found)
        self.assertEqual(found.method, tracker.METHOD_NEARBY)
        self.assertGreater(found.likeness, 0.8)

    def test_how_much_of_a_shape_shows_is_worked_out_for_any_shape(self):
        """An L half off the picture's edge. Catches `in_view` being
        worked out for the box round the shape, or failing for shapes
        that are not convex."""
        ell = np.float32([[0, 0], [40, 0], [40, 60], [100, 60], [100, 100],
                          [0, 100]])                    # area 6400
        self.assertAlmostEqual(tracker.polygon_area(ell), 6400.0)
        size = (800, 600)
        self.assertAlmostEqual(tracker.share_in_view(ell + 100, size), 1.0)
        # Pushed off the left edge by 40: the upright bar is gone (2400
        # of it) and 40 x 40 of the foot: 2400 of 6400 is left.
        self.assertAlmostEqual(
            tracker.share_in_view(ell + [-40, 100], size), 2400 / 6400,
            places=3)
        self.assertEqual(tracker.share_in_view(ell + [-500, 0], size), 0.0)
        box = tracker.bounding_frame(ell + [-40, 100])
        self.assertAlmostEqual(tracker.share_in_view(box, size), 0.6,
                               places=3)

    def test_the_look_of_a_shape_is_judged_inside_the_shape_only(self):
        """Catches the appearance check comparing the whole box: two
        patches that agree inside a triangle and differ outside it must
        count as alike."""
        frame = np.float32([[0, 0], [100, 0], [100, 100], [0, 100]])
        triangle = np.float32([[0, 0], [100, 0], [0, 100]])
        mask = tracker.patch_mask(triangle, frame)
        self.assertAlmostEqual(mask.mean(), 0.5, delta=0.05)
        self.assertTrue(mask[5, 5])
        self.assertFalse(mask[45, 45])
        rng = np.random.default_rng(3)
        a = rng.random((48, 48)).astype(np.float32) * 200
        b = a.copy()
        b[~mask] = rng.random(int((~mask).sum())).astype(np.float32) * 200
        self.assertAlmostEqual(tracker.likeness(a, b, mask), 1.0, places=4)
        self.assertLess(tracker.likeness(a, b), 0.8)


class TestGeometry(unittest.TestCase):
    SQUARE = np.float32([[0, 0], [100, 0], [100, 100], [0, 100]])

    def test_share_in_view(self):
        """Catches the share being of the picture rather than of the
        item, or an outline wholly outside counting as seen."""
        size = (800, 600)
        self.assertAlmostEqual(tracker.share_in_view(self.SQUARE + 50, size), 1.0)
        self.assertAlmostEqual(
            tracker.share_in_view(self.SQUARE + [750, 100], size), 0.5,
            places=2)
        self.assertEqual(tracker.share_in_view(self.SQUARE + 2000, size), 0.0)

    def test_an_unbelievable_outline_is_refused(self):
        """A bad fit shows up as an outline turned inside out, mirrored,
        or shrunk to a speck. Catches such fits being reported as finds."""
        self.assertTrue(tracker.sane(self.SQUARE * 1.5 + 30, self.SQUARE))
        self.assertFalse(tracker.sane(self.SQUARE[::-1], self.SQUARE))
        self.assertFalse(tracker.sane(self.SQUARE * 0.05, self.SQUARE))
        bow_tie = self.SQUARE[[0, 1, 3, 2]]
        self.assertFalse(tracker.sane(bow_tie, self.SQUARE))

    def test_likeness_ignores_brightness_and_tells_patterns_apart(self):
        """Catches a dimmer room counting as a different item, and two
        different patterns counting as the same."""
        rng = np.random.default_rng(1)
        a = rng.random((48, 48)).astype(np.float32) * 200
        b = rng.random((48, 48)).astype(np.float32) * 200
        self.assertAlmostEqual(tracker.likeness(a, a * 0.5 + 20), 1.0, places=4)
        self.assertLess(abs(tracker.likeness(a, b)), 0.2)
        self.assertEqual(tracker.likeness(a, np.full_like(a, 7.0)), 0.0)


class TestFeaturesAhead(unittest.TestCase):
    """Several pictures' features found at once (tracker.features_ahead),
    with a stand-in for the finding: a picture here is one number, its
    "features" that number, and each finding takes as long as wanted."""

    def setUp(self):
        self.real = tracker.features
        self.addCleanup(lambda: setattr(tracker, "features", self.real))
        self.lock = threading.Lock()
        self.threads, self.running, self.most_running = [], 0, 0
        self.takes = lambda number: 0.002

        def stand_in(gray, params):
            number = int(gray[0, 0])
            with self.lock:
                self.threads.append(threading.current_thread())
                self.running += 1
                self.most_running = max(self.most_running, self.running)
            time.sleep(self.takes(number))
            with self.lock:
                self.running -= 1
            if number == 250:
                raise ValueError("no features in this one")
            return number, "features"

        tracker.features = stand_in

    def _pictures(self, numbers, pulled=None):
        for key, number in enumerate(numbers):
            if pulled is not None:
                pulled.append(key)
            yield key, (None if number is None
                        else np.full((4, 4), number, np.uint8))

    def test_each_picture_gets_its_own_features_in_the_pictures_order(self):
        """The earlier pictures here take longest, so their features
        are ready last. Catches the answers coming out in the order they
        were finished, a picture handed its neighbour's features, and a
        missing picture (None: the video ran short, or a frame that is
        not searched) losing its place or being searched."""
        numbers = [None if k % 5 == 3 else k for k in range(30)]
        self.takes = lambda number: 0.03 if number < 6 else 0.001
        got = list(tracker.features_ahead(self._pictures(numbers),
                                          workers=3))
        self.assertEqual([key for key, _p, _f in got], list(range(30)))
        for (key, picture, found), number in zip(got, numbers):
            if number is None:
                self.assertIsNone(picture)
                self.assertIsNone(found)
            else:
                self.assertEqual(int(picture[0, 0]), number)
                self.assertEqual(found, (number, "features"))
        self.assertEqual(len(self.threads), 24)     # once each, no more

    def test_the_finding_is_done_in_other_threads_several_at_a_time(self):
        """Catches the finding being done here after all (no faster
        than before), or one at a time."""
        self.takes = lambda number: 0.02
        list(tracker.features_ahead(self._pictures(range(16)), workers=4))
        self.assertNotIn(threading.main_thread(), self.threads)
        self.assertGreaterEqual(self.most_running, 3)
        self.assertLessEqual(self.most_running, 4)

    def test_only_a_few_pictures_are_held_at_a_time(self):
        """A half-hour video is 56,000 pictures of 6 MB. Catches the
        whole video being read in before the first answer comes out."""
        pulled, ahead = [], []
        for key, _picture, _found in tracker.features_ahead(
                self._pictures(range(60), pulled), workers=2):
            ahead.append(len(pulled) - key)
        self.assertLessEqual(max(ahead), 2 * 2)
        self.assertEqual(len(ahead), 60)

    def test_a_failure_comes_out_at_its_picture_and_stops_the_rest(self):
        """Catches a failure in a thread being swallowed (the frame
        then has no features and no reason), or the run hanging."""
        pulled, got = [], []
        numbers = list(range(8)) + [250] + list(range(9, 200))
        with self.assertRaises(ValueError):
            for key, _picture, _found in tracker.features_ahead(
                    self._pictures(numbers, pulled), workers=2):
                got.append(key)
        self.assertEqual(got, list(range(8)))
        self.assertLess(len(pulled), 20)

    def test_unreachable_objects_are_cleared_out_in_the_calling_thread(self):
        """Python clears out unreachable objects in whichever thread is
        making objects when their number passes a limit; a window (Tk)
        object cleared out in a thread that is not its own stops the
        program. With the finding in other threads that happened: the
        whole test run died with "Tcl_AsyncDelete: async handler deleted
        by the wrong thread". Catches the clearing-out being left to
        start in those threads, never being done at all during a long
        video, and being left switched off afterwards. The finding here
        makes thousands of objects, as the real one does."""
        where = []

        def started(phase, _info):
            if phase == "start":
                where.append(threading.current_thread())

        def busy(number):
            [[n] for n in range(3000)]              # objects, lots of them
            return 0.0

        self.takes = busy
        gc.callbacks.append(started)
        self.addCleanup(lambda: started in gc.callbacks
                        and gc.callbacks.remove(started))
        self.assertTrue(gc.isenabled())
        list(tracker.features_ahead(
            self._pictures([k % 200 for k in range(2 * tracker.COLLECT_EVERY)]),
            workers=4))
        gc.callbacks.remove(started)
        self.assertTrue(gc.isenabled())
        self.assertEqual(set(where), {threading.main_thread()})
        self.assertEqual(len(where), 2)             # once every COLLECT_EVERY
        # Found switched off, it is left switched off.
        gc.disable()
        self.addCleanup(gc.enable)
        list(tracker.features_ahead(self._pictures(range(5)), workers=2))
        self.assertFalse(gc.isenabled())

    def test_features_found_already_are_used_not_found_again(self):
        """Catches update() finding the features itself all the same
        (the work done twice), or fitting to other features than the
        ones it is handed."""
        tracker.features = self.real
        desk = synthetic.desk()
        reference = synthetic.frame_of(desk, synthetic.view_of())
        moved = synthetic.frame_of(desk, synthetic.view_of(shift=(60, 25)))
        plain = tracker.Tracker(_views(), {0: reference}).update(moved)
        handed = tracker.Tracker(_views(), {0: reference})
        ready = tracker.features(tracker.to_gray(moved))
        fresh = tracker.Tracker(_views(), {0: reference})

        def never(gray, params):
            raise AssertionError("the features were found again")

        tracker.features = never
        got = handed.update(moved, ready)
        for name in ("card", "blank"):
            np.testing.assert_array_equal(got[name].outline,
                                          plain[name].outline)
        # Handed no features, a tracker with no frame before finds nothing.
        empty = (np.zeros((0, 2), np.float32), np.zeros((0, 128), np.float32))
        self.assertIsNone(fresh.update(moved, empty)["card"])


if __name__ == "__main__":
    unittest.main()
