"""Tracking instances: several separate goes at one recording
(gaze_items/instances.py), and their wiring in the main window, the run,
the saved-items choice and the catalog. Windows are withdrawn and never
shown; the box that asks for a new instance's name is stood in for."""

import os
import shutil
import tempfile
import unittest

from gaze_items import (catalog, instances, items, library, pipeline, results,
                        settings, window)
from tests import synthetic
from tests.test_catalog import age
from tests.test_editing import _Windowed
from tests.test_viewer import _Tracked, press


class TestOnDisk(unittest.TestCase):
    def setUp(self):
        self.rec = tempfile.mkdtemp(prefix="gaze_items_inst_")
        self.addCleanup(shutil.rmtree, self.rec, ignore_errors=True)

    def test_the_first_instance_is_where_the_files_always_were(self):
        """Catches a recording tracked before there were instances
        showing as empty (its items and results looked for somewhere
        new), and merely opening a recording leaving a folder in it."""
        self.assertEqual(instances.names(self.rec), [instances.FIRST])
        self.assertEqual(instances.current(self.rec), instances.FIRST)
        self.assertEqual(instances.folder(self.rec, instances.FIRST), self.rec)
        self.assertEqual(instances.items_path(self.rec, instances.FIRST),
                         os.path.join(self.rec, pipeline.ITEMS_NAME))
        self.assertEqual(instances.results_folder(self.rec, instances.FIRST),
                         os.path.join(self.rec, results.OUTPUT_NAME))
        instances.choose(self.rec, instances.FIRST)
        self.assertEqual(os.listdir(self.rec), [])
        self.assertFalse(instances.tracked(self.rec))

    def test_new_instances_are_empty_and_listed_in_the_order_made(self):
        """Catches a new instance sharing the first one's folder (so
        "new" would wipe nothing and change everything), the list sorted
        by name rather than in the order made, a folder added by hand
        not listed, a stray file listed, a suggested name already in
        use, and a damaged list hiding the instances."""
        self.assertEqual(instances.next_name(self.rec), "Tracking 2")
        # Made in an order that sorting by name would turn round.
        self.assertEqual(instances.create(self.rec, "apple"), "apple")
        self.assertEqual(instances.create(self.rec, "  Zebra   run "),
                         "Zebra run")
        home = os.path.join(self.rec, instances.FOLDER_NAME)
        os.makedirs(os.path.join(home, "by hand"))
        with open(os.path.join(home, "notes.txt"), "w", encoding="utf-8"):
            pass
        self.assertEqual(instances.names(self.rec),
                         [instances.FIRST, "apple", "Zebra run", "by hand"])
        folder = instances.folder(self.rec, "apple")
        self.assertEqual(folder, os.path.join(home, "apple"))
        self.assertEqual(os.listdir(folder), [])
        self.assertEqual(instances.items_path(self.rec, "apple"),
                         os.path.join(folder, pipeline.ITEMS_NAME))
        self.assertEqual(instances.next_name(self.rec), "Tracking 5")
        instances.create(self.rec, "tracking 5")
        self.assertEqual(instances.next_name(self.rec), "Tracking 6")
        with open(os.path.join(home, instances.INDEX_NAME), "w",
                  encoding="utf-8") as f:
            f.write("not json")
        self.assertEqual(instances.names(self.rec),
                         [instances.FIRST, "Zebra run", "apple", "by hand",
                          "tracking 5"])
        other = tempfile.mkdtemp(prefix="gaze_items_inst_")
        self.addCleanup(shutil.rmtree, other, ignore_errors=True)
        instances.create(other, "Tracking 3")    # the next by count: taken
        self.assertEqual(instances.next_name(other), "Tracking 4")

    def test_a_name_that_cannot_be_a_folder_or_is_taken_is_refused(self):
        """Catches a name with a slash making a folder somewhere else,
        two instances that differ only in capitals (one folder on a Mac
        or Windows disk), a second "Tracking 1", and a refused name
        leaving a folder behind."""
        instances.create(self.rec, "Second")
        for bad in ("", "   ", "a/b", "..", "../x", ".hidden", "ends.",
                    "a\\b", "x" * 61, "second", "SECOND", "tracking 1",
                    None):
            with self.subTest(bad):
                with self.assertRaises(instances.InstanceError):
                    instances.create(self.rec, bad)
        self.assertEqual(instances.names(self.rec),
                         [instances.FIRST, "Second"])
        self.assertEqual(
            sorted(os.listdir(os.path.join(self.rec, instances.FOLDER_NAME))),
            ["Second", instances.INDEX_NAME])

    def test_the_instance_last_worked_on_is_remembered(self):
        """Catches the window reopening on the first instance every
        time, making a new one changing which is being worked on behind
        the window's back, and a remembered instance that has since been
        deleted being "opened"."""
        instances.create(self.rec, "A")
        self.assertEqual(instances.current(self.rec), instances.FIRST)
        instances.choose(self.rec, "A")
        instances.create(self.rec, "B")
        self.assertEqual(instances.current(self.rec), "A")
        instances.choose(self.rec, instances.FIRST)
        self.assertEqual(instances.current(self.rec), instances.FIRST)
        instances.choose(self.rec, "B")
        with self.assertRaises(instances.InstanceError):
            instances.choose(self.rec, "nope")
        self.assertEqual(instances.current(self.rec), "B")
        shutil.rmtree(instances.folder(self.rec, "B"))
        self.assertEqual(instances.current(self.rec), instances.FIRST)
        self.assertEqual(instances.names(self.rec), [instances.FIRST, "A"])


