"""What the person sets up for an object in a region (gaze_items/region.py):
the set-up file, kept and checked."""

import json
import os
import tempfile
import unittest

from gaze_items import items, region, region_pipeline, region_window


class TestSetUp(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)

    def test_the_set_up_is_kept_and_a_bad_one_is_refused_in_plain_words(self):
        """Catches region.json not reading back as written, a size typed
        as text being kept as text, and a set-up the run cannot use
        getting through to it."""
        setup = region.Setup("table", "cup", region.KIND_CORNERS, "120",
                              "80", " cm ")
        region.save_setup(self._tmp.name, setup)
        self.assertEqual(region.load_setup(self._tmp.name),
                         region.Setup("table", "cup", region.KIND_CORNERS,
                                       120.0, 80.0, "cm"))
        for bad, says in (
                (setup._replace(object="table"), "both the region"),
                (setup._replace(width="wide"), "as numbers"),
                (setup._replace(height=0), "more than 0"),
                (setup._replace(kind="cube"), "Unknown kind"),
                (setup._replace(region=""), "Choose the region")):
            with self.assertRaises(region.RegionError) as caught:
                region.check(bad)
            self.assertIn(says, str(caught.exception))
        with self.assertRaises(region.RegionError) as caught:
            region.load_setup(os.path.join(self._tmp.name, "nowhere"))
        self.assertIn("No region is set up", str(caught.exception))

    def test_a_newer_set_up_and_a_folder_gone_are_left_alone(self):
        """Catches an older Gaze Items overwriting a set-up a newer one
        wrote (its keys lost), and a vanished instance folder being made
        again or failing with a bare OSError that names a path."""
        path = region.setup_path(self._tmp.name)
        newer = {"v": region.VERSION + 1, "region": "table",
                 "object": "cup", "kind": "plane"}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(newer, f)
        setup = region.Setup("table", "cup", region.KIND_OUTLINE)
        for act in (lambda: region.save_setup(self._tmp.name, setup),
                    lambda: region.load_setup(self._tmp.name)):
            with self.assertRaises(region.RegionError) as caught:
                act()
            self.assertIn("newer version", str(caught.exception))
        with open(path, encoding="utf-8") as f:
            self.assertEqual(json.load(f), newer)
        gone = os.path.join(self._tmp.name, "gone")
        with self.assertRaises(region.RegionError) as caught:
            region.save_setup(gone, setup)
        self.assertNotIn(gone, str(caught.exception))
        self.assertFalse(os.path.exists(gone))


def _row(n, x=None, y=None, inside=None, region_by="direct",
         object_by="direct"):
    return region_pipeline.Row(n, n / 30, n, x, y, inside, None, region_by,
                               object_by, 1.0, None, None, None)


class TestWhatTheBoxShows(unittest.TestCase):
    """The plain logic the "Object in a region" box draws from (the box
    itself is looked over on GitHub, tests/test_window_fit.py)."""

    def test_the_plot_keeps_true_shape_and_shows_every_point(self):
        """Catches x and y scaled differently (a square region drawn as
        a rectangle), a point outside the region drawn off the canvas,
        and the path joined across frames where nothing was found."""
        shape = region.rectangle(100, 100)
        points = [(-50, 20), (150, 120)]
        scale = region.PlotScale(shape, points, 600, 300)
        (x0, y0), (x1, y1) = scale((0, 0)), scale((100, 100))
        self.assertAlmostEqual(x1 - x0, y1 - y0)
        for point in points:
            x, y = scale(point)
            self.assertTrue(0 <= x <= 600 and 0 <= y <= 300, (x, y))
        rows = [_row(0, 1, 1, True), _row(1, 2, 2, True), _row(2),
                _row(3, 5, 5, False)]
        self.assertEqual(region.path_runs(rows),
                         [[(1, 1, True), (2, 2, True)], [(5, 5, False)]])
        self.assertEqual(region.ticks(0, 120), [0, 20, 40, 60, 80, 100, 120])

    def test_find_is_held_back_until_the_set_up_can_run_and_says_why(self):
        """Catches Find pressable with no object, with the same item as
        region and object, or with the screen chosen and no layout."""
        views = [items.View("table", 0, items.box_quad(0, 0, 10, 10)),
                 items.View("cup", 0, items.box_quad(2, 2, 3, 3))]
        self.assertEqual(region.blocked(views, "table", "cup", False), "")
        self.assertIn("different", region.blocked(views, "cup", "cup", False))
        self.assertIn("first", region.blocked(views[:1], "table", "", False))
        self.assertIn("layout", region.blocked(views, region.SCREEN_CHOICE,
                                               "cup", False))
        self.assertEqual(region.blocked(views, region.SCREEN_CHOICE, "cup",
                                        True), "")
        self.assertIn("pixels of frame 0",
                      region.size_note(views, "table", known=False))

    def test_the_summary_leaves_missing_as_missing(self):
        """Catches "inside 0 of 0 (0%)" when nothing was placed: a
        share of nothing reads as a finding."""
        nothing = [_row(n, object_by=region_pipeline.LOST) for n in range(3)]
        text = " ".join(region_pipeline.summary_lines(nothing))
        self.assertIn("not placed in any of 3", text)
        self.assertNotIn("Inside", text)
        some = nothing + [_row(3, 1, 1, True), _row(4, 9, 9, False)]
        self.assertIn("Inside the region in 1 of 2 (50%)",
                      " ".join(region_pipeline.summary_lines(some)))

    def test_every_tip_is_worded_as_the_rules_ask(self):
        """Catches a tooltip that repeats its label, runs long or uses
        banned filler words."""
        labels = {"button": "Object in a region", "region": "Region",
                  "object": "Object", "known": "I know its real size",
                  "unknown": "No real size", "width": "Width",
                  "height": "Height", "units": "Units",
                  "layout": "Choose screen layout",
                  "find": "Find in every frame", "change": "Change set-up",
                  "open": "Open results folder"}
        self.assertEqual(set(labels), set(region_window.TIPS))
        for key, text in region_window.TIPS.items():
            self.assertEqual(region_window.tooltip.check_text(
                labels[key], text), [], key)
