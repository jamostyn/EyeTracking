"""The window (gaze_items/window.py): marking items and starting a run.
The Tk root is withdrawn and never shown; no update() is called."""

import os
import shutil
import tempfile
import types
import unittest

import numpy as np

from gaze_items import (catalog, catalog_window, cpu, discover, items,
                        recording, settings, window)
from tests import synthetic
from tests.test_catalog import age


def job_threads_run_at_once(test):
    """Make the window's job thread (`gently`, in Window._start) run at
    once on the calling thread, undone when `test` ends. Other threads are
    left real: `window.threading` is the one threading module, so a blanket
    stand-in also caught the speed log's sampling thread, which loops until
    the job ends and, run at once, never returned (the first CI hang)."""
    real_thread = window.threading.Thread

    class Now:
        def __init__(self, target, daemon, args):
            self.go = lambda: target(*args)

        def start(self):
            self.go()

    def thread(target, daemon, args):
        kind = Now if target.__name__ == "gently" else real_thread
        return kind(target=target, daemon=daemon, args=args)
    window.threading.Thread = thread
    test.addCleanup(setattr, window.threading, "Thread", real_thread)


class TestMarking(unittest.TestCase):
    def test_a_box_is_kept_in_video_pixels_whichever_way_it_was_dragged(self):
        """Catches a box dragged up-and-left coming out inside out, and a
        slip of the mouse or an unnamed box becoming an item."""
        marking = window.Marking()
        self.assertTrue(marking.add_box("phone", 7, (300, 200), (100, 50)))
        view, = marking.views
        self.assertEqual((view.name, view.frame), ("phone", 7))
        self.assertEqual(view.outline.tolist(),
                         [[100, 50], [300, 50], [300, 200], [100, 200]])
        self.assertFalse(marking.add_box("slip", 7, (10, 10), (15, 12)))
        self.assertFalse(marking.add_box("  ", 7, (10, 10), (200, 200)))
        self.assertFalse(marking.add_box(None, 7, (10, 10), (200, 200)))
        self.assertEqual(len(marking.views), 1)
        self.assertEqual(marking.rows(), ["phone   (frame 7)"])
        self.assertEqual(marking.on_frame(8), [])

    def test_clicking_the_first_dot_again_closes_the_shape(self):
        """Asked for: "i click dots and it draws the shape and it closes the
        shape when i click on the first dot again". Catches a click near
        the first dot adding another dot, the shape closing before it has
        three dots, and "near" being measured in video pixels (on a
        shrunken picture the target would be half the size it looks)."""
        draft = window.Draft()
        self.assertFalse(draft.click((100, 100), 0.5))
        self.assertFalse(draft.click((104, 100), 0.5))    # near, but 2 dots
        self.assertFalse(draft.click((300, 120), 0.5))
        self.assertEqual(len(draft.points), 3)
        self.assertFalse(draft.click((130, 100), 0.5))    # 15 px on screen
        self.assertEqual(len(draft.points), 4)
        self.assertTrue(draft.click((120, 100), 0.5))     # 10 px on screen
        self.assertEqual(len(draft.points), 4)            # the click itself
        draft.undo()                                      # is not a dot
        self.assertEqual(draft.points[-1], (300.0, 120.0))
        draft.clear()
        self.assertEqual(draft.points, [])

    def test_a_clicked_out_shape_is_kept_with_every_dot_in_order(self):
        """Catches a shape being stored as the box round it, and a shape
        with no name, too few dots or no size becoming an item."""
        marking = window.Marking()
        dots = [(10, 10), (200, 20), (220, 150), (120, 200), (15, 140)]
        self.assertTrue(marking.add_outline("mug", 4, dots))
        view, = marking.views
        self.assertEqual((view.name, view.frame), ("mug", 4))
        self.assertEqual(view.outline.tolist(), [list(map(float, d))
                                                 for d in dots])
        self.assertFalse(marking.add_outline("", 4, dots))
        self.assertFalse(marking.add_outline("two", 4, dots[:2]))
        self.assertFalse(marking.add_outline(
            "speck", 4, [(10, 10), (14, 10), (12, 13)]))
        self.assertEqual(len(marking.views), 1)

    def test_the_picture_is_fitted_whole_and_clicks_map_back(self):
        """The video is shown smaller than it is. Catches a box drawn on
        the shrunken picture being saved in canvas pixels -- it would land
        on the wrong part of every frame."""
        scale = window.fit((1600, 1200), (800, 900))
        self.assertAlmostEqual(scale, 0.5)
        self.assertEqual(window.to_video((400, 300), scale), (800.0, 600.0))
        self.assertAlmostEqual(window.fit((1600, 1200), (2000, 600)), 0.5)


