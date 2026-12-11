"""Pupil Cloud's answers beside this program's (gaze_items/cloud.py and
the viewer's row for them, cloud_bar.py), on the made-up recording with
known answers. The Pupil Cloud files are written here, with Pupil
Cloud's own column names and rows of a second recording mixed in.
Windows are withdrawn and never shown; no update() is called."""

import csv
import json
import os
import shutil
import unittest

import numpy as np

from gaze_items import cloud, cloud_bar, recording, viewer
from tests import synthetic
from tests.test_editing import _Windowed, _life_size
from tests.test_export import SPANS
from tests.test_viewer import _Tracked

OTHER = "another-0000-recording"
SHIFT = (7.0, -5.0)         # Pupil Cloud's gaze, from the recording's own
LATE_NS = 1_000_000         # ... and its samples' timestamps, 1 ms on
GAZE_HEADER = ["section id", "recording id", "timestamp [ns]",
               "gaze x [px]", "gaze y [px]", "worn", "fixation id",
               "blink id", "azimuth [deg]", "elevation [deg]"]
AOI_HEADER = ["label id", "aoi label", "section id", "recording id",
              "fixation id", "fixation duration [ms]"]
FIXATION_HEADER = ["section id", "recording id", "fixation id",
                   "start timestamp [ns]", "end timestamp [ns]",
                   "duration [ms]"]
# The made-up eye: fixation 1 on the card, 2 mostly on the blank square,
# 3 on the note, 4 on bare desk (tests/test_export.py). Pupil Cloud is
# made to say: 1 Card, 2 Card, 3 Sticky, 4 nothing.
AREAS = ((1, "Card"), (2, "Card"), (3, "Sticky"))


class _CloudFiles:
    """Writes Pupil Cloud's files into the class's own copy of the
    recording, and takes them away after each test."""

    def _clean(self):
        self.cloud_folder = cloud.folder(self.folder)
        shutil.rmtree(self.cloud_folder, ignore_errors=True)
        self.addCleanup(shutil.rmtree, self.cloud_folder, ignore_errors=True)

    def _put(self, name, header, rows):
        path = os.path.join(self.cloud_folder, name)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([header, *rows])
        return path

    def _put_gaze(self, name="gaze.csv", mine=True, between=False):
        """This recording's own samples, moved by SHIFT and 1 ms late,
        after another recording's at the same times but far away.
        `between`: with a sample of this recording's 3.5 ms after each
        of its own as well, 100 pixels off (Pupil Cloud's samples need
        not be the recording's, one for one)."""
        rec = self.rec
        rows = [["s", OTHER, int(ns) + LATE_NS, 5.0, 5.0, "true", "", "",
                 0, 0] for ns in rec.gaze_ns]
        if between:
            rows += [["s", synthetic.RECORDING_ID, int(ns) + 3_500_000,
                      x + 100, y, "true", "", "", 0, 0]
                     for ns, (x, y) in zip(rec.gaze_ns, rec.gaze_xy)]
        if mine:
            rows += [["s", synthetic.RECORDING_ID, int(ns) + LATE_NS,
                      x + SHIFT[0], y + SHIFT[1], "true", "", "", 0, 0]
                     for ns, (x, y) in zip(rec.gaze_ns, rec.gaze_xy)]
        return self._put(name, GAZE_HEADER, rows)

    def _put_areas(self, name="aoi_fixations.csv"):
        rows = [["id", label, "s", synthetic.RECORDING_ID, number, 100]
                for number, label in AREAS]
        # Another recording's: its fixation 4 is on the card, its 1 on a
        # lamp. Neither is this recording's.
        rows += [["id", "Card", "s", OTHER, 4, 100],
                 ["id", "Lamp", "s", OTHER, 1, 100]]
        return self._put(name, AOI_HEADER, rows)


class _Files(_CloudFiles, _Tracked):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        synthetic.write_fixations(cls.folder, SPANS)
        cls.rec = recording.load(cls.folder)
        cls.run_folder = cls.tracked.out_dir

    def setUp(self):
        self._clean()


