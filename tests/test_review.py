"""Pointing out outlines that are probably wrong (gaze_items/review.py):
the shape measure, which frames are flagged and how they are grouped,
and the results viewer's marks. Windows are withdrawn and never shown;
no update() is called."""

import math
import os
import shutil
import unittest

import numpy as np

from gaze_items import absent, items, results, review, tracker, viewer
from gaze_items.absent import Span
from gaze_items.review import CHECK, FIXED, Stretch
from tests.test_editing import _Windowed, _life_size

# An uneven four-sided shape: no turn or new starting corner maps it
# onto itself, so a mix-up of corners shows.
GOOD = np.float32([[100, 100], [320, 110], [300, 260], [90, 230]])


def _moved(outline, shift=(0, 0), turn_deg=0.0, size=1.0, start=0):
    """The same shape somewhere else: turned, resized, moved, and listed
    from another corner."""
    a = math.radians(turn_deg)
    turn = np.array([[math.cos(a), -math.sin(a)], [math.sin(a), math.cos(a)]])
    out = (np.asarray(outline, float) @ turn.T) * size + np.asarray(shift)
    return np.float32(np.roll(out, start, axis=0))


def _shot(outline, corner=2, by=(300, 250)):
    """The outline with one corner shot off: the mistake seen in real
    runs."""
    out = np.float32(outline).copy()
    out[corner] += np.float32(by)
    return out


def _location(outline, in_view=1.0):
    return tracker.Location(np.float32(outline), tracker.METHOD_DIRECT, 30,
                            in_view, 1.0)


class TestTheMeasure(unittest.TestCase):
    def test_place_turn_size_and_starting_corner_do_not_count(self):
        """Catches the measure calling a good outline wrong because the
        head moved, tilted or came closer, or because this view lists
        its corners from another one; and calling a flipped-over
        outline (never a real view of a flat thing) the same shape."""
        same = _moved(GOOD, shift=(400, -30), turn_deg=37, size=2.6, start=3)
        self.assertLess(review.misfit(GOOD, same), 1e-4)
        self.assertLess(review.misfit(same, GOOD), 1e-4)
        flipped = GOOD * np.float32([-1, 1])
        self.assertGreater(review.misfit(GOOD, flipped), review.FLAG_MISFIT)

    def test_a_new_angle_is_near_and_a_corner_shot_off_is_far(self):
        """Catches a limit that flags the ordinary bend of a new angle,
        or that lets through the mistake it is there for; and outlines
        with different corner counts being compared at all."""
        bent = GOOD + np.float32([[6, -4], [-5, 7], [8, 5], [-6, -6]])
        self.assertLess(review.misfit(GOOD, bent), review.SAME_MISFIT)
        self.assertGreater(review.misfit(GOOD, _shot(GOOD)),
                           review.FLAG_MISFIT)
        self.assertEqual(review.misfit(GOOD, GOOD[:3]), float("inf"))


def _run():
    """A made-up run of 40 frames. The mug is found throughout: right
    except for one mistake on frames 10 to 14 (worst on 12), the same
    mistake again on 16 and 30, and another on 20. On 25 it is half off
    the picture and bent by the edge. The cup is wrong on 11; the pen
    has an outline of five corners."""
    wrong = _shot(GOOD)
    locations = []
    for n in range(40):
        mug = _moved(GOOD, shift=(n * 3, n), turn_deg=n * 0.5)
        if 10 <= n <= 14 or n in (16, 30):
            mug = _moved(_shot(GOOD, by=(330, 270) if n == 12 else (300, 250)),
                         shift=(n * 3, n))
        elif n == 20:
            mug = _shot(GOOD, corner=0, by=(260, 300))
        here = {"mug": _location(mug), "cup": _location(GOOD),
                "pen": _location(np.vstack([GOOD, [[60, 160]]])),
                "gone": None}
        if n == 25:
            here["mug"] = _location(wrong, in_view=0.5)
        if n == 11:
            here["cup"] = _location(wrong)
        locations.append(here)
    return locations


VIEWS = [items.View("mug", 0, GOOD), items.View("cup", 0, GOOD),
         items.View("pen", 0, GOOD)]


