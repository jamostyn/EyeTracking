"""Blinks: the glasses' own list read from the recording
(recording.blinks) and put beside the results (gaze_items/blinks.py),
on a made-up recording with a made-up blink file."""

import csv
import os
import shutil
import tempfile
import unittest

import numpy as np

from gaze_items import (blinks, export, items, pipeline, recording, results)
from tests import synthetic

SPANS = [(0.10, 0.20), (0.30, 0.34)]          # seconds from the first frame


def _ns(seconds) -> int:
    return synthetic.START_NS + int(round(seconds * 1e9))


class TestBlinks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="gaze_items_blinks_")
        desk = synthetic.desk()
        frames = [synthetic.frame_of(desk, synthetic.view_of(shift=(n * 3, 0)))
                  for n in range(12)]
        card = synthetic.true_quad("card", synthetic.view_of()).mean(axis=0)
        cls.plain = synthetic.write_recording(
            os.path.join(cls.tmp, "plain"), frames, np.tile(card, (80, 1)),
            recording_id=synthetic.RECORDING_ID)
        items.save(os.path.join(cls.plain, pipeline.ITEMS_NAME), [items.View(
            "card", 0, synthetic.true_quad("card", synthetic.view_of()))])
        cls.empty = os.path.join(cls.tmp, "none")

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _copy(self, name, spans=SPANS, **how) -> str:
        folder = os.path.join(self.tmp, name)
        shutil.copytree(self.plain, folder)
        if spans is not None:
            synthetic.write_blinks(folder, spans, **how)
        return folder

    def _run(self, folder):
        return pipeline.run(folder, library_folder=self.empty,
                            fixation_folder=self.empty)

    @staticmethod
    def _rows(folder, name):
        with open(os.path.join(folder, name), newline="",
                  encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_the_glasses_blinks_are_read(self):
        """Catches the blink file read with its fields in the wrong
        places, rows that are not blinks counted as blinks, times
        counted from the wrong moment, and a recording without the file
        (or with a damaged one) passing as one with no blinks."""
        for name, own in (("read", False), ("read_own", True)):
            rec = recording.load(self._copy(name, others=[(0.22, 0.25)],
                                            own_layout=own))
            found = recording.blinks(rec)
            self.assertEqual(len(found), 2, name)
            for blink, (start, end) in zip(found, SPANS):
                self.assertEqual((blink.start_ns, blink.end_ns),
                                 (_ns(start), _ns(end)))
                self.assertAlmostEqual(blink.start, start, places=6)
                self.assertAlmostEqual(blink.end, end, places=6)
        self.assertIsNone(recording.blinks(recording.load(self.plain)))
        self.assertEqual(blinks.read(recording.load(self.plain)),
                         blinks.Found(None, ""))
        none = recording.load(self._copy("read_none", spans=[]))
        self.assertEqual(recording.blinks(none), [])
        damaged = self._copy("read_damaged")
        with open(os.path.join(damaged, "blinks.dtype"), "w") as f:
            f.write('[("event_type", "int32")]')
        rec = recording.load(damaged)
        with self.assertRaises(recording.RecordingError):
            recording.blinks(rec)
        found = blinks.read(rec)
        self.assertIsNone(found.blinks)
        self.assertIn("blinks file", found.problem)

    def test_a_sample_in_a_blink_carries_that_blinks_number(self):
        """Catches samples just outside a blink counted in (or its first
        and last left out), the second blink's samples given the first's
        number, and blinks out of order in the file breaking the
        lookup."""
        rec = recording.load(self._copy("ids", list(reversed(SPANS)),
                                        in_order=False))
        self.assertEqual([b.start_ns for b in recording.blinks(rec)],
                         [_ns(SPANS[1][0]), _ns(SPANS[0][0])])
        found = blinks.read(rec).blinks
        self.assertEqual([b.start_ns for b in found],
                         [_ns(SPANS[0][0]), _ns(SPANS[1][0])])
        got = blinks.ids(found, rec.gaze_ns)
        want = [next((n for n, (s, e) in enumerate(SPANS, start=1)
                      if _ns(s) <= ns <= _ns(e)), 0) for ns in rec.gaze_ns]
        self.assertEqual(list(got), want)
        self.assertEqual(sorted(set(want)), [0, 1, 2])
        edges = [_ns(0.10) - 1, _ns(0.10), _ns(0.20), _ns(0.20) + 1,
                 _ns(0.30), _ns(0.34), _ns(0.34) + 1, _ns(0.0)]
        self.assertEqual(list(blinks.ids(found, edges)),
                         [0, 1, 1, 0, 2, 2, 0, 0])
        self.assertEqual(list(blinks.ids([], edges)), [0] * 8)
        self.assertEqual(list(blinks.ids(found, [])), [])
        self.assertEqual(blinks.at(found, 0.15), 0)
        self.assertEqual(blinks.at(found, 0.34), 1)
        self.assertIsNone(blinks.at(found, 0.25))
        self.assertIsNone(blinks.at(None, 0.15))

    def test_a_run_lists_the_blinks_and_marks_the_samples(self):
        """Through the files. Catches blinks.csv holding other numbers
        than the glasses', a sample's blink number written on another
        sample's row, the summary's count being off, and the results not
        reading back (or the export losing the column) once the column
        is there."""
        folder = self._copy("run")
        done = self._run(folder)
        listed = self._rows(done.out_dir, blinks.FILE_NAME)
        self.assertEqual(
            list(listed[0]),
            ["recording id", "blink id", "start timestamp [ns]",
             "end timestamp [ns]", "duration [ms]", "start_s", "end_s"])
        self.assertEqual(
            [(r["recording id"], r["blink id"], r["start timestamp [ns]"],
              r["end timestamp [ns]"], r["duration [ms]"]) for r in listed],
            [(synthetic.RECORDING_ID, "1", str(_ns(0.10)), str(_ns(0.20)),
              "100"),
             (synthetic.RECORDING_ID, "2", str(_ns(0.30)), str(_ns(0.34)),
              "40")])
        self.assertEqual((listed[1]["start_s"], listed[1]["end_s"]),
                         ("0.3000", "0.3400"))
        samples = self._rows(done.out_dir, "gaze_items.csv")
        self.assertEqual(len(samples), 80)
        counts = {"": 0, "1": 0, "2": 0}
        for row in samples:
            ns = int(row["timestamp [ns]"])
            want = next((str(n) for n, (s, e) in enumerate(SPANS, start=1)
                         if _ns(s) <= ns <= _ns(e)), "")
            self.assertEqual(row[blinks.ID_COLUMN], want, row["time_s"])
            counts[want] += 1
        self.assertGreater(counts["1"], 15)
        self.assertGreater(counts["2"], 5)
        self.assertEqual(row["item"], "card")       # the other columns hold
        length = float(recording.load(folder).frame_times[-1])
        self.assertIn(f"Blinks: 2, {120 / length:.1f} a minute", done.summary)
        with open(os.path.join(done.out_dir, "summary.txt"),
                  encoding="utf-8") as f:
            self.assertIn("Blinks: 2", f.read())
        self.assertEqual(results.load(folder).looked[5], "card")
        out = os.path.join(self.tmp, "exported.csv")
        self.assertEqual(export.write(folder, done.out_dir, export.SAMPLES,
                                      out), 80)
        exported = self._rows(self.tmp, "exported.csv")
        self.assertEqual([r[blinks.ID_COLUMN] for r in exported],
                         [r[blinks.ID_COLUMN] for r in samples])

    def test_a_recording_without_a_blink_list_gets_none(self):
        """Catches an empty blink column or an empty blinks.csv passing
        for "no blinks" when the truth is "not known", and a blinks.csv
        from an earlier run staying behind."""
        folder = self._copy("without")
        first = self._run(folder)
        self.assertTrue(os.path.exists(os.path.join(first.out_dir,
                                                    blinks.FILE_NAME)))
        for name in ("blinks ps1.raw", "blinks ps1.time"):
            os.remove(os.path.join(folder, name))
        done = self._run(folder)
        self.assertFalse(os.path.exists(os.path.join(done.out_dir,
                                                     blinks.FILE_NAME)))
        samples = self._rows(done.out_dir, "gaze_items.csv")
        self.assertNotIn(blinks.ID_COLUMN, samples[0])
        self.assertIn("no blink list", done.summary)
        out = os.path.join(self.tmp, "exported_without.csv")
        export.write(folder, done.out_dir, export.SAMPLES, out)
        self.assertNotIn(blinks.ID_COLUMN,
                         self._rows(self.tmp, "exported_without.csv")[0])
        # A list with no blinks in it is a different thing: said, and the
        # column is there, empty.
        calm = self._copy("calm", spans=[])
        done = self._run(calm)
        self.assertIn("Blinks: none", done.summary)
        self.assertEqual(self._rows(done.out_dir, blinks.FILE_NAME), [])
        self.assertEqual({r[blinks.ID_COLUMN] for r in
                          self._rows(done.out_dir, "gaze_items.csv")}, {""})

    def test_a_damaged_blink_file_does_not_stop_the_run(self):
        """Catches Track failing altogether because of a file it can do
        without, and the summary keeping quiet about it."""
        folder = self._copy("damaged")
        with open(os.path.join(folder, "blinks.dtype"), "w") as f:
            f.write('[("event_type", "int32")]')
        done = self._run(folder)
        self.assertIn("Blinks: not used", done.summary)
        self.assertNotIn(blinks.ID_COLUMN,
                         self._rows(done.out_dir, "gaze_items.csv")[0])
        self.assertFalse(os.path.exists(os.path.join(done.out_dir,
                                                     blinks.FILE_NAME)))


if __name__ == "__main__":
    unittest.main()
