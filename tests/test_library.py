"""Saved items (gaze_items/library.py): an item kept for other
recordings, angles from several videos combined, and a recording told
which saved items to look for. Windows are withdrawn and never shown."""

import os
import shutil
import tempfile
import unittest

import numpy as np

from gaze_items import (angles, instances, items, library, library_window,
                        pipeline, recording, settings, tracker, window)
from tests import synthetic


class _Videos(unittest.TestCase):
    """Three made-up recordings of the same desk:
      A  the desk straight on (the card is marked there)
      B  the desk from 50 and 65 degrees round (the card marked on both)
      C  a new video: from 72 degrees, then straight on but shifted.
    Gaze in C is on the card throughout."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="gaze_items_library_")
        cls.desk = synthetic.desk()

        def video(name, transforms, gaze_on=None, frames_each=1):
            frames = [synthetic.frame_of(cls.desk, t) for t in transforms
                      for _ in range(frames_each)]
            n = len(frames)
            gaze = np.full((int(n / synthetic.FPS * 200) + 1, 2), 5.0)
            if gaze_on:
                for i in range(len(gaze)):
                    t = transforms[min(int(i / 200 * synthetic.FPS)
                                       // frames_each, len(transforms) - 1)]
                    gaze[i] = synthetic.true_quad(gaze_on, t).mean(axis=0)
            return recording.load(synthetic.write_recording(
                os.path.join(cls.tmp, name), frames, gaze))

        cls.at = {"a": [synthetic.view_from_side(0)],
                  "b": [synthetic.view_from_side(50),
                        synthetic.view_from_side(65)],
                  "c": [synthetic.view_from_side(72),
                        synthetic.view_of(shift=(40, 20), turn_deg=5)]}
        cls.a = video("a", cls.at["a"])
        cls.b = video("b", cls.at["b"])
        cls.c = video("c", cls.at["c"], gaze_on="card", frames_each=15)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.lib = tempfile.mkdtemp(prefix="lib_", dir=self.tmp)
        self.addCleanup(library.choose, self.c.path, [])

    def _marked(self, which, name="card"):
        return [items.View(name, n, synthetic.true_quad(name, t))
                for n, t in enumerate(self.at[which])]

    def _save(self, rec, which, name="card", saved_as=None):
        views = self._marked(which, name)
        pictures = pipeline.read_frames(rec.video_path,
                                        [v.frame for v in views])
        return library.save_item(saved_as or name, views, pictures,
                                 library.source_of(rec), self.lib)

    def _error(self, location, transform, name="card"):
        return float(np.linalg.norm(
            location.outline - synthetic.true_quad(name, transform),
            axis=1).max())


class TestAcrossVideos(_Videos):
    def test_an_item_saved_from_one_video_is_followed_in_another(self):
        """Asked for: "when i add a new video, i can choose which of the saved
        objects it looks for". Catches the saved item not reaching the
        tracker, its outline coming out in the OTHER video's place, and
        an items file appearing in a recording that marked nothing."""
        self.assertEqual(self._save(self.a, "a"), (1, 0))
        library.choose(self.c.path, ["card"])
        out = os.path.join(self.tmp, "out1")
        done = pipeline.run(self.c.path, out_dir=out,
                            library_folder=self.lib)
        self.assertEqual(done.names, ["card"])
        found = done.locations[20]["card"]            # straight on, shifted
        self.assertIsNotNone(found)
        self.assertLess(self._error(found, self.at["c"][1]), 6.0)
        self.assertFalse(os.path.exists(
            os.path.join(self.c.path, pipeline.ITEMS_NAME)))
        self.assertEqual({l.item for l in done.looks}, {"card"})
        self.assertIn("Saved items looked for (from the library): card",
                      done.summary)

    def test_angles_from_two_videos_reach_where_one_cannot(self):
        """Asked for: "two different videos with the same object in both. i
        want to be able to combine the angles from both videos". From A's
        straight-on view alone the card is not found at 72 degrees; with
        B's two angles saved under the same name it is. Catches a second
        save replacing the first, and only one recording's views being
        used."""
        self._save(self.a, "a")
        library.choose(self.c.path, ["card"])
        alone = pipeline.run(self.c.path, out_dir=os.path.join(self.tmp, "o2"),
                             library_folder=self.lib)
        self.assertIsNone(alone.locations[5]["card"])         # 72 degrees

        self.assertEqual(self._save(self.b, "b"), (2, 0))
        self.assertEqual(library.rows(self.lib),
                         [("card", 3, ["a", "b"])])
        both = pipeline.run(self.c.path, out_dir=os.path.join(self.tmp, "o3"),
                            library_folder=self.lib)
        found = both.locations[5]["card"]
        self.assertIsNotNone(found)
        self.assertLess(self._error(found, self.at["c"][0]), 8.0)

    def test_a_recordings_own_item_of_the_same_name_is_the_same_item(self):
        """Catches the saved item and the recording's own being followed
        as two things, and a view saved FROM this recording being learned
        twice over."""
        self._save(self.a, "a")
        own = self._marked("a")
        self.assertEqual(library.load(["card"], self.lib)[0][0].name, "card")
        library.choose(self.a.path, ["card"])
        self.addCleanup(library.choose, self.a.path, [])
        views, pictures = library.for_recording(self.a, own, self.lib)
        self.assertEqual((views, pictures), ([], {}))      # already its own
        views, pictures = library.for_recording(self.a, [], self.lib)
        self.assertEqual(len(views), 1)                    # its own removed
        self.assertTrue(library.is_saved(views[0]))
        self.assertEqual(pictures[views[0].frame].shape[:2], (600, 800))

        # C's own view on ITS frame 0 is not A's frame 0: A's is brought.
        same_number = [items.View("card", 0, synthetic.true_quad(
            "card", self.at["c"][0]))]
        library.choose(self.c.path, ["card"])
        self.assertEqual(len(library.for_recording(
            self.c, same_number, self.lib)[0]), 1)
        # In C, marked there as well as saved from A: one item, two views.
        marked_c = [items.View("card", 20, synthetic.true_quad(
            "card", self.at["c"][1]))]
        library.choose(self.c.path, ["card"])
        saved = library.for_recording(self.c, marked_c, self.lib)
        names, _locations = pipeline.follow(self.c, marked_c, saved=saved)
        self.assertEqual(names, ["card"])
        follower = tracker.Tracker(
            marked_c + saved[0],
            {**pipeline.read_frames(self.c.video_path, [20]), **saved[1]})
        self.assertEqual(len(follower.views["card"]), 2)

    def test_add_this_angle_finds_a_saved_item_and_takes_the_frame(self):
        """A saved item found poorly in a new video is helped by giving
        it an angle from that video. Catches Add this angle ignoring the
        saved items, and the new view pointing at the library's picture
        instead of this video's frame."""
        self._save(self.a, "a")
        library.choose(self.c.path, ["card"])
        saved = library.for_recording(self.c, [], self.lib)
        result = angles.add_angle(self.c, [], 20, saved=saved)
        self.assertEqual(result.added, ["card"])
        self.assertEqual([(v.name, v.frame) for v in result.views],
                         [("card", 20)])
        self.assertLess(np.linalg.norm(
            result.views[0].outline - synthetic.true_quad(
                "card", self.at["c"][1]), axis=1).max(), 6.0)
        with self.assertRaises(items.ItemsError):
            angles.add_angle(self.c, [], 20)


