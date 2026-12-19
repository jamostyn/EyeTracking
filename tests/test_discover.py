"""Finding the items without anyone marking them (gaze_items/discover.py
and detect.py), on the made-up desk. The detector is stood in for by one
that "sees" the made-up items wherever they truly are, so what is tested
is what discovery DOES with detections: which become items, which are the
same item again, which are dropped."""

import csv
import os
import shutil
import tempfile
import unittest

import numpy as np

from gaze_items import (detect, discover, items, pipeline, recording,
                        results, tracker)
from tests import slow, synthetic

KINDS = {"card": "book", "blank": "mouse", "note": "book"}


class FakeDetector:
    """Reports each made-up item whose true outline is wholly in the
    picture, under the kind KINDS gives it. `extra[frame]` adds
    detections to that call (counted from 0); `covered` items are not
    reported."""

    def __init__(self, transforms, extra=None, covered=()):
        self.transforms = transforms
        self.extra = extra or {}
        self.covered = set(covered)
        self.calls = 0

    def detect(self, frame):
        transform = self.transforms[self.calls]
        found = list(self.extra.get(self.calls, []))
        self.calls += 1
        w, h = synthetic.FRAME
        for name, kind in KINDS.items():
            if name in self.covered:
                continue
            quad = synthetic.true_quad(name, transform)
            x0, y0 = quad.min(axis=0)
            x1, y1 = quad.max(axis=0)
            if x0 >= 0 and y0 >= 0 and x1 <= w and y1 <= h:
                found.append(detect.Detection(
                    kind, 0.9, (float(x0), float(y0), float(x1 - x0),
                                float(y1 - y0))))
        return found


class _Desk(unittest.TestCase):
    """Sixteen seconds at the desk, one sample every two: the camera
    drifts for four samples (card and blank in view), looks right for two
    (only the note), and comes back for three."""
    SHIFTS = [(0, 0), (20, 5), (40, 10), (30, 0),
              (650, 0), (640, -10), (10, 10), (25, 15), (5, 0)]

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="gaze_items_disc_")
        desk = synthetic.desk()
        cls.sampled = [synthetic.view_of(shift=s) for s in cls.SHIFTS]
        frames = []
        for transform in cls.sampled:            # 60 frames = 2 s each
            frames += [synthetic.frame_of(desk, transform)] * 60
        cls.folder = synthetic.write_recording(
            os.path.join(cls.tmp, "rec"), frames[:-59],
            np.full((40, 2), 400.0),
            # The view changes exactly on the sampled moments here, so an
            # uneven clock would sample the frame before the change.
            even_times=True)
        cls.rec = recording.load(cls.folder)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _found(self, **kwargs):
        return discover.discover(self.rec, FakeDetector(self.sampled,
                                                        **kwargs))