class TestReadingTheFiles(_Files):
    def test_only_this_recordings_rows_are_read(self):
        """Pupil Cloud's files can hold many recordings. Catches every
        row being taken (the other recording's gaze is at 5, 5 and its
        fixation 4 is on the card), and the columns being read by place
        rather than by name."""
        self.assertEqual(self.rec.recording_id, synthetic.RECORDING_ID)
        self._put_gaze("export/gaze.csv")           # in a sub-folder
        self._put_areas()
        self.assertEqual(cloud.kinds(self.folder), {"gaze", "aoi"})
        got = cloud.load(self.rec)
        self.assertEqual(len(got.gaze_ns), len(self.rec.gaze_ns))
        np.testing.assert_array_equal(
            got.gaze_ns, np.asarray(self.rec.gaze_ns) + LATE_NS)
        np.testing.assert_allclose(
            got.gaze_xy, np.asarray(self.rec.gaze_xy) + SHIFT, atol=1e-3)
        self.assertEqual(got.aoi, {1: ["Card"], 2: ["Card"], 3: ["Sticky"]})
        self.assertEqual(got.labels(), ["Card", "Sticky"])
        self.assertEqual(got.notes, [])

    def test_a_file_for_another_recording_is_said_to_be_one(self):
        """The gaze file Jack first tried was another recording's.
        Catches that passing in silence (nothing drawn, no reason given)
        and its rows being used anyway."""
        self._put_gaze(mine=False)
        self._put_areas()
        got = cloud.load(self.rec)
        self.assertFalse(got.has_gaze)
        self.assertTrue(got.has_aoi)
        self.assertEqual(len(got.notes), 1)
        self.assertIn("gaze.csv has nothing for this recording",
                      got.notes[0])
        self.assertIn("1 other recording)", got.notes[0])

    def test_no_folder_no_cloud_and_a_broken_file_says_which(self):
        """Catches a recording with no pupil_cloud folder (nearly all of
        them) failing or being offered the row, a csv that is not Pupil
        Cloud's counting as one, and a file with a bad number failing
        without its name."""
        self.assertIsNone(cloud.load(self.rec))
        self.assertEqual(cloud.kinds(self.folder), set())
        self._put("notes.csv", ["a", "b"], [[1, 2]])
        self.assertIsNone(cloud.load(self.rec))
        self._put("gaze.csv", GAZE_HEADER,
                  [["s", synthetic.RECORDING_ID, "soon", 1, 2, "true", "",
                    "", 0, 0]])
        with self.assertRaises(cloud.CloudError) as caught:
            cloud.load(self.rec)
        self.assertIn("gaze.csv", str(caught.exception))


class TestFrameByFrame(_Files):
    def test_each_frame_has_pupil_clouds_gaze_and_its_areas(self):
        """Catches Pupil Cloud's samples landing on the wrong frames
        (its clock is the recording's: nanoseconds since 1970), a
        fixation's area running on past its end or starting early, and
        the areas' fixations being out of order on the timeline."""
        self._put_gaze()
        self._put_areas()
        got = cloud.load(self.rec)
        points = cloud.frame_points(self.rec, got)
        self.assertEqual(len(points), self.loaded.n_frames)
        for frame in (15, 45, 75, 100):
            ours = self.loaded.points[frame]
            self.assertAlmostEqual(points[frame][0], ours[0] + SHIFT[0],
                                   delta=3)
            self.assertAlmostEqual(points[frame][1], ours[1] + SHIFT[1],
                                   delta=3)
        areas = cloud.frame_areas(self.rec, got)
        # Fixation 1 is 0.10 to 0.60 s: frames 3 to 18 at 30 a second.
        self.assertEqual(areas[1], ())
        self.assertEqual(areas[3], ("Card",))
        self.assertEqual(areas[18], ("Card",))
        self.assertEqual(areas[21], ())
        self.assertEqual(areas[75], ("Sticky",))
        self.assertEqual(areas[100], ())            # fixation 4: no area
        line = cloud.timeline(self.rec, got)
        self.assertEqual(list(line), ["Card", "Sticky"])
        for (start, end), span in zip(line["Card"], SPANS[:2]):
            self.assertAlmostEqual(start, span[0], places=3)
            self.assertAlmostEqual(end, span[1], places=3)
        self.assertEqual(len(line["Sticky"]), 1)

    def test_pupil_clouds_own_fixation_times_are_used_when_given(self):
        """With a fixations file from Pupil Cloud, its times are the
        ones to trust, not the numbering of the glasses' list. Catches
        that file being ignored."""
        self._put_areas()
        start = synthetic.START_NS + 3_000_000_000
        self._put("fixations.csv", FIXATION_HEADER,
                  [["s", synthetic.RECORDING_ID, 1, start,
                    start + 500_000_000, 500],
                   ["s", OTHER, 2, start, start + 500_000_000, 500]])
        got = cloud.load(self.rec)
        self.assertEqual(cloud.kinds(self.folder), {"aoi", "fixations"})
        (first, last), = cloud.timeline(self.rec, got)["Card"]
        self.assertAlmostEqual(first, 3.0, places=3)
        self.assertAlmostEqual(last, 3.5, places=3)


