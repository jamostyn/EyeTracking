"""What is marked and where (gaze_items/marking.py): which frames hold
views, stepping between them, and taking hold of an outline's corner.
No window."""

import unittest

import numpy as np

from gaze_items import items, marking


def _marked():
    """A phone found on frame 10 with angles on 40 and 90; a mug marked on
    frame 40 (its first view) with an angle on 90; and, added last, a pen
    marked on frame 5 -- so the list is not in video order."""
    return marking.Marking([
        items.View("phone", 10, items.box_quad(100, 100, 80, 160)),
        items.View("phone", 40, items.box_quad(300, 120, 90, 150)),
        items.View("mug", 40, np.float32([[500, 300], [560, 290], [590, 360],
                                          [540, 400], [490, 370]])),
        items.View("phone", 90, items.box_quad(600, 200, 70, 140)),
        items.View("mug", 90, items.box_quad(200, 400, 60, 70)),
        items.View("pen", 5, items.box_quad(700, 500, 20, 90)),
    ])


class TestReferenceFrames(unittest.TestCase):
    def test_every_frame_that_holds_a_view_is_listed_with_what_is_on_it(self):
        """Asked for: "a way to see where the angles are". Catches a frame
        with only angles being left off, an item's first view being
        counted as an angle, and the frames coming out in list order
        rather than video order."""
        m = _marked()
        self.assertEqual(m.reference_frames(),
                         [(5, 1, 0), (10, 1, 0), (40, 1, 1), (90, 0, 2)])
        self.assertEqual([m.is_angle(i) for i in range(6)],
                         [False, True, False, True, True, False])
        self.assertEqual(marking.Marking().reference_frames(), [])

    def test_stepping_goes_to_the_next_one_and_stops_at_the_ends(self):
        """Asked for: "quickly navigate to them". Catches Next landing on the
        frame already on show, skipping one, or wrapping round."""
        m = _marked()
        self.assertEqual(m.step_reference(0, 1), 5)
        self.assertEqual(m.step_reference(5, 1), 10)
        self.assertEqual(m.step_reference(10, 1), 40)
        self.assertEqual(m.step_reference(55, 1), 90)
        self.assertIsNone(m.step_reference(90, 1))
        self.assertEqual(m.step_reference(90, -1), 40)
        self.assertEqual(m.step_reference(41, -1), 40)
        self.assertEqual(m.step_reference(10, -1), 5)
        self.assertIsNone(m.step_reference(5, -1))

    def test_a_tick_on_the_strip_and_a_click_on_it_mean_the_same_frame(self):
        """Catches ticks drawn at one scale and clicks read at another,
        and a click off either end leaving the video."""
        for frame in (0, 250, 999):
            x = marking.strip_x(frame, 1000, 620)
            self.assertEqual(marking.strip_frame(x, 1000, 620), frame)
        self.assertEqual(marking.strip_x(0, 1000, 620), marking.STRIP_PAD)
        self.assertEqual(marking.strip_frame(-50, 1000, 620), 0)
        self.assertEqual(marking.strip_frame(5000, 1000, 620), 999)

    def test_a_click_on_a_tick_goes_to_the_frame_it_marks(self):
        """In a three-thousand-frame video each pixel of the strip is
        five frames. Catches a click a few pixels off a tick landing
        beside the reference frame instead of on it, the farther of two
        ticks being chosen, and a click well away from any tick being
        pulled onto one."""
        m = _marked()
        tick = marking.strip_x(90, 3000, 620)
        self.assertEqual(m.strip_target(tick + 6, 3000, 620), 90)
        self.assertEqual(marking.strip_frame(tick + 6, 3000, 620), 120)
        between = (marking.strip_x(5, 3000, 620)
                   + marking.strip_x(10, 3000, 620)) / 2 + 0.2
        self.assertEqual(m.strip_target(between, 3000, 620), 10)
        far = marking.strip_x(1500, 3000, 620)
        self.assertEqual(m.strip_target(far, 3000, 620), 1500)


class TestCorners(unittest.TestCase):
    def test_the_corner_under_the_pointer_is_the_one_taken_hold_of(self):
        """Asked for: "navigate to them to modify". Catches a corner of an
        outline on ANOTHER frame being grabbed, the wrong one of two
        near corners, and a press well away from any corner grabbing
        one."""
        m = _marked()
        self.assertEqual(m.grab(40, (391, 121), 9), (1, 1))     # phone, top right
        self.assertEqual(m.grab(40, (492, 368), 9), (2, 4))     # the mug's fifth
        self.assertIsNone(m.grab(40, (430, 200), 9))
        self.assertIsNone(m.grab(10, (391, 121), 9))            # not this frame
        close = marking.Marking([
            items.View("a", 1, items.box_quad(0, 0, 100, 100)),
            items.View("b", 1, items.box_quad(106, 0, 100, 100))])
        self.assertEqual(close.grab(1, (104, 0), 9), (1, 0))

    def test_moving_a_corner_changes_that_corner_only(self):
        """Catches the whole outline being shifted, another view of the
        item being changed too, and the corner count changing."""
        m = _marked()
        before = [v.outline.copy() for v in m.views]
        m.move_corner(2, 4, (470.5, 380.0))
        self.assertEqual(m.views[2].outline[4].tolist(), [470.5, 380.0])
        self.assertEqual(m.views[2].outline[:4].tolist(),
                         before[2][:4].tolist())
        self.assertEqual((m.views[2].name, m.views[2].frame), ("mug", 40))
        for i in (0, 1, 3, 4):
            self.assertEqual(m.views[i].outline.tolist(), before[i].tolist())


if __name__ == "__main__":
    unittest.main()