class TestTheLibrary(_Videos):
    def test_saving_again_updates_and_names_keep_apart(self):
        """Catches an item saved twice from the same frame holding two
        copies of it, a corrected outline not replacing the old one, two
        names that differ only in characters a folder cannot hold sharing
        one folder, and Delete removing the wrong item."""
        self._save(self.a, "a")
        views = self._marked("a")
        moved = [items.View("card", 0, views[0].outline + 3.0)]
        pictures = pipeline.read_frames(self.a.video_path, [0])
        self.assertEqual(library.save_item("card", moved, pictures, "a",
                                           self.lib), (0, 1))
        loaded, _pictures = library.load(["card"], self.lib)
        self.assertEqual(len(loaded), 1)
        np.testing.assert_allclose(loaded[0].outline, moved[0].outline,
                                   atol=0.1)

        self._save(self.a, "a", saved_as="mug: big/1")
        self._save(self.b, "b", saved_as="mug? big:1")
        self.assertEqual(library.names(self.lib),
                         ["card", "mug: big/1", "mug? big:1"])
        self.assertEqual(len(library.load(["mug? big:1"], self.lib)[0]), 2)
        self.assertTrue(library.remove("mug: big/1", self.lib))
        self.assertFalse(library.remove("mug: big/1", self.lib))
        self.assertEqual(library.names(self.lib), ["card", "mug? big:1"])
        with self.assertRaises(library.LibraryError):
            library.save_item("  ", views, pictures, "a", self.lib)

    def test_a_later_tracking_instance_has_its_own_choice(self):
        """Catches a run in a later tracking instance (instances.py)
        following the saved items the first instance chose, or none,
        instead of its own."""
        self._save(self.a, "a")
        self.addCleanup(shutil.rmtree, os.path.join(
            self.c.path, instances.FOLDER_NAME), ignore_errors=True)
        second = instances.folder(self.c.path,
                                  instances.create(self.c.path, "Second"))
        library.choose(second, ["card"])
        self.assertEqual(library.chosen(self.c.path), [])
        self.assertEqual(library.for_recording(self.c, [], self.lib)[0], [])
        self.assertEqual(
            [v.name for v in
             library.for_recording(self.c, [], self.lib, second)[0]],
            ["card"])
        run = pipeline.run(self.c.path, library_folder=self.lib,
                           work_folder=second)
        self.assertEqual(run.names, ["card"])
        self.assertEqual(run.out_dir,
                         instances.results_folder(self.c.path, "Second"))

    def test_what_a_recording_looks_for_is_remembered_with_it(self):
        """Catches the choice not being kept, a name being listed twice,
        an emptied choice leaving its file behind, and a saved item that
        has since been deleted failing with a traceback, or silently."""
        self.assertEqual(library.chosen(self.c.path), [])
        library.choose(self.c.path, ["card", "mug", "card"])
        self.assertEqual(library.chosen(self.c.path), ["card", "mug"])
        with self.assertRaisesRegex(items.ItemsError,
                                    "no longer in the library"):
            pipeline.run(self.c.path, library_folder=self.lib,
                         out_dir=os.path.join(self.tmp, "o4"))
        library.choose(self.c.path, [])
        self.assertFalse(os.path.exists(
            os.path.join(self.c.path, library.USE_NAME)))
        self.assertEqual(library.rows(os.path.join(self.tmp, "nowhere")), [])