class TestDiscover(_Desk):
    def test_each_thing_becomes_one_item_however_often_it_is_seen(self):
        """The card is detected in seven samples and must be ONE item.
        Catches a new item per sighting, the two "book"s being taken for
        one, and an item that comes into view later (the note, first seen
        at the fifth sample) being missed."""
        found = self._found()
        names = items.names(found.views)
        self.assertEqual(sorted(names), ["book 1", "book 2", "mouse 1"])
        first = {v.name: v for v in reversed(found.views)}
        self.assertEqual(first["book 1"].frame, 0)
        self.assertEqual(first["book 2"].frame, 240)      # the fifth sample
        self.assertLess(np.linalg.norm(
            first["book 1"].outline - items.box_quad(*discover._bounds(
                synthetic.true_quad("card", self.sampled[0]))),
            axis=1).max(), 1.0)
        by_name = {r[0]: r for r in found.report}
        self.assertGreaterEqual(by_name["book 1"][2], 5)   # seen again
        self.assertTrue(all(r[3] for r in found.report))

    def test_a_thing_named_once_and_never_again_is_left_out(self):
        """The detector puts a name on something that is not there now
        and then. Catches a one-off mistake becoming an item that is then
        'followed' through the whole video."""
        ghost = detect.Detection("tv", 0.8, (40.0, 40.0, 70.0, 60.0))
        found = self._found(extra={1: [ghost]})
        self.assertNotIn("tv 1", items.names(found.views))
        dropped = [r for r in found.report if not r[3]]
        self.assertEqual([r[0] for r in dropped], ["tv 1"])
        self.assertIn("left out", discover.report_text(found))

    def test_people_and_cut_off_or_tiny_things_do_not_become_items(self):
        """Catches the wearer's own arm (a "person" at the picture's
        edge), a thing half out of the picture, and a speck starting
        items."""
        w, h = synthetic.FRAME
        size = (w, h)
        ok = detect.Detection("cup", 0.9, (100.0, 100.0, 80.0, 80.0))
        self.assertTrue(discover.usable(ok, size))
        for bad in (ok._replace(kind="person"),
                    ok._replace(box=(0.0, 100.0, 80.0, 80.0)),
                    ok._replace(box=(100.0, h - 82.0, 80.0, 80.0)),
                    ok._replace(box=(100.0, 100.0, 20.0, 80.0))):
            self.assertFalse(discover.usable(bad, size), bad)
        arm = detect.Detection("person", 0.95, (200.0, 300.0, 300.0, 250.0))
        found = self._found(extra={i: [arm] for i in range(9)})
        self.assertFalse(any(n.startswith("person")
                             for n in items.names(found.views)))

    def test_a_thing_the_detector_calls_two_names_is_one_item(self):
        """A tablet is a "book" in one frame and a "laptop" in the next.
        Catches the same thing being listed under both names."""
        extra = {i: [detect.Detection("laptop", 0.9, discover._bounds(
            synthetic.true_quad("card", self.sampled[i])))]
            for i in (2, 3, 6, 7)}
        found = self._found(extra=extra)
        self.assertEqual(sorted(items.names(found.views)),
                         ["book 1", "book 2", "mouse 1"])
        self.assertEqual([r for r in found.report if not r[3]], [])

    def test_a_thing_whose_look_changes_stays_one_item(self):
        """A phone's screen lights up; a laptop shows another page. The
        thing no longer looks like itself but sits where it sat. Catches
        it being listed again as a new item -- looks at it would be split
        between two names."""
        folder = os.path.join(self.tmp, "relit")
        before, after = synthetic.desk(), synthetic.desk(changed=("card",))
        shifts = [(0, 0), (20, 5), (40, 10), (30, 0), (10, 10), (25, 15)]
        sampled = [synthetic.view_of(shift=s) for s in shifts]
        frames = []
        for i, transform in enumerate(sampled):
            frames += [synthetic.frame_of(before if i < 3 else after,
                                          transform)] * 60
        rec = recording.load(synthetic.write_recording(
            folder, frames[:-59], np.full((40, 2), 400.0)))
        found = discover.discover(rec, FakeDetector(sampled))
        self.assertEqual(sorted(items.names(found.views)),
                         ["book 1", "mouse 1"])
        frames_of_book = [v.frame for v in found.views if v.name == "book 1"]
        self.assertEqual(frames_of_book, [0, 180])     # a second view, relit

    def test_nothing_found_says_so(self):
        """Catches an empty items file being written and then tracked."""
        class Blind:
            def detect(self, frame):
                return []
        path = os.path.join(self.tmp, "none.json")
        with self.assertRaises(items.ItemsError) as caught:
            discover.find_and_save(self.rec, path, Blind())
        self.assertIn("marked by hand", str(caught.exception))
        self.assertFalse(os.path.exists(path))

    @slow
    def test_track_finds_nothing_by_itself_and_follows_what_find_saved(self):
        """Asked for: "i should be able to process a video without selecting
        any objects without it auto finding them for me". End to end, on
        a recording nobody has marked. Catches Track going off to find
        items (or writing an items file), stopping for want of one, the
        video being searched when there is nothing to look for, and the
        gaze files or the viewer's reading of them failing with no item;
        then, after Find items, the items it saved not being the ones
        the next Track follows."""
        folder = os.path.join(self.tmp, "fresh")
        shutil.copytree(self.folder, folder)
        items_path = os.path.join(folder, pipeline.ITEMS_NAME)

        def refuse(*_args, **_named):
            raise AssertionError("looked for items, or searched a frame")

        real = discover.find_and_save, tracker.features
        discover.find_and_save = tracker.features = refuse
        try:
            result = pipeline.run(folder)
        finally:
            discover.find_and_save, tracker.features = real
        self.assertEqual(result.names, [])
        self.assertFalse(os.path.exists(items_path))
        self.assertIn(pipeline.NO_ITEMS, result.summary)
        self.assertNotIn("in view", result.summary)     # no empty table

        def table(name):
            with open(os.path.join(result.out_dir, name), newline="",
                      encoding="utf-8") as f:
                return list(csv.DictReader(f))

        gaze = table("gaze_items.csv")
        self.assertEqual(len(gaze), 40)                 # every gaze sample
        self.assertEqual({row["item"] for row in gaze}, {""})
        self.assertEqual(float(gaze[7]["gaze_x"]), 400.0)
        self.assertEqual(table("looks.csv"), [])
        self.assertEqual(table("item_positions.csv"), [])
        self.assertTrue(os.path.exists(os.path.join(result.out_dir,
                                                    "check_sheet.jpg")))
        shown = results.load(folder)
        self.assertEqual((shown.names, shown.n_frames, shown.looks),
                         ([], 481, []))
        self.assertEqual({p for p in shown.points if p is not None},
                         {(400.0, 400.0)})

        discover.find_and_save(self.rec, items_path,
                               FakeDetector(self.sampled))
        # Every tenth frame: what is checked here is that the found items
        # are the ones followed, not how well 481 frames are followed.
        result = pipeline.run(folder, every=10)
        self.assertEqual(sorted(result.names), ["book 1", "book 2", "mouse 1"])
        self.assertNotIn(pipeline.NO_ITEMS, result.summary)
        # A run that searched fewer frames says so where it is read.
        self.assertIn("Searched every 10th frame", result.summary)
        self.assertIn("up to 9 frames", result.summary)
        with open(os.path.join(result.out_dir, "summary.txt"),
                  encoding="utf-8") as f:
            self.assertIn("Searched every 10th frame", f.read())


