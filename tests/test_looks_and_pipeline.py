"""Gaze matched to items (gaze_items/looks.py), the recording reader, the
item file, and the whole run on a made-up recording with known answers."""

import csv
import os
import shutil
import tempfile
import threading
import unittest

import numpy as np

from gaze_items import (items, looks, pipeline, recording, speedlog,
                        tracker)
from tests import slow, synthetic


def _location(x, y, w, h, method=tracker.METHOD_DIRECT):
    return tracker.Location(items.box_quad(x, y, w, h), method, 20, 1.0, 0.9)


class TestItemAt(unittest.TestCase):
    FRAME = {"book": _location(100, 100, 300, 200),
             "phone": _location(150, 150, 60, 100),
             "cup": _location(500, 100, 80, 80),
             "keys": None}

    def test_a_look_goes_to_the_item_under_it_or_just_beside_it(self):
        """Catches gaze just off an item's edge counting as nothing (gaze
        is never exact), gaze far from everything counting as the nearest
        item, and an item that was not found being looked at."""
        at = lambda x, y: looks.item_at((x, y), self.FRAME)
        self.assertEqual(at(540, 140), "cup")
        self.assertEqual(at(500 - 20, 140), "cup")           # 20 px outside
        self.assertEqual(at(500 - 30, 140), looks.NOTHING)   # 30 px outside
        self.assertEqual(at(900, 500), looks.NOTHING)

    def test_on_two_items_at_once_the_smaller_wins(self):
        """A phone lying on a book: a look at the phone is not a look at
        the book. Catches the bigger outline swallowing the smaller."""
        self.assertEqual(looks.item_at((180, 200), self.FRAME), "phone")
        self.assertEqual(looks.item_at((350, 250), self.FRAME), "book")


class TestAssign(unittest.TestCase):
    def test_gaze_with_the_glasses_off_is_no_gaze_at_all(self):
        """When the glasses are off the tracker still writes numbers.
        Catches those being counted as looks at whatever lies under them,
        and a sample being matched against the wrong frame's outlines."""
        rec = recording.Recording(
            "x", "x.mp4", np.array([0.0, 1.0]),
            np.array([0.1, 0.2, 0.3, 1.1, 1.2, 1.3]),
            np.float32([[540, 140]] * 6),
            np.array([True, True, False, True, False, False]), 0.0)
        cup = {"cup": _location(500, 100, 80, 80, tracker.METHOD_NEARBY)}
        labels, methods, frames = looks.assign(rec, [cup, {"cup": None}])
        self.assertEqual(labels, ["cup", "cup", looks.NO_GAZE,
                                  looks.NOTHING, looks.NO_GAZE,
                                  looks.NO_GAZE])
        self.assertEqual(methods, ["nearby", "nearby", "", "", "", ""])
        self.assertEqual(frames.tolist(), [0, 0, 0, 1, 1, 1])


class TestLooks(unittest.TestCase):
    def test_looks_are_unbroken_runs_without_the_passing_glances(self):
        """Catches a single stray sample counting as a look, looks either
        side of a dropout being joined, gaze with the glasses off counting,
        and each look not saying how its item was found."""
        t = np.arange(0, 1.0, 0.005)
        labels = (["cup"] * 40 + [looks.NOTHING] * 10 + ["book"] * 4
                  + ["cup"] * 46 + [looks.NO_GAZE] * 20 + ["cup"] * 80)
        methods = (["direct"] * 40 + [""] * 10 + ["direct"] * 4
                   + ["nearby"] * 30 + ["direct"] * 16 + [""] * 20
                   + ["flow"] * 80)
        found = looks.looks(t, labels, methods)
        self.assertEqual([l.item for l in found], ["cup", "cup", "cup"])
        self.assertAlmostEqual(found[0].start, 0.0)
        self.assertAlmostEqual(found[0].end, 0.195)
        self.assertEqual(found[1].methods, {"nearby": 30, "direct": 16})
        self.assertAlmostEqual(found[2].start, 0.6)
        (name, seconds, count, first), = looks.totals(found)
        self.assertEqual((name, count, first), ("cup", 3, 0.0))

    def test_the_totals_list_the_most_looked_at_item_first(self):
        """Catches the summary (and the viewer's list) putting the item
        looked at least first."""
        found = [looks.Look("cup", 0.0, 0.2, 40, {}),
                 looks.Look("book", 1.0, 2.0, 200, {}),
                 looks.Look("cup", 3.0, 3.2, 40, {})]
        self.assertEqual([row[0] for row in looks.totals(found)],
                         ["book", "cup"])

    def test_a_long_gap_between_samples_ends_a_look(self):
        """Catches two looks half a second apart being reported as one
        long look across the gap."""
        t = [0.0, 0.05, 0.10, 0.60, 0.65, 0.70]
        found = looks.looks(t, ["cup"] * 6)
        self.assertEqual([(l.start, l.end) for l in found],
                         [(0.0, 0.10), (0.60, 0.70)])


