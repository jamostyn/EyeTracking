"""Exporting a finished run's gaze as a csv (gaze_items/export.py), on
the made-up recordings with known answers. No window is shown."""

import contextlib
import csv
import io
import os
import shutil
import tempfile
import unittest

import numpy as np

from gaze_items import __main__ as cli
from gaze_items import export, recording, results, viewer, window
from tests import slow, synthetic
from tests.test_screen import SPOTS
from tests.test_screen import _Recorded as _ScreenRecorded
from tests.test_viewer import _Tracked

# Fixations laid over the made-up gaze (card 0-1 s, blank square 1-2 s,
# note 2-3 s, bare desk 3-4 s). The second straddles card and blank,
# mostly on the blank.
SPANS = ((0.10, 0.60), (0.95, 1.25), (2.20, 2.90), (3.20, 3.80))


def _table(path):
    with open(path, newline="", encoding="utf-8") as f:
        return list(csv.DictReader(f))


class TestObjectExports(_Tracked):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        synthetic.write_fixations(cls.folder, SPANS, own_layout=True)
        cls.out = os.path.join(cls.tmp, "out.csv")
        cls.run_folder = results.folder_for(cls.folder)

    def test_each_fixation_has_its_times_its_place_and_its_item(self):
        """Catches saccades listed as fixations, times left in
        nanoseconds since 1970, a fixation given the item before or after
        it, a fixation that straddles two items given the lesser one, and
        the position being the file's own (here a made-up 111, 222)
        rather than this run's gaze. The fixations file here lists its
        fields in another order, so reading it by a fixed layout fails
        too."""
        rows_written = export.write(self.folder, self.run_folder,
                                    export.FIXATIONS, self.out)
        rows = _table(self.out)
        self.assertEqual(rows_written, 4)
        self.assertEqual([r["fixation"] for r in rows], ["1", "2", "3", "4"])
        self.assertEqual([r["item"] for r in rows],
                         ["card", "blank", "note", ""])
        for row, (start, end) in zip(rows, SPANS):
            self.assertAlmostEqual(float(row["start_s"]), start, places=3)
            self.assertAlmostEqual(float(row["end_s"]), end, places=3)
            self.assertAlmostEqual(float(row["duration_s"]), end - start,
                                   places=3)
            self.assertEqual(int(row["start timestamp [ns]"]),
                             synthetic.START_NS + int(round(start * 1e9)))
        rec = recording.load(self.folder)
        inside = (rec.gaze_times >= 0.10) & (rec.gaze_times <= 0.60)
        mean = rec.gaze_xy[inside].mean(axis=0)
        self.assertAlmostEqual(float(rows[0]["gaze_x"]), mean[0], delta=0.2)
        self.assertAlmostEqual(float(rows[0]["gaze_y"]), mean[1], delta=0.2)

    def test_every_sample_has_its_time_its_place_and_its_item(self):
        """Catches rows dropped or doubled, the timestamps coming from
        another sample, and the item column being left out."""
        export.write(self.folder, self.run_folder, export.SAMPLES, self.out)
        rows = _table(self.out)
        rec = recording.load(self.folder)
        self.assertEqual(len(rows), 800)
        for i in (0, 150, 399, 650, 799):
            self.assertEqual(int(rows[i]["timestamp [ns]"]), int(rec.gaze_ns[i]))
            self.assertAlmostEqual(float(rows[i]["time_s"]),
                                   rec.gaze_times[i], places=3)
            self.assertAlmostEqual(float(rows[i]["gaze_x"]),
                                   rec.gaze_xy[i][0], delta=0.1)
        self.assertEqual([rows[i]["item"] for i in (100, 300, 500, 700)],
                         ["card", "blank", "note", ""])
        self.assertNotIn("screen_x", rows[0])

    def test_the_looks_are_the_runs_looks_in_order(self):
        """Catches the looks being re-derived differently from what the
        viewer lists, or losing their order."""
        export.write(self.folder, self.run_folder, export.LOOKS, self.out)
        rows = _table(self.out)
        self.assertEqual([(r["item"], float(r["start_s"]), float(r["end_s"]))
                          for r in rows],
                         [(l.item, round(l.start, 3), round(l.end, 3))
                          for l in self.tracked.looks])
        self.assertEqual([r["look"] for r in rows],
                         [str(n + 1) for n in range(len(rows))])

    def test_what_cannot_be_exported_says_why(self):
        """Catches a traceback, or an empty file, where a person needs to
        be told what to do: no run yet, no fixations in the recording, a
        run that is not this recording's."""
        tmp = tempfile.mkdtemp(prefix="gaze_items_export_")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        with self.assertRaisesRegex(export.ExportError, "Run Track"):
            export.write(self.folder, os.path.join(tmp, "no run"),
                         export.SAMPLES, self.out)
        bare = shutil.copytree(self.folder, os.path.join(tmp, "bare"))
        os.remove(os.path.join(bare, "fixations ps1.raw"))
        with self.assertRaisesRegex(recording.RecordingError,
                                    "no fixations file"):
            export.write(bare, results.folder_for(bare), export.FIXATIONS,
                         self.out)
        short = os.path.join(tmp, "short")
        shutil.copytree(self.run_folder, short)
        with open(os.path.join(short, export.OBJECT_FILE),
                  encoding="utf-8") as f:
            lines = f.read().splitlines()
        with open(os.path.join(short, export.OBJECT_FILE), "w",
                  encoding="utf-8") as f:
            f.write("\n".join(lines[:300]) + "\n")
        with self.assertRaisesRegex(export.ExportError, "Run Track again"):
            export.write(self.folder, short, export.SAMPLES, self.out)
        with self.assertRaisesRegex(export.ExportError, "Could not write"):
            export.write(self.folder, self.run_folder, export.LOOKS,
                         os.path.join(tmp, "no such folder", "x.csv"))

    def test_the_command_line_and_the_viewer_write_the_same_file(self):
        """Both are thin: catches either passing the wrong folder or
        form on."""
        from_cli = os.path.join(self.tmp, "cli.csv")
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["export", self.folder, "fixations",
                                       from_cli]), 0)
        root = window.tk.Tk()
        root.withdraw()
        self.addCleanup(root.destroy)
        shown = viewer.Viewer(root, self.loaded)
        shown.win.withdraw()
        self.assertEqual(shown.export(export.FIXATIONS, self.out), 4)
        self.assertEqual(_table(from_cli), _table(self.out))
        # The choices offered are the ones this run can give.
        self.assertEqual([f[0] for f in export.formats(self.run_folder)],
                         [export.FIXATIONS, export.SAMPLES, export.LOOKS])
        box = shown.export_dialog()
        box.withdraw()
        self.assertEqual(export.default_name(self.folder, "samples"),
                         "rec_samples.csv")
        shown.close()
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(cli.main([
                "export", self.folder, "samples",
                os.path.join(self.tmp, "none", "x.csv")]), 1)


