"""Frames suggested for a new angle from the glasses' movement data
(gaze_items/motion.py), and their ticks and buttons in the main window.
Windows are withdrawn and never shown; no update() is called."""

import os
import shutil
import tempfile
import unittest

import numpy as np

from gaze_items import motion, recording, settings, window
from tests import synthetic

# Still for a second; a turn of 30 degrees in half a second; still for a
# second; a slow drift of 5 degrees; still.
HEADINGS = [(0.0, 0.0), (1.0, 0.0), (1.5, 30.0), (2.5, 30.0), (3.0, 35.0),
            (4.0, 35.0)]
FRAMES = np.arange(120) / synthetic.FPS


def _turned(degrees):
    half = np.radians(degrees) / 2
    return np.array([np.cos(half), 0.0, 0.0, np.sin(half)])


def _samples(headings=HEADINGS, seconds=4.0):
    at = np.arange(int(seconds * 100)) / 100
    turn = np.array([synthetic.heading_at(headings, t) for t in at])
    return (at, np.abs(np.gradient(turn, at)),
            np.array([_turned(d) for d in turn]))


class TestSuggestions(unittest.TestCase):
    def test_a_frame_is_suggested_where_the_head_settles_somewhere_new(self):
        """Asked for: "when there is a notable change, mark the frames ... so
        i can skip through and find those unique angles". Catches a
        frame suggested in mid-turn (blurred), one for every still
        frame, one for a change too small to matter, and none at all
        for the way the head points at the start."""
        found = motion.suggest(FRAMES, *_samples())
        self.assertEqual(len(found.frames), 2)
        self.assertEqual(found.frames[0], 0)
        # The turn ends at 1.5 s; still for 0.2 s after: frame 51 or so.
        self.assertIn(found.frames[1], (51, 52, 53))
        # Turned back to where it began: nothing new.
        there_and_back = HEADINGS[:4] + [(3.0, 0.0), (4.0, 0.0)]
        self.assertEqual(len(motion.suggest(
            FRAMES, *_samples(there_and_back)).frames), 2)
        # A second new place is a third suggestion.
        on = HEADINGS[:4] + [(3.0, 60.0), (4.0, 60.0)]
        third = motion.suggest(FRAMES, *_samples(on)).frames
        self.assertEqual(len(third), 3)
        self.assertGreaterEqual(third[2], 96)             # 3.2 s
        self.assertEqual(motion.suggest([], *_samples()).frames, [])

    def test_a_suggestion_is_answered_by_a_view_near_it(self):
        """Catches a suggestion still offered after an angle was added
        on it (or on a frame where the head pointed the same way), one
        withdrawn because of a view far from it, and a saved item's view
        (which has no frame of this video) breaking it."""
        found = motion.suggest(FRAMES, *_samples())
        second = found.frames[1]
        self.assertEqual(found.open(), [0, second])
        self.assertEqual(found.open([10]), [second])       # same as frame 0
        self.assertEqual(found.open([110]), [0])           # 35: 5 from 30
        self.assertEqual(found.open([10, second]), [])
        self.assertEqual(found.open(["saved", 5000, -3]), [0, second])

    def test_the_angle_between_two_orientations(self):
        """Catches the half-angle being given, and a quaternion and its
        negative (the same orientation) being called far apart."""
        self.assertAlmostEqual(
            float(motion.angle_between(_turned(0), _turned(90))), 90.0, 4)
        self.assertAlmostEqual(
            float(motion.angle_between(_turned(40), -_turned(40))), 0.0, 4)
        self.assertEqual(motion.angle_between(
            np.array([_turned(0), _turned(20)]), _turned(50)).round(3)
            .tolist(), [50.0, 30.0])

    def test_stepping_through_them_stops_at_the_ends(self):
        self.assertEqual(motion.step([0, 52, 99], 52, 1), 99)
        self.assertEqual(motion.step([0, 52, 99], 60, -1), 52)
        self.assertIsNone(motion.step([0, 52, 99], 99, 1))
        self.assertIsNone(motion.step([0, 52, 99], 0, -1))
        self.assertIsNone(motion.step([], 5, 1))