class TestItemsFile(unittest.TestCase):
    def test_a_box_and_four_points_both_read_and_saving_keeps_them(self):
        """Catches a box read as x0, y0, x1, y1 instead of x, y, width,
        height, and a save that does not read back the same."""
        views = items.parse({"items": [
            {"name": "phone", "frame": 12, "box": [10, 20, 30, 40]},
            {"name": "phone", "frame": 90,
             "points": [[1, 2], [3, 2], [3, 5], [1, 5]]},
            {"name": "cup", "frame": 12, "box": [0, 0, 5, 5]}]})
        self.assertEqual(views[0].outline.tolist(),
                         [[10, 20], [40, 20], [40, 60], [10, 60]])
        self.assertEqual(items.names(views), ["phone", "cup"])
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "items.json")
            items.save(path, views)
            again = items.load(path)
        self.assertEqual([(v.name, v.frame, v.outline.tolist()) for v in again],
                         [(v.name, v.frame, v.outline.tolist()) for v in views])

    def test_a_partial_view_stays_partial_through_a_save(self):
        """Catches the partial flag being lost when a file is written or
        read: the tracker would then treat the cut-off outline as the
        whole item."""
        views = items.parse({"items": [
            {"name": "mug", "frame": 1, "box": [0, 0, 5, 5]},
            {"name": "mug", "frame": 9, "partial": True,
             "points": [[0, 0], [3, 0], [3, 4]]}]})
        self.assertEqual([v.partial for v in views], [False, True])
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "items.json")
            items.save(path, views)
            self.assertEqual([v.partial for v in items.load(path)],
                             [False, True])

    def test_a_bad_items_file_says_what_is_wrong(self):
        """Catches a typo in the file surfacing as a bare KeyError, and a
        'shape' of two dots being accepted."""
        for bad in ({"items": []}, {"items": [{"name": "x", "frame": 1}]},
                    {"items": [{"name": "", "frame": 1, "box": [0, 0, 5, 5]}]},
                    {"items": [{"name": "x", "frame": 1,
                                "points": [[0, 0], [1, 1]]}]},
                    {"items": [{"name": "x", "frame": 1,
                                "points": [1, 2, 3, 4, 5, 6]}]}):
            with self.assertRaises(items.ItemsError):
                items.parse(bad)

    def test_a_drawn_shape_of_any_number_of_corners_is_kept_as_drawn(self):
        """Catches a five- or six-cornered shape being refused, cut down
        to four corners, or written to the results in a way that does not
        read back."""
        ell = [[0, 0], [40, 0], [40, 60], [100, 60], [100, 100], [0, 100]]
        view, = items.parse({"items": [
            {"name": "bracket", "frame": 3, "points": ell}]})
        self.assertEqual(view.outline.tolist(), ell)
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "items.json")
            items.save(path, [view])
            self.assertEqual(items.load(path)[0].outline.tolist(), ell)
        text = pipeline.outline_text(view.outline + 0.25)
        self.assertEqual(text.split()[2], "40.2,60.2")
        self.assertTrue(np.allclose(pipeline.outline_from_text(text),
                                    view.outline + 0.25, atol=0.06))