class TestPairs(_Files):
    def test_same_names_pair_and_what_is_kept_comes_back(self):
        """Catches "Card" not being paired with "card" to begin with, a
        kept pair being lost, an area set to no item being paired by
        name again, and a pair with an item that is gone being kept."""
        names = self.loaded.names                   # card, blank, note
        labels = ["Card", "Sticky"]
        self.assertEqual(cloud.default_pairs(labels, names),
                         {"Card": "card"})
        self.assertEqual(cloud.default_pairs(["card ", "STICKY"],
                                             ["Card", "Sticky"]),
                         {"card ": "Card", "STICKY": "Sticky"})
        self.assertEqual(cloud.load_pairs(self.folder, labels, names),
                         {"Card": "card"})
        os.makedirs(self.cloud_folder)
        cloud.save_pairs(self.folder, labels, {"Sticky": "note"})
        self.assertEqual(cloud.load_pairs(self.folder, labels, names),
                         {"Sticky": "note"})
        with open(os.path.join(self.cloud_folder, cloud.PAIRS_NAME),
                  encoding="utf-8") as f:
            self.assertEqual(json.load(f), {"Card": None, "Sticky": "note"})
        self.assertEqual(cloud.load_pairs(self.folder, labels, ["card"]),
                         {})


class TestTheComparison(_Files):
    def setUp(self):
        super().setUp()
        self._put_gaze()
        self._put_areas()
        self.cloud = cloud.load(self.rec)

    def _compare(self, pairs, **more):
        return cloud.compare(self.rec, self.run_folder, self.cloud, pairs,
                             **more)

    def test_every_fixation_is_set_beside_pupil_clouds_answer(self):
        """Catches a fixation matched with its neighbour's area, an area
        paired with no item counting as agreement, "nothing" from both
        not counting as agreement, and the seconds being counts."""
        got = self._compare({"Card": "card"})
        self.assertEqual(
            [(r.fixation, r.item, r.areas, r.paired, r.same)
             for r in got.rows],
            [(1, "card", ("Card",), ("card",), True),
             (2, "blank", ("Card",), ("card",), False),
             (3, "note", ("Sticky",), (), False),
             (4, "", (), (), True)])
        self.assertEqual(dict(got.table),
                         {("card", "card"): 1, ("card", "blank"): 1,
                          ("(Sticky)", "note"): 1, ("none", "none"): 1})
        self.assertAlmostEqual(got.seconds[("card", "card")], 0.5, places=3)
        paired = self._compare({"Card": "card", "Sticky": "note"})
        self.assertEqual([r.same for r in paired.rows],
                         [True, False, True, True])
        self.assertEqual(paired.table[("note", "note")], 1)

    def test_only_the_seconds_asked_for(self):
        """Pupil Cloud's file may cover more, or less, than was
        tracked. Catches the window being ignored and a fixation that
        only starts inside it being counted."""
        got = self._compare({"Card": "card"}, first=0.9, last=3.0)
        self.assertEqual([r.fixation for r in got.rows], [2, 3])
        self.assertEqual(sum(got.table.values()), 2)
        # Fixation 3 is 2.20 to 2.90 s: begun, not finished, by 2.5 s.
        cut = self._compare({"Card": "card"}, first=0.9, last=2.5)
        self.assertEqual([r.fixation for r in cut.rows], [2])

    def test_how_far_apart_the_two_gazes_are(self):
        """Pupil Cloud's gaze here is the recording's moved 7 across
        and 5 up, 1 ms late: 8.6 pixels away, every sample matched.
        Catches samples matched by place in the file rather than by
        time, and the other recording's rows (at 5, 5) being used."""
        matched, total, median, most = self._compare({}).gaze
        self.assertEqual((matched, total), (800, 800))
        self.assertAlmostEqual(median, 74 ** 0.5, places=2)
        self.assertAlmostEqual(most, 74 ** 0.5, places=2)
        # Twice as many samples in Pupil Cloud's file: each of the
        # recording's still meets the one 1 ms from it.
        self._put_gaze(between=True)
        self.cloud = cloud.load(self.rec)
        self.assertEqual(len(self.cloud.gaze_ns), 1600)
        matched, total, median, most = self._compare({}).gaze
        self.assertEqual((matched, total), (800, 800))
        self.assertAlmostEqual(median, 74 ** 0.5, places=2)
        self.assertAlmostEqual(most, 74 ** 0.5, places=2)

    def test_the_report_and_the_file_say_what_was_found(self):
        """Catches the share that agree being wrong in words, a row of
        the table missing, and the csv losing a fixation or its
        columns."""
        pairs = {"Card": "card"}
        got = self._compare(pairs)
        said = cloud.report(got, pairs)
        self.assertIn("Fixations compared: 4. The same answer from both: "
                      "2 (50%).", said)
        self.assertIn("Card = card", said)
        self.assertIn("(Sticky)", said)
        self.assertIn("800 of the recording's 800 samples", said)
        self.assertIn("8.6 pixels", said)
        path = os.path.join(self.tmp, "compared.csv")
        self.addCleanup(lambda: os.path.exists(path) and os.remove(path))
        self.assertEqual(cloud.write(got, path), 4)
        with open(path, newline="", encoding="utf-8") as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(
            [(r["fixation"], r["item"], r["pupil_cloud_aoi"],
              r["paired_item"], r["same"]) for r in rows],
            [("1", "card", "Card", "card", "1"),
             ("2", "blank", "Card", "card", "0"),
             ("3", "note", "Sticky", "", "0"), ("4", "", "", "", "1")])
        with self.assertRaises(cloud.CloudError):
            cloud.write(got, os.path.join(self.tmp, "no", "such", "x.csv"))


