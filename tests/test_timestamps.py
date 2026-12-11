"""Every csv carries the recording's id and each row's own timestamp,
under the names Pupil's exports use, so a row here can be matched to
Pupil's row for the same sample, frame or fixation. The made-up
recordings' timestamps are uneven, as a real one's are."""

import csv
import os
import shutil
import unittest

import numpy as np

from gaze_items import export, recording, results, screen_pipeline
from tests import synthetic
from tests.test_export import SPANS
from tests.test_screen import _Recorded as _ScreenRecorded
from tests.test_viewer import _Tracked

# Written out, not taken from the program: these are Pupil's names, and
# a file that calls them something else no longer joins to Pupil's.
ID, STAMP = "recording id", "timestamp [ns]"
START, END = "start timestamp [ns]", "end timestamp [ns]"


def _table(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


def _stamps(rows, column=STAMP):
    return [int(r[column]) for r in rows]


def _without(folder, name, columns):
    """Rewrite one csv of a run without some columns: the file as a run
    made before those columns existed has it."""
    path = os.path.join(folder, name)
    rows = _table(path)
    keep = [c for c in rows[0] if c not in columns]
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=keep, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


class TestObjectTimestamps(_Tracked):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        synthetic.write_fixations(cls.folder, SPANS)
        cls.rec = recording.load(cls.folder)
        cls.run_folder = results.folder_for(cls.folder)
        cls.out = os.path.join(cls.tmp, "stamped.csv")

    def _run_file(self, name):
        return _table(os.path.join(self.run_folder, name))

    def test_a_runs_files_carry_each_rows_own_timestamp(self):
        """Catches a timestamp worked out from the rounded seconds (up to
        a twentieth of a millisecond off, so no exact match to Pupil's
        row), a sample given its frame's timestamp or the next sample's,
        a frame row given a sample's, and the recording's id left out."""
        rec = self.rec
        gaze = self._run_file(export.OBJECT_FILE)
        self.assertEqual(_stamps(gaze), [int(n) for n in rec.gaze_ns])
        places = self._run_file("item_positions.csv")
        self.assertEqual(_stamps(places),
                         [int(rec.frame_ns[int(r["frame"])]) for r in places])
        self.assertEqual({r[ID] for r in gaze + places},
                         {synthetic.RECORDING_ID})

    def test_a_look_starts_and_ends_on_its_own_samples_timestamps(self):
        """Catches a look's timestamps being its rounded seconds turned
        back into nanoseconds (not any sample's timestamp), the start and
        end swapped, the end being the sample after the look, and a time
        turned back into a timestamp coming out a nanosecond short (cut
        off, not rounded) so that it matches no row of Pupil's."""
        rec = self.rec
        self.assertEqual([rec.ns_at(t) for t in rec.gaze_times],
                         [int(n) for n in rec.gaze_ns])
        looks = self._run_file(export.LOOKS_FILE)
        self.assertEqual(len(looks), len(self.tracked.looks))
        for row, look in zip(looks, self.tracked.looks):
            first = int(np.argmin(np.abs(rec.gaze_times - look.start)))
            last = int(np.argmin(np.abs(rec.gaze_times - look.end)))
            self.assertLess(first, last)
            self.assertEqual(int(row[START]), int(rec.gaze_ns[first]))
            self.assertEqual(int(row[END]), int(rec.gaze_ns[last]))
            self.assertEqual(row[ID], synthetic.RECORDING_ID)

    def test_the_exports_carry_pupils_columns(self):
        """Catches an export losing the id or the timestamps, the looks
        export's not being the run's, and a fixation's end timestamp
        being its start."""
        export.write(self.folder, self.run_folder, export.SAMPLES, self.out)
        rows = _table(self.out)
        self.assertEqual(_stamps(rows), [int(n) for n in self.rec.gaze_ns])
        self.assertEqual({r[ID] for r in rows}, {synthetic.RECORDING_ID})

        export.write(self.folder, self.run_folder, export.LOOKS, self.out)
        rows = _table(self.out)
        run = self._run_file(export.LOOKS_FILE)
        self.assertEqual([(r[ID], r[START], r[END]) for r in rows],
                         [(r[ID], r[START], r[END]) for r in run])

        export.write(self.folder, self.run_folder, export.FIXATIONS, self.out)
        rows = _table(self.out)
        for row, (start, end) in zip(rows, SPANS):
            self.assertEqual(int(row[START]),
                             synthetic.START_NS + int(round(start * 1e9)))
            self.assertEqual(int(row[END]),
                             synthetic.START_NS + int(round(end * 1e9)))
            self.assertEqual(row[ID], synthetic.RECORDING_ID)

    def test_a_run_made_before_the_timestamps_still_exports_with_them(self):
        """A results folder tracked with an earlier version has no id or
        timestamp columns. Catches the export failing on it, or writing
        blanks: samples must still get their own timestamps (they come
        from the recording), looks theirs to the millisecond the old file
        kept."""
        old = shutil.copytree(self.run_folder, os.path.join(self.tmp, "old"))
        _without(old, export.OBJECT_FILE, (ID, STAMP))
        _without(old, export.LOOKS_FILE, (ID, START, END))
        export.write(self.folder, old, export.SAMPLES, self.out)
        self.assertEqual(_stamps(_table(self.out)),
                         [int(n) for n in self.rec.gaze_ns])
        export.write(self.folder, old, export.LOOKS, self.out)
        rows = _table(self.out)
        run = self._run_file(export.LOOKS_FILE)
        self.assertEqual(len(rows), len(run))
        for row, new in zip(rows, run):
            self.assertEqual(row[ID], synthetic.RECORDING_ID)
            for column in (START, END):
                self.assertLess(abs(int(row[column]) - int(new[column])),
                                1_000_000)
        shutil.rmtree(old)


class TestScreenTimestamps(_ScreenRecorded):
    def test_a_screen_runs_files_carry_each_rows_own_timestamp(self):
        """Catches the screen files' timestamps coming from the rounded
        seconds, a frame row given a gaze sample's, and the id left out
        (the Neon Player form beside them has always had both)."""
        rec = recording.load(self.folder)
        gaze = self._rows(export.SCREEN_FILE)
        self.assertEqual(_stamps(gaze), [int(n) for n in rec.gaze_ns])
        places = self._rows("screen_positions.csv")
        self.assertEqual(len(places), 90)
        self.assertEqual(_stamps(places),
                         [int(rec.frame_ns[int(r["frame"])]) for r in places])
        player = self._rows(screen_pipeline.PLAYER_EXPORT_NAME)
        self.assertEqual({r[ID] for r in gaze + places + player},
                         {synthetic.RECORDING_ID})
        # The Neon Player form's rows are a subset of the gaze rows, on
        # the same timestamps: the two files join.
        self.assertTrue(set(_stamps(player)) <= set(_stamps(gaze)))


if __name__ == "__main__":
    unittest.main()