class TestWindow(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="gaze_items_win_")
        desk = synthetic.desk()
        frames = [synthetic.frame_of(desk, synthetic.view_of(shift=(n * 4, 0)))
                  for n in range(12)]
        cls.folder = synthetic.write_recording(
            os.path.join(cls.tmp, "rec"), frames, np.full((80, 2), 400.0))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display available for tkinter")
        self.root.withdraw()
        self.addCleanup(self._destroy_root)
        # The app's own memory of what was open must not be read or
        # written by a test.
        self._settings = settings.PATH
        settings.PATH = os.path.join(self.tmp, "settings.json")
        if os.path.exists(settings.PATH):
            os.remove(settings.PATH)
        self.addCleanup(lambda: setattr(settings, "PATH", self._settings))
        saved = os.path.join(self.folder, window.ITEMS_NAME)
        if os.path.exists(saved):
            os.remove(saved)
        # A hidden window's canvas is one pixel wide, which would put
        # every position on it far outside the picture (and nothing can
        # be marked off the picture). Give it a size: half life-size.
        build = window.Window._build

        def sized(w):
            build(w)
            w.canvas.winfo_width = lambda: synthetic.FRAME[0] // 2
            w.canvas.winfo_height = lambda: synthetic.FRAME[1] // 2
        window.Window._build = sized
        self.addCleanup(lambda: setattr(window.Window, "_build", build))
        self.shown = []
        self._saved = (window.messagebox.showerror,
                       window.messagebox.showinfo)
        window.messagebox.showerror = lambda *a, **k: self.shown.append(a)
        window.messagebox.showinfo = lambda *a, **k: self.shown.append(a)
        self.addCleanup(lambda: (
            setattr(window.messagebox, "showerror", self._saved[0]),
            setattr(window.messagebox, "showinfo", self._saved[1])))

    def _destroy_root(self):
        import tkinter as tk
        try:
            self.root.destroy()
        except tk.TclError:                # a test closed it already
            pass

    def test_marking_an_item_saves_it_and_reopening_brings_it_back(self):
        """Catches marked items being lost when the window closes, a box
        saved for the wrong frame or in canvas pixels, and removing one
        not updating the file."""
        w = window.Window(self.root)
        self.assertTrue(w.open_recording(self.folder))
        self.assertEqual(len(w.rec.frame_times), 12)
        w.show_frame(5)
        self.assertNotAlmostEqual(w.scale, 1.0, places=2)
        self.assertTrue(w.add_item("card", (10, 10), (120, 90)))
        self.assertEqual(w.listbox.size(), 1)
        saved = items.load(os.path.join(self.folder, window.ITEMS_NAME))
        self.assertEqual((saved[0].name, saved[0].frame), ("card", 5))
        self.assertAlmostEqual(float(saved[0].outline[2][0]), 120 / w.scale,
                               delta=0.2)

        again = window.Window(self.root)
        again.open_recording(self.folder)
        self.assertEqual(again.marking.rows(), ["card   (frame 5)"])
        self.assertEqual(again.frame_number, 0)
        again.listbox.selection_set(0)
        again.remove_selected()
        self.assertEqual(again.marking.views, [])
        self.assertFalse(os.path.exists(
            os.path.join(self.folder, window.ITEMS_NAME)))

    def test_a_shape_is_clicked_out_on_the_picture_named_and_saved(self):
        """The whole gesture as the mouse does it: four dots, then the
        first again. Catches the dots being saved in screen pixels, the
        shape landing on another frame, an unnamed shape being kept, and
        a half-clicked shape following the slider onto another frame."""
        w = window.Window(self.root)
        w.open_recording(self.folder)
        w.show_frame(4)
        scale = w.scale
        clicks = [(30, 30), (150, 40), (160, 120), (40, 110)]
        for position in clicks:
            self.assertFalse(w.click_at(position))
        w.undo_dot()
        self.assertEqual(len(w.draft.points), 3)
        self.assertFalse(w.click_at(clicks[3]))
        self.assertTrue(w.click_at((32, 31)))              # on the first dot
        self.assertTrue(w.finish_outline("mug"))
        self.assertEqual(w.draft.points, [])
        saved, = items.load(os.path.join(self.folder, window.ITEMS_NAME))
        self.assertEqual((saved.name, saved.frame, len(saved.outline)),
                         ("mug", 4, 4))
        self.assertAlmostEqual(float(saved.outline[1][0]), 150 / scale,
                               delta=0.2)
        self.assertAlmostEqual(float(saved.outline[2][1]), 120 / scale,
                               delta=0.2)

        for position in clicks[:3]:
            w.click_at(position)
        self.assertFalse(w.finish_outline(None))           # no name given
        self.assertEqual((w.draft.points, len(w.marking.views)), ([], 1))
        for position in clicks[:2]:
            w.click_at(position)
        w.show_frame(7)                                    # another frame
        self.assertEqual(w.draft.points, [])
        w.click_at(clicks[0])
        w.abandon_outline()
        self.assertEqual(w.draft.points, [])

    def test_a_folder_that_is_not_a_recording_is_refused_with_a_reason(self):
        """Catches the wrong folder leaving the window half-loaded."""
        w = window.Window(self.root)
        self.assertFalse(w.open_recording(self.tmp))
        self.assertIsNone(w.rec)
        self.assertIn("scene video", self.shown[-1][1])

    def test_renaming_fixes_a_name_and_the_same_name_joins_two_items(self):
        """The detector's names are guesses ("cell phone" for a wallet),
        and one thing can be listed twice. Catches Rename changing only
        one view of an item, an empty name being accepted, and the file
        not following."""
        w = window.Window(self.root)
        w.open_recording(self.folder)
        w.show_frame(2)
        w.add_item("cell phone 1", (10, 10), (120, 90))
        w.add_item("cell phone 2", (200, 10), (320, 90))
        w.show_frame(6)
        w.add_item("cell phone 2", (210, 10), (330, 90))
        self.assertFalse(w.rename_item(0, "  "))
        self.assertTrue(w.rename_item(1, "wallet"))
        self.assertEqual(w.marking.rows(), [
            "cell phone 1   (frame 2)", "wallet   (frame 2)",
            "wallet   (angle, frame 6)"])
        self.assertTrue(w.rename_item(0, "wallet"))
        saved = items.load(os.path.join(self.folder, window.ITEMS_NAME))
        self.assertEqual(items.names(saved), ["wallet"])
        self.assertEqual(len(saved), 3)

    def test_add_this_angle_lists_the_new_views_and_saves_them(self):
        """Catches the button adding nothing to the list, not saving, or
        saying nothing about what it did; and crashing when no item has
        been marked yet."""
        w = window.Window(self.root)
        w.open_recording(self.folder)
        self.assertIsNone(w.add_angle())                   # nothing marked
        self.assertIn("Find or mark", self.shown[-1][1])
        w.show_frame(0)
        scale = w.scale
        card = synthetic.true_quad("card", synthetic.view_of())
        w.add_item("card", tuple(card[0] * scale), tuple(card[2] * scale))
        w.show_frame(8)                                    # the camera has moved on
        result = w.add_angle()
        self.assertEqual(result.added, ["card"])
        self.assertEqual(w.marking.rows(), ["card   (frame 0)",
                                            "card   (angle, frame 8)"])
        saved = items.load(os.path.join(self.folder, window.ITEMS_NAME))
        self.assertEqual([v.frame for v in saved], [0, 8])
        truth = synthetic.true_quad("card", synthetic.view_of(shift=(32, 0)))
        self.assertLess(float(abs(saved[1].outline - truth).max()), 8.0)
        self.assertIn("reference angle for: card", self.shown[-1][1])

    def test_an_angle_added_by_mistake_can_be_taken_back(self):
        """Asked for: "there needs to be a way to remove angles added by
        mistake". Catches the button removing the item itself (its first
        view) along with the angle, leaving the angle in the saved file,
        and saying nothing when there is no angle on the frame."""
        w = window.Window(self.root)
        w.open_recording(self.folder)
        w.show_frame(0)
        scale = w.scale
        card = synthetic.true_quad("card", synthetic.view_of())
        w.add_item("card", tuple(card[0] * scale), tuple(card[2] * scale))
        w.show_frame(8)
        w.add_angle()
        self.assertEqual(len(w.marking.views), 2)
        self.assertEqual(w.remove_angle(), ["card"])
        self.assertEqual(w.marking.rows(), ["card   (frame 0)"])
        saved = items.load(os.path.join(self.folder, window.ITEMS_NAME))
        self.assertEqual([v.frame for v in saved], [0])
        self.assertIn("no longer an angle for: card", self.shown[-1][1])
        w.show_frame(0)                    # the item's own frame: not an angle
        self.assertEqual(w.remove_angle(), [])
        self.assertEqual(len(w.marking.views), 1)
        self.assertIn("No angle to remove", self.shown[-1][1])

    def _with_card_and_an_angle(self):
        """A window on the recording with the card marked on frame 0 and
        frame 8 added as an angle; its strip 600 pixels wide."""
        w = window.Window(self.root)
        w.open_recording(self.folder)
        w.strip.winfo_width = lambda: 600
        w.show_frame(0)
        card = synthetic.true_quad("card", synthetic.view_of())
        w.add_item("card", tuple(card[0] * w.scale), tuple(card[2] * w.scale))
        w.show_frame(8)
        w.add_angle()
        return w

    def test_the_strip_and_the_angle_buttons_go_to_the_reference_frames(self):
        """Asked for: "a way to see where the angles are and quickly navigate
        to them". Catches the buttons doing nothing or overshooting, a
        click a few pixels off a tick missing it, the list not showing
        which entries are on the frame on show, and the strip acting in
        screen mode, which has no angles."""
        from gaze_items import marking
        w = self._with_card_and_an_angle()
        self.assertEqual(w.references_var.get(),
                         "2 reference frames, 1 of them angles")
        w.show_frame(3)
        self.assertEqual(w.go_to_reference(1), 8)
        self.assertEqual(w.frame_number, 8)
        self.assertIsNone(w.go_to_reference(1))            # the last one
        self.assertEqual(w.go_to_reference(-1), 0)
        self.assertEqual(w.frame_number, 0)
        self.assertEqual(w.listbox.itemcget(0, "background"), "#fff3c4")
        self.assertEqual(w.listbox.itemcget(1, "background"), "")

        tick = marking.strip_x(8, len(w.rec.frame_times), 600)
        w.strip_clicked(tick + 5)                          # near the tick
        self.assertEqual(w.frame_number, 8)
        self.assertEqual(w.listbox.itemcget(1, "background"), "#fff3c4")
        w.strip_clicked(marking.strip_x(4, len(w.rec.frame_times), 600))
        self.assertEqual(w.frame_number, 4)                # between ticks

        # As if the video were three thousand frames long: a pixel of the
        # strip is then five frames, and a click six pixels off the tick
        # must still land on the reference frame, not thirty frames on.
        w.rec.frame_times = np.arange(3000) / 30.0
        w.strip_clicked(marking.strip_x(8, 3000, 600) + 6)
        self.assertEqual(w.frame_number, 8)
        w.show_frame(4)

        w.mode.set(settings.MODE_SCREEN)
        w._mode_changed()
        self.assertIsNone(w.go_to_reference(1))
        w.strip_clicked(tick)
        self.assertEqual(w.frame_number, 4)

    def test_dragging_a_corner_adjusts_the_outline_and_saves_it(self):
        """Asked for: "to modify". Catches a drag near a corner starting a new
        box instead, the adjusted outline not reaching the file, the
        item's other view being moved with it, and a corner being
        grabbed while a shape is being clicked out (the click would
        vanish)."""
        w = self._with_card_and_an_angle()
        scale = w.scale
        # (The window is never shown, so its picture is tiny: positions
        # are worked out in video pixels and scaled, as the mouse's are.)
        corner = w.marking.views[1].outline[2].copy()      # the angle's
        there = (float(corner[0] + 3) * scale, float(corner[1] - 2) * scale)
        self.assertTrue(w.grab_at(there))
        self.assertEqual(w._grabbed, (1, 2))
        w.drag_to((float(corner[0] + 40) * scale,
                   float(corner[1] + 25) * scale))
        w.drop()
        self.assertIsNone(w._grabbed)
        saved = items.load(os.path.join(self.folder, window.ITEMS_NAME))
        self.assertAlmostEqual(float(saved[1].outline[2][0]),
                               float(corner[0]) + 40, delta=0.2)
        self.assertAlmostEqual(float(saved[1].outline[2][1]),
                               float(corner[1]) + 25, delta=0.2)
        # Its other corners are where they were (the file keeps one
        # decimal place).
        self.assertLess(float(abs(
            saved[1].outline[[0, 1, 3]]
            - w.marking.views[1].outline[[0, 1, 3]]).max()), 0.06)
        first = synthetic.true_quad("card", synthetic.view_of())
        self.assertLess(float(abs(saved[0].outline - first).max()), 3.0)

        # The same through the mouse: a press on a corner takes the
        # corner; it does not begin a box or a dot.
        class At:
            def __init__(self, x, y):
                self.x, self.y = x, y
        moved = w.marking.views[1].outline[0].copy()
        w._press(At(float(moved[0]) * scale, float(moved[1]) * scale))
        self.assertEqual(w._grabbed, (1, 0))
        self.assertIsNone(w._drag_start)
        w._motion(At(float(moved[0] - 30) * scale, float(moved[1]) * scale))
        w._release(At(float(moved[0] - 30) * scale, float(moved[1]) * scale))
        self.assertEqual(len(w.marking.views), 2)          # no new item
        self.assertEqual(w.draft.points, [])
        saved = items.load(os.path.join(self.folder, window.ITEMS_NAME))
        self.assertAlmostEqual(float(saved[1].outline[0][0]),
                               float(moved[0]) - 30, delta=0.2)

        # Twenty pixels of SCREEN away from the nearest corner: out of
        # reach, however small the picture.
        moved = w.marking.views[1].outline[2]
        self.assertFalse(w.grab_at((float(moved[0]) * scale + 20,
                                    float(moved[1]) * scale + 20)))
        w.click_at((300 * scale, 40 * scale))              # a shape begun
        moved = w.marking.views[1].outline[2]
        self.assertFalse(w.grab_at((float(moved[0]) * scale,
                                    float(moved[1]) * scale)))
        w.abandon_outline()

    def test_back_and_forward_only_move_and_change_nothing(self):
        """Asked for: Back and Forward in every window. Catches Back returning
        to where the jump landed instead of where the person was (a slid
        frame), a step made by sliding, Forward kept after a new jump,
        buttons not greyed with nowhere to go or during a run, and Back
        or Forward touching the items, Undo or Redo."""
        w = self._with_card_and_an_angle()          # frames 0 and 8
        w.show_frame(3)                             # slid, no step
        self.assertEqual(w.go_to_reference(1), 8)
        self.assertEqual(self._nav(w), ("normal", "disabled"))
        saved = open(w.items_path(), "rb").read()
        undo = (w.history.can_undo(), w.history.can_redo())
        rows = w.marking.rows()
        self.assertTrue(w.go_back())
        self.assertEqual(w.frame_number, 3)
        self.assertEqual(self._nav(w), ("disabled", "normal"))
        self.assertTrue(w.go_forward())
        self.assertEqual(w.frame_number, 8)
        self.assertEqual(open(w.items_path(), "rb").read(), saved)
        self.assertEqual((w.history.can_undo(), w.history.can_redo()), undo)
        self.assertEqual(w.marking.rows(), rows)
        w.go_back()
        w.strip_clicked(0)                          # a new jump
        self.assertEqual(self._nav(w)[1], "disabled")
        w._busy = True
        w._show_nav()
        self.assertEqual(self._nav(w), ("disabled", "disabled"))
        self.assertFalse(w.go_back())

    def test_back_to_another_recording_opens_it_and_skips_one_that_is_gone(self):
        """Catches Back changing recording without opening it as by hand,
        starting a run, and stopping at a recording that is no longer
        there."""
        desk = synthetic.desk()
        frames = [synthetic.frame_of(desk, synthetic.view_of(shift=(n * 4, 0)))
                  for n in range(12)]
        other = synthetic.write_recording(
            os.path.join(self.tmp, "rec2"), frames, np.full((80, 2), 400.0))
        gone = synthetic.write_recording(
            os.path.join(self.tmp, "rec3"), frames, np.full((80, 2), 400.0))
        w = window.Window(self.root)
        w.open_recording(self.folder)
        w.show_frame(5)
        w.open_recording(gone)
        w.open_recording(other)
        w._start = lambda *a, **k: self.fail("Back must not start a run")
        shutil.rmtree(gone)
        self.assertTrue(w.go_back())
        self.assertTrue(os.path.samefile(w.rec.path, self.folder))   # past the gone one
        self.assertEqual(w.frame_number, 5)
        self.assertTrue(w.go_forward())
        self.assertTrue(os.path.samefile(w.rec.path, other))
        self.assertEqual(self._nav(w), ("normal", "disabled"))

    def test_back_returns_to_the_mode_and_keys_are_not_undos(self):
        """Catches a mode change not being a step, and Back or Forward
        sharing a key with Undo or Redo."""
        from gaze_items import nav_buttons
        w = window.Window(self.root)
        w.open_recording(self.folder)
        w.mode.set(settings.MODE_SCREEN)
        w._mode_changed()
        self.assertTrue(w.go_back())
        self.assertEqual(w.mode.get(), settings.MODE_OBJECTS)
        self.assertTrue(w.go_forward())
        self.assertEqual(w.mode.get(), settings.MODE_SCREEN)
        for key in nav_buttons.keys():
            self.assertTrue(w.root.bind(key))
        undo_keys = ("<Command-z>", "<Control-z>", "<Command-Shift-z>",
                     "<Command-Z>", "<Control-Shift-z>", "<Control-Z>",
                     "<Control-y>")
        self.assertFalse(set(nav_buttons.keys()) & set(undo_keys))

    @staticmethod
    def _nav(w):
        return (str(w.nav.back_button.cget("state")),
                str(w.nav.forward_button.cget("state")))

    def test_it_reopens_where_it_was_closed(self):
        """Asked for: "make it remember where the file [was] last time it was
        closed". Catches the next launch opening empty, on the wrong
        frame or in the other mode; and a remembered recording that has
        since been moved stopping the app from opening."""
        first = window.Window(self.root)
        first.open_recording(self.folder)
        first.show_frame(7)
        first.mode.set(settings.MODE_SCREEN)
        first.close()
        import tkinter as tk
        with self.assertRaises(tk.TclError):           # the window is gone
            self.root.winfo_exists()
        self.root = tk.Tk()
        self.root.withdraw()
        again = window.Window(self.root)
        self.assertEqual(again.rec.path, self.folder)
        self.assertEqual(again.frame_number, 7)
        self.assertTrue(again.screen_mode())
        again.close()

        # The remembered folder has gone, or is still there but no longer
        # holds a recording: either way the app just opens empty.
        emptied = os.path.join(self.tmp, "emptied")
        os.makedirs(emptied, exist_ok=True)
        for remembered in (os.path.join(self.tmp, "gone"), emptied):
            settings.save({"last_recording": remembered, "last_frame": 3})
            self.root = tk.Tk()
            self.root.withdraw()
            empty = window.Window(self.root)
            self.assertIsNone(empty.rec)
            self.assertEqual(self.shown, [])           # no complaint
            self.root.destroy()

    def test_the_line_above_the_picture_says_how_to_outline_an_item(self):
        """A colleague on Windows (10 Dec) could "only create square"
        items: he dragged, got boxes, and nothing in sight said that a
        shape is clicked out (the side text that says so ends below the
        window's bottom edge). Catches the line being missing or empty,
        not following the shape under way (how many dots, when it can be
        closed), or telling how to draw where nothing can be drawn (no
        recording, screen mode); and a slip of a drag bringing up the
        name box for a box too small to keep."""
        w = window.Window(self.root)
        self.assertEqual(w.how_var.get(), "")              # no recording
        w.open_recording(self.folder)
        w.show_frame(4)
        self.assertEqual(w.how_var.get(), window.HOW_IDLE)
        for said in ("click round its edge", "click the first dot",
                     "drag for a box"):
            self.assertIn(said, window.HOW_IDLE)
        w.click_at((30, 30))
        self.assertTrue(w.how_var.get().startswith(
            "1 dot down: click on round the edge (a shape needs 3 dots"))
        w.click_at((150, 40))
        self.assertTrue(w.how_var.get().startswith("2 dots down: click on"))
        w.click_at((160, 120))
        self.assertTrue(w.how_var.get().startswith(
            "3 dots down: click the first dot (ringed) to close"))
        w.undo_dot()
        self.assertTrue(w.how_var.get().startswith("2 dots down"))
        w.abandon_outline()
        self.assertEqual(w.how_var.get(), window.HOW_IDLE)
        w.mode.set(settings.MODE_SCREEN)
        w._mode_changed()
        self.assertEqual(w.how_var.get(), "")
        w.mode.set(settings.MODE_OBJECTS)
        w._mode_changed()
        self.assertEqual(w.how_var.get(), window.HOW_IDLE)

        # The mouse as it comes: a press, and a release somewhere else.
        asked = []
        w.ask_name = lambda parent, names: asked.append(True) or "patch"

        def at(x, y):
            return types.SimpleNamespace(x=x, y=y)

        w._press(at(200, 100))
        w._release(at(208, 103))       # a drag, but 6 video pixels tall
        self.assertEqual((asked, len(w.marking.views), w.draft.points),
                         ([], 0, []))
        w._press(at(200, 100))
        w._release(at(300, 180))
        self.assertEqual((asked, len(w.marking.views)), ([True], 1))

    def test_a_job_is_run_gently_on_the_cores_chosen(self):
        """Catches a job started outside cpu.eased (full priority: the
        complaint that nothing else could be done meanwhile), the choice
        of cores not reaching the job or not being remembered, a
        damaged settings file leaving the box empty, and the work or
        what it was given being lost on the way."""
        w = window.Window(self.root)
        self.assertEqual(w.cores_var.get(), cpu.LABELS[cpu.ALL])
        self.assertEqual(list(w.cores_box.cget("values")),
                         [cpu.LABELS[level] for level in cpu.LEVELS])
        w.cores_var.set(cpu.LABELS[cpu.HALF])
        w.cores_chosen()
        self.assertEqual(settings.load()["cores"], cpu.HALF)
        again = window.Window(self.root)
        self.assertEqual(again.cores_level(), cpu.HALF)

        job_threads_run_at_once(self)
        seen = []
        again._start("Tracking…", lambda *given: seen.append(
            (given, cpu.at_once(), cpu._jobs)), "a", 2)
        self.assertEqual(seen, [(("a", 2), cpu.at_once(cpu.HALF), 1)])
        self.assertEqual(cpu._jobs, 0)                 # and it is over
        again.handle(("failed", ValueError("stopped")))

        settings.save({"cores": "lots"})
        self.assertEqual(window.Window(self.root).cores_level(), cpu.ALL)

    def test_which_frames_are_searched_is_chosen_kept_and_handed_on(self):
        """Catches the "Search" box offering something the run does not
        do, the choice not reaching Track's run or not being remembered,
        and a damaged settings file choosing for the person."""
        w = window.Window(self.root)
        w.open_recording(self.folder)
        self.assertEqual(list(w.every_box.cget("values")),
                         ["every frame", "every 2nd frame",
                          "every 3rd frame"])
        self.assertEqual(w.every_step(), 1)
        started = []
        w._start = lambda status, work, *args: started.append(args)
        w.track()
        self.assertEqual(started[-1][-1], 1)
        w.every_var.set("every 3rd frame")
        w.every_chosen()
        self.assertEqual(settings.load()["every"], 3)
        w.track()
        self.assertEqual(started[-1][-1], 3)
        seen = []

        def run(*given, **named):
            seen.append(named["every"])
            raise ValueError("stop here")
        real = window.pipeline.run
        window.pipeline.run = run
        self.addCleanup(setattr, window.pipeline, "run", real)
        w._work(*started[-1])
        self.assertEqual(seen, [3])
        self.assertEqual(window.Window(self.root).every_step(), 3)
        for damaged in (7, "often", None):
            settings.save({"every": damaged})
            self.assertEqual(window.Window(self.root).every_step(), 1)

    def test_a_speed_log_is_kept_when_ticked_and_the_person_told_where(self):
        """Catches a job run without its log when the box is ticked, a
        log kept when it is not, the log landing outside the person's
        own folder, the person never told where it is, and one job's
        log being claimed by the next job."""
        import types
        from gaze_items import speedlog
        home = os.path.join(self.tmp, "home_speed")
        w = window.Window(self.root)
        w.files_home = home

        job_threads_run_at_once(self)
        on, said = [], []
        w._show_summary = said.append
        done = types.SimpleNamespace(out_dir=self.tmp, summary="All found.")

        w._start("Tracking…", lambda: on.append(speedlog.on()))
        w.handle(("done", done))
        self.assertEqual((on, said), ([False], ["All found."]))
        self.assertFalse(os.path.exists(speedlog.folder(home)))

        w.speed_log_var.set(True)
        w.cores_var.set(cpu.LABELS[cpu.HALF])
        w._start("Tracking…", lambda: on.append(speedlog.on()))
        kept, = os.listdir(speedlog.folder(home))
        path = os.path.join(speedlog.folder(home), kept)
        with open(path, encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(on, [False, True])
        self.assertIn("job: Tracking\n", text)
        self.assertIn("cores allowed: half the cores (", text)
        self.assertIn("# priority: ", text)
        self.assertIn("in all:", text)                 # closed with the job
        w.handle(("done", done))
        self.assertEqual(said[-1], f"All found.\nSpeed log: {path}\n")
        w.speed_log_var.set(False)
        w._start("Tracking…", lambda: None)
        w.handle(("done", done))
        self.assertEqual(said[-1], "All found.")       # not the last job's
        w.speed_log_var.set(True)
        w._start("Finding items…", lambda: None)
        w.handle(("failed", ValueError("stopped")))
        self.assertEqual(w.status_var.get(),
                         'Failed.  Speed log kept (in "Speed logs").')

    def test_track_with_nothing_listed_says_it_is_the_gaze_only(self):
        """Asked first: the tool is "supposed to be tracking the items"
        itself; later: "i should be able to process a video without
        selecting any objects without it auto finding them for me". So
        Track finds nothing by itself and Find items is the button for
        it. Catches Track refusing to start with no item marked, saying
        it will find them, or not saying the run will have none; and the
        items Find items found not being listed afterwards. (The work
        itself is stood in for: no thread runs.)"""
        w = window.Window(self.root)
        w.open_recording(self.folder)
        started = []
        w._start = lambda status, work, *args: started.append((status, work))
        w.track()
        self.assertEqual(started[-1][0],
                         "Tracking (no items listed: gaze only)…")
        w.add_item("card", (10, 10), (120, 90))
        w.track()
        self.assertEqual(started[-1][0], "Tracking…")
        w.find_button.invoke                       # exists
        found = discover.Found(
            [items.View("laptop 1", 3, items.box_quad(50, 60, 200, 150))],
            [("laptop 1", 1, 5, True)])
        w._busy = True
        w.handle(("found", found))
        self.assertFalse(w._busy)
        self.assertEqual(w.marking.rows(), ["laptop 1   (frame 3)"])
        self.assertIn("laptop 1", self.shown[-1][1])

    def _home(self, *dropped):
        """A fresh home for the Inbox and Recordings, with a copy of the
        recording dropped in the Inbox under each name given."""
        home = tempfile.mkdtemp(prefix="home_", dir=self.tmp)
        catalog.prepare(home)
        for n, name in enumerate(dropped):
            folder = os.path.join(catalog.inbox(home), name)
            shutil.copytree(self.folder, folder)
            synthetic.write_info(
                folder, f"{n}{n}{n}{n}{n}{n}{n}{n}-made-up",
                synthetic.START_NS + n * 3_600_000_000_000, 75.0, "Ada")
            age(folder)
        return home

    def test_scan_inbox_brings_recordings_in_and_lists_them(self):
        """Catches the button scanning somewhere other than the Inbox,
        the list not showing what was just brought in, Open opening
        another recording than the one selected, and a scan that fails
        passing without a word."""
        w = window.Window(self.root)
        w.files_home = self._home("from phone", "later one")
        box = w.scan_inbox()
        box.win.withdraw()
        self.assertEqual(str(box.win.wm_transient()), str(self.root))
        self.assertIn("2 recordings brought in", box.said_var.get())
        rows = box.tree.get_children()
        self.assertEqual(len(rows), 2)
        listed = catalog.entries(w.files_home)
        self.assertEqual([box.tree.set(row, "folder") for row in rows],
                         [e.name for e in listed])
        self.assertEqual(box.tree.set(rows[0], "wearer"), "Ada")
        self.assertEqual(box.tree.set(rows[0], "length"), "1:15")
        self.assertEqual(box.tree.set(rows[0], "tracked"), "")
        self.assertEqual(box.tree.set(rows[1], "when"),
                         catalog_window.when(synthetic.START_NS))
        self.assertIn(box.selected(), [e.path for e in listed])
        box.tree.selection_set(rows[1])
        box.open_selected()
        self.assertFalse(box.win.winfo_exists())
        self.assertEqual(w.rec.path, listed[1].path)
        self.assertEqual(w.rec.data_path,
                         os.path.join(listed[1].path, recording.RAW_FOLDER))
        self.assertEqual(self.shown, [])

        # Nothing new: said so, with where to drop things.
        box = w.scan_inbox()
        box.win.withdraw()
        self.assertIn("Nothing new in the Inbox", box.said_var.get())
        self.assertIn(catalog.inbox(w.files_home), box.said_var.get())
        self.assertEqual(len(box.tree.get_children()), 2)
        box.win.destroy()

        blocked = os.path.join(self.tmp, "a file in the way")
        with open(blocked, "w") as f:
            f.write("x")
        w.files_home = blocked
        self.assertIsNone(w.scan_inbox())
        self.assertEqual(self.shown[-1][0], "Scan inbox")

    def test_the_recordings_box(self):
        """Catches Open with nothing selected opening something (or
        closing the box), the box's own Scan button not listing what it
        brought in, and Show inbox folder pointing somewhere else."""
        opened, revealed = [], []
        home = self._home()
        box = catalog_window.RecordingsBox(
            self.root, opened.append, home, reveal=revealed.append,
            said="hello")
        box.win.withdraw()
        self.assertEqual(box.said_var.get(), "hello")
        self.assertEqual(box.tree.get_children(), ())
        box.open_selected()
        self.assertEqual(opened, [])
        self.assertTrue(box.win.winfo_exists())
        self.assertIn("Select a recording", box.said_var.get())
        shutil.rmtree(catalog.inbox(home))
        box.show_inbox()
        self.assertEqual(revealed, [catalog.inbox(home)])
        self.assertTrue(os.path.isdir(catalog.inbox(home)))
        dropped = os.path.join(catalog.inbox(home), "dropped")
        shutil.copytree(self.folder, dropped)
        age(dropped)
        box.scan()
        self.assertIn("1 recording brought in: dropped", box.said_var.get())
        row, = box.tree.get_children()
        self.assertEqual(box.tree.selection(), (row,))
        self.assertEqual(box.tree.set(row, "when"), "")
        self.assertEqual(box.tree.set(row, "length"), "")
        box.open_selected()
        self.assertEqual(opened,
                         [os.path.join(catalog.recordings(home), "dropped")])
        self.assertEqual(catalog_window.length(59.9), "0:59")
        self.assertEqual(catalog_window.length(3725), "62:05")

    def test_a_finished_or_failed_run_unlocks_the_window(self):
        """Catches a failure in the run being lost in its thread, and the
        window staying locked after a run ends."""
        w = window.Window(self.root)
        w.open_recording(self.folder)
        w._busy = True
        w.handle(("progress", 30, 120))
        self.assertTrue(w._busy)
        w.handle(("failed", ValueError("the video ended early")))
        self.assertFalse(w._busy)
        self.assertIn("the video ended early", self.shown[-1][1])

        class Result:
            out_dir, summary = os.path.join(self.tmp, "out"), "card  100%"
        w._busy = True
        w.handle(("done", Result))
        self.assertFalse(w._busy)
        self.assertEqual(w.results_dir, Result.out_dir)
        self.assertEqual(str(w.open_button.cget("state")), "normal")
        w.summary_window.withdraw()


if __name__ == "__main__":
    unittest.main()