class TestTheFlags(unittest.TestCase):
    def setUp(self):
        self.review = review.Review(_run())

    def test_wrong_shapes_are_flagged_in_stretches(self):
        """Catches a good outline being flagged, a wrong one missed, an
        outline cut by the picture's edge or with another corner count
        being judged, one item's flags landing on another, each frame
        of a run of wrong frames being its own stretch, frames far
        apart being one, and the frame gone to not being the worst."""
        r = self.review
        r.update(VIEWS)
        self.assertEqual(sorted(r.states), sorted(
            [(n, "mug") for n in (10, 11, 12, 13, 14, 16, 20, 30)]
            + [(11, "cup")]))
        self.assertEqual(set(r.states.values()), {CHECK})
        self.assertEqual(r.stretches, [
            Stretch("mug", 10, 20, 20, CHECK),     # 16 and 20: within 5
            Stretch("cup", 11, 11, 11, CHECK),
            Stretch("mug", 30, 30, 30, CHECK)])
        r.update(VIEWS, gap=1)
        self.assertEqual([s[:4] for s in r.stretches if s.name == "mug"], [
            ("mug", 10, 14, 12), ("mug", 16, 16, 16), ("mug", 20, 20, 20),
            ("mug", 30, 30, 30)])
        self.assertEqual(r.frames(), [11, 12, 16, 20, 30])
        self.assertEqual(r.on_frame(11), {"mug": CHECK, "cup": CHECK})
        self.assertEqual(r.on_frame(15), {})
        self.assertEqual(r.text(), "5 stretches to check")
        self.assertEqual(r.frame_text(11),
                         "Check: cup, mug (shape unlike its angles)")
        self.assertEqual(r.frame_text(15), "")

    def test_an_outline_along_the_pictures_edge_is_not_judged(self):
        """Catches an item that runs off the picture being flagged
        because the edge has cut its shape."""
        cut = np.float32([[0, 100], [40, 105], [38, 260], [0, 230]])
        self.assertGreater(review.misfit(GOOD, cut), review.FLAG_MISFIT)
        run = [{}, {}, {}, {"mug": _location(cut)},
               {"mug": _location(_shot(GOOD))}]
        r = review.Review(run, size=(800, 600))
        r.update(VIEWS)
        self.assertEqual(sorted(r.states), [(4, "mug")])
        r = review.Review(run)               # no size: an edge is not known
        r.update(VIEWS)
        self.assertEqual(sorted(r.states), [(3, "mug"), (4, "mug")])

    def test_a_correction_marks_the_same_mistake_elsewhere_as_fixed(self):
        """Catches the corrected frame staying flagged, the same mistake
        on other frames still asking for attention (or a DIFFERENT
        mistake being waved through), another item's same mistake being
        counted as fixed, a stretch mixing the two kinds, and the
        buttons' frames including the ones probably fixed."""
        r = self.review
        fixed = VIEWS + [items.View("mug", 12, _moved(GOOD, shift=(36, 12)))]
        r.update(fixed)
        self.assertNotIn((12, "mug"), r.states)
        self.assertEqual({k: s for k, s in r.states.items() if s == FIXED},
                         {(n, "mug"): FIXED for n in (10, 11, 13, 14, 16, 30)})
        self.assertEqual(r.states[(20, "mug")], CHECK)
        self.assertEqual(r.states[(11, "cup")], CHECK)
        self.assertEqual([s for s in r.stretches if s.name == "mug"], [
            Stretch("mug", 10, 16, 10, FIXED), Stretch("mug", 20, 20, 20, CHECK),
            Stretch("mug", 30, 30, 30, FIXED)])
        self.assertEqual(r.frames(), [11, 20])
        self.assertEqual(r.frames(FIXED), [10, 30])
        self.assertEqual(r.text(), "2 stretches to check, 2 probably fixed")
        self.assertEqual(r.frame_text(11), "Check: cup (shape unlike its "
                         "angles).  Probably fixed by a correction: mug")
        r.update(VIEWS)                          # the correction taken back
        self.assertEqual(r.states[(12, "mug")], CHECK)
        self.assertEqual(set(r.states.values()), {CHECK})
        # The CUP corrected on a frame where the mug is wrong says
        # nothing about the mug's mistake.
        r.update(VIEWS + [items.View("cup", 13, GOOD)])
        self.assertEqual({r.states[(n, "mug")] for n in (10, 13, 16)},
                         {CHECK})

    def test_not_here_frames_and_newly_logged_shapes_are_not_flagged(self):
        """Catches a frame already dealt with by "not here" still being
        flagged (or another item's span hiding it), a shape that has
        since been logged as an angle still being called unlike any,
        and one stretch left reading "1 stretches"."""
        r = self.review
        r.update(VIEWS, [Span("mug", 16, 30), Span("cup", 10, 10),
                         Span("pen", 0, 39)])
        self.assertEqual(sorted(r.states), [
            (10, "mug"), (11, "cup"), (11, "mug"), (12, "mug"), (13, "mug"),
            (14, "mug")])
        # The shape on frame 20 is a real angle after all, logged on a
        # frame outside this run's.
        logged = VIEWS + [items.View("mug", 99, _moved(
            _shot(GOOD, corner=0, by=(260, 300)), shift=(-40, 5), start=1))]
        r.update(logged)
        self.assertNotIn((20, "mug"), r.states)
        self.assertIn((16, "mug"), r.states)
        r.update([items.View("cup", 0, GOOD)])
        self.assertEqual(r.text(), "1 stretch to check")
        r.update([])
        self.assertEqual((r.states, r.stretches, r.text()), ({}, [], ""))