class TestInTheWindow(_Videos):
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
        self.w = window.Window(self.root, restore=False)
        self.w.library_folder = self.lib

    def test_saving_from_the_list_and_choosing_for_another_video(self):
        """Through the window. Catches Save taking only the selected row
        (not every angle of that item), saving under the old name when
        another was typed, the choice not being written, and the box
        ticking or returning the wrong items."""
        w = self.w
        w.open_recording(self.b.path)
        items.save(w.items_path(), self._marked("b") + [
            items.View("blank", 0, synthetic.true_quad("blank",
                                                       self.at["b"][0]))])
        self.addCleanup(os.remove, w.items_path())
        w.reload_items()
        self.assertEqual(w.save_to_library(1, "playing card"), (2, 0))
        self.assertEqual(library.rows(self.lib),
                         [("playing card", 2, ["b"])])
        self._save(self.a, "a")

        w.open_recording(self.c.path)
        self.assertEqual(w.saved_var.get(), "")
        box = w.saved_items()
        box.win.withdraw()
        self.assertEqual(sorted(box.ticks), ["card", "playing card"])
        self.assertEqual(box.ticked(), [])
        box.ticks["playing card"].set(True)
        box.ok()
        self.assertEqual(library.chosen(self.c.path), ["playing card"])
        self.assertEqual(w.saved_var.get(),
                         "Saved items looked for: playing card")

        again = w.saved_items()
        again.win.withdraw()
        self.assertEqual(again.ticked(), ["playing card"])
        again.ticks["card"].set(True)
        again.delete("playing card")
        self.assertEqual(again.ticked(), ["card"])
        self.assertEqual(library.names(self.lib), ["card"])
        again.ok()
        self.assertEqual(library.chosen(self.c.path), ["card"])
        self.assertEqual(library_window.row_text("card", 1, ["a"]),
                         "card   (1 angle from 1 recording)")

    def test_add_this_angle_in_the_window_uses_the_saved_items(self):
        """Catches the window's button leaving the saved items out, and
        the run it starts looking in the wrong library."""
        self._save(self.a, "a")
        w = self.w
        w.open_recording(self.c.path)
        w.use_saved(["card"])
        self.addCleanup(lambda: os.path.exists(w.items_path())
                        and os.remove(w.items_path()))
        w.slider.set(20)
        w.show_frame(20)
        shown = []
        saved = window.messagebox.showinfo
        window.messagebox.showinfo = lambda *a, **k: shown.append(a)
        try:
            result = w.add_angle()
        finally:
            window.messagebox.showinfo = saved
        self.assertEqual(result.added, ["card"])
        self.assertEqual([(v.name, v.frame) for v in w.marking.views],
                         [("card", 20)])
        ran = []
        saved_run = window.pipeline.run
        window.pipeline.run = lambda *a, **k: ran.append(k) or None
        try:
            w._work(self.c.path, w.items_path(), False)
        finally:
            window.pipeline.run = saved_run
        self.assertEqual(ran[0]["library_folder"], self.lib)


if __name__ == "__main__":
    unittest.main()