class TestSameThing(unittest.TestCase):
    def test_a_loose_box_and_a_tight_one_round_one_thing_are_the_same(self):
        """The detector's box for a laptop is sometimes the whole machine
        and sometimes its base. Catches those being two laptops, and two
        things side by side being one."""
        whole, base = (100, 100, 400, 400), (140, 300, 300, 180)
        self.assertGreaterEqual(discover.inside_share(whole, base), 0.99)
        self.assertLess(detect.iou(whole, base), 0.4)
        self.assertTrue(discover.same_thing(whole, "laptop", base, "laptop"))
        self.assertFalse(discover.same_thing(whole, "laptop", base, "book"))
        beside = (520, 100, 400, 400)
        self.assertFalse(discover.same_thing(whole, "laptop", beside,
                                             "laptop"))

    def test_two_items_that_keep_coinciding_are_merged_into_the_older(self):
        """A phone whose screen lit up while its surroundings were hidden
        gets listed twice. Catches the pair staying two (looks at the
        phone would be split between them), a single coincidence merging
        two real things, and the merged item's views being lost."""
        views = [items.View("cell phone 1", 0, items.box_quad(0, 0, 9, 9)),
                 items.View("cell phone 2", 60, items.box_quad(1, 1, 9, 9)),
                 items.View("cup 1", 0, items.box_quad(50, 50, 9, 9)),
                 items.View("cup 2", 0, items.box_quad(52, 50, 9, 9))]
        confirmed = {"cell phone 1": 4, "cell phone 2": 3, "cup 1": 2,
                     "cup 2": 2}
        together = {("cell phone 1", "cell phone 2"): 3,
                    ("cup 1", "cup 2"): 1}
        out, seen = discover.merged(views, confirmed, together)
        self.assertEqual([v.name for v in out],
                         ["cell phone 1", "cell phone 1", "cup 1", "cup 2"])
        self.assertEqual([v.frame for v in out][:2], [0, 60])
        self.assertEqual(seen, {"cell phone 1": 7, "cup 1": 2, "cup 2": 2})


