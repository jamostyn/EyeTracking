"""Batch: several recordings tracked in one go for saved items
(gaze_items/batch.py), its box and the main window's part. Windows are
withdrawn and never shown; no update() is called."""

import os
import shutil
import unittest

from gaze_items import (batch, batch_window, instances, items, library,
                        pipeline, results, settings, window)
from tests import synthetic
from tests.test_library import _Videos


class _Batched(_Videos):
    def setUp(self):
        super().setUp()
        self._save(self.a, "a")                    # "card", from video A
        for rec in (self.a, self.b, self.c):
            self.addCleanup(shutil.rmtree, os.path.join(
                rec.path, instances.FOLDER_NAME), ignore_errors=True)

    def _run(self, paths, names=("card",), **how):
        return batch.run(paths, list(names), library_folder=self.lib,
                         fixation_folder=self.lib, **how)


class TestBatch(_Batched):
    def test_each_recording_is_tracked_for_the_saved_items_chosen(self):
        """Asked for: "batch processing ... asks you to choose which video
        files to include and which items to look for". Catches a
        recording left out, the saved item not looked for in one, the
        results landing somewhere the recording does not open on, and
        the progress not saying which recording is going."""
        seen = []
        first, second = self._run(
            [self.c.path, self.b.path],
            progress=lambda index, done, total: seen.append(index))
        self.assertEqual((first.path, second.path),
                         (self.c.path, self.b.path))
        self.assertEqual((first.problem, second.problem), ("", ""))
        self.assertEqual(first.result.names, ["card"])
        self.assertIsNotNone(first.result.locations[20]["card"])
        self.assertEqual(sorted(set(seen)), [0, 1])
        for rec in (self.c, self.b):
            self.assertEqual(instances.current(rec.path), batch.INSTANCE)
            folder = instances.folder(rec.path, batch.INSTANCE)
            self.assertEqual(library.chosen(folder), ["card"])
            self.assertTrue(results.exists(
                rec.path, instances.results_folder(rec.path, batch.INSTANCE)))
        text = batch.report([first, second])
        self.assertIn("2 of 2 recordings tracked", text)
        self.assertIn("c: card in view", text)

    def test_work_done_by_hand_is_left_as_it_is(self):
        """Catches a batch writing over a recording's own items, its
        choice of saved items or its results (the first tracking
        instance's), and a second batch failing because the Batch
        instance is already there."""
        own = os.path.join(self.c.path, pipeline.ITEMS_NAME)
        items.save(own, [items.View("mine", 20, synthetic.true_quad(
            "card", self.at["c"][1]))])
        self.addCleanup(os.remove, own)
        library.choose(self.c.path, [])
        by_hand = pipeline.run(self.c.path, library_folder=self.lib,
                               fixation_folder=self.lib)
        self.addCleanup(shutil.rmtree, by_hand.out_dir, ignore_errors=True)
        self.assertEqual(by_hand.names, ["mine"])
        for _ in range(2):
            outcome, = self._run([self.c.path])
            self.assertEqual(outcome.problem, "")
            self.assertEqual(outcome.result.names, ["card"])
        self.assertEqual([v.name for v in items.load(own)], ["mine"])
        self.assertEqual(library.chosen(self.c.path), [])
        self.assertEqual(results.load(self.c.path).names, ["mine"])
        self.assertEqual(instances.names(self.c.path),
                         [instances.FIRST, batch.INSTANCE])

    def test_an_angle_changed_in_one_recording_stays_in_that_recording(self):
        """Asked for: "any angles that are modified in a specific video will
        only apply to a reprocessing of that specific video". Catches a
        view added in one recording's Batch instance being lost at the
        next batch, or turning up in another recording's."""
        self._run([self.c.path, self.b.path])
        added = items.View("card", 5, synthetic.true_quad(
            "card", self.at["c"][0]))                  # 72 degrees, in C
        items.save(instances.items_path(self.c.path, batch.INSTANCE), [added])
        first, second = self._run([self.c.path, self.b.path])
        self.assertIsNotNone(first.result.locations[5]["card"])
        self.assertEqual(len(items.load(instances.items_path(
            self.c.path, batch.INSTANCE))), 1)
        self.assertFalse(os.path.exists(instances.items_path(
            self.b.path, batch.INSTANCE)))
        self.assertEqual(library.rows(self.lib)[0][1], 1)   # not saved

    def test_one_recording_failing_does_not_stop_the_rest(self):
        """Catches a damaged recording ending the batch with the ones
        after it untracked, its reason being lost, and a batch with no
        saved item or no recording starting anyway (it would go off to
        find items of its own in every video)."""
        gone = os.path.join(self.tmp, "not a recording")
        bad, good = self._run([gone, self.c.path])
        self.assertIsNone(bad.result)
        self.assertTrue(bad.problem)
        self.assertEqual(good.problem, "")
        text = batch.report([bad, good])
        self.assertIn("1 of 2 recordings tracked", text)
        self.assertIn("not a recording: NOT tracked.", text)
        self.assertIn(bad.problem, text)
        with self.assertRaises(batch.BatchError):
            self._run([self.c.path], names=())
        with self.assertRaises(batch.BatchError):
            self._run([])
        self.assertEqual(instances.names(self.b.path), [instances.FIRST])
        # The same recording chosen twice is tracked once.
        calls = []
        self._run([self.c.path, self.c.path], video=True, every=3,
                  track=lambda path, *a, **k: calls.append(
                      (path, k["video"], k["every"])))
        self.assertEqual(calls, [(self.c.path, True, 3)])