class _Recorded(unittest.TestCase):
    """A 4 s made-up recording: the camera pans steadily right for 2 s,
    then jumps to look far right (the card leaves the picture), then comes
    back. Gaze, 200 a second: on the card for the first second, on the
    blank square for the second, on the note while the card is out of
    view (2-3 s), then on bare desk (3-4 s)."""

    @staticmethod
    def build(tmp) -> list:
        """Write the recording (`rec`) and its items file into `tmp`;
        the camera's view of the desk in each frame."""
        desk = synthetic.desk()
        transforms = []
        for n in range(120):
            if n < 60:
                transforms.append(synthetic.view_of(shift=(n * 1.5, 0)))
            elif n < 90:
                transforms.append(synthetic.view_of(shift=(650, 150)))
            else:
                transforms.append(synthetic.view_of(shift=(40, 20),
                                                    turn_deg=6))
        frames = [synthetic.frame_of(desk, t) for t in transforms]
        gaze = []
        for i in range(800):
            frame = min(int(i / 200 * synthetic.FPS), 119)
            if i < 200:
                target = synthetic.true_quad("card", transforms[frame])
            elif i < 400:
                target = synthetic.true_quad("blank", transforms[frame])
            elif i < 600:
                target = synthetic.true_quad("note", transforms[frame])
            else:                       # bare desk, clear of every item
                target = np.float32([[400, 60]] * 4)
            gaze.append(target.mean(axis=0))
        synthetic.write_recording(
            os.path.join(tmp, "rec"), frames, gaze,
            recording_id=synthetic.RECORDING_ID)
        # The card and the blank square are marked on frame 0; the note,
        # which frame 0 does not show, on frame 75.
        items.save(os.path.join(tmp, "items.json"), [
            items.View("card", 0, synthetic.true_quad("card", transforms[0])),
            items.View("blank", 0, synthetic.true_quad("blank", transforms[0])),
            # The note as a drawn shape: its bottom-right corner cut off.
            items.View("note", 75, synthetic.true_shape(
                "note", synthetic.CUT_CORNER, transforms[75]))])
        return transforms

    @classmethod
    def _take(cls, tmp, transforms) -> None:
        cls.tmp = tmp
        cls.transforms = list(transforms)
        cls.folder = os.path.join(tmp, "rec")
        cls.items_path = os.path.join(tmp, "items.json")

    @classmethod
    def setUpClass(cls):
        # Built once for the whole test run; each class has its own copy.
        cls._take(*synthetic.copy_of("objects", cls.build))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)


class TestSharedRecordings(unittest.TestCase):
    def test_a_made_up_recording_is_built_once_and_copied_for_each_class(self):
        """Catches the recording being built again for every class that
        wants it (which once made two thirds of the suite's time), and
        classes being handed one folder, so that what one writes there
        another finds."""
        built = []

        def build(folder):
            built.append(folder)
            with open(os.path.join(folder, "made.txt"), "w") as f:
                f.write("as built")
            return "kept"

        one, kept = synthetic.copy_of("only for this test", build)
        self.addCleanup(shutil.rmtree, one, ignore_errors=True)
        two, kept_again = synthetic.copy_of("only for this test", build)
        self.addCleanup(shutil.rmtree, two, ignore_errors=True)
        self.assertEqual((len(built), kept, kept_again), (1, "kept", "kept"))
        self.assertEqual(len({one, two, built[0]}), 3)
        with open(os.path.join(one, "made.txt"), "w") as f:
            f.write("changed by one class")
        for folder in (two, built[0]):
            with open(os.path.join(folder, "made.txt")) as f:
                self.assertEqual(f.read(), "as built")


