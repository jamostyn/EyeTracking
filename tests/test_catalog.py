"""The Inbox and Recordings (gaze_items/catalog.py), and a recording
kept in the tidy layout, phone files in "neon" (gaze_items/recording.py).
Everything happens in temporary folders."""

import json
import os
import shutil
import tempfile
import time
import unittest

import numpy as np

from gaze_items import (catalog, eyes, items, pipeline, recording, results,
                        settings)
from tests import synthetic


def age(folder, seconds=60.0) -> None:
    """Make a folder and all in it look last changed `seconds` ago (a
    folder just changed is taken to be still copying)."""
    then = time.time() - seconds
    for root, _dirs, files in os.walk(folder):
        for name in files:
            os.utime(os.path.join(root, name), (then, then))
        os.utime(root, (then, then))


class TestCatalog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="gaze_items_catalog_")
        desk = synthetic.desk()
        frames = [synthetic.frame_of(desk, synthetic.view_of(shift=(n * 3, 0)))
                  for n in range(12)]
        card = synthetic.true_quad("card", synthetic.view_of()).mean(axis=0)
        cls.source = synthetic.write_recording(
            os.path.join(cls.tmp, "source"), frames,
            np.tile(card, (80, 1)))
        cls.phone_files = sorted(os.listdir(cls.source))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.home = tempfile.mkdtemp(prefix="home_", dir=self.tmp)
        catalog.prepare(self.home)

    def drop(self, *where, recording_id="abcdef12-3456-made-up", wearer="Ada",
             start_ns=synthetic.START_NS, info=True, old=True) -> str:
        """Put a copy of the recording in the Inbox as the phone would
        leave it; `where`: the folder's name, after any folders it is
        inside."""
        folder = os.path.join(catalog.inbox(self.home), *where)
        shutil.copytree(self.source, folder)
        if info:
            synthetic.write_info(folder, recording_id, start_ns, 0.4, wearer)
        if old:
            age(os.path.join(catalog.inbox(self.home), where[0]))
        return folder

    def test_a_dropped_folder_becomes_a_tidy_one(self):
        """Catches the phone's files altered or left behind, work done
        earlier in the dropped folder (items, results) hidden inside
        "neon" where the program no longer looks, the card not written,
        and the tidy folder not opening as a recording."""
        folder = self.drop("export (3) from phone")
        items.save(os.path.join(folder, pipeline.ITEMS_NAME), [items.View(
            "card", 0, synthetic.true_quad("card", synthetic.view_of()))])
        os.makedirs(os.path.join(folder, results.OUTPUT_NAME))
        with open(os.path.join(folder, results.OUTPUT_NAME, "kept.txt"),
                  "w", encoding="utf-8") as f:
            f.write("earlier results")
        age(folder)
        result = catalog.scan(self.home)
        self.assertEqual(result.left, [])
        entry, = result.brought_in
        began = time.strftime("%Y-%m-%d_%H-%M-%S",
                              time.localtime(synthetic.START_NS / 1e9))
        self.assertEqual(entry.name, f"{began}_Ada_abcdef12")
        self.assertEqual(os.path.dirname(entry.path),
                         catalog.recordings(self.home))
        self.assertFalse(os.path.exists(folder))
        neon = os.path.join(entry.path, recording.RAW_FOLDER)
        self.assertEqual(sorted(os.listdir(neon)),
                         sorted(self.phone_files + ["info.json", "wearer.json"]))
        for name in self.phone_files:
            with self.subTest(name):
                self.assertEqual(
                    os.path.getsize(os.path.join(neon, name)),
                    os.path.getsize(os.path.join(self.source, name)))
        self.assertEqual(
            sorted(os.listdir(entry.path)),
            sorted([recording.RAW_FOLDER, catalog.CARD_NAME,
                    pipeline.ITEMS_NAME, results.OUTPUT_NAME]))
        with open(os.path.join(entry.path, results.OUTPUT_NAME, "kept.txt"),
                  encoding="utf-8") as f:
            self.assertEqual(f.read(), "earlier results")
        with open(os.path.join(entry.path, catalog.CARD_NAME),
                  encoding="utf-8") as f:
            card = json.load(f)
        self.assertEqual(card["recording_id"], "abcdef12-3456-made-up")
        self.assertEqual(card["wearer"], "Ada")
        self.assertEqual(card["start_time_ns"], synthetic.START_NS)
        self.assertEqual(card["dropped_as"], "export (3) from phone")
        self.assertEqual((entry.recording_id, entry.wearer, entry.start_ns,
                          entry.tracked),
                         ("abcdef12-3456-made-up", "Ada", synthetic.START_NS,
                          True))
        self.assertAlmostEqual(entry.seconds, 0.4)
        self.assertEqual(catalog.entries(self.home), [entry])
        rec = recording.load(entry.path)
        self.assertEqual(rec.path, entry.path)
        self.assertEqual(rec.data_path, neon)
        self.assertEqual(len(rec.frame_times), 12)
        self.assertEqual(rec.recording_id, "abcdef12-3456-made-up")

    def test_every_file_the_program_keeps_comes_out_beside_neon(self):
        """A recording worked on where it lay, then dropped in the
        Inbox. Catches a file the program keeps in a recording folder
        (the "not here" stretches, the run history, the step being
        worked on) being filed inside "neon", where it is not looked
        for: that work would seem lost."""
        from gaze_items import absent, runs, stepwise
        kept = (absent.FILE_NAME, runs.FILE_NAME, stepwise.FILE_NAME)
        folder = self.drop("worked on before")
        for name in kept:
            with open(os.path.join(folder, name), "w", encoding="utf-8") as f:
                f.write("{}")
        age(folder)
        entry, = catalog.scan(self.home).brought_in
        for name in kept:
            with self.subTest(name):
                self.assertTrue(os.path.exists(os.path.join(entry.path, name)))
                self.assertFalse(os.path.exists(os.path.join(
                    entry.path, recording.RAW_FOLDER, name)))

    def test_tracking_writes_beside_the_phone_files_not_among_them(self):
        """Catches results, or anything else the program writes, landing
        in "neon", and the eye files and the glasses' fixations not
        being found there."""
        folder = self.drop("rec")
        synthetic.write_eyes(folder, seconds=0.3)
        synthetic.write_fixations(folder, [(0.05, 0.2)])
        age(folder)
        entry, = catalog.scan(self.home).brought_in
        self.assertFalse(entry.tracked)
        neon = os.path.join(entry.path, recording.RAW_FOLDER)
        before = sorted(os.listdir(neon))
        items_path = os.path.join(entry.path, pipeline.ITEMS_NAME)
        items.save(items_path, [items.View(
            "card", 0, synthetic.true_quad("card", synthetic.view_of()))])
        empty = os.path.join(self.home, "none")
        pipeline.run(entry.path, library_folder=empty, fixation_folder=empty)
        self.assertEqual(sorted(os.listdir(neon)), before)
        self.assertTrue(results.exists(entry.path))
        self.assertTrue(os.path.isdir(os.path.join(entry.path,
                                                   results.OUTPUT_NAME)))
        self.assertTrue(catalog.entries(self.home)[0].tracked)
        loaded = results.load(entry.path)
        self.assertEqual(loaded.looked[5], "card")
        fixation, = recording.fixations(loaded.rec)
        self.assertAlmostEqual(fixation.end, 0.2, places=6)
        found = eyes.Eyes(loaded.rec)
        self.addCleanup(found.close)
        self.assertTrue(found.can_overlay)
        self.assertEqual(
            synthetic.eye_picture_number(found.picture(0.1001)), 20)

    def test_nothing_is_brought_in_twice_or_overwritten(self):
        """Catches a second scan moving things again, the same recording
        dropped again replacing or doubling the first, and two different
        recordings that would get one name overwriting each other."""
        self.drop("first")
        first, = catalog.scan(self.home).brought_in
        again = catalog.scan(self.home)
        self.assertEqual((again.brought_in, again.left), ([], []))
        self.assertEqual(catalog.report(again), "Nothing new in the Inbox.")
        copy = self.drop("the same again")
        result = catalog.scan(self.home)
        self.assertEqual(result.brought_in, [])
        (left, why), = result.left
        self.assertEqual(left, copy)
        self.assertIn("already in Recordings as " + first.name, why)
        self.assertEqual(sorted(os.listdir(copy)),
                         sorted(self.phone_files + ["info.json", "wearer.json"]))
        self.assertEqual(catalog.entries(self.home), [first])
        said = catalog.report(result)
        self.assertIn("Left in the Inbox: the same again", said)
        shutil.rmtree(copy)
        # No info from the phone: named as dropped; a second of that name
        # stays where it is.
        self.drop("one", "bare", info=False)
        other = self.drop("two", "bare", info=False)
        with open(os.path.join(other, "mark.txt"), "w") as f:
            f.write("the second")
        age(os.path.join(catalog.inbox(self.home), "two"))
        result = catalog.scan(self.home)
        self.assertEqual([e.name for e in result.brought_in], ["bare"])
        self.assertEqual([left for left, _why in result.left], [other])
        self.assertIn("already has a folder called bare", result.left[0][1])
        self.assertTrue(os.path.exists(os.path.join(other, "mark.txt")))
        self.assertFalse(os.path.exists(os.path.join(
            result.brought_in[0].path, recording.RAW_FOLDER, "mark.txt")))

    def test_a_folder_still_copying_or_not_whole_is_left(self):
        """Catches half a recording being moved while the copy from the
        phone is still running, and a folder missing its gaze being
        brought in as a recording."""
        fresh = self.drop("fresh", old=False)
        result = catalog.scan(self.home)
        self.assertEqual(result.brought_in, [])
        self.assertIn("still be copying", result.left[0][1])
        self.assertTrue(os.path.isdir(fresh))
        # One file newer than the rest is enough.
        age(fresh)
        os.utime(os.path.join(fresh, "gaze ps1.raw"), None)
        self.assertEqual(catalog.scan(self.home).brought_in, [])
        later = catalog.scan(self.home, now=time.time() + 60)
        self.assertEqual(len(later.brought_in), 1)
        part = self.drop("part", recording_id="another-id")
        os.remove(os.path.join(part, "gaze ps1.raw"))
        age(part)
        result = catalog.scan(self.home)
        self.assertEqual(result.brought_in, [])
        self.assertIn("not a whole recording", result.left[0][1])
        self.assertTrue(os.path.isdir(part))
        self.assertEqual(len(catalog.entries(self.home)), 1)

    def test_folders_inside_folders_are_looked_through(self):
        """Catches a batch dropped as one folder of recordings being
        missed, and the list not being newest first."""
        day = 86_400_000_000_000
        self.drop("batch", "monday", "a", recording_id="aaaaaaaa-1",
                  wearer="Ada")
        self.drop("batch", "b", recording_id="bbbbbbbb-2", wearer="Dr. B/C",
                  start_ns=synthetic.START_NS + day)
        self.drop("c", recording_id="cccccccc-3", wearer=None,
                  start_ns=synthetic.START_NS - day)
        result = catalog.scan(self.home)
        self.assertEqual(result.left, [])
        self.assertEqual(sorted(e.recording_id for e in result.brought_in),
                         ["aaaaaaaa-1", "bbbbbbbb-2", "cccccccc-3"])
        listed = catalog.entries(self.home)
        self.assertEqual([e.recording_id for e in listed],
                         ["bbbbbbbb-2", "aaaaaaaa-1", "cccccccc-3"])
        self.assertTrue(listed[0].name.endswith("_Dr-B-C_bbbbbbbb"))
        self.assertEqual(listed[2].wearer, "")
        self.assertTrue(listed[2].name.endswith("_cccccccc"))
        self.assertIn("3 recordings brought in", catalog.report(result))
        self.assertEqual(catalog.found_in_inbox(self.home), [])

    def test_older_layouts_are_listed_and_can_be_converted(self):
        """Catches a recording folder put in Recordings by hand (no
        "neon", no card) vanishing from the list or not opening, and a
        tidy folder dropped back in the Inbox being nested a level
        deeper."""
        flat = os.path.join(catalog.recordings(self.home), "by hand")
        shutil.copytree(self.source, flat)
        entry, = catalog.entries(self.home)
        self.assertEqual((entry.name, entry.recording_id, entry.start_ns),
                         ("by hand", "", None))
        self.assertEqual(recording.load(flat).data_path, flat)
        # Dropped in the Inbox, it is converted.
        shutil.move(flat, os.path.join(catalog.inbox(self.home), "by hand"))
        age(os.path.join(catalog.inbox(self.home), "by hand"))
        tidy, = catalog.scan(self.home).brought_in
        self.assertEqual(recording.load(tidy.path).data_path,
                         os.path.join(tidy.path, recording.RAW_FOLDER))
        # A tidy folder dropped in the Inbox is moved as it is.
        back = os.path.join(catalog.inbox(self.home), "came back")
        shutil.move(tidy.path, back)
        with open(os.path.join(back, pipeline.ITEMS_NAME), "w") as f:
            f.write("[]")
        age(back)
        again, = catalog.scan(self.home).brought_in
        self.assertEqual(
            sorted(os.listdir(again.path)),
            sorted([recording.RAW_FOLDER, catalog.CARD_NAME,
                    pipeline.ITEMS_NAME]))
        self.assertEqual(
            sorted(os.listdir(os.path.join(again.path, recording.RAW_FOLDER))),
            self.phone_files)

    def test_where_the_folders_are(self):
        """Catches the built app keeping recordings inside itself (lost
        on update) and the folders not being made on first use."""
        self.assertEqual(settings.files_home(frozen=False, env={}), settings.PROJECT)
        self.assertEqual(
            settings.files_home(frozen=True, home=os.path.join("x", "me"), env={}),
            os.path.join("x", "me", "Documents", settings.APP_NAME))
        new = os.path.join(self.home, "elsewhere")
        self.assertEqual(catalog.entries(new), [])
        result = catalog.scan(new)
        self.assertEqual((result.brought_in, result.left), ([], []))
        self.assertTrue(os.path.isdir(catalog.inbox(new)))
        self.assertTrue(os.path.isdir(catalog.recordings(new)))
        blocked = os.path.join(self.home, "a file")
        with open(blocked, "w") as f:
            f.write("in the way")
        with self.assertRaises(catalog.CatalogError):
            catalog.scan(blocked)

    def test_folder_names(self):
        """Catches a name that some system cannot make a folder of, and
        parts the phone did not give leaving stray separators."""
        self.assertEqual(catalog.folder_name({}, "My rec (2)"), "My-rec-2")
        self.assertEqual(catalog.folder_name({}, "///"), "recording")
        self.assertEqual(
            catalog.folder_name({"recording_id": "dd0c658f-aaaa",
                                 "wearer_name": "  "}, "x"), "dd0c658f")
        self.assertEqual(
            catalog.folder_name({"wearer_name": "José: P.",
                                 "start_time": "not a number"}, "x"),
            "Jos-P")


if __name__ == "__main__":
    unittest.main()