class TestInTheViewer(_Windowed):
    """The made-up run with the card's outline made wrong on frames 10
    to 14 (one corner shot off; worst on 12) and, another way, on 40."""

    def setUp(self):
        super().setUp()
        self.items_copy = os.path.join(self.tmp, f"items_{self.id()}.json")
        shutil.copy(self.items_path, self.items_copy)
        spans_path = absent.path_beside(self.items_copy)
        self.addCleanup(lambda: os.path.exists(spans_path)
                        and os.remove(spans_path))
        r = self.loaded
        locations = [dict(here) for here in r.locations]
        for n in (10, 11, 12, 13, 14, 40):
            right = locations[n]["card"]
            wrong = _shot(right.outline, by=(170, 150) if n == 12
                          else (150, 130)) if n != 40 else \
                _shot(right.outline, corner=0, by=(-80, 190))
            locations[n]["card"] = right._replace(outline=wrong)
        self.right = r.locations[12]["card"].outline
        self.wrong = locations[12]["card"].outline
        self.made = results.Results(r.rec, r.out_dir, r.names, locations,
                                   r.points, r.looked, r.looks)

    def _viewer(self, run=None, **more):
        v = viewer.Viewer(self.root, run or self.made, **more)
        v.win.withdraw()
        _life_size(v.canvas)
        v.timeline.winfo_width = lambda: 1000
        v.post_menu = lambda at: None
        v.ask_name = lambda parent, names: None
        self.addCleanup(lambda: v.win.winfo_exists() and v.close())
        v.show_frame(0)
        v.draw_timeline()
        return v

    def _handles(self, v) -> list:
        return sorted(v.canvas.itemcget(i, "fill")
                      for i in v.canvas.find_withtag("handle"))

    def _lines(self, v) -> list:
        """(colour, first x, last x, y) of the timeline's flag lines."""
        return sorted((v.timeline.itemcget(i, "fill"),)
                      + tuple(round(c) for c in v.timeline.coords(i))[:3:2]
                      + (round(v.timeline.coords(i)[1]),)
                      for i in v.timeline.find_withtag("flag"))

    def test_wrong_outlines_are_pointed_out_and_stepped_through(self):
        """Catches the flags not reaching the window: no amber handles
        (or amber on every outline in the frame), no line over the
        stretch on the item's row (or over the wrong row or frames),
        the note not saying which item, and Check ▶ not going to the
        worst frame of each stretch in turn or running off the end."""
        v = self._viewer(items_path=self.items_copy)
        amber, grey = (viewer.FLAG_COLOURS[k] for k in (CHECK, FIXED))
        self.assertEqual(v.review.frames(), [12, 40])
        self.assertEqual(str(v.check_on_button.cget("state")), "normal")
        self.assertEqual(v.review_var.get(), "2 stretches to check")
        self.assertNotIn(amber, self._handles(v))
        times = v.results.rec.frame_times
        x = lambda n: round(viewer.timeline_x(float(times[n]),
                                              float(times[-1]), 1000))
        self.assertEqual(self._lines(v), [
            (amber, x(10), x(14), 5), (amber, x(40), x(40) + 2, 5)])
        self.assertEqual(v.results.names[0], "card")      # row 0: y is 5
        self.assertEqual(v.step_check(1), 12)
        self.assertEqual(v.frame_number, 12)
        self.assertEqual(v.review_var.get(),
                         "Check: card (shape unlike its angles)")
        self.assertEqual(self._handles(v).count(amber), 4)
        self.assertEqual(self._handles(v).count("#ffffff"), 4 * (len([
            1 for loc in v.results.locations[12].values() if loc]) - 1))
        self.assertEqual(v.step_check(1), 40)
        self.assertIsNone(v.step_check(1))
        self.assertEqual(v.frame_number, 40)
        self.assertEqual(v.step_check(-1), 12)
        self.assertIsNone(v.step_check(-1))
        self.assertEqual(grey, viewer.FLAG_COLOURS[FIXED])

    def test_correcting_one_turns_the_same_mistake_grey_elsewhere(self):
        """Catches a correction leaving its own frame flagged, the other
        frames of that mistake still amber and still stepped to, the
        different mistake on frame 40 going grey with them, the
        timeline keeping its old lines, and Undo not bringing the flags
        back."""
        v = self._viewer(items_path=self.items_copy)
        amber, grey = (viewer.FLAG_COLOURS[k] for k in (CHECK, FIXED))
        v.show_frame(12)
        self.assertTrue(v.press_at(tuple(self.wrong[2])))
        v.drag_to(tuple(self.right[2]))
        v.drop()
        self.assertEqual([(view.name, view.frame) for view
                          in items.load(self.items_copy)][-1], ("card", 12))
        self.assertEqual(v.review.on_frame(12), {})
        self.assertEqual(v.review.on_frame(11), {"card": FIXED})
        self.assertEqual(v.review.frames(), [40])
        self.assertEqual(v.review_var.get(),
                         "1 stretch to check, 1 probably fixed")
        self.assertEqual({c for c, *_ in self._lines(v)}, {amber, grey})
        self.assertEqual(len(self._lines(v)), 2)
        v.show_frame(11)
        self.assertEqual(self._handles(v).count(grey), 4)
        self.assertNotIn(amber, self._handles(v))
        self.assertEqual(v.review_var.get(),
                         "Probably fixed by a correction: card")
        v.show_frame(0)
        self.assertEqual(v.step_check(1), 40)
        self.assertTrue(v.undo())
        self.assertEqual(v.review.frames(), [12, 40])
        self.assertEqual({c for c, *_ in self._lines(v)}, {amber})

    def test_not_here_takes_the_flag_and_no_items_file_means_no_flags(self):
        """Catches a frame marked "not here" still being pointed out,
        the Check buttons staying live with nothing left, and a viewer
        with no items file (or screen results) failing or flagging."""
        v = self._viewer(items_path=self.items_copy)
        v.mark_not_here("card", 40, 40)
        self.assertEqual(v.review.frames(), [12])
        v.mark_not_here("card", 0, 39)
        self.assertEqual(v.review.frames(), [])
        self.assertEqual(self._lines(v), [])
        self.assertEqual(str(v.check_on_button.cget("state")), "disabled")
        self.assertEqual(str(v.check_back_button.cget("state")), "disabled")
        self.assertIsNone(v.step_check(1))
        plain = self._viewer()
        self.assertEqual((plain.review.frames(), self._lines(plain)),
                         ([], []))
        self.assertEqual(plain.review_var.get(), "")
        self.assertIsNone(plain.step_check(1))
        missing = self._viewer(
            items_path=os.path.join(self.tmp, "no_such_items.json"))
        self.assertEqual(missing.review.frames(), [])


if __name__ == "__main__":
    unittest.main()