class TestInTheViewer(_CloudFiles, _Windowed):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        synthetic.write_fixations(cls.folder, SPANS)
        cls.rec = recording.load(cls.folder)

    def setUp(self):
        super().setUp()
        self._clean()

    def _viewer(self):
        v = viewer.Viewer(self.root, self.loaded)
        v.win.withdraw()
        _life_size(v.canvas)
        v.timeline.winfo_width = lambda: 1000
        self.errors = []
        v.cloud_bar.show_error = self.errors.append
        self.addCleanup(lambda: v.win.winfo_exists() and v.close())
        v.show_frame(0)
        v.draw_timeline()
        return v

    def _rings(self, v, frame) -> list:
        """Where the viewer draws Pupil Cloud's ring on a frame."""
        drawn, real = [], viewer.cv2.circle

        def circle(picture, centre, radius, colour, *more, **named):
            if tuple(colour) == cloud_bar.RING_BGR:
                drawn.append(centre)
            return real(picture, centre, radius, colour, *more, **named)

        viewer.cv2.circle = circle
        try:
            v.show_frame(frame)
        finally:
            viewer.cv2.circle = real
        return drawn

    def test_the_row_is_there_only_with_pupil_cloud_files(self):
        """Catches the row cluttering every recording's viewer, and a
        box that can be ticked for a file that is not there."""
        plain = self._viewer()
        self.assertFalse(plain.cloud_bar.available())
        self.assertEqual(plain.cloud_bar.frame.winfo_manager(), "")
        self._put_areas()
        v = self._viewer()
        self.assertTrue(v.cloud_bar.available())
        self.assertEqual(v.cloud_bar.frame.winfo_manager(), "pack")
        self.assertEqual(str(v.cloud_bar.gaze_box.cget("state")),
                         "disabled")
        self.assertEqual(str(v.cloud_bar.areas_box.cget("state")), "normal")

    def test_gaze_draws_pupil_clouds_ring_where_it_says(self):
        """Catches the ring drawn without the box ticked, not drawn
        with it, or drawn at another frame's gaze."""
        self._put_gaze()
        v = self._viewer()
        self.assertEqual(self._rings(v, 15), [])
        v.cloud_bar.gaze_box.invoke()
        (x, y), = self._rings(v, 15)
        ours = self.loaded.points[15]
        self.assertAlmostEqual(x, ours[0] + SHIFT[0], delta=3)
        self.assertAlmostEqual(y, ours[1] + SHIFT[1], delta=3)
        (x2, _y2), = self._rings(v, 75)             # the note, not the card
        self.assertGreater(abs(x2 - x), 50)
        v.cloud_bar.gaze_box.invoke()
        self.assertEqual(self._rings(v, 15), [])
        self.assertEqual(self.errors, [])

    def test_areas_says_the_area_and_lines_the_paired_items_row(self):
        """Catches the frame's area not being said, the timeline lines
        missing or on another item's row, lines for an area paired with
        nothing, and a new pair not being drawn or kept."""
        self._put_areas()
        v = self._viewer()
        self.assertEqual(v.timeline.find_withtag("cloud"), ())
        v.show_frame(15)
        self.assertEqual(v.cloud_bar.said_var.get(), "")
        v.cloud_bar.areas_box.invoke()              # no move to another frame
        self.assertEqual(v.cloud_bar.said_var.get(),
                         "Pupil Cloud: on Card (= card)")
        v.show_frame(75)
        self.assertEqual(v.cloud_bar.said_var.get(),
                         "Pupil Cloud: on Sticky")
        v.show_frame(100)
        self.assertEqual(v.cloud_bar.said_var.get(),
                         "Pupil Cloud: on no area")
        lines = v.timeline.find_withtag("cloud")
        self.assertEqual(len(lines), 2)             # Card's two fixations
        card = self.loaded.names.index("card")
        for line in lines:
            _x, y, _x2, _y2 = v.timeline.coords(line)
            self.assertEqual(y, 2 + (card + 1) * viewer.ROW_HEIGHT)
        self.assertLess(v.timeline.coords(lines[0])[0],
                        v.timeline.coords(lines[1])[0])
        box = v.cloud_bar.pair_box()
        box.withdraw()
        self.assertEqual(box.chosen["Card"].get(), "card")
        self.assertEqual(box.chosen["Sticky"].get(), cloud_bar.NO_PAIR)
        box.chosen["Sticky"].set("note")
        box.keep()
        self.assertEqual(v.cloud_bar.pairs,
                         {"Card": "card", "Sticky": "note"})
        self.assertEqual(len(v.timeline.find_withtag("cloud")), 3)
        self.assertEqual(
            cloud.load_pairs(self.folder, ["Card", "Sticky"],
                             self.loaded.names),
            {"Card": "card", "Sticky": "note"})
        v.cloud_bar.areas_box.invoke()              # unticked again
        self.assertEqual(v.timeline.find_withtag("cloud"), ())
        self.assertEqual(v.cloud_bar.said_var.get(), "")
        self.assertEqual(self.errors, [])

    def test_compare_shows_the_report_and_a_wrong_file_its_reason(self):
        """Catches the Compare box showing another pairing than the one
        in use, and a gaze file for another recording leaving a box that
        can be ticked and draws nothing, with no word why."""
        self._put_areas()
        self._put_gaze(mine=False)
        v = self._viewer()
        self.assertEqual(str(v.cloud_bar.gaze_box.cget("state")), "normal")
        box = v.cloud_bar.compare_box()
        box.withdraw()
        said = box.text.get("1.0", "end")
        self.assertIn("Fixations compared: 4. The same answer from both: "
                      "2 (50%).", said)
        self.assertIn("gaze.csv has nothing for this recording", said)
        self.assertEqual(str(v.cloud_bar.gaze_box.cget("state")),
                         "disabled")
        v.show_frame(15)
        self.assertIn("gaze.csv has nothing for this recording",
                      v.cloud_bar.said_var.get())
        self.assertEqual(self.errors, [])


if __name__ == "__main__":
    unittest.main()