class TestARunInAnInstance(_Tracked):
    def test_it_reads_and_writes_only_its_own(self):
        """Catches a run in a new instance tracking the first one's
        items, or writing over the first one's results (the reason for
        instances is to keep them)."""
        self.addCleanup(shutil.rmtree, os.path.join(
            self.folder, instances.FOLDER_NAME), ignore_errors=True)
        name = instances.create(self.folder, "Card only")
        card = items.load(self.items_path)[0]
        items.save(instances.items_path(self.folder, name), [card])
        first = os.path.join(self.folder, results.OUTPUT_NAME, "looks.csv")
        with open(first, encoding="utf-8") as f:
            before = f.read()
        self.assertFalse(results.exists(
            self.folder, instances.results_folder(self.folder, name)))
        run = pipeline.run(self.folder,
                           work_folder=instances.folder(self.folder, name))
        self.assertEqual(run.out_dir,
                         instances.results_folder(self.folder, name))
        self.assertEqual(run.names, ["card"])
        self.assertEqual(results.load(self.folder, run.out_dir).names,
                         ["card"])
        with open(first, encoding="utf-8") as f:
            self.assertEqual(f.read(), before)
        self.assertEqual(results.load(self.folder).names,
                         ["card", "blank", "note"])
        self.assertTrue(instances.tracked(self.folder))


class TestInTheCatalog(unittest.TestCase):
    def test_instances_come_along_and_count_as_tracked(self):
        """Catches a dropped folder's later instances being left inside
        "neon", where the program no longer looks, and a recording whose
        only results are a later instance's being listed as not
        tracked."""
        home = tempfile.mkdtemp(prefix="gaze_items_inst_home_")
        self.addCleanup(shutil.rmtree, home, ignore_errors=True)
        catalog.prepare(home)
        import numpy as np
        desk = synthetic.desk()
        frames = [synthetic.frame_of(desk, synthetic.view_of(shift=(n * 3, 0)))
                  for n in range(6)]
        folder = synthetic.write_recording(
            os.path.join(catalog.inbox(home), "dropped"), frames,
            np.full((40, 2), 400.0))
        synthetic.write_info(folder)
        name = instances.create(folder, "Second")
        self.assertFalse(instances.tracked(folder))
        os.makedirs(instances.results_folder(folder, name))
        age(folder)
        entry, = catalog.scan(home).brought_in
        self.assertEqual(instances.names(entry.path),
                         [instances.FIRST, "Second"])
        self.assertTrue(os.path.isdir(
            instances.results_folder(entry.path, "Second")))
        self.assertTrue(entry.tracked)