class TestTheBoxAndTheWindow(_Batched):
    def setUp(self):
        super().setUp()
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display available for tkinter")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        saved_path = settings.PATH
        settings.PATH = os.path.join(self.tmp, "settings.json")
        self.addCleanup(lambda: setattr(settings, "PATH", saved_path))
        self.shown = []                    # these would come up on screen
        for box in ("showerror", "showinfo", "showwarning"):
            real = getattr(window.messagebox, box)
            setattr(window.messagebox, box,
                    lambda *a, **k: self.shown.append(a))
            self.addCleanup(setattr, window.messagebox, box, real)
        # A home whose Recordings holds copies of videos C and B.
        self.home = os.path.join(self.tmp, f"home_{self.id()}")
        for name, rec in (("first", self.c), ("second", self.b)):
            shutil.copytree(rec.path, os.path.join(
                self.home, "Recordings", name))
        self.addCleanup(shutil.rmtree, self.home, ignore_errors=True)

    def test_the_box_hands_on_what_was_chosen(self):
        """Catches the box running with nothing chosen, handing on a
        recording or an item that was not picked, and losing the tick
        for the annotated videos."""
        ran = []
        box = batch_window.BatchBox(
            self.root, lambda *a: ran.append(a), self.home, self.lib)
        box.win.withdraw()
        self.addCleanup(lambda: box.win.winfo_exists() and box.win.destroy())
        self.assertEqual(len(box.recordings.get_children()), 2)
        self.assertEqual(box.saved.get_children(), ("card",))
        self.assertFalse(box.run())
        self.assertEqual(ran, [])
        self.assertIn("at least one", box.said_var.get())
        key = next(k for k, p in box.paths.items() if p.endswith("second"))
        box.recordings.selection_set(key)
        self.assertFalse(box.run())                   # no item yet
        box.saved.selection_set("card")
        box.video_var.set(True)
        self.assertTrue(box.run())
        self.assertEqual(ran, [([box.paths[key]], ["card"], True)])
        self.assertFalse(box.win.winfo_exists())

    def test_the_window_runs_a_batch_and_takes_up_what_it_made(self):
        """Catches Batch starting while something else runs, the line
        not saying which recording is going, the report not shown, and
        the recording that is open still showing its old instance (and
        no results) after a batch that tracked it."""
        w = window.Window(self.root, restore=False)
        w.library_folder, w.fixation_folder = self.lib, self.lib
        w.files_home = self.home
        paths = [os.path.join(self.home, "Recordings", n)
                 for n in ("first", "second")]
        self.assertTrue(w.open_recording(paths[0]))
        self.assertEqual(str(w.view_button.cget("state")), "disabled")
        started = []
        w._start = lambda status, work, *args: started.append((status, args))
        w._busy = True
        self.assertIsNone(w.show_batch())
        w.run_batch(paths, ["card"])
        self.assertEqual(started, [])
        w._busy = False
        box = w.show_batch()
        box.win.withdraw()
        self.addCleanup(lambda: box.win.winfo_exists() and box.win.destroy())
        self.assertEqual(len(box.recordings.get_children()), 2)
        w.every_var.set(pipeline.search_text(3))   # the "Search" box
        w.run_batch(paths, ["card"])
        self.assertEqual(started[-1], ("Batch: recording 1 of 2…",
                                       (paths, ["card"], False, 3)))
        w._batch_work(paths, ["card"], False)          # as the thread would
        sent = list(w._messages.queue)
        self.assertEqual(sent[-1][0], "batch_done")
        self.assertEqual({m[1] for m in sent if m[0] == "batch"}, {0, 1})
        w._busy, w._pace = True, window.stepwise.Pace(0.0)
        w.clock = lambda: 1.0
        w.handle(("batch", 1, 2, 0, 30))
        self.assertEqual(w.status_var.get(), "Batch: recording 2 of 2…  0%")
        said = []
        w._show_summary = said.append
        w.batch_button.configure(state="disabled")     # as a run leaves it
        w.handle(sent[-1])
        self.assertFalse(w._busy)
        self.assertEqual(str(w.batch_button.cget("state")), "normal")
        self.assertIn("2 of 2 recordings tracked", said[0])
        self.assertEqual(w.instance, batch.INSTANCE)
        self.assertEqual(str(w.view_button.cget("state")), "normal")
        self.assertEqual(library.chosen(w.work_folder()), ["card"])
        # Any run locks the Batch button until it ends.
        window.Window._start(w, "Tracking…", lambda: None)
        self.assertEqual(str(w.batch_button.cget("state")), "disabled")
        w.handle(("failed", ValueError("stopped")))
        self.assertEqual(str(w.batch_button.cget("state")), "normal")


if __name__ == "__main__":
    unittest.main()
