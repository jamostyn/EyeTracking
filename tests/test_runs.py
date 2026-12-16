"""The history of runs (gaze_items/runs.py, runs_window.py): what each
set of views found. Windows are withdrawn and never shown; no update()
is called."""

import datetime
import json
import os
import shutil
import tempfile
import unittest

import numpy as np

from gaze_items import items, pipeline, runs, runs_window, window
from gaze_items.absent import Span
from tests import slow, synthetic
from tests.test_editing import _Windowed
from tests.test_looks_and_pipeline import _Recorded

BOX = items.box_quad(100, 100, 200, 150)
WHEN = datetime.datetime(2026, 12, 8, 14, 3, 22)


def _rows(found):
    """pipeline.item_rows for items found in these shares of frames."""
    return [(name, share, 10 * share, int(20 * share), 0.5,
             {"direct": 0.75, "flow": 0.25}) for name, share in found]


def _views(*frames, name="phone"):
    return [items.View(name, f, BOX) for f in frames]


class TestTheHistory(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.mkdtemp(prefix="gaze_runs_")
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def _record(self, views, found, spans=(), saved=(), minute=0):
        return runs.record(self.folder, views, saved, spans, _rows(found),
                           1800, 0.4, WHEN + datetime.timedelta(minutes=minute))

    def test_each_run_keeps_its_views_and_what_they_found(self):
        """Asked for: "with this set of angles, this was the result". Catches
        a run not being kept, kept without its views (the numbers would
        say nothing about which angles bought them), newest first, or
        with another run's numbers."""
        self.assertEqual(runs.load(self.folder), [])
        self._record(_views(426), [("phone", 0.5)])
        self._record(_views(426, 900) + [items.View("phone", 120, BOX, True)],
                     [("phone", 0.8)], minute=5)
        first, second = runs.load(self.folder)
        self.assertEqual(first["when"], "2026-12-08 14:03:22")
        self.assertEqual(runs.angles(first), [("phone", 426, False)])
        self.assertEqual(runs.angles(second), [
            ("phone", 120, True), ("phone", 426, False),
            ("phone", 900, False)])
        self.assertEqual(items.parse({"items": second["items"]})[1].frame, 900)
        self.assertEqual((first["results"][0]["found"],
                          second["results"][0]["found"]), (0.5, 0.8))
        self.assertEqual(second["results"][0]["by"],
                         {"direct": 0.75, "flow": 0.25})
        self.assertEqual((second["frames"], second["gaze_on_item"]),
                         (1800, 0.4))

    def test_the_same_set_again_is_the_same_entry(self):
        """Catches every press of Track adding a row (the chart would be
        flat stretches of nothing changing), and a real change -- an
        outline redrawn, a saved item added, a "not here" -- being taken
        for the same set."""
        self._record(_views(426), [("phone", 0.5)])
        self._record(_views(426), [("phone", 0.52)], minute=1)
        only, = runs.load(self.folder)
        self.assertEqual(only["results"][0]["found"], 0.52)   # the latest
        self._record([items.View("phone", 426, BOX + 5)], [("phone", 0.6)])
        self._record([items.View("phone", 426, BOX + 5)], [("phone", 0.6)],
                     saved=["mug"])
        self._record([items.View("phone", 426, BOX + 5)], [("phone", 0.6)],
                     saved=["mug"], spans=[Span("phone", 3, 9)])
        history = runs.load(self.folder)
        self.assertEqual(len(history), 4)
        self.assertEqual([runs.change(history[i - 1] if i else None, run)
                          for i, run in enumerate(history)],
                         ["first run", "outlines changed",
                          "saved items changed", "\"not here\" changed"])

    def test_what_changed_since_the_run_before_is_said_by_frame(self):
        """Catches the row not saying which angles a run gained or lost,
        and views taken away being counted as added."""
        self._record(_views(426), [("phone", 0.5)])
        self._record(_views(426, 900, 120), [("phone", 0.7)])
        self._record(_views(900, 120, 300), [("phone", 0.71)])
        rows = runs.table(runs.load(self.folder))
        self.assertEqual([row[3] for row in rows], [
            "first run", "+2 (frames 120, 900)",
            "+1 (frame 300), −1 (frame 426)"])
        self.assertEqual([row[0] for row in rows], [1, 2, 3])
        self.assertEqual([row[2] for row in rows], [1, 3, 3])
        self.assertAlmostEqual(rows[1][4], 0.7)
        self.assertEqual(rows[1][7], 14)                  # looks

    def test_the_lines_are_one_per_item_with_gaps_where_it_was_not(self):
        """Catches an item added later being drawn from the first run
        (as found 0%, a false climb), the mean taking a missing item as
        0, and a run's item table measuring change against the wrong
        run."""
        self._record(_views(1), [("phone", 0.5)])
        self._record(_views(1) + _views(2, name="mug"),
                     [("phone", 0.7), ("mug", 0.3)])
        history = runs.load(self.folder)
        lines = runs.series(history)
        self.assertEqual(list(lines), [runs.MEAN, "phone", "mug"])
        self.assertEqual(lines["mug"], [None, 0.3])
        self.assertEqual(lines["phone"], [0.5, 0.7])
        self.assertEqual(lines[runs.MEAN], [0.5, 0.5])
        table = runs.item_table(history, 1)
        self.assertEqual([row[0] for row in table], ["phone", "mug"])
        self.assertAlmostEqual(table[0][2], 0.2)
        self.assertIsNone(table[1][2])                    # new in this run
        self.assertEqual(table[0][5], "direct 75%, flow 25%")
        self.assertIsNone(runs.item_table(history, 0)[0][2])

    def test_the_scale_runs_round_the_values_not_from_zero(self):
        """A gain from 82% to 84% is the thing to see. Catches the scale
        starting at 0 (the lines would be flat along the top), running
        outside 0 to 100%, or having no height when every run found the
        same."""
        low, high = runs.axis([0.82, 0.84, None, 0.83])
        self.assertGreater(low, 0.7)
        self.assertLess(low, 0.82)
        self.assertGreater(high, 0.84)
        self.assertLess(high, 0.95)
        low, high = runs.axis([0.99, 1.0])
        self.assertEqual(high, 1.0)
        self.assertAlmostEqual(high - low, 0.1)
        low, high = runs.axis([0.0, 0.01])
        self.assertEqual(low, 0.0)
        low, high = runs.axis([0.5])
        self.assertAlmostEqual(high - low, 0.1)
        self.assertEqual(runs.axis([None]), (0.0, 1.0))

    def test_a_history_that_cannot_be_read_is_set_aside_not_lost(self):
        """Catches one damaged file stopping every later run from being
        recorded, or being overwritten (it may only need mending)."""
        path = runs.path_in(self.folder)
        with open(path, "w", encoding="utf-8") as f:
            f.write("{\"runs\": [{\"when\": 1}]}")
        with self.assertRaises(runs.RunsError):
            runs.load(self.folder)
        self._record(_views(426), [("phone", 0.5)])
        self.assertEqual(len(runs.load(self.folder)), 1)
        with open(path + ".unreadable", encoding="utf-8") as f:
            self.assertIn("\"when\": 1", f.read())


@slow
class TestRunsAreRecorded(_Recorded):
    """Track, end to end, on the smallest recording that shows it: the
    first second (30 frames) of the made-up one, with the card and the
    blank square marked, gaze on the card throughout."""

    @staticmethod
    def build_small(tmp) -> list:
        desk = synthetic.desk()
        transforms = [synthetic.view_of(shift=(n * 1.5, 0))
                      for n in range(30)]
        frames = [synthetic.frame_of(desk, t) for t in transforms]
        gaze = [synthetic.true_quad(
            "card", transforms[min(int(i / 200 * synthetic.FPS), 29)]
        ).mean(axis=0) for i in range(200)]
        synthetic.write_recording(
            os.path.join(tmp, "rec"), frames, gaze,
            recording_id=synthetic.RECORDING_ID)
        items.save(os.path.join(tmp, "items.json"), [
            items.View("card", 0, synthetic.true_quad("card", transforms[0])),
            items.View("blank", 0,
                       synthetic.true_quad("blank", transforms[0]))])
        return transforms

    @classmethod
    def setUpClass(cls):
        cls._take(*synthetic.copy_of("small", cls.build_small))
        cls.work = os.path.join(cls.tmp, "work")
        os.makedirs(cls.work)
        cls.own_items = os.path.join(cls.work, "items.json")
        shutil.copy(cls.items_path, cls.own_items)
        cls.first = pipeline.run(cls.folder, cls.own_items,
                                 work_folder=cls.work)
        cls.after_one = runs.load(cls.work)
        views = items.load(cls.own_items)
        views.append(items.View("card", 20, synthetic.true_quad(
            "card", cls.transforms[20])))
        items.save(cls.own_items, views)
        pipeline.run(cls.folder, cls.own_items, work_folder=cls.work)
        cls.after_more = runs.load(cls.work)

    def test_a_track_adds_its_views_and_results_to_the_history(self):
        """Catches Track not recording the run, recording it somewhere
        other than the folder the run works in (another instance's
        history), or with numbers that are not the run's own."""
        run, = self.after_one
        self.assertEqual([(n, f) for n, f, _p in runs.angles(run)],
                         [("blank", 0), ("card", 0)])
        rows = {name: (share, seconds, count) for
                name, share, seconds, count, _first, _how in
                pipeline.item_rows(self.first.names, self.first.locations,
                                   self.first.looks)}
        for result in run["results"]:
            share, seconds, count = rows[result["name"]]
            self.assertAlmostEqual(result["found"], share, places=3)
            self.assertAlmostEqual(result["seconds"], seconds, places=2)
            self.assertEqual(result["looks"], count)
        self.assertEqual(run["frames"], 30)
        self.assertAlmostEqual(run["gaze_on_item"],
                               pipeline.gaze_on_item(self.first.labels),
                               places=3)
        self.assertGreater(run["gaze_on_item"], 0.5)
        self.assertFalse(os.path.exists(runs.path_in(self.folder)))

    def test_a_track_with_an_angle_more_is_a_new_run_with_that_angle(self):
        """Catches a run with an angle more not showing as a new run
        with that angle. (The same views again are one entry: the
        history's own test.)"""
        self.assertEqual(len(self.after_one), 1)
        self.assertEqual(len(self.after_more), 2)
        self.assertEqual(runs.table(self.after_more)[1][3],
                         "+1 (frame 20)")


class TestInTheWindow(_Windowed):
    def _history(self, folder):
        for minute, (frames, found) in enumerate((
                ((426,), [("phone", 0.50)]),
                ((426, 900), [("phone", 0.70)]),
                ((426, 900, 120), [("phone", 0.72), ("mug", 0.40)]))):
            runs.record(folder, _views(*frames), [], [], _rows(found), 1800,
                        0.4, WHEN + datetime.timedelta(minutes=minute))

    def _box(self, folder):
        box = runs_window.RunsWindow(self.root, folder, label="Tracking 1")
        box.win.withdraw()
        box.canvas.winfo_width = lambda: 900
        box.canvas.winfo_height = lambda: 260
        self.addCleanup(lambda: box.win.winfo_exists() and box.win.destroy())
        box.draw_chart()
        return box

    def test_the_box_lists_the_runs_and_draws_a_line_per_item(self):
        """Catches the table missing a run or in another order, the
        chart having no line for the mean or for an item, a line drawn
        through a run its item was not in, and a higher share being
        drawn lower (the picture's y grows downwards)."""
        folder = os.path.join(self.tmp, f"runs_{self.id()}")
        os.makedirs(folder)
        self._history(folder)
        box = self._box(folder)
        rows = [box.runs_tree.item(i, "values")
                for i in box.runs_tree.get_children()]
        self.assertEqual([r[0] for r in rows], ["1", "2", "3"])
        self.assertEqual(rows[2][3], "+1 (frame 120)")
        self.assertEqual(rows[1][4], "70.0%")
        mean, = box.canvas.find_withtag(runs_window.MEAN_TAG + "&&line")
        phone, = box.canvas.find_withtag("phone&&line")
        self.assertEqual(len(box.canvas.coords(phone)), 6)     # three runs
        self.assertEqual(box.canvas.find_withtag("mug&&line"), ())
        self.assertEqual(len(box.canvas.find_withtag("mug&&dot")), 1)
        _x0, y0, _x1, y1, _x2, y2 = box.canvas.coords(phone)
        self.assertGreater(y0, y1)                 # 50% is below 70%
        self.assertGreater(y1, y2)
        self.assertEqual(float(box.canvas.itemcget(mean, "width")), 3.0)

    def test_picking_a_run_shows_its_items_and_its_views(self):
        """Catches the lower table staying on the last run, the change
        column measuring against the wrong run, and the views shown
        being another run's."""
        folder = os.path.join(self.tmp, f"runs_{self.id()}")
        os.makedirs(folder)
        self._history(folder)
        box = self._box(folder)
        self.assertEqual(box.picked, 2)                   # opens on the last
        shown = [box.items_tree.item(i, "values")
                 for i in box.items_tree.get_children()]
        self.assertEqual([(r[0], r[1], r[2]) for r in shown],
                         [("phone", "72.0%", "+2.0"), ("mug", "40.0%", "new")])
        box.pick(1)
        shown = [box.items_tree.item(i, "values")
                 for i in box.items_tree.get_children()]
        self.assertEqual([(r[0], r[1], r[2]) for r in shown],
                         [("phone", "70.0%", "+20.0")])
        self.assertEqual(box.views_text.get("1.0", "end").strip(),
                         "phone: frames 426, 900")
        self.assertIn("Run 2", box.picked_var.get())
        self.assertEqual(len(box.canvas.find_withtag("picked")), 1)

    def test_the_main_window_opens_it_on_the_instance_worked_on(self):
        """Catches History… showing another instance's runs, opening an
        empty box when there are none (rather than saying so), and a
        damaged history being shown as none."""
        shown = []
        saved = (window.messagebox.showinfo, window.messagebox.showerror)
        window.messagebox.showinfo = lambda *a, **k: shown.append(("info", a))
        window.messagebox.showerror = lambda *a, **k: shown.append(("err", a))
        self.addCleanup(lambda: (
            setattr(window.messagebox, "showinfo", saved[0]),
            setattr(window.messagebox, "showerror", saved[1])))
        w = self._window()
        path = runs.path_in(w.work_folder())
        if os.path.exists(path):
            os.remove(path)
        self.addCleanup(lambda: os.path.exists(path) and os.remove(path))
        self.assertIsNone(w.show_history())
        self.assertEqual([kind for kind, _a in shown], ["info"])
        self._history(w.work_folder())
        box = w.show_history()
        box.win.withdraw()
        self.addCleanup(lambda: box.win.winfo_exists() and box.win.destroy())
        self.assertEqual(len(box.runs), 3)
        self.assertIn(w.instance, box.win.title())
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"runs": [{"when": "x"}]}, f)
        self.assertIsNone(w.show_history())
        self.assertEqual([kind for kind, _a in shown], ["info", "err"])
        # Another instance has a history of its own: none yet.
        os.remove(path)
        self._history(w.work_folder())
        self.assertTrue(w.add_instance("second go"))
        self.addCleanup(shutil.rmtree, os.path.join(
            self.folder, "tracking_instances"), ignore_errors=True)
        self.assertIsNone(w.show_history())
        self.assertEqual([kind for kind, _a in shown],
                         ["info", "err", "info"])
        # Once it has a run, the box shows that one, not the first
        # instance's three.
        runs.record(w.work_folder(), _views(426), [], [],
                    _rows([("phone", 0.5)]), 1800, 0.4, WHEN)
        own = w.show_history()
        own.win.withdraw()
        self.addCleanup(lambda: own.win.winfo_exists() and own.win.destroy())
        self.assertEqual(len(own.runs), 1)


if __name__ == "__main__":
    unittest.main()
