"""Screen mode: a screen showing markers, found in the camera's picture,
and gaze turned into screen pixels (gaze_items/screen.py,
screen_pipeline.py), on a made-up marker screen with known answers
(tests/screen_scene.py)."""

import csv
import json
import os
import shutil
import tempfile
import unittest

import cv2
import numpy as np

from gaze_items import pipeline, recording, results, screen, screen_pipeline
from gaze_items import settings, viewer
from tests import screen_scene, slow, synthetic

NO_LENS = screen.Lens()
# Places on the screen to "look at", in screen pixels.
SPOTS = [(640, 400), (300, 200), (1000, 650), (200, 700)]


def _gray(picture):
    return cv2.cvtColor(picture, cv2.COLOR_BGR2GRAY)


class TestLayout(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.dir = self._tmp.name

    def test_a_gang_experiment_log_gives_the_layout_it_showed(self):
        """The session's own event log is the record of where the markers
        were. Catches its line not being found, "window" not being taken
        for the screen, and a session with no markers being read as one
        with a default layout."""
        setup = {"family": "tag36h11", "window": [1728, 1117],
                 "task": [245, 94, 1238, 928],
                 "surface": [24, 24, 1680, 1069],
                 "markers": [{"id": 0, "black": [24, 24, 192, 192]},
                             {"id": 1, "black": [1512, 24, 192, 192]}],
                 "unix_time": 1796235180.9, "session_time": 0.64}
        path = os.path.join(self.dir, "Experiment_Log.csv")
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["log_type", "log_value", "session_time"])
            w.writerow([0, "session start", "0.1"])
            w.writerow([0, screen.GANGS_PREFIX + json.dumps(setup), "0.6"])
        layout = screen.load(path)
        self.assertEqual((layout.width, layout.height), (1728.0, 1117.0))
        self.assertEqual(layout.markers[1], (1512.0, 24.0, 192.0, 192.0))
        self.assertEqual(layout.surface, (24.0, 24.0, 1680.0, 1069.0))

        plain = os.path.join(self.dir, "plain.csv")
        with open(plain, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows([["log_type", "log_value", "session_time"],
                                     [0, "session start", "0.1"]])
        with self.assertRaises(screen.LayoutError) as caught:
            screen.load(plain)
        self.assertIn("Eye tracking ticked", str(caught.exception))

    def test_a_layout_file_is_kept_and_read_back_the_same(self):
        """Catches the saved copy in the recording folder differing from
        what was chosen, the box round the markers not being worked out
        when the file does not give it, and a file that is not a layout
        surfacing as a KeyError."""
        layout = screen_scene.layout()
        self.assertEqual(layout.surface, (
            screen_scene.CELL, screen_scene.CELL,
            screen_scene.WIDTH - 2 * screen_scene.CELL,
            screen_scene.HEIGHT - 2 * screen_scene.CELL))
        path = os.path.join(self.dir, screen.LAYOUT_NAME)
        screen.save(path, layout)
        self.assertEqual(screen.load(path), layout)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"items": []}, f)
        with self.assertRaises(screen.LayoutError):
            screen.load(path)
        with self.assertRaises(screen.LayoutError):
            screen.load(os.path.join(self.dir, "nowhere.json"))


