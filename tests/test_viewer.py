"""The results viewer: a finished run read back (gaze_items/results.py)
and shown (gaze_items/viewer.py), on the made-up recording with known
answers. Windows are withdrawn and never shown; no update() is called."""

import copy
import os
import re
import unittest

import numpy as np

from gaze_items.adjust import same_state
from gaze_items import eyes, pipeline, results, settings, viewer, window
from tests import synthetic
from tests.test_looks_and_pipeline import _Recorded


def press(widget, key):
    """Do what pressing `key` on `widget` is bound to do, and return what
    the binding returns. (A hidden window cannot be sent a key press, so
    the bound command is called directly.)"""
    command = re.search(r"\[(\S+)", widget.bind(key)).group(1)
    return str(widget.tk.call(command, *["0"] * 19))


class _Tracked(_Recorded):
    """The made-up recording, tracked into its own gaze_items_output
    (where the window looks for it)."""

    @staticmethod
    def build_tracked(tmp) -> tuple:
        """The recording written into `tmp` and tracked there; (the
        camera's views, the run)."""
        transforms = _Recorded.build(tmp)
        return transforms, pipeline.run(os.path.join(tmp, "rec"),
                                        os.path.join(tmp, "items.json"))

    @classmethod
    def setUpClass(cls):
        # Tracked once for the whole test run; each class has its own
        # copy of the recording with the run's files in it.
        tmp, (transforms, run) = synthetic.copy_of("tracked",
                                                   cls.build_tracked)
        cls._take(tmp, transforms)
        cls.tracked = run._replace(out_dir=results.folder_for(cls.folder))
        cls.loaded = results.load(cls.folder)


class TestResults(_Tracked):
    def test_what_is_read_back_is_what_the_run_found(self):
        """The viewer shows the files, not the run in memory. Catches the
        files being read onto the wrong frames, an item that was not found
        coming back as found, and the looks losing their order or times."""
        r = self.loaded
        self.assertEqual(r.names, ["card", "blank", "note"])
        self.assertEqual(r.n_frames, 120)
        self.assertIsNone(r.locations[75]["card"])
        self.assertEqual(dict(r.in_view(75)), {"note": "direct"})
        self.assertEqual(r.looked[15], "card")       # 0.5 s: on the card
        self.assertEqual(r.looked[45], "blank")      # 1.5 s
        self.assertEqual(r.looked[75], "note")
        truth = synthetic.true_quad("card", self.transforms[15])
        self.assertLess(np.linalg.norm(
            r.locations[15]["card"].outline - truth, axis=1).max(), 6.0)
        centre = truth.mean(axis=0)
        self.assertAlmostEqual(r.points[15][0], float(centre[0]), delta=3)
        self.assertAlmostEqual(r.points[15][1], float(centre[1]), delta=3)
        # 3.3 s in: the eye is on bare desk -- gaze, but no item.
        self.assertIsNotNone(r.points[100])
        self.assertIsNone(r.looked[100])
        self.assertEqual([(l.item, round(l.start, 3), round(l.end, 3))
                          for l in r.looks],
                         [(l.item, round(l.start, 3), round(l.end, 3))
                          for l in self.tracked.looks])

    def test_the_look_going_on_and_the_ones_either_side(self):
        """Catches the list highlighting the wrong look, a moment between
        looks being given to one, and Look > skipping or sticking."""
        r = self.loaded
        self.assertEqual(r.look_at(0.5), 0)
        self.assertEqual(r.look_at(1.5), 1)
        self.assertIsNone(r.look_at(3.5))
        self.assertEqual(r.step_look(0.5, 1), 1)
        self.assertEqual(r.step_look(r.looks[2].start, 1), None)
        self.assertEqual(r.step_look(2.5, -1), 2)       # back to its start
        self.assertEqual(r.step_look(r.looks[2].start, -1), 1)
        # One frame into a look still counts as its start: Back must not
        # stick there.
        self.assertEqual(r.step_look(r.looks[2].start + 0.034, -1), 1)
        self.assertIsNone(r.step_look(r.looks[0].start, -1))
        self.assertEqual(sorted(r.timeline()), ["blank", "card", "note"])
        self.assertEqual(len(r.timeline()["card"]), 1)

    def test_the_item_totals_match_the_summary(self):
        """Catches the viewer's table and summary.txt disagreeing."""
        rows = {row[0]: row for row in self.loaded.item_rows}
        self.assertAlmostEqual(rows["card"][1], 0.75, places=2)   # in view
        self.assertAlmostEqual(rows["card"][2], 1.0, delta=0.1)   # looked
        self.assertEqual(rows["card"][3], 1)
        self.assertLess(rows["card"][4], 0.1)                     # first look

    def test_gaze_with_the_glasses_off_is_not_drawn(self):
        """Catches the viewer drawing a gaze point, and naming an item
        looked at, for frames recorded with the glasses off."""
        desk = synthetic.desk()
        view = synthetic.view_of()
        centre = synthetic.true_quad("card", view).mean(axis=0)
        worn = np.array([255] * 40 + [0] * 40, np.uint8)     # off from 0.2 s
        folder = synthetic.write_recording(
            os.path.join(self.tmp, "off"),
            [synthetic.frame_of(desk, view)] * 12, [centre] * 80, worn)
        marked = os.path.join(self.tmp, "off_items.json")
        from gaze_items import items
        items.save(marked, [items.View(
            "card", 0, synthetic.true_quad("card", view))])
        pipeline.run(folder, marked)
        r = results.load(folder)
        self.assertEqual(r.looked[2], "card")
        self.assertIsNotNone(r.points[2])
        self.assertIsNone(r.points[9])
        self.assertIsNone(r.looked[9])

    def test_a_recording_not_yet_tracked_says_so(self):
        """Catches the viewer opening empty, or crashing on a missing
        file, for a recording nobody has run Track on."""
        other = os.path.join(self.tmp, "untracked_out")
        self.assertTrue(results.exists(self.folder))
        self.assertFalse(results.exists(self.folder, other))
        with self.assertRaises(results.ResultsError) as caught:
            results.load(self.folder, other)
        self.assertIn("Track", str(caught.exception))