class _Moved(unittest.TestCase):
    """A made-up 4 s recording whose movement file has the head turn as
    HEADINGS says, and a copy with no movement file."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="gaze_motion_")
        desk = synthetic.desk()
        frames = [synthetic.frame_of(desk, synthetic.view_of(shift=(n, 0)))
                  for n in range(120)]
        cls.plain = synthetic.write_recording(
            os.path.join(cls.tmp, "plain"), frames, np.full((80, 2), 400.0),
            even_times=True)
        cls.folder = os.path.join(cls.tmp, "moved")
        shutil.copytree(cls.plain, cls.folder)
        synthetic.write_motion(cls.folder, HEADINGS)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _copy(self, name, **how):
        folder = os.path.join(self.tmp, name)
        shutil.copytree(self.plain, folder)
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        synthetic.write_motion(folder, HEADINGS, **how)
        return folder


class TestTheFile(_Moved):
    def test_the_movement_file_is_read_onto_the_videos_clock(self):
        """Catches the samples' times not counted from the first frame
        (every suggestion would be on the wrong frame), the turn rate
        or the orientation read from the wrong fields, and a recording
        without the file being an error."""
        seconds, rate, turned = motion.read(recording.load(self.folder))
        self.assertEqual(len(seconds), 400)
        self.assertAlmostEqual(float(seconds[0]), 0.0, places=6)
        self.assertAlmostEqual(float(seconds[150]), 1.5, places=6)
        self.assertAlmostEqual(float(rate[125]), 60.0, delta=0.5)   # mid-turn
        self.assertLess(float(rate[50]), 0.01)
        self.assertAlmostEqual(float(motion.angle_between(
            turned[0], turned[200])), 30.0, delta=0.01)
        self.assertIsNone(motion.read(recording.load(self.plain)))
        self.assertIsNone(motion.for_recording(recording.load(self.plain)))
        found = motion.for_recording(recording.load(self.folder))
        self.assertEqual(len(found.frames), 2)
        self.assertIn(found.frames[1], (51, 52, 53))

    def test_the_files_own_description_of_its_fields_is_followed(self):
        """Catches a later Companion app's layout being read by this
        one's (orientations and turn rates swapped: nonsense, silently),
        samples with no orientation (all zeros) being used, and a file
        that cannot be read passing for one with nothing in it."""
        other = recording.load(self._copy("other", own_layout=True))
        _seconds, rate, turned = motion.read(other)
        self.assertAlmostEqual(float(rate[125]), 60.0, delta=0.5)
        self.assertAlmostEqual(float(motion.angle_between(
            turned[0], turned[200])), 30.0, delta=0.01)
        padded = recording.load(self._copy("zeros", zeros=7))
        self.assertEqual(len(motion.read(padded)[0]), 400)
        bad = self._copy("bad")
        with open(os.path.join(bad, "imu.dtype"), "w", encoding="utf-8") as f:
            f.write('[("timestamp_ns", "int64"), ("other", "float32")]')
        with self.assertRaises(motion.MotionError):
            motion.read(recording.load(bad))


class TestInTheWindow(_Moved):
    def setUp(self):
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

    def _window(self, folder=None):
        w = window.Window(self.root, restore=False)
        w.canvas.winfo_width = lambda: 800
        w.canvas.winfo_height = lambda: 600
        w.strip.winfo_width = lambda: 616          # 5 pixels a frame
        folder = folder or self.folder
        for name in (window.ITEMS_NAME, "stepwise.json"):
            path = os.path.join(folder, name)
            self.addCleanup(lambda path=path: os.path.exists(path)
                            and os.remove(path))
        self.assertTrue(w.open_recording(folder))
        return w

    def test_suggested_frames_are_ticked_and_stepped_through(self):
        """Catches the suggestions not reaching the strip, the buttons
        going to some other frame or past the ends, a click on a tick
        landing beside its frame, and a suggestion still offered once a
        view is marked on its frame."""
        w = self._window()
        first, second = w.suggested_frames()
        self.assertEqual(first, 0)
        self.assertEqual(len(w.strip.find_withtag("suggested")), 2)
        self.assertIn("2 suggested", w.references_var.get())
        self.assertEqual(w.go_to_suggested(1), second)
        self.assertEqual(w.frame_number, second)
        self.assertIsNone(w.go_to_suggested(1))
        self.assertEqual(w.go_to_suggested(-1), 0)
        w.strip_clicked(window.marking.strip_x(second, 120, 616) + 4)
        self.assertEqual(w.frame_number, second)
        w.add_item("card", (100, 100), (300, 250))         # a view here
        self.assertEqual(w.suggested_frames(), [0])
        self.assertEqual(len(w.strip.find_withtag("suggested")), 1)
        self.assertIn("1 suggested", w.references_var.get())

    def test_a_reference_tick_wins_a_click_near_both(self):
        """On a strip a pixel a frame wide, a view on frame 39 (in
        mid-turn, 12 degrees short of the suggestion on frame 52 or so,
        which therefore stays). Catches a click between the two, nearer
        the suggestion, going to it: the frame that holds work is the
        one a click near it is for."""
        w = self._window()
        w.strip.winfo_width = lambda: 135          # 1 pixel a frame
        second = w.suggested_frames()[1]
        w.show_frame(39)
        w.add_item("card", (100, 100), (300, 250))
        self.assertEqual(w.suggested_frames(), [0, second])
        w.show_frame(0)
        reach = window.marking.GRAB_RADIUS_PX
        x = window.marking.strip_x(39, 120, 135) + reach - 1
        self.assertLess(abs(window.marking.strip_x(second, 120, 135) - x),
                        reach - 1)                 # nearer the suggestion
        w.strip_clicked(x)
        self.assertEqual(w.frame_number, 39)
        w.strip_clicked(window.marking.strip_x(second, 120, 135) + reach - 1)
        self.assertEqual(w.frame_number, second)

    def test_no_movement_data_or_screen_mode_means_no_suggestions(self):
        """Catches a recording without the file (or with one that cannot
        be read) failing to open, and suggestions offered in screen mode,
        where there are no angles to add."""
        w = self._window(self.plain)
        self.assertEqual(w.suggested_frames(), [])
        self.assertIsNone(w.go_to_suggested(1))
        self.assertNotIn("suggested", w.references_var.get())
        bad = self._copy("unreadable")
        with open(os.path.join(bad, "imu.dtype"), "w", encoding="utf-8") as f:
            f.write('[("timestamp_ns", "int64"), ("other", "float32")]')
        broken = self._window(bad)
        self.assertEqual(broken.suggested_frames(), [])
        self.assertEqual(self.shown, [])
        moved = self._window()
        self.assertEqual(len(moved.suggested_frames()), 2)
        moved.mode.set(settings.MODE_SCREEN)
        moved._mode_changed()
        moved.show_frame()
        self.assertEqual(moved.suggested_frames(), [])
        self.assertEqual(moved.strip.find_withtag("suggested"), ())
        # Another recording's suggestions do not stay behind.
        moved.mode.set(settings.MODE_OBJECTS)
        moved._mode_changed()
        self.assertTrue(moved.open_recording(self.plain))
        self.assertEqual(moved.suggested_frames(), [])


if __name__ == "__main__":
    unittest.main()