class TestDetectorArithmetic(unittest.TestCase):
    def test_the_models_numbers_come_back_as_boxes_in_the_pictures_pixels(self):
        """One cell of the model's output, decoded by hand: the box is
        given relative to its grid cell, in the shrunken picture. Catches
        the cell offset, the stride or the un-shrinking being dropped --
        every box would be in the wrong place."""
        output = np.zeros((len(detect._CELLS), 85), np.float32)
        cell = 80 * 10 + 20                       # stride-8 grid, row 10, col 20
        self.assertEqual(detect._CELLS[cell].tolist(), [20, 10])
        output[cell, :4] = [0.5, 0.25, np.log(4.0), np.log(2.0)]
        output[cell, 4] = 0.9
        output[cell, 5 + detect.CLASSES.index("cup")] = 0.8
        (found,) = detect.decode(output, ratio=0.5)
        self.assertEqual(found.kind, "cup")
        self.assertAlmostEqual(found.score, 0.72, places=5)
        # centre (20.5, 10.25) * 8 = (164, 82); size (4, 2) * 8 = (32, 16);
        # then un-shrunk by 2.
        x, y, w, h = found.box
        self.assertAlmostEqual(w, 64.0, places=3)
        self.assertAlmostEqual(h, 32.0, places=3)
        self.assertAlmostEqual(x, 296.0, places=3)
        self.assertAlmostEqual(y, 148.0, places=3)

    def test_overlapping_finds_of_one_thing_are_merged_keeping_the_surest(self):
        """The picture is searched whole and in quarters, so one thing is
        found several times. Catches it being listed several times, and
        two different kinds side by side being merged."""
        a = detect.Detection("cup", 0.9, (100.0, 100.0, 50.0, 50.0))
        b = detect.Detection("cup", 0.7, (104.0, 102.0, 50.0, 50.0))
        c = detect.Detection("bowl", 0.8, (101.0, 101.0, 50.0, 50.0))
        d = detect.Detection("book", 0.6, (160.0, 100.0, 50.0, 50.0))
        self.assertEqual(detect.merge([b, d, c, a]), [a, d])

    def test_a_thing_cut_by_the_edge_of_a_quarter_is_left_to_another_view(self):
        """Catches half a laptop, seen in one quarter of the picture,
        being reported as a small laptop."""
        size = (1600, 1200)
        views = detect.tiles(size)
        self.assertEqual(views[0], (0, 0, 1600, 1200))
        self.assertEqual(len(views), 5)
        top_left = views[1]
        self.assertTrue(detect._cut_by((700, 100, 258, 200), top_left, size))
        self.assertFalse(detect._cut_by((300, 100, 200, 200), top_left, size))
        # The picture's own edge is not a cut.
        self.assertFalse(detect._cut_by((0, 0, 200, 200), top_left, size))
        bottom_right = views[4]
        self.assertEqual(bottom_right, (640, 480, 960, 720))
        self.assertTrue(detect._cut_by((641, 700, 200, 200), bottom_right,
                                       size))
        self.assertTrue(detect._cut_by((900, 481, 200, 200), bottom_right,
                                       size))
        self.assertFalse(detect._cut_by((1300, 900, 300, 300), bottom_right,
                                        size))

    def test_a_missing_detector_file_says_how_to_get_it(self):
        """Catches the first run on another computer failing with an
        OpenCV error nobody can read."""
        with self.assertRaises(detect.DetectError) as caught:
            detect.Detector(os.path.join("nowhere", "model.onnx"))
        self.assertIn("download-model", str(caught.exception))


if __name__ == "__main__":
    unittest.main()