@slow
class TestScreenExports(_ScreenRecorded):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        # One fixation on each of the first two spots; one while the
        # screen is out of the picture (1.5-2.0 s).
        synthetic.write_fixations(
            cls.folder, ((0.10, 0.60), (0.85, 1.40), (1.60, 1.90)),
            saccades=False)
        cls.out = os.path.join(cls.tmp, "out.csv")

    def test_a_screen_runs_fixations_are_in_screen_pixels(self):
        """Catches a screen fixation given picture pixels, one with no
        screen in sight given a made-up position, one off the screen
        marked as on it, and looks being offered for a run that has
        none."""
        export.write(self.folder, self.done.out_dir, export.FIXATIONS,
                     self.out)
        rows = _table(self.out)
        self.assertEqual(len(rows), 3)
        for row, spot in zip(rows[:2], SPOTS):
            self.assertAlmostEqual(float(row["screen_x"]), spot[0], delta=8)
            self.assertAlmostEqual(float(row["screen_y"]), spot[1], delta=8)
            self.assertEqual(row["on_screen"], "1")
        self.assertEqual((rows[2]["screen_x"], rows[2]["on_screen"]),
                         ("", "0"))
        self.assertNotIn("item", rows[0])
        self.assertEqual([f[0] for f in export.formats(self.done.out_dir)],
                         [export.FIXATIONS, export.SAMPLES])
        with self.assertRaisesRegex(export.ExportError, "Objects mode"):
            export.write(self.folder, self.done.out_dir, export.LOOKS,
                         self.out)
        # The same run with the first fixation's gaze put off the screen.
        moved = shutil.copytree(self.done.out_dir,
                                os.path.join(self.tmp, "moved"))
        table = _table(os.path.join(moved, export.SCREEN_FILE))
        for row in table:
            if 0.10 <= float(row["time_s"]) <= 0.60:
                row["screen_x"], row["on_screen"] = "5000.0", "0"
        with open(os.path.join(moved, export.SCREEN_FILE), "w", newline="",
                  encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=list(table[0]))
            writer.writeheader()
            writer.writerows(table)
        export.write(self.folder, moved, export.FIXATIONS, self.out)
        off = _table(self.out)[0]
        self.assertEqual((off["screen_x"], off["on_screen"]), ("5000.0", "0"))
        export.write(self.folder, self.done.out_dir, export.SAMPLES,
                     self.out)
        samples = _table(self.out)
        self.assertEqual(len(samples), 600)
        self.assertAlmostEqual(float(samples[20]["screen_x"]), SPOTS[0][0],
                               delta=8)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(cli.main(["export", self.folder, "samples",
                                       self.out, "--screen"]), 0)
        self.assertEqual(len(_table(self.out)), 600)


if __name__ == "__main__":
    unittest.main()