class TestFinding(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.layout = screen_scene.layout()
        cls.shown = screen_scene.picture()
        cls.finder = screen.MarkerFinder()

    def _found(self, transform, shown=None):
        picture = screen_scene.frame(self.shown if shown is None else shown,
                                     transform)
        return self.finder.find(_gray(picture), self.layout.markers)

    def test_gaze_comes_out_in_the_screens_own_pixels(self):
        """The whole point: a look at a known place on the screen, with
        the screen seen small, shifted and from one side, comes back as
        that place. Catches the transform being fitted the wrong way
        round, the corners being taken in the detector's order, and y
        running up instead of down."""
        transform = screen_scene.to_frame(shift=(40, -20), angle_deg=25)
        found = self._found(transform)
        self.assertEqual(sorted(found), [0, 1, 2, 3, 4, 5])
        fitted = screen.fit(found, self.layout, NO_LENS)
        self.assertEqual(fitted.markers, 6)
        self.assertLess(fitted.misfit, 1.5)
        gaze = screen_scene.in_frame(SPOTS, transform)
        back = screen.to_screen(gaze, fitted.to_picture, NO_LENS)
        self.assertLess(np.abs(back - np.float32(SPOTS)).max(), 4.0)
        self.assertEqual(
            screen.on_screen(back, self.layout).tolist(), [True] * 4)
        outside = screen.to_screen(
            screen_scene.in_frame([(-300, 400), (640, 1100)], transform),
            fitted.to_picture, NO_LENS)
        self.assertEqual(screen.on_screen(outside, self.layout).tolist(),
                         [False, False])

    def test_which_way_round_the_corners_come_is_worked_out(self):
        """The gang experiment draws its tags half a turn from OpenCV's
        numbering; other software may not. Catches the half turn being
        assumed: a screen drawn the other way would be mapped upside
        down and back to front, with nothing to say so."""
        transform = screen_scene.to_frame(angle_deg=10)
        ours = self._found(transform)
        theirs = self._found(transform, screen_scene.picture(turned=False))
        self.assertEqual(screen.best_turn([ours], self.layout, NO_LENS), 2)
        self.assertEqual(screen.best_turn([theirs], self.layout, NO_LENS), 0)
        self.assertEqual(screen.best_turn([], self.layout, NO_LENS),
                         screen.CORNER_TURN)
        fitted = screen.fit(theirs, self.layout, NO_LENS, turn=0)
        back = screen.to_screen(screen_scene.in_frame(SPOTS, transform),
                                fitted.to_picture, NO_LENS)
        self.assertLess(np.abs(back - np.float32(SPOTS)).max(), 4.0)
        self.assertIsNone(screen.fit(theirs, self.layout, NO_LENS, turn=2))

    def test_too_few_markers_or_markers_that_disagree_are_not_trusted(self):
        """One marker alone is a poor guide and is used only when asked
        for; markers that do not agree on a flat screen mean something
        was misread. Catches a screen position being given on such
        evidence as if it were sound."""
        transform = screen_scene.to_frame()
        found = self._found(transform)
        one = {0: found[0]}
        self.assertIsNone(screen.fit(one, self.layout, NO_LENS))
        rough = screen.fit(one, self.layout, NO_LENS, min_markers=1)
        self.assertEqual(rough.markers, 1)
        self.assertIsNone(screen.fit({}, self.layout, NO_LENS, min_markers=1))
        wrong = dict(found)
        wrong[5] = found[5] + [90.0, -60.0]         # one marker misplaced
        wrong[4] = found[4] + [-70.0, 80.0]
        wrong[3] = found[3] + [60.0, 60.0]
        self.assertIsNone(screen.fit(wrong, self.layout, NO_LENS))

    def test_the_lens_bend_is_undone_before_fitting_and_redone_for_drawing(self):
        """A wide lens bends a flat screen's edges. Catches the bend not
        being undone (the markers then cannot agree on one flat screen
        and gaze lands off), and undo and redo not being each other's
        inverse (the drawn outline would not sit on the screen)."""
        lens = screen.Lens(
            [[620.0, 0, 400.0], [0, 620.0, 300.0], [0, 0, 1.0]],
            [-0.28, 0.09, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0])
        points = np.float32([[100, 80], [400, 300], [700, 520], [650, 90]])
        self.assertLess(np.abs(lens.redo(lens.undo(points)) - points).max(),
                        0.05)
        self.assertGreater(np.abs(lens.undo(points) - points).max(), 5.0)
        # Markers as an unbent camera sees them, then bent by the lens.
        transform = screen_scene.to_frame(shift=(60, 40), scale=0.55)
        unbent = {i: screen_scene.in_frame(np.roll(c, 2, axis=0), transform)
                  for i, c in screen.marker_corners(self.layout).items()}
        bent = {i: lens.redo(c) for i, c in unbent.items()}
        with_lens = screen.fit(bent, self.layout, lens)
        without = screen.fit(bent, self.layout, NO_LENS)
        self.assertLess(with_lens.misfit, 0.2)
        self.assertGreater(without.misfit, 5 * with_lens.misfit + 0.5)
        gaze = lens.redo(screen_scene.in_frame(SPOTS, transform))
        back = screen.to_screen(gaze, with_lens.to_picture, lens)
        self.assertLess(np.abs(back - np.float32(SPOTS)).max(), 1.0)
        edge = screen.outline(with_lens.to_picture, self.layout, lens)
        self.assertEqual(len(edge), 32)
        corner = lens.redo(screen_scene.in_frame([(0, 0)], transform))[0]
        self.assertLess(float(np.abs(edge[0] - corner).max()), 0.5)


class _Recorded(unittest.TestCase):
    """A 3 s made-up recording of the marker screen: one second with the
    camera drifting (all markers in sight), frames 30-44 with five of the
    six markers blanked out (the screen must be followed by its look),
    frames 45-59 with the screen out of the picture, then back. Gaze, 200
    a second, is put on SPOTS in turn, three quarters of a second each."""

    @staticmethod
    def build(tmp) -> tuple:
        """Write the recording into `tmp` and run it; (the screen's
        layout, where the screen is in each frame, the run)."""
        layout = screen_scene.layout()
        full = screen_scene.picture()
        few = screen_scene.picture(cover=(1, 2, 3, 4, 5))
        transforms, frames = [], []
        for n in range(90):
            if 45 <= n < 60:
                transform = screen_scene.to_frame(shift=(1500, 0))
            else:
                transform = screen_scene.to_frame(
                    shift=(n * 0.8 - 30, n * 0.3 - 10), angle_deg=n * 0.25)
            transforms.append(transform)
            frames.append(screen_scene.frame(few if 30 <= n < 45 else full,
                                             transform))
        gaze = []
        for i in range(600):
            n = min(int(i / 200 * synthetic.FPS), 89)
            gaze.append(screen_scene.in_frame([SPOTS[i // 150]],
                                              transforms[n])[0])
        folder = synthetic.write_recording(
            os.path.join(tmp, "rec"), frames, gaze,
            recording_id=synthetic.RECORDING_ID)
        screen.save(screen_pipeline.layout_path(folder), layout)
        synthetic.write_blinks(folder, [(0.5, 0.7)])
        return layout, transforms, screen_pipeline.run(folder)

    @classmethod
    def setUpClass(cls):
        # Made and run once for the whole test run; each class has its
        # own copy of the recording with the run's files in it.
        cls.tmp, (cls.layout, transforms, done) = synthetic.copy_of(
            "screen", cls.build)
        cls.transforms = list(transforms)
        cls.folder = os.path.join(cls.tmp, "rec")
        cls.done = done._replace(
            out_dir=os.path.join(cls.folder, os.path.relpath(
                done.out_dir, os.path.join(synthetic.master(
                    "screen", cls.build)[0], "rec"))))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _rows(self, name):
        with open(os.path.join(self.done.out_dir, name), newline="",
                  encoding="utf-8") as f:
            return list(csv.DictReader(f))


@slow
class TestWholeRun(_Recorded):
    def test_a_screen_run_lists_the_blinks_too(self):
        """Catches screen mode leaving the blinks out (or marking the
        wrong samples) while objects mode has them."""
        listed = self._rows("blinks.csv")
        self.assertEqual([r["duration [ms]"] for r in listed], ["200"])
        start, end = (int(listed[0]["start timestamp [ns]"]),
                      int(listed[0]["end timestamp [ns]"]))
        self.assertEqual(start, synthetic.START_NS + 500_000_000)
        rows = self._rows("screen_gaze.csv")
        inside = [start <= int(r["timestamp [ns]"]) <= end for r in rows]
        self.assertEqual([r["blink id"] for r in rows],
                         ["1" if i else "" for i in inside])
        self.assertGreater(sum(inside), 35)
        self.assertEqual(rows[20]["on_screen"], "1")
        self.assertIn("Blinks: 1", self.done.summary)

    def test_every_look_lands_on_the_spot_that_was_looked_at(self):
        """End to end, through the files. Catches gaze matched to the
        wrong frame's screen, positions written in picture pixels, and
        the on-screen flag being wrong."""
        rows = self._rows("screen_gaze.csv")
        self.assertEqual(len(rows), 600)
        for i in (20, 100, 170, 420, 590):
            row, spot = rows[i], SPOTS[i // 150]
            self.assertEqual(row["on_screen"], "1", i)
            self.assertAlmostEqual(float(row["screen_x"]), spot[0], delta=8)
            self.assertAlmostEqual(float(row["screen_y"]), spot[1], delta=8)
        # The screen is half size in the picture: the two columns are
        # different numbers, not one copied to the other.
        self.assertGreater(float(rows[20]["screen_x"])
                           - float(rows[20]["gaze_x"]), 150)

    def test_each_frame_says_how_its_screen_was_placed(self):
        """With all markers in sight the screen is placed by them; with
        one left it is followed by its look; out of the picture it is not
        found and gaze there has no screen position. Catches a single
        marker being trusted when the screen could be followed, the
        follower's answer being off, and a position being made up for a
        frame with no screen in it."""
        frames = self._rows("screen_positions.csv")
        self.assertEqual(len(frames), 90)
        self.assertEqual({frames[n]["placed_by"] for n in range(0, 30)},
                         {screen_pipeline.METHOD_MARKERS})
        self.assertEqual({frames[n]["placed_by"] for n in range(31, 44)},
                         {screen_pipeline.METHOD_TRACKED})
        self.assertEqual({frames[n]["placed_by"] for n in range(46, 59)},
                         {screen_pipeline.METHOD_NONE})
        self.assertEqual(frames[50]["corners"], "")
        corners = pipeline.outline_from_text(frames[38]["corners"])
        truth = screen_scene.in_frame(
            screen.screen_corners(self.layout), self.transforms[38])
        self.assertLess(np.abs(corners - truth).max(), 6.0)
        gaze = self._rows("screen_gaze.csv")
        tracked = gaze[250]                         # frame 37: followed
        self.assertEqual(tracked["placed_by"], screen_pipeline.METHOD_TRACKED)
        self.assertAlmostEqual(float(tracked["screen_x"]), SPOTS[1][0],
                               delta=15)
        lost = gaze[340]                            # frame 51: no screen
        self.assertEqual((lost["screen_x"], lost["on_screen"]), ("", "0"))

    def test_the_neon_player_form_is_a_share_of_the_box_round_the_markers(self):
        """Software that reads Neon Player's export (the gang experiment's
        gaze import) reads this file. Catches the position being a share
        of the whole screen, samples with no screen being written as
        zeros, and the timestamps not being the samples' own."""
        rows = self._rows(screen_pipeline.PLAYER_EXPORT_NAME)
        self.assertLess(len(rows), 600)             # no-screen samples left out
        first = rows[20]
        sx, sy, sw, sh = self.layout.surface
        self.assertAlmostEqual(
            float(first["gaze position on surface x [normalized]"]),
            (SPOTS[0][0] - sx) / sw, delta=0.01)
        self.assertAlmostEqual(
            float(first["gaze position on surface y [normalized]"]),
            (SPOTS[0][1] - sy) / sh, delta=0.01)
        self.assertEqual(first["gaze detected on surface"], "True")
        rec = recording.load(self.folder)
        self.assertEqual(int(first["timestamp [ns]"]), int(rec.gaze_ns[20]))
        # A spot away from the middle, where a share of the box round the
        # markers and a share of the whole screen are different numbers
        # (0.891 and 0.875 down).
        late = next(r for r in rows
                    if int(r["timestamp [ns]"]) == int(rec.gaze_ns[590]))
        self.assertAlmostEqual(
            float(late["gaze position on surface y [normalized]"]),
            (SPOTS[3][1] - sy) / sh, delta=0.008)

    def test_the_summary_and_check_sheet_are_written(self):
        for name in ("summary.txt", "check_sheet.jpg"):
            self.assertGreater(os.path.getsize(os.path.join(
                self.done.out_dir, name)), 300, name)
        self.assertIn("by its markers", self.done.summary)
        self.assertIn("followed by its look", self.done.summary)

    def test_a_recording_with_no_layout_says_to_choose_one(self):
        """Catches a run starting with nothing to say where the markers
        are."""
        bare = synthetic.write_recording(
            os.path.join(self.tmp, "bare"),
            [screen_scene.frame(screen_scene.picture(),
                                screen_scene.to_frame())] * 3,
            np.full((10, 2), 400.0))
        with self.assertRaises(screen.LayoutError) as caught:
            screen_pipeline.run(bare)
        self.assertIn("Choose the layout", str(caught.exception))
        self.assertFalse(screen_pipeline.exists(bare))


@slow
class TestViewing(_Recorded):
    def setUp(self):
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display available for tkinter")
        self.root.withdraw()
        self.addCleanup(self._destroy_root)
        self._settings = settings.PATH
        settings.PATH = os.path.join(self.tmp, "settings.json")
        self.addCleanup(lambda: setattr(settings, "PATH", self._settings))

    def _destroy_root(self):
        import tkinter as tk
        try:
            self.root.destroy()
        except tk.TclError:
            pass

    def test_the_viewer_shows_where_on_the_screen_the_gaze_is(self):
        """Catches the flat-screen panel showing another frame's
        position, a position for a frame with no screen in it, and the
        screen not being offered as the thing looked at."""
        loaded = screen_pipeline.load(self.folder)
        self.assertEqual(loaded.names, [screen_pipeline.ITEM])
        self.assertEqual(loaded.looked[10], screen_pipeline.ITEM)
        self.assertIsNone(loaded.screen.points[50])
        self.assertAlmostEqual(loaded.screen.points[10][0], SPOTS[0][0],
                               delta=8)
        v = viewer.Viewer(self.root, loaded)
        v.win.withdraw()
        self.addCleanup(lambda: v.win.winfo_exists() and v.close())
        v.show_frame(10)
        self.assertEqual(v.looking_var.get(), "Looking at: screen")
        text = v.screen_var.get()
        self.assertTrue(text.startswith("On the screen: x 6"), text)
        v.show_frame(50)
        self.assertEqual(v.screen_var.get(),
                         "On the screen: no position in this frame")
        v.show_frame(80)                             # the last spot
        self.assertIn("y 70", v.screen_var.get())

    def test_the_window_runs_screen_mode_only_once_a_layout_is_chosen(self):
        """Catches Track starting with no layout, a file that is not a
        layout being accepted, the two modes showing each other's
        results, and marking by hand being possible in screen mode."""
        from gaze_items import window
        shown = []
        saved = (window.messagebox.showinfo, window.messagebox.showerror)
        window.messagebox.showinfo = lambda *a, **k: shown.append(a)
        window.messagebox.showerror = lambda *a, **k: shown.append(a)
        self.addCleanup(lambda: (
            setattr(window.messagebox, "showinfo", saved[0]),
            setattr(window.messagebox, "showerror", saved[1])))
        bare = synthetic.write_recording(
            os.path.join(self.tmp, "untouched"),
            [screen_scene.frame(screen_scene.picture(),
                                screen_scene.to_frame())] * 3,
            np.full((10, 2), 400.0))
        w = window.Window(self.root)
        w.open_recording(bare)
        w.mode.set(settings.MODE_SCREEN)
        w._mode_changed()
        started = []
        w._start = lambda status, work, *args: started.append(status)
        w.track()
        self.assertEqual(started, [])
        self.assertIn("Choose the screen layout", shown[-1][1])
        not_a_layout = os.path.join(self.tmp, "notes.json")
        with open(not_a_layout, "w", encoding="utf-8") as f:
            json.dump({"hello": 1}, f)
        self.assertFalse(w.set_layout(not_a_layout))
        self.assertTrue(w.set_layout(screen_pipeline.layout_path(self.folder)))
        self.assertIn("1280 x 800 pixels, 6 markers", w.layout_var.get())
        w.track()
        self.assertEqual(started, ["Finding the screen…"])
        self.assertEqual(str(w.view_button.cget("state")), "disabled")

        w.open_recording(self.folder)                # this one has a run
        self.assertTrue(w.screen_mode())
        self.assertEqual(str(w.view_button.cget("state")), "normal")
        opened = w.view_results()
        self.assertIsNotNone(opened.results.screen)
        opened.win.withdraw()
        opened.close()
        self.assertFalse(w.click_at((50, 50)) or w.draft.points == [])
        w.abandon_outline()

        class Press:
            x, y = 60, 60
        w._press(Press)
        self.assertIsNone(w._drag_start)             # no marking here
        w.mode.set(settings.MODE_OBJECTS)
        w._mode_changed()
        self.assertEqual(str(w.view_button.cget("state")), "disabled")


class TestSettings(unittest.TestCase):
    def test_a_missing_or_damaged_settings_file_means_nothing_is_remembered(self):
        """Catches a corrupt file stopping the app from opening, and one
        thing being saved wiping out the others."""
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, "settings.json")
            self.assertEqual(settings.load(path), settings.DEFAULTS)
            with open(path, "w", encoding="utf-8") as f:
                f.write("{not json")
            self.assertEqual(settings.load(path), settings.DEFAULTS)
            settings.save({"last_recording": "/a/b", "last_frame": 12}, path)
            settings.save({"mode": settings.MODE_SCREEN, "junk": 1}, path)
            self.assertEqual(settings.load(path), {
                "last_recording": "/a/b", "last_frame": 12,
                "mode": settings.MODE_SCREEN, "cores": "all", "every": 1})
            settings.save({"mode": "sideways"}, path)
            self.assertEqual(settings.load(path)["mode"],
                             settings.MODE_OBJECTS)


if __name__ == "__main__":
    unittest.main()