class TestFramesAtOnce(_Recorded):
    """Tracking finds several frames' features at once (pipeline.follow
    with tracker.features_ahead). Frames 56 to 65, the smallest stretch
    with a jump in it: the camera pans, then jumps away at 60. (The
    short-video test below takes 50 to 79.)"""

    SPAN = (56, 66)

    def _follow(self, only=SPAN, **more):
        rec = recording.load(self.folder)
        _names, locations = pipeline.follow(
            rec, items.load(self.items_path), only=only, **more)
        return locations

    def _one_at_a_time(self, **more):
        """The run as it was before: each frame's features found by the
        tracker itself, when its turn comes."""
        real = tracker.features_ahead
        tracker.features_ahead = lambda pictures, params, workers: (
            (key, picture, None) for key, picture in pictures)
        try:
            return self._follow(**more)
        finally:
            tracker.features_ahead = real

    def _assert_same(self, a, b):
        self.assertEqual(len(a), len(b))
        found = 0
        for n, (one, other) in enumerate(zip(a, b)):
            for name in one:
                if one[name] is None:
                    self.assertIsNone(other[name], (n, name))
                    continue
                found += 1
                self.assertEqual(one[name].method, other[name].method)
                np.testing.assert_array_equal(one[name].outline,
                                              other[name].outline)
        return found

    @slow
    def test_the_answers_are_the_same_as_one_frame_at_a_time(self):
        """Catches a frame fitted with another frame's features (every
        outline a frame or two out while the camera moves), a frame
        dropped or doubled, and, searching every third frame, the wrong
        frames being the ones searched, and settings other than the
        usual ones not reaching the finding."""
        found = self._assert_same(self._one_at_a_time(),
                                  self._follow(workers=4))
        self.assertGreaterEqual(found, 8)   # there was something to compare
        self._assert_same(self._one_at_a_time(every=3),
                          self._follow(every=3, workers=4))
        # Settings other than the usual ones reach the finding too.
        larger = tracker.DEFAULTS._replace(scale=0.75)
        self._assert_same(self._one_at_a_time(params=larger),
                          self._follow(params=larger, workers=4))

    def test_each_searched_frame_is_searched_once_and_not_by_the_fitting(self):
        """Catches the speed being lost without a wrong answer to show
        it: the features found ahead and then found again at the frame's
        turn, or frames that are not searched (two in three here) having
        theirs found for nothing."""
        real, seen = tracker.features, []

        def counted(gray, params=tracker.DEFAULTS):
            seen.append(threading.current_thread() is threading.main_thread())
            return real(gray, params)

        tracker.features = counted
        try:
            self._follow(every=3, workers=4)
        finally:
            tracker.features = real
        self.assertEqual(seen.count(False), 4)      # frames 56, 59, 62, 65
        # Here, only the two reference frames (0 and 75), once each.
        self.assertEqual(seen.count(True), 2)

    def test_frames_the_video_lacks_have_nothing_found(self):
        """A video can hold fewer pictures than it has timestamps.
        Catches the frames past its last picture carrying the last
        answer on, as if the items were still there."""
        real = pipeline.cv2.VideoCapture

        class Short:
            """A video that gives out after its fifth picture read."""

            def __init__(self, path):
                self.cap, self.read_so_far = real(path), 0

            def read(self):
                self.read_so_far += 1
                return (self.cap.read() if self.read_so_far <= 5
                        else (False, None))

            def __getattr__(self, name):
                return getattr(self.cap, name)

        pipeline.cv2.VideoCapture = Short
        try:
            locations = self._follow(only=(50, 80), workers=4)
        finally:
            pipeline.cv2.VideoCapture = real
        self.assertEqual(len(locations), 120)
        self.assertTrue(any(l is not None for l in locations[54].values()))
        for n in range(55, 80):
            self.assertEqual(set(locations[n].values()), {None}, n)


class TestRecording(_Recorded):
    def test_times_count_from_the_first_frame_and_gaze_lines_up(self):
        """Catches times left in nanoseconds since 1970, x and y swapped,
        and a gaze sample being put on the frame after the one on show."""
        rec = recording.load(self.folder)
        self.assertEqual(len(rec.frame_times), 120)
        self.assertEqual(rec.frame_times[0], 0.0)
        self.assertAlmostEqual(rec.frame_times[30], 1.0, places=3)
        self.assertAlmostEqual(rec.start_unix, synthetic.START_NS / 1e9)
        self.assertEqual(rec.gaze_xy.shape, (800, 2))
        self.assertAlmostEqual(rec.gaze_times[200], 1.0, places=3)
        self.assertEqual(rec.frame_at(np.array([0.0, 0.034, 0.999, 99.0])
                                      ).tolist(), [0, 1, 29, 119])
        self.assertTrue(rec.worn.all())
        # A time exactly on a frame's own time is on THAT frame, not the one before.
        self.assertEqual(rec.frame_at(rec.frame_times[[5, 60]]).tolist(),
                         [5, 60])
        # Gaze sample 0 was put on the card's centre in frame 0.
        centre = synthetic.true_quad("card", self.transforms[0]).mean(axis=0)
        self.assertAlmostEqual(float(rec.gaze_xy[0][0]), float(centre[0]),
                               places=2)
        self.assertAlmostEqual(float(rec.gaze_xy[0][1]), float(centre[1]),
                               places=2)

    def test_a_worn_file_that_does_not_fit_the_gaze_is_not_trusted(self):
        """A damaged worn file (the wrong number of samples). Catches it
        being used anyway: it would mark real gaze as glasses-off, or fail
        on the first sample past its end."""
        folder = os.path.join(self.tmp, "short_worn")
        picture = np.zeros((synthetic.FRAME[1], synthetic.FRAME[0], 3),
                           np.uint8)
        synthetic.write_recording(folder, [picture] * 3,
                                  np.full((10, 2), 50.0), worn=[0, 0, 0, 0])
        self.assertTrue(recording.load(folder).worn.all())

    def test_a_folder_that_is_not_a_recording_says_what_is_missing(self):
        """Catches the wrong folder surfacing as a crash deep in numpy."""
        with self.assertRaises(recording.RecordingError) as caught:
            recording.load(self.tmp)
        self.assertIn("scene video", str(caught.exception))
        with self.assertRaises(recording.RecordingError):
            recording.load(os.path.join(self.tmp, "nowhere"))