class TestInTheMainWindow(_Windowed):
    def setUp(self):
        super().setUp()
        self.addCleanup(shutil.rmtree, os.path.join(
            self.folder, instances.FOLDER_NAME), ignore_errors=True)
        self.shown = []
        saved = window.messagebox.showerror
        window.messagebox.showerror = lambda *a, **k: self.shown.append(a)
        self.addCleanup(lambda: setattr(window.messagebox, "showerror", saved))

    def _named(self, w, answer):
        self.suggested = []
        w.ask_instance_name = lambda suggested: (
            self.suggested.append(suggested), answer)[1]

    def _first_items(self):
        return len(items.load(os.path.join(self.folder, window.ITEMS_NAME)))

    def test_a_new_instance_starts_empty_and_the_other_is_kept(self):
        """Asked for: "click new tracking instance. and it resets all the
        angles and stuff". Catches the new instance starting with the
        old items, the old items or results being wiped, work in the new
        one being saved into the old one's file, Undo reaching back into
        the instance left, results offered that are another instance's,
        and a cancelled or refused name making or changing anything."""
        w = self._window()
        self.assertEqual(w.instance, instances.FIRST)
        self.assertEqual(w.instance_box.cget("values"), (instances.FIRST,))
        self.assertEqual(str(w.view_button.cget("state")), "normal")

        self._named(w, None)                     # the name box cancelled
        self.assertIsNone(w.new_instance())
        self._named(w, "bad/name")
        self.assertIsNone(w.new_instance())
        self.assertEqual(len(self.shown), 1)
        self.assertEqual((w.instance, len(w.marking.views)),
                         (instances.FIRST, 3))
        self.assertEqual(instances.names(self.folder), [instances.FIRST])

        self._named(w, "Second try")
        self.assertEqual(w.new_instance(), "Second try")
        self.assertEqual(self.suggested, ["Tracking 2"])
        self.assertEqual(w.instance, "Second try")
        self.assertEqual(w.instance_var.get(), "Second try")
        self.assertEqual(w.instance_box.cget("values"),
                         (instances.FIRST, "Second try"))
        self.assertEqual((w.marking.views, w.listbox.size()), ([], 0))
        self.assertEqual(str(w.view_button.cget("state")), "disabled")
        self.assertEqual(str(w.open_button.cget("state")), "disabled")
        self.assertEqual(self._first_items(), 3)
        self.assertTrue(results.exists(self.folder))
        self.assertFalse(w.undo())               # nothing of the old one's

        self.assertTrue(w.add_item("pen", (500, 300), (600, 380)))
        mine = instances.items_path(self.folder, "Second try")
        self.assertEqual([v.name for v in items.load(mine)], ["pen"])
        self.assertEqual(self._first_items(), 3)

        self.assertTrue(w.use_instance(instances.FIRST))
        self.assertEqual([v.name for v in w.marking.views],
                         ["card", "blank", "note"])
        self.assertEqual(w.listbox.size(), 3)
        self.assertEqual(str(w.view_button.cget("state")), "normal")
        self.assertFalse(w.undo())               # the pen is not this one's
        self.assertEqual([v.name for v in items.load(mine)], ["pen"])

    def test_the_box_picks_an_instance_and_it_is_reopened_on(self):
        """Asked for: "a drop down to select which of the versions to be
        working on". Catches the drop-down showing one instance while
        another is worked on, a pick not loading that instance, and the
        window reopening on the first instance whatever was left open."""
        w = self._window()
        w.add_instance("Second")
        w.add_item("pen", (500, 300), (600, 380))
        w.instance_var.set(instances.FIRST)
        press(w.instance_box, "<<ComboboxSelected>>")
        self.assertEqual((w.instance, len(w.marking.views)),
                         (instances.FIRST, 3))
        w.instance_var.set("Second")
        press(w.instance_box, "<<ComboboxSelected>>")
        self.assertEqual((w.instance, [v.name for v in w.marking.views]),
                         ("Second", ["pen"]))
        w.instance_var.set("no such")
        press(w.instance_box, "<<ComboboxSelected>>")
        self.assertEqual((w.instance, w.instance_var.get()),
                         ("Second", "Second"))

        again = window.Window(self.root, restore=False)
        again.open_recording(self.folder)
        self.assertEqual((again.instance, again.instance_var.get()),
                         ("Second", "Second"))
        self.assertEqual([v.name for v in again.marking.views], ["pen"])

    def test_tracking_and_viewing_are_the_instance_s_own(self):
        """Catches Track in a new instance writing over the first one's
        results or following its items, View results showing another
        instance's run, the viewer's corrections going into the wrong
        items file, and a viewer left open on the instance just left."""
        w = self._window()
        card = w.marking.views[0]
        w.add_instance("Card only")
        w.marking.views.append(card)
        w._keep()
        started = []
        w._start = lambda status, work, *args: started.append((work, args))
        w.track()
        work, args = started[0]
        self.assertEqual(args[1], instances.items_path(self.folder,
                                                       "Card only"))
        self.assertEqual(args[3], instances.folder(self.folder, "Card only"))
        w._busy = True
        work(args[0], args[1], False, args[3])   # the run itself, no thread
        w.summary_window = None
        w._show_summary = lambda text: None
        w.handle(w._messages.queue[-1])
        self.assertEqual(w.results_dir,
                         instances.results_folder(self.folder, "Card only"))
        self.assertEqual(str(w.view_button.cget("state")), "normal")
        self.assertEqual(results.load(self.folder).names,
                         ["card", "blank", "note"])

        opened = w.view_results()
        opened.win.withdraw()
        self.assertEqual(opened.results.names, ["card"])
        self.assertEqual(opened.items_path, w.items_path())
        self.assertIn("Card only", opened.win.title())
        self.assertTrue(w.use_instance(instances.FIRST))
        self.assertFalse(opened.win.winfo_exists())
        first = w.view_results()
        first.win.withdraw()
        self.addCleanup(lambda: first.win.winfo_exists() and first.close())
        self.assertEqual(first.results.names, ["card", "blank", "note"])
        self.assertIn(instances.FIRST, first.win.title())

    def test_saved_items_are_chosen_per_instance(self):
        """Catches a new instance still looking for the saved items the
        old one chose (not a fresh start), and a choice made in one
        showing up in the other."""
        w = self._window()
        w.use_saved(["card"])
        self.addCleanup(library.choose, self.folder, [])
        w.add_instance("Second")
        self.assertEqual(w.saved_var.get(), "")
        self.assertEqual(library.chosen(w.work_folder()), [])
        w.use_saved(["mug"])
        self.assertEqual(library.chosen(self.folder), ["card"])
        self.assertEqual(library.chosen(w.work_folder()), ["mug"])
        w.use_instance(instances.FIRST)
        self.assertIn("card", w.saved_var.get())
        self.assertNotIn("mug", w.saved_var.get())

    def test_no_change_of_instance_while_busy_or_in_screen_mode(self):
        """Catches the instance being changed under a run (its results
        would be credited to the instance switched to), and screen mode,
        which has one set of results, offering instances."""
        w = self._window()
        w.add_instance("Second")
        w.use_instance(instances.FIRST)
        self._named(w, "Third")
        w._busy = True
        w._show_instances()
        self.assertEqual(str(w.instance_box.cget("state")), "disabled")
        self.assertEqual(str(w.new_instance_button.cget("state")), "disabled")
        self.assertFalse(w.use_instance("Second"))
        self.assertIsNone(w.new_instance())
        self.assertIsNone(w.add_instance("Third"))
        self.assertEqual((w.instance, self.suggested), (instances.FIRST, []))
        w._busy = False
        w._show_instances()
        self.assertEqual(str(w.instance_box.cget("state")), "readonly")
        self.assertEqual(str(w.new_instance_button.cget("state")), "normal")

        w.mode.set(settings.MODE_SCREEN)
        w._mode_changed()
        self.assertEqual(str(w.instance_box.cget("state")), "disabled")
        self.assertFalse(w.use_instance("Second"))
        self.assertIsNone(w.new_instance())
        self.assertEqual(instances.names(self.folder),
                         [instances.FIRST, "Second"])


if __name__ == "__main__":
    unittest.main()