class TestTimeline(unittest.TestCase):
    def test_a_click_on_the_timeline_means_the_moment_drawn_there(self):
        """Catches bars drawn at one scale and clicks read at another, and
        a click on the item names seeking somewhere odd."""
        for t in (0.0, 12.5, 60.0):
            x = viewer.timeline_x(t, 60.0, 900)
            self.assertAlmostEqual(viewer.timeline_seconds(x, 60.0, 900), t,
                                   places=6)
        self.assertEqual(viewer.timeline_x(0.0, 60.0, 900),
                         viewer.LABEL_WIDTH)
        self.assertEqual(viewer.timeline_seconds(20, 60.0, 900), 0.0)
        self.assertEqual(viewer.timeline_seconds(5000, 60.0, 900), 60.0)


class TestViewer(_Tracked):
    def setUp(self):
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display available for tkinter")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)

    def _viewer(self):
        v = viewer.Viewer(self.root, self.loaded)
        v.win.withdraw()
        self.addCleanup(lambda: v.win.winfo_exists() and v.close())
        return v

    def test_each_frame_shows_what_is_looked_at_and_what_is_in_view(self):
        """Catches the words beside the picture belonging to another
        frame, an item out of the picture shown as present, and the list
        not following the video."""
        v = self._viewer()
        self.assertEqual(str(v.win.wm_transient()), str(self.root))
        self.assertEqual(v.looking_var.get(), "Looking at: card")
        self.assertEqual(len(v.looks_tree.get_children()), 3)
        v.show_frame(75)
        self.assertEqual(v.looking_var.get(), "Looking at: note")
        self.assertEqual(v.items_tree.set("card", "now"), "not found")
        self.assertEqual(v.items_tree.set("note", "now"), "direct")
        self.assertEqual(v.items_tree.set("card", "view"), "75%")
        self.assertEqual(v.looks_tree.selection(), ("2",))
        v.show_frame(45)
        self.assertEqual(v.looks_tree.selection(), ("1",))
        v.show_frame(100)
        self.assertEqual(v.looking_var.get(), "Looking at: nothing marked")
        self.assertIn("frame 100", v.time_var.get())

    def test_back_and_forward_only_move_the_picture(self):
        """Catches Back landing on the look's start instead of the frame
        the person had slid to, playing or sliding making steps, a new
        jump keeping Forward, and Back or Forward touching the corrections
        or Undo and Redo."""
        v = self._viewer()
        self.assertEqual(self._nav(v), ("disabled", "disabled"))
        v.show_frame(50)                           # slid, no step
        v.step_look(1)
        landed = v.frame_number
        self.assertEqual(self._nav(v), ("normal", "disabled"))
        corrections = (v.adjust.state(), v.history.can_undo(),
                       v.history.can_redo())
        self.assertTrue(v.go_back())
        self.assertEqual(v.frame_number, 50)
        self.assertEqual(self._nav(v), ("disabled", "normal"))
        self.assertTrue(v.go_forward())
        self.assertEqual(v.frame_number, landed)
        self.assertTrue(same_state(v.adjust.state(), corrections[0]))
        self.assertEqual((v.history.can_undo(), v.history.can_redo()),
                         corrections[1:])
        self.assertFalse(v.go_forward())
        v.go_back()
        v.step_check(1)
        v.go_to_look(0)
        self.assertEqual(self._nav(v)[1], "disabled")

    def test_the_keys_for_back_and_forward_reach_the_slider_too(self):
        """Catches Alt+Left being taken by the slider as a frame step."""
        from gaze_items import nav_buttons
        v = self._viewer()
        for key in nav_buttons.keys():
            self.assertTrue(v.win.bind(key))
            self.assertTrue(v.slider.bind(key))

    @staticmethod
    def _nav(v):
        return (str(v.nav.back_button.cget("state")),
                str(v.nav.forward_button.cget("state")))

    def test_picking_a_look_and_the_look_buttons_move_the_video(self):
        """Catches a click on a look not going to it, and the video's own
        highlighting of the list being taken for a click (which would
        yank playback back to each look's start)."""
        v = self._viewer()
        v.looks_tree.selection_set("2")
        v._look_picked()
        start = int(self.loaded.rec.frame_at(self.loaded.looks[2].start))
        self.assertIn(v.frame_number, (start, start + 1))
        # The frame landed on shows the look that was asked for.
        self.assertEqual(v.looking_var.get(), "Looking at: note")
        v.step_look(-1)
        self.assertEqual(v.looking_var.get(), "Looking at: blank")
        v.step_look(-1)
        self.assertEqual(v.looking_var.get(), "Looking at: card")
        v.step_look(1)
        self.assertEqual(v.looking_var.get(), "Looking at: blank")
        # Mid-look, the video highlights look 1 in the list itself. When
        # Tk then reports "selection changed", that is not a click.
        v.show_frame(50)
        self.assertEqual(v.looks_tree.selection(), ("1",))
        v._look_picked()
        self.assertEqual(v.frame_number, 50)

    def test_going_to_a_look_lands_on_a_frame_that_shows_it(self):
        """A look usually starts partway through a frame that mostly
        belongs to the look before. Catches "go to this look" showing the
        previous item under the gaze."""
        v = self._viewer()
        start = int(self.loaded.rec.frame_at(self.loaded.looks[1].start))
        saved = self.loaded.looked[start]
        self.loaded.looked[start] = "card"      # as if most of it were card
        try:
            v.go_to_look(1)
        finally:
            self.loaded.looked[start] = saved
        self.assertEqual(v.frame_number, start + 1)

    def test_play_runs_to_the_end_and_stops_and_close_cancels(self):
        """Catches a timer left running after Pause or after the window
        closes, playback running past the last frame, and speed not being
        the video's own seconds."""
        v = self._viewer()
        v.play()
        self.assertTrue(v.playing)
        self.assertIsNotNone(v._timer)
        v.pause()
        self.assertIsNone(v._timer)
        v.playing, v._clock = True, v.seconds()
        v.advance(1.0)
        self.assertEqual(v.frame_number, 30)
        v.advance(60.0)
        self.assertEqual((v.frame_number, v.playing), (119, False))
        v.play()                            # at the end: starts over
        self.assertEqual(v.frame_number, 0)
        v.close()
        self.assertIsNone(v._timer)
        self.assertFalse(v.playing)

    def _with_eyes(self, seconds=1.5):
        """The loaded results, for a recording that also has eye files
        (kept in a folder of their own, so the other tests' recording
        stays without)."""
        folder = os.path.join(self.tmp, f"eye_files_{seconds}")
        if not os.path.isdir(folder):
            synthetic.write_eyes(folder, seconds=seconds)
        loaded = copy.copy(self.loaded)
        loaded.rec = copy.copy(self.loaded.rec)
        loaded.rec.data_path = folder
        return loaded

    def test_eye_boxes_cannot_be_ticked_without_eye_data(self):
        """Catches boxes offered for a recording with no eye video or
        eye state, which would show nothing or fail when ticked."""
        v = self._viewer()
        for box in (v.eyes_box, v.overlay_box, v.pupils_box):
            self.assertTrue(box.instate(["disabled"]))
        self.assertIsNone(v.eye_picture())
        v.eyes_var.set(True)
        v.pupils_var.set(True)
        v.eyes_changed()
        self.assertFalse(v.eyes_var.get() or v.pupils_var.get())
        self.assertIsNone(v.eye_shown)
        self.assertEqual(v.eye_label.winfo_manager(), "")

    def test_the_eye_panel_follows_the_boxes_and_the_video(self):
        """Catches the eye picture staying on another moment than the
        scene video's frame, the overlay box usable while the eyes are
        hidden (or staying ticked when they are hidden), the pupil discs
        needing the eyes shown, and the panel staying up when everything
        is unticked."""
        v = viewer.Viewer(self.root, self._with_eyes())
        v.win.withdraw()
        self.addCleanup(lambda: v.win.winfo_exists() and v.close())
        half, discs = eyes.HALF_WIDTH, eyes.PUPIL_HEIGHT
        self.assertTrue(v.eyes_box.instate(["!disabled"]))
        self.assertTrue(v.pupils_box.instate(["!disabled"]))
        self.assertTrue(v.overlay_box.instate(["disabled"]))
        self.assertIsNone(v.eye_shown)
        self.assertEqual(v.eye_label.winfo_manager(), "")

        v.eyes_var.set(True)
        v.eyes_changed()
        self.assertTrue(v.overlay_box.instate(["!disabled"]))
        self.assertEqual(v.eye_label.winfo_manager(), "pack")
        plain = v.eye_shown
        self.assertEqual(plain.shape, (half, 2 * half, 3))
        self.assertEqual(synthetic.eye_picture_number(plain), 0)
        for frame in (30, 12, 13, 40):
            v.show_frame(frame)
            self.assertEqual(
                synthetic.eye_picture_number(v.eye_shown),
                int(round(v.seconds() * synthetic.EYE_HZ)), f"frame {frame}")
        self.assertEqual((v._eye_photo.width(), v._eye_photo.height()),
                         (2 * half, half))

        v.overlay_var.set(True)
        v.eyes_changed()
        plain, drawn = eyes.panel(v.eyes, v.seconds(), True, False, False), \
            v.eye_shown
        self.assertGreater((plain != drawn).any(axis=2).sum(), 100)

        v.pupils_var.set(True)
        v.eyes_changed()
        self.assertEqual(v.eye_shown.shape, (half + discs, 2 * half, 3))
        self.assertEqual(v._eye_photo.height(), half + discs)

        v.eyes_var.set(False)                 # hiding the eyes
        v.eyes_changed()
        self.assertFalse(v.overlay_var.get())
        self.assertTrue(v.overlay_box.instate(["disabled"]))
        self.assertEqual(v.eye_shown.shape, (discs, 2 * half, 3))
        self.assertTrue((v.eye_shown == eyes.pupil_picture(
            v.eyes.state(v.seconds()))).all())

        v.pupils_var.set(False)
        v.eyes_changed()
        self.assertIsNone(v.eye_shown)
        self.assertEqual(v.eye_label.winfo_manager(), "")

        # Past the end of the eye data the panel goes dark; it does not
        # hold the last picture.
        v.eyes_var.set(True)
        v.eyes_changed()
        v.show_frame(90)
        self.assertFalse(v.eye_shown.any())
        v.show_frame(30)
        self.assertEqual(synthetic.eye_picture_number(v.eye_shown),
                         int(round(v.seconds() * synthetic.EYE_HZ)))
        v.close()
        self.assertIsNone(v.eyes._cap)

    def test_frame_buttons_and_arrow_keys_step_one_frame(self):
        """Catches a step of more or less than one frame, the two
        buttons (or keys) going the same way, stepping past either end
        of the video, playing carrying on after a step, and an arrow key
        on the slider moving twice (once by the slider itself)."""
        v = self._viewer()
        last = v.results.n_frames - 1
        v.show_frame(10)
        v.frame_on_button.invoke()
        self.assertEqual(v.frame_number, 11)
        self.assertIn("frame 11 of", v.time_var.get())
        self.assertAlmostEqual(float(v.slider.get()), 11)
        v.frame_back_button.invoke()
        v.frame_back_button.invoke()
        self.assertEqual(v.frame_number, 9)
        self.assertEqual((str(v.frame_back_button.cget("text")),
                          str(v.frame_on_button.cget("text"))),
                         ("◀ Frame", "Frame ▶"))
        # The ends: no further, and no wrapping round.
        v.show_frame(0)
        v.frame_back_button.invoke()
        self.assertEqual(v.frame_number, 0)
        v.show_frame(last)
        v.frame_on_button.invoke()
        self.assertEqual(v.frame_number, last)
        v.frame_back_button.invoke()
        self.assertEqual(v.frame_number, last - 1)
        # The arrow keys, anywhere in the window and on the slider.
        v.show_frame(50)
        press(v.win, "<Right>")
        self.assertEqual(v.frame_number, 51)
        press(v.win, "<Left>")
        press(v.win, "<Left>")
        self.assertEqual(v.frame_number, 49)
        self.assertEqual(press(v.slider, "<Right>"), "break")
        self.assertEqual(v.frame_number, 50)
        self.assertEqual(press(v.slider, "<Left>"), "break")
        self.assertEqual(v.frame_number, 49)
        # A step while playing stops the playing, one frame on.
        v.play()
        self.assertTrue(v.playing)
        v.frame_on_button.invoke()
        self.assertFalse(v.playing)
        self.assertIsNone(v._timer)
        self.assertEqual(str(v.play_button.cget("text")), "Play")
        self.assertEqual(v.frame_number, 50)

    def test_blinks_are_said_and_marked_on_the_timeline(self):
        """Catches "Blink" shown on frames outside a blink (or not on
        those inside), the timeline's marks at the wrong moments, and a
        blink row offered for a recording that lists no blinks."""
        plain = self._viewer()
        self.assertIsNone(plain.blinks)
        plain.show_frame(18)
        self.assertEqual(plain.blink_var.get(), "")
        plain.draw_timeline()
        self.assertEqual(plain.timeline.find_withtag("blink"), ())
        rows = len(self.loaded.names)
        self.assertEqual(int(plain.timeline.cget("height")),
                         viewer.ROW_HEIGHT * rows + 8)

        folder = os.path.join(self.tmp, "blink_files")
        os.makedirs(folder)
        synthetic.write_blinks(folder, [(0.5, 0.7), (2.0, 2.2)])
        loaded = copy.copy(self.loaded)
        loaded.rec = copy.copy(self.loaded.rec)
        loaded.rec.data_path = folder
        v = viewer.Viewer(self.root, loaded)
        v.win.withdraw()
        self.addCleanup(lambda: v.win.winfo_exists() and v.close())
        self.assertEqual(len(v.blinks), 2)
        self.assertEqual(int(v.timeline.cget("height")),
                         viewer.ROW_HEIGHT * (rows + 1) + 8)
        for frame, said in ((0, ""), (14, ""), (16, "Blink"), (20, "Blink"),
                            (22, ""), (61, "Blink"), (75, "")):
            v.show_frame(frame)
            self.assertEqual(v.blink_var.get(), said, f"frame {frame}")
        self.assertEqual(v.looking_var.get(), "Looking at: note")
        v._timeline_x = lambda seconds: 100 * seconds
        v.draw_timeline()
        marks = [v.timeline.coords(mark)
                 for mark in v.timeline.find_withtag("blink")]
        self.assertEqual([(round(m[0]), round(m[2])) for m in marks],
                         [(50, 70), (200, 220)])
        # In the row under the items' rows.
        top = 4 + rows * viewer.ROW_HEIGHT
        self.assertTrue(all(top <= m[1] < m[3] <= top + viewer.ROW_HEIGHT
                            for m in marks))

    def test_the_main_window_offers_the_viewer_once_a_recording_is_tracked(self):
        """Catches View results being dead for a recording tracked on an
        earlier day, and live for one that has nothing to show."""
        saved_path = settings.PATH
        settings.PATH = os.path.join(self.tmp, "settings.json")
        self.addCleanup(lambda: setattr(settings, "PATH", saved_path))
        w = window.Window(self.root)
        w.open_recording(self.folder)
        self.assertEqual(str(w.view_button.cget("state")), "normal")
        opened = w.view_results()
        self.assertIsInstance(opened, viewer.Viewer)
        opened.win.withdraw()
        opened.close()

        bare = synthetic.write_recording(
            os.path.join(self.tmp, "bare"),
            [synthetic.frame_of(synthetic.desk(), synthetic.view_of())] * 3,
            np.full((10, 2), 100.0))
        w.open_recording(bare)
        self.assertEqual(str(w.view_button.cget("state")), "disabled")
        shown = []
        saved = window.messagebox.showerror
        window.messagebox.showerror = lambda *a, **k: shown.append(a)
        try:
            self.assertIsNone(w.view_results())
        finally:
            window.messagebox.showerror = saved
        self.assertIn("Track", shown[-1][1])


if __name__ == "__main__":
    unittest.main()