class TestBadMarking(_Recorded):
    def test_an_item_marked_off_the_picture_stops_the_run_with_a_reason(self):
        """Catches a three-minute run that ends with an item silently
        never found because of where it was marked."""
        bad = os.path.join(self.tmp, "bad_items.json")
        items.save(bad, [items.View("note", 0, synthetic.true_quad(
            "note", self.transforms[0]))])
        with self.assertRaises(items.ItemsError) as caught:
            pipeline.run(self.folder, bad, os.path.join(self.tmp, "bad_out"))
        self.assertIn("note", str(caught.exception))


@slow
class TestWholeRun(_Recorded):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.out = os.path.join(cls.tmp, "out")
        cls.log = os.path.join(cls.tmp, "speed_log.txt")
        with speedlog.recording(cls.log, {"job": "a test"}, interval=None):
            cls.result = pipeline.run(cls.folder, cls.items_path, cls.out,
                                      video=True)

    def test_a_run_tells_the_speed_log_where_its_time_went(self):
        """Catches a run that says nothing to the log (the log would
        hold the computer's load and no clue to what the run was doing),
        a stage or a kind of work left out, the frames not counted, and
        anything in the log that names the person's files or items."""
        with open(self.log, encoding="utf-8") as f:
            text = f.read()
        lines = text.splitlines()
        frames = len(recording.load(self.folder).frame_times)
        width, height = pipeline.video_size(
            recording.load(self.folder).video_path)
        self.assertIn(f"# video: {width} x {height}, {frames} frames, ",
                      text)
        self.assertIn(f"# items: {len(items.load(self.items_path))} views "
                      "marked, 0 saved views chosen", lines)
        self.assertIn("# searched: every frame", lines)
        self.assertIn(f"# followed: {len(self.result.names)} items", lines)
        stages = lines[-2].split(": ", 1)[1].split("; ")
        self.assertEqual([s.rsplit(" ", 1)[0] for s in stages], [
            "looking for a fixation screen", "following the items",
            "gaze onto items, and the tables", "the check sheet",
            "writing the annotated video"])
        work = dict(part.rsplit(" ", 1)
                    for part in lines[-1].split(": ", 1)[1].split("; "))
        self.assertEqual(sorted(work), ["finding features",
                                        "fitting the views",
                                        "reading the video"])
        # Seconds are written to a tenth: reading a tiny test video can
        # honestly be 0.0, so only "a number, not negative" is checked.
        self.assertTrue(all(float(seconds) >= 0 for seconds in work.values()),
                        work)
        last = lines[-5].split("\t")           # the line as the job ended
        self.assertEqual(last[1], "writing the annotated video")
        self.assertEqual(int(last[3]), frames)
        self.assertGreater(int(last[2]), 0)
        self.assertNotIn(self.tmp, text)
        for name in self.result.names:
            self.assertNotIn(name, text)
        self.assertNotIn("Searched", self.result.summary)   # every frame

    def test_what_searching_fewer_frames_is_called_and_what_it_costs(self):
        """Catches the window's choices and the summary's words drifting
        apart, "every 1st frame", and a summary that does not say how old
        an outline can be or when not to use it."""
        self.assertEqual([pipeline.search_text(n)
                          for n in pipeline.SEARCH_CHOICES],
                         ["every frame", "every 2nd frame",
                          "every 3rd frame"])
        self.assertEqual(pipeline.search_text(10), "every 10th frame")
        note = pipeline.search_note(3, 1 / 30)
        self.assertIn("Searched every 3rd frame", note)
        self.assertIn("up to 2 frames (67 ms) old", note)
        self.assertIn("up to 1 frame (33 ms) old",
                      pipeline.search_note(2, 1 / 30))
        self.assertIn("many small items close together", note)

    def _rows(self, name):
        with open(os.path.join(self.out, name), newline="",
                  encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_the_looks_are_the_items_the_gaze_was_put_on_and_when(self):
        """The end-to-end answer Jack asked for: "they were looking at
        this object during this period". Catches gaze matched against the
        wrong frame's outlines, looks credited while the eye was on bare
        desk, and the order or timing being lost."""
        found = [(l["item"], float(l["start_s"]), float(l["end_s"]))
                 for l in self._rows("looks.csv")]
        self.assertEqual([name for name, _s, _e in found],
                         ["card", "blank", "note"])
        (_c, c0, c1), (_b, b0, b1), (_n, n0, n1) = found
        self.assertLess(c0, 0.1)
        self.assertAlmostEqual(c1, 1.0, delta=0.1)
        self.assertAlmostEqual(b0, 1.0, delta=0.1)
        self.assertAlmostEqual(b1, 2.0, delta=0.1)
        self.assertAlmostEqual(n0, 2.0, delta=0.15)
        self.assertAlmostEqual(n1, 3.0, delta=0.1)

    def test_an_item_out_of_the_picture_is_reported_as_not_found(self):
        """While the head is turned away (frames 60-89) the card is not in
        the picture and the note is. Catches the file claiming every item
        is always somewhere, and not-found rows being left out."""
        rows = self._rows("item_positions.csv")
        self.assertEqual(len(rows), 120 * 3)
        by = {(int(r["frame"]), r["item"]): r for r in rows}
        self.assertEqual(by[(75, "card")]["found"], "0")
        self.assertEqual(by[(75, "card")]["outline"], "")
        self.assertEqual(by[(75, "note")]["found"], "1")
        self.assertEqual(by[(30, "card")]["found"], "1")
        self.assertEqual(by[(110, "card")]["found"], "1")     # back again
        truth = synthetic.true_quad("card", self.transforms[110])
        got = pipeline.outline_from_text(by[(110, "card")]["outline"])
        self.assertLess(np.linalg.norm(got - truth, axis=1).max(), 6.0)
        # The note was drawn with five corners and comes out as that
        # shape: the part of it in the picture (it is half off the edge
        # here, and an outline is cut to the picture).
        note = pipeline.outline_from_text(by[(80, "note")]["outline"])
        truth = synthetic.true_shape("note", synthetic.CUT_CORNER,
                                     self.transforms[80])
        self.assertLess(truth[:, 1].min(), -20)       # off the top edge
        self.assertLess(synthetic.corner_gap(
            note, tracker.clipped(truth, synthetic.FRAME)), 6.0)
        self.assertGreaterEqual(note.min(), 0.0)
        # ...and no stray corner where its top side meets the edge.
        self.assertEqual(len(note), 5)

    def test_every_gaze_sample_is_accounted_for(self):
        """Catches samples dropped from the file, and gaze on bare desk
        being given to an item."""
        rows = self._rows("gaze_items.csv")
        self.assertEqual(len(rows), 800)
        self.assertEqual({r["item"] for r in rows[650:780]}, {""})
        self.assertEqual({r["item"] for r in rows[40:160]}, {"card"})

    def test_the_summary_and_the_pictures_are_written(self):
        """Catches a run that 'finishes' without the files a person
        checks it by."""
        for name in ("summary.txt", "check_sheet.jpg", "annotated.mp4"):
            path = os.path.join(self.out, name)
            self.assertTrue(os.path.exists(path), name)
            self.assertGreater(os.path.getsize(path), 400, name)
        self.assertIn("in view", self.result.summary)
        card_line = next(l for l in self.result.summary.splitlines()
                         if l.startswith("card"))
        # Out of the picture for 30 of 120 frames.
        self.assertIn("75%", card_line)


if __name__ == "__main__":
    unittest.main()
