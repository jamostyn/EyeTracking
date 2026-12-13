"""Back and Forward (gaze_items/places.py), with no window."""

import os
import subprocess
import sys
import unittest

from gaze_items.places import Places


def trail(*places):
    found = Places()
    for place in places:
        found.visit(place)
    return found


class TestPlaces(unittest.TestCase):
    def test_back_and_forward_retrace_the_steps(self):
        found = trail("a", "b", "c")
        self.assertEqual(found.back(), "b")
        self.assertEqual(found.back(), "a")
        self.assertIsNone(found.back())
        self.assertEqual(found.forward(), "b")
        self.assertEqual(found.forward(), "c")
        self.assertIsNone(found.forward())

    def test_a_new_step_after_back_drops_the_forward_steps(self):
        found = trail("a", "b", "c")
        found.back()
        found.back()
        found.visit("d")
        self.assertFalse(found.can_forward())
        self.assertEqual(found.back(), "a")
        self.assertEqual(found.forward(), "d")

    def test_the_same_place_again_is_no_step(self):
        found = trail("a")
        self.assertFalse(found.visit("a"))
        self.assertFalse(found.can_back())
        self.assertFalse(found.visit(None))

    def test_buttons_are_greyed_with_nowhere_to_go(self):
        found = Places()
        self.assertFalse(found.can_back() or found.can_forward())
        found.visit("a")
        self.assertFalse(found.can_back() or found.can_forward())
        found.visit("b")
        self.assertTrue(found.can_back())
        self.assertFalse(found.can_forward())
        found.back()
        self.assertTrue(found.can_forward())

    def test_missing_places_are_skipped(self):
        found = trail("a", "gone", "c")
        here = lambda place: place != "gone"
        self.assertTrue(found.can_back(here))
        self.assertEqual(found.back(here), "a")
        self.assertEqual(found.forward(here), "c")
        only_gone = trail("a", "gone", "b")
        nothing = lambda place: place == "b"
        self.assertFalse(only_gone.can_back(nothing))
        self.assertIsNone(only_gone.back(nothing))
        self.assertEqual(only_gone.current, "b")

    def test_a_skipped_place_that_leaves_the_same_place_is_no_move(self):
        found = trail("a", "gone", "a")
        self.assertFalse(found.can_back(lambda place: place != "gone"))

    def test_playing_is_not_recorded_but_back_returns_to_where_it_got_to(self):
        found = trail("start")
        for place in ("p1", "p2", "p3"):         # playing or dragging
            found.note(place)
        found.visit("jump")
        self.assertEqual(found.back(), "p3")
        self.assertFalse(found.can_back())

    def test_noting_a_first_place_makes_it_the_first(self):
        found = Places()
        found.note(None)
        self.assertIsNone(found.current)
        found.note("a")
        found.visit("b")
        self.assertEqual(found.back(), "a")

    def test_the_oldest_steps_go_when_there_are_too_many(self):
        found = Places(limit=3)
        for place in "abcde":
            found.visit(place)
        self.assertEqual([found.back(), found.back(), found.back()],
                         ["d", "c", None])

    def test_places_are_compared_with_the_callers_test(self):
        found = Places(same=lambda a, b: a[0] == b[0])
        found.visit((1, "x"))
        self.assertFalse(found.visit((1, "y")))
        self.assertTrue(found.visit((2, "x")))

    def test_the_module_has_no_window_code(self):
        """Catches the history growing a window import: it is meant to be
        used by any app and tested without a screen."""
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        done = subprocess.run(
            [sys.executable, "-B", "-c",
             "import sys; import gaze_items.places; "
             "sys.exit('tkinter' in sys.modules)"], cwd=root)
        self.assertEqual(done.returncode, 0)


if __name__ == "__main__":
    unittest.main()
