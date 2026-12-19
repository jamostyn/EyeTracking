"""Reference angles (gaze_items/angles.py), the tracker using every view
it has, and the launcher that cuts the app loose from its Terminal window
(gaze_items/launch.py). Nothing here starts the app or touches Terminal."""

import contextlib
import io
import os
import shutil
import subprocess
import tempfile
import unittest

import numpy as np

from gaze_items import angles, items, launch, recording, tracker
from tests import synthetic

# The camera straight on, then moved round the desk by these angles.
ANGLES = [0, 50, 65, 72]


class _Round(unittest.TestCase):
    """A four-frame recording: the desk seen straight on (frame 0) and
    from 50, 65 and 72 degrees round to one side (frames 1 to 3)."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="gaze_items_angles_")
        cls.desk = synthetic.desk()
        cls.views_from = [synthetic.view_from_side(a) for a in ANGLES]
        cls.frames = [synthetic.frame_of(cls.desk, t) for t in cls.views_from]
        cls.folder = synthetic.write_recording(
            os.path.join(cls.tmp, "rec"), cls.frames, np.full((20, 2), 400.0))
        cls.rec = recording.load(cls.folder)
        cls.marked = [items.View("card", 0, synthetic.true_quad(
            "card", cls.views_from[0]))]

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _error(self, location, frame, name="card"):
        truth = synthetic.true_quad(name, self.views_from[frame])
        return float(np.linalg.norm(location.outline - truth, axis=1).max())


class TestAngles(_Round):
    def test_more_angles_reach_where_one_view_cannot(self):
        """Asked for: "you look at objects from a few different angles and it
        considers those angles when identifying the object". From the
        straight-on view alone the card is not found at 72 degrees. With
        50 and then 65 degrees added as angles it is. Catches the added
        views not being used by the tracker, and an angle being added
        with an outline that is not on the item."""
        alone = tracker.Tracker(self.marked, {0: self.frames[0]})
        self.assertIsNone(alone.update(self.frames[3])["card"])

        first = angles.add_angle(self.rec, self.marked, 1)
        self.assertEqual((first.added, first.missing), (["card"], []))
        second = angles.add_angle(self.rec, first.views, 2)
        self.assertEqual(second.added, ["card"])
        self.assertEqual([(v.name, v.frame) for v in second.views],
                         [("card", 0), ("card", 1), ("card", 2)])
        for view in second.views[1:]:
            self.assertLess(np.linalg.norm(
                view.outline - synthetic.true_quad(
                    "card", self.views_from[view.frame]), axis=1).max(), 6.0)

        pictures = {i: self.frames[i] for i in (0, 1, 2)}
        found = tracker.Tracker(second.views, pictures).update(
            self.frames[3])["card"]
        self.assertIsNotNone(found)
        self.assertLess(self._error(found, 3), 8.0)

    def test_whatever_is_in_the_frame_is_taken_and_the_rest_is_named(self):
        """Asked for: "with whichever objects are in frame". The card and the
        plain square are in the frame taken from 35 degrees round; the
        note is marked on a frame of its own and is not. Catches an item out of the picture
        being given an outline anyway, one item's failure stopping the
        others, and nothing being said about what was not found."""
        there = synthetic.view_of(shift=(650, 0))
        side = synthetic.view_from_side(35)
        folder = synthetic.write_recording(
            os.path.join(self.tmp, "two"),
            [self.frames[0], synthetic.frame_of(self.desk, side),
             synthetic.frame_of(self.desk, there)],
            np.full((20, 2), 400.0))
        rec = recording.load(folder)
        marked = self.marked + [
            items.View("blank", 0, synthetic.true_quad(
                "blank", self.views_from[0])),
            items.View("note", 2, synthetic.true_quad("note", there))]
        result = angles.add_angle(rec, marked, 1)
        self.assertEqual(result.added, ["card", "blank"])
        self.assertEqual(result.missing, ["note"])
        self.assertEqual(len(result.views), 5)
        text = angles.report_text(result, 1)
        self.assertIn("card, blank", text)
        self.assertIn("Not found in this frame: note", text)

    def test_a_frame_is_one_angle_of_an_item_however_often_it_is_added(self):
        """Catches pressing the button twice on a frame giving every item
        two identical views of it (each costs time on every frame)."""
        once = angles.add_angle(self.rec, self.marked, 1)
        twice = angles.add_angle(self.rec, once.views, 1)
        self.assertEqual((twice.added, twice.already), ([], ["card"]))
        self.assertEqual(len(twice.views), len(once.views))
        self.assertIn("No item was found", angles.report_text(twice, 1))

    def test_with_no_items_it_says_to_find_some_first(self):
        """Catches the button crashing on a recording nobody has marked."""
        with self.assertRaises(items.ItemsError) as caught:
            angles.add_angle(self.rec, [], 1)
        self.assertIn("Find or mark", str(caught.exception))

    def test_a_reference_frame_is_searched_once_however_many_items_it_has(self):
        """Twelve items found on one frame used to search that frame
        twelve times before tracking could start. Catches that coming
        back."""
        calls = []
        real = tracker.features

        def counting(gray, params=tracker.DEFAULTS):
            calls.append(1)
            return real(gray, params)

        tracker.features = counting
        try:
            views = [items.View(n, 0, synthetic.true_quad(
                n, self.views_from[0])) for n in ("card", "blank")]
            views.append(items.View("card", 1, synthetic.true_quad(
                "card", self.views_from[1])))
            tracker.Tracker(views, {0: self.frames[0], 1: self.frames[1]})
        finally:
            tracker.features = real
        self.assertEqual(len(calls), 2)            # two frames, three views


class _Process:
    def __init__(self, code=None):
        self.code = code

    def poll(self):
        return self.code


class TestLaunch(unittest.TestCase):
    def setUp(self):
        self.started = []
        self._log = launch.LOG_PATH
        self._tmp = tempfile.mkdtemp(prefix="gaze_items_launch_")
        launch.LOG_PATH = os.path.join(self._tmp, "log.txt")

    def tearDown(self):
        launch.LOG_PATH = self._log
        shutil.rmtree(self._tmp, ignore_errors=True)

    def _popen(self, code=None):
        def popen(command, **options):
            self.started.append((command, options))
            if command[0] != "osascript":
                options["stderr"].write("could not import cv2\n")
            return _Process(code)
        return popen

    def test_the_app_is_cut_loose_and_the_window_that_started_it_closed(self):
        """Asked for: "when i run the command to launch it i want it to close
        automatically after the software opens". Catches the app being
        started still tied to the Terminal window (closing the window
        would close the app), and the window not being asked to close."""
        code = launch.detach("/dev/ttys004", popen=self._popen(),
                             sleep=lambda _s: None, out=io.StringIO())
        self.assertEqual(code, 0)
        (app, app_options), (closer, closer_options) = self.started
        self.assertEqual(app[1:], ["-m", "gaze_items"])
        self.assertTrue(app_options["start_new_session"])
        self.assertEqual(app_options["stdin"], subprocess.DEVNULL)
        self.assertEqual(app_options["cwd"], launch.PROJECT)
        self.assertEqual(closer[:2], ["osascript", "-e"])
        self.assertIn('"/dev/ttys004"', closer[2])
        self.assertTrue(closer_options["start_new_session"])

    def test_an_app_that_dies_at_once_leaves_the_window_open_with_the_reason(self):
        """A broken install. Catches the window closing on an app that
        never opened, leaving nothing on screen to say why."""
        said = io.StringIO()
        code = launch.detach("/dev/ttys004", popen=self._popen(code=1),
                             sleep=lambda _s: None, out=said)
        self.assertEqual(code, 1)
        self.assertEqual(len(self.started), 1)          # no closer
        self.assertIn("did not start", said.getvalue())
        self.assertIn("could not import cv2", said.getvalue())

    def test_only_the_launching_window_is_closed_and_only_if_it_is_alone(self):
        """Catches a launch typed into one tab of a working Terminal
        window taking the other tabs with it, a made-up tty reaching the
        script, and a launch with no Terminal trying to close one."""
        script = launch.close_script("/dev/ttys012")
        self.assertIn("(count of tabs of w) is 1", script)
        self.assertIn('tty of tab 1 of w is "/dev/ttys012"', script)
        for not_a_tty in (None, "", "not a tty", '/dev/ttys1" then beep'):
            self.assertIsNone(launch.close_script(not_a_tty))
        code = launch.detach("not a tty", popen=self._popen(),
                             sleep=lambda _s: None, out=io.StringIO())
        self.assertEqual((code, len(self.started)), (0, 1))

    def test_the_detach_option_detaches_instead_of_opening_the_window(self):
        """Catches the option being accepted and ignored: the app would
        open inside the Terminal window after all. (Both ways of opening
        are stood in for; no window opens here.)"""
        from gaze_items import __main__ as cli, window
        calls = []
        saved = (launch.detach, window.main)
        launch.detach = lambda tty=None, dev=False: calls.append(
            ("detach", tty, dev)) or 0
        window.main = lambda modes=(): calls.append(
            ("window", len(modes))) or 0
        try:
            self.assertEqual(cli.main(["--detach", "--close-terminal",
                                       "/dev/ttys007"]), 0)
            self.assertEqual(cli.main([]), 0)
            # The dev launcher's start keeps its dev features on (a copy
            # without them, like the released one, refuses --dev).
            has_dev = cli.dev_features() is not None
            if has_dev:
                from gaze_items import copying, table_copy
                from gaze_items.dev_only import table_format
                # --dev switches the table copy choice on: undone after.
                self.addCleanup(table_copy.use_table_format, None)
                self.addCleanup(copying.menu_extras.clear)
                self.assertEqual(cli.main(["--dev", "--detach"]), 0)
                self.assertEqual(cli.main(["--dev"]), 0)
                self.assertEqual(copying.menu_extras,
                                 [table_format.add_choices])
            else:
                with contextlib.redirect_stderr(io.StringIO()):
                    self.assertEqual(cli.main(["--dev"]), 1)
        finally:
            launch.detach, window.main = saved
        want = [("detach", "/dev/ttys007", False), ("window", 0)]
        if has_dev:
            want += [("detach", None, True), ("window", 1)]
        self.assertEqual(calls, want)

    def test_the_launcher_file_asks_for_exactly_that(self):
        """The double-click file and the code must agree on the options.
        Catches the file going back to running the app inside the
        Terminal window."""
        path = os.path.join(launch.PROJECT, "Gaze Items.command")
        with open(path, encoding="utf-8") as f:
            text = f.read()
        self.assertIn('-m gaze_items --detach --close-terminal "$(tty)"', text)
        self.assertNotIn("exec .venv", text)
        self.assertTrue(os.access(path, os.X_OK))


if __name__ == "__main__":
    unittest.main()
