"""Outlines held to the picture (gaze_items/onscreen.py), partial views
(items.py, tracker.py) and the list in frame order (marking.py), in the
arithmetic and in both windows. Windows are withdrawn and never shown;
no update() is called."""

import csv
import os
import shutil
import unittest

import numpy as np

from gaze_items import (adjust, angles, items, marking, onscreen, pipeline,
                        recording, results, tracker, viewer)
from tests import synthetic
from tests.test_editing import _Windowed, _life_size
from tests.test_looks_and_pipeline import _Recorded

SIZE = synthetic.FRAME                      # 800 x 600
INSIDE = np.float32([[100, 100], [300, 100], [300, 300], [100, 300]])
# A square with its right 60% beyond the picture's right edge.
HALF_OFF = np.float32([[700, 100], [950, 100], [950, 300], [700, 300]])
# One that only just crosses it (5% beyond).
JUST_OFF = np.float32([[610, 100], [810, 100], [810, 300], [610, 300]])


class TestTheArithmetic(unittest.TestCase):
    def test_a_point_beside_the_picture_is_the_nearest_place_in_it(self):
        """Catches a corner dragged past an edge staying out there
        (Asked for: "those nodes are impossible to modify"), only one axis
        being held, and a point inside being moved."""
        self.assertEqual(onscreen.held((900, -40), SIZE), (800.0, 0.0))
        self.assertEqual(onscreen.held((-5, 700), SIZE), (0.0, 600.0))
        self.assertEqual(onscreen.held((123.5, 456.5), SIZE), (123.5, 456.5))
        self.assertEqual(onscreen.held((900, -40), None), (900.0, -40.0))
        self.assertEqual(marking.to_video((450, 100), 0.5, SIZE),
                         (800.0, 200.0))
        self.assertEqual(marking.to_video((450, 100), 0.5), (900.0, 200.0))

    def test_a_side_along_the_edge_is_what_a_cut_item_looks_like(self):
        """Catches one corner touching the edge counting (a thing can
        reach the edge without leaving the picture), two corners on
        DIFFERENT edges counting, the closing side (last corner back to
        the first) being missed, and the far edges (right, bottom) not
        being looked at."""
        flat = np.float32([[700, 100], [800, 100], [800, 300], [700, 300]])
        self.assertTrue(onscreen.at_edge(flat, SIZE))
        self.assertTrue(onscreen.at_edge(np.roll(flat, 2, axis=0), SIZE))
        self.assertTrue(onscreen.at_edge(
            np.float32([[100, 600], [50, 500], [200, 500], [150, 600]]),
            SIZE))                                       # the closing side
        self.assertTrue(onscreen.at_edge(
            np.float32([[0, 10], [40, 10], [40, 90], [0, 90]]), SIZE))
        self.assertFalse(onscreen.at_edge(
            np.float32([[700, 100], [800, 200], [700, 300]]), SIZE))
        self.assertFalse(onscreen.at_edge(
            np.float32([[700, 0], [800, 100], [700, 100]]), SIZE))
        self.assertFalse(onscreen.at_edge(INSIDE, SIZE))
        self.assertFalse(onscreen.at_edge(flat, None))

    def test_a_side_a_hair_across_the_edge_gains_no_corner(self):
        """An outline lying along the edge comes back from the tracker
        a hair inside at one end and a hair outside at the other.
        Catches the cut leaving a stray corner where that side crosses
        the edge (one more every run), and a corner well inside being
        pulled to the edge."""
        wobbly = np.float32([[370, -0.0004], [570, 0.0003], [570, 40],
                             [490, 100], [370, 100.3]])
        got = onscreen.cut(wobbly, SIZE)
        self.assertEqual(got.tolist(), [[370, 0], [570, 0], [570, 40],
                                        [490, 100], [370, 100.30000305175781]])
        self.assertEqual(len(tracker.clipped(wobbly, SIZE)), 6)   # unsnapped
        near = np.float32([[799.7, 599.8], [700, 599.8], [799.7, 500]])
        self.assertEqual(onscreen.cut(near, SIZE).tolist(),
                         [[800, 600], [700, 600], [800, 500]])

    def test_a_whole_outline_stops_when_its_first_corner_reaches_an_edge(self):
        """Catches a moved outline going off the picture, being squashed
        against the edge instead of stopping, and one axis's stop
        stopping the other."""
        out = onscreen.moved(INSIDE, (700, 50), SIZE)
        self.assertEqual(out.tolist(), (INSIDE + (500, 50)).tolist())
        out = onscreen.moved(INSIDE, (-300, -300), SIZE)
        self.assertEqual(out.tolist(), (INSIDE - (100, 100)).tolist())
        free = onscreen.moved(INSIDE, (700, 50), None)
        self.assertEqual(free.tolist(), (INSIDE + (700, 50)).tolist())

    def test_views_are_cut_to_the_picture_and_a_big_cut_is_partial(self):
        """Asked for: "the AOI should be flat against the edge". Catches an
        outline left running off the picture, a view that lost most of
        itself being learned as the whole item, a sliver's loss being
        called partial, a view inside being touched, and a saved item's
        view (on a picture of its own, not this video) being cut to this
        video's size."""
        views = [items.View("in", 3, INSIDE),
                 items.View("half", 3, HALF_OFF),
                 items.View("just", 3, JUST_OFF),
                 items.View("was", 3, HALF_OFF, True),
                 items.View("gone", 3, HALF_OFF + (400, 0)),
                 items.View("saved", "library:mug/0.png", HALF_OFF)]
        inside, half, just, was, gone, saved = onscreen.bound(views, SIZE)
        self.assertIs(inside, views[0])
        self.assertEqual(half.outline.tolist(),
                         [[700, 100], [800, 100], [800, 300], [700, 300]])
        self.assertTrue(half.partial)
        self.assertEqual(float(just.outline[:, 0].max()), 800.0)
        self.assertFalse(just.partial)
        self.assertTrue(was.partial)
        self.assertIs(gone, views[4])             # nothing of it to keep
        self.assertIs(saved, views[5])
        self.assertTrue(onscreen.changed(views, [inside, half, just, was,
                                                 gone, saved]))
        self.assertFalse(onscreen.changed(views[:1], [inside]))

    def test_a_partial_view_stays_partial_when_its_outline_is_changed(self):
        """Catches a corner dragged, a corner added, a rename or a
        correction in the results quietly turning a partial view back
        into a whole one."""
        m = marking.Marking([items.View("mug", 4, INSIDE, True)])
        m.move_corner(0, 1, (310, 90))
        self.assertTrue(m.edit_node(4, (100, 200), 9, 6))
        self.assertTrue(m.rename(0, "cup"))
        self.assertEqual((m.views[0].name, m.views[0].partial, len(
            m.views[0].outline)), ("cup", True, 5))
        a = adjust.Adjustments()
        a.drag(4, "cup", 0, m.views[0].outline, (100, 100), (90, 90))
        a.drag(9, "cup", 0, INSIDE, (100, 100), (90, 90))
        kept = a.views(m.views, partial={(9, "cup")})
        self.assertEqual([(v.frame, v.partial) for v in kept],
                         [(4, True), (9, True)])
        self.assertEqual([v.partial for v in a.views(m.views)], [True, False])

    def test_a_correction_cannot_leave_the_picture_whoever_asks(self):
        """The corrections themselves hold a dragged outline to the
        picture, not only the viewer that feeds them positions. Catches
        that being left to the caller: a corner, or the whole outline,
        handed a place beside the picture would be kept there."""
        a = adjust.Adjustments(SIZE)
        a.drag(3, "mug", 1, INSIDE, (300, 100), (900, -50))
        self.assertEqual(a.changed[(3, "mug")][1].tolist(), [800, 0])
        a.drag(3, "mug", adjust.WHOLE, INSIDE, (200, 200), (1200, 200))
        self.assertEqual(a.changed[(3, "mug")].tolist(),
                         (INSIDE + (500, 0)).tolist())

    def test_a_partial_view_is_kept_in_the_items_file(self):
        """Catches "partial" being lost on save or load (the view would
        be learned as the whole item again after a restart), an old file
        with no such key failing to load, and anything but true being
        read as partial."""
        data = items.as_data([items.View("a", 1, INSIDE),
                              items.View("a", 2, INSIDE, True)])
        self.assertNotIn("partial", data["items"][0])
        self.assertIs(data["items"][1]["partial"], True)
        back = items.parse(data)
        self.assertEqual([v.partial for v in back], [False, True])
        data["items"][0]["partial"] = "no"
        self.assertFalse(items.parse(data)[0].partial)
        self.assertFalse(marking.same_views(back, [back[0], back[1]._replace(
            partial=False)]))


class TestPartialViewsInTheTracker(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.desk = synthetic.desk()
        cls.here = synthetic.view_of()
        cls.frame = synthetic.frame_of(cls.desk, cls.here)
        cls.truth = synthetic.true_quad("card", cls.here)
        # The left half of the card, as it is in `frame`.
        middle = (cls.truth[1] + cls.truth[0]) / 2, \
                 (cls.truth[2] + cls.truth[3]) / 2
        cls.half = np.float32([cls.truth[0], middle[0], middle[1],
                               cls.truth[3]])

    def test_a_whole_view_is_used_before_a_partial_one(self):
        """The partial view is of this very frame (every feature
        matches), the whole one of the scene from twice as far. Catches
        the partial view winning because it matches best: the item would
        be given the outline of its visible half."""
        other = synthetic.view_of(zoom=0.5)
        track = tracker.Tracker(
            [items.View("card", 1, self.half, True),
             items.View("card", 0, synthetic.true_quad("card", other))],
            {0: synthetic.frame_of(self.desk, other), 1: self.frame})
        card = track.update(self.frame)["card"]
        self.assertIsNotNone(card)
        self.assertLess(synthetic.corner_gap(card.outline, self.truth), 6.0)
        # The same two, neither partial: the best match wins, the half.
        track = tracker.Tracker(
            [items.View("card", 1, self.half),
             items.View("card", 0, synthetic.true_quad("card", other))],
            {0: synthetic.frame_of(self.desk, other), 1: self.frame})
        card = track.update(self.frame)["card"]
        self.assertLess(synthetic.corner_gap(card.outline, self.half), 6.0)

    def test_a_partial_view_finds_the_item_where_no_whole_view_does(self):
        """Asked for: "mark a selected angle as partial so it can still run
        with those". Catches partial views being ignored altogether."""
        track = tracker.Tracker([items.View("card", 0, self.half, True)],
                                {0: self.frame})
        moved = synthetic.view_of(shift=(40, 10))
        card = track.update(synthetic.frame_of(self.desk, moved))["card"]
        self.assertIsNotNone(card)
        self.assertEqual(card.method, tracker.METHOD_DIRECT)

    def test_a_view_running_off_the_picture_no_longer_stops_the_run(self):
        """Asked for: "it stopped it from running bc i marked an item as in
        the frame when it was only partially". A view with most of its
        outline off the picture was refused. Catches the refusal coming
        back, and the cut view being learned as the whole item."""
        edge = synthetic.view_of(shift=(330, 0))
        truth = synthetic.true_quad("card", edge)
        self.assertLess(tracker.share_in_view(truth, SIZE), 0.5)
        view = items.View("card", 0, truth)
        picture = synthetic.frame_of(self.desk, edge)
        with self.assertRaises(tracker.ReferenceError_):
            tracker.Tracker([view], {0: picture})
        bound = onscreen.bound([view], SIZE)
        self.assertTrue(bound[0].partial)
        track = tracker.Tracker(bound, {0: picture})
        self.assertIsNotNone(track.update(picture)["card"])


class TestAnOldItemsFile(_Recorded):
    def test_a_view_off_the_picture_is_cut_for_a_run_and_for_an_angle(self):
        """An items file from before outlines were held to the picture,
        used without the window (the command line). Catches Track, or
        Add this angle, still refusing it."""
        rec = recording.load(self.folder)
        old = items.load(self.items_path)[:2] + [
            items.View("ghost", 0, HALF_OFF)]
        names, locations = pipeline.follow(rec, old, every=60)
        self.assertEqual(names, ["card", "blank", "ghost"])
        self.assertIsNotNone(locations[0]["card"])
        added = angles.add_angle(rec, old, 30)
        self.assertIn("card", added.added)
        self.assertTrue(added.views[2].partial)
        self.assertEqual(float(added.views[2].outline[:, 0].max()), 800.0)


class TestOldResults(_Windowed):
    def test_a_run_made_before_this_opens_with_its_outlines_cut(self):
        """Results written before outlines were held to the picture have
        corners off it. Catches them coming back as they were written
        (unreachable in the viewer until the next Track)."""
        out = os.path.join(self.tmp, "old_out")
        shutil.copytree(os.path.join(self.folder, results.OUTPUT_NAME), out)
        path = os.path.join(out, "item_positions.csv")
        with open(path, newline="", encoding="utf-8") as f:
            rows = list(csv.reader(f))
        column = rows[0].index("outline")
        for row in rows[1:]:
            if row[rows[0].index("frame")] == "15" and row[4] == "card":
                row[column] = pipeline.outline_text(HALF_OFF)
        with open(path, "w", newline="", encoding="utf-8") as f:
            csv.writer(f).writerows(rows)
        card = results.load(self.folder, out).locations[15]["card"]
        self.assertEqual(card.outline.tolist(),
                         [[700, 100], [800, 100], [800, 300], [700, 300]])


class TestInTheViewer(_Windowed):
    def _viewer(self):
        self.items_copy = os.path.join(self.tmp, f"items_{self.id()}.json")
        shutil.copy(self.items_path, self.items_copy)
        v = viewer.Viewer(self.root, self.loaded, items_path=self.items_copy)
        v.win.withdraw()
        _life_size(v.canvas)
        # Both would put something on the screen.
        v.post_menu = lambda at: None
        v.ask_name = lambda parent, names: None
        self.addCleanup(lambda: v.win.winfo_exists() and v.close())
        v.show_frame(15)
        self.assertAlmostEqual(v.scale, 1.0)
        return v

    def test_nothing_is_dragged_or_drawn_off_the_picture(self):
        """Catches a corner dropped beside the picture being saved out
        there, a whole outline pushed through the edge, and a box drawn
        past the edge keeping the part outside."""
        v = self._viewer()
        card = v.results.locations[15]["card"].outline.copy()
        self.assertTrue(v.press_at(tuple(card[1])))
        v.drag_to((900, -30))
        v.drop()
        saved = [x for x in items.load(self.items_copy)
                 if (x.name, x.frame) == ("card", 15)]
        self.assertEqual(saved[0].outline[1].tolist(), [800, 0])

        v.undo()
        centre = tuple(card.mean(axis=0))
        self.assertTrue(v.press_at(centre))
        v.drag_to((centre[0] + 2000, centre[1]))
        v.drop()
        moved = v.adjust.changed[(15, "card")]
        self.assertEqual(float(moved[:, 0].max()), 800.0)
        self.assertAlmostEqual(float(np.ptp(moved[:, 0])),
                               float(np.ptp(card[:, 0])), places=3)

        v.ask_name = lambda parent, names: "edge thing"
        v.start_drawing()
        v.press_at((700, 400))
        v.drag_to((950, 700))
        v.drop()
        drawn = v.adjust.changed[(15, "edge thing")]
        self.assertEqual(drawn.max(axis=0).tolist(), [800, 600])

    def test_a_correction_of_an_item_half_off_the_picture_is_partial(self):
        """Frame 80 shows only part of the note (its outline lies along
        the picture's edge); frame 15 all of the card. Catches the
        corrected half-outline being saved as a whole view (the next
        Track would give the note that outline everywhere), and every
        correction being called partial."""
        v = self._viewer()
        v.show_frame(80)
        note = v.results.locations[80]["note"]
        self.assertTrue(onscreen.at_edge(note.outline, SIZE))
        # A corner that is not on the edge, moved a little.
        corner = note.outline[np.argmax(note.outline[:, 1])]
        self.assertTrue(v.press_at(tuple(corner)))
        v.drag_to((corner[0] + 15, corner[1] + 10))
        v.drop()
        v.show_frame(15)
        card = v.results.locations[15]["card"].outline
        self.assertTrue(v.press_at(tuple(card[0])))
        v.drag_to((card[0][0] - 10, card[0][1] - 10))
        v.drop()
        saved = {(x.name, x.frame): x.partial
                 for x in items.load(self.items_copy)}
        self.assertTrue(saved[("note", 80)])
        self.assertFalse(saved[("card", 15)])


class TestInTheMainWindow(_Windowed):
    def _marked(self):
        """A window with views made in the order of frames 6, 2, 4."""
        w = self._window()
        os.remove(w.items_path())
        w.reload_items()
        for frame, name in ((6, "late"), (2, "early"), (4, "late")):
            w.show_frame(frame)
            self.assertTrue(w.add_item(name, (100, 100), (300, 250)))
        return w

    def test_the_list_is_in_frame_order_and_acts_on_the_entry_picked(self):
        """Asked for: "listed frames should be in order of frame, not when
        they were added". Catches the list in the order made, and -- now
        that a row's place is not its view's -- a click, Remove selected
        or the tint acting on the view at that place among the views
        instead of the one the row shows."""
        w = self._marked()
        self.assertEqual([w.listbox.get(i) for i in range(3)],
                         ["early   (frame 2)", "late   (angle, frame 4)",
                          "late   (frame 6)"])
        self.assertEqual([v.frame for v in w.marking.views], [6, 2, 4])
        w.show_frame(6)
        self.assertEqual([w.listbox.itemcget(i, "background")
                          for i in range(3)], ["", "", "#fff3c4"])
        w.listbox.selection_set(0)
        w._item_picked()
        self.assertEqual(w.frame_number, 2)
        w.listbox.selection_clear(0, "end")
        w.listbox.selection_set(1)
        w.remove_selected()
        self.assertEqual([(v.name, v.frame) for v in w.marking.views],
                         [("late", 6), ("early", 2)])
        self.assertEqual(self._saved(w), [("late", 6, 4), ("early", 2, 4)])

    def test_the_selected_entry_is_marked_partial_and_back(self):
        """Catches Partial marking the wrong view (the row's place taken
        for the view's), the list not saying so, the file not following,
        the selection being lost (a second press would do nothing), and
        Undo not taking it back."""
        w = self._marked()
        self.assertIsNone(w.toggle_partial())            # nothing selected
        w.listbox.selection_set(1)                       # late, frame 4
        self.assertIs(w.toggle_partial(), True)
        self.assertEqual(w.listbox.get(1), "late   (partial angle, frame 4)")
        self.assertEqual([v.partial for v in w.marking.views],
                         [False, False, True])
        self.assertEqual([v.partial for v in items.load(w.items_path())],
                         [False, False, True])
        self.assertEqual(w.listbox.curselection(), (1,))
        self.assertIs(w.toggle_partial(), False)
        self.assertEqual(w.listbox.get(1), "late   (angle, frame 4)")
        self.assertTrue(w.undo())
        self.assertTrue(w.marking.views[2].partial)

    def test_outlines_stay_in_the_picture_here_too(self):
        """Catches a corner dragged off the picture in the main window,
        a box dragged past its edge, and an items file from before
        (outlines off the picture) being shown, and tracked, as it
        was."""
        w = self._marked()
        w.show_frame(2)
        self.assertTrue(w.grab_at((300, 250)))
        w.drag_to((1000, 900))
        w.drop()
        self.assertEqual(w.marking.views[1].outline[2].tolist(), [800, 600])
        self.assertTrue(w.add_item("box", (600, 100), (900, 300)))
        self.assertEqual(float(w.marking.views[-1].outline[:, 0].max()),
                         800.0)
        # Flat against the edge: it starts as partial; one inside not.
        self.assertTrue(w.marking.views[-1].partial)
        self.assertFalse(w.marking.views[0].partial)

        items.save(w.items_path(), [items.View("old", 3, HALF_OFF),
                                    items.View("old", 5, INSIDE)])
        w._load_instance()
        self.assertEqual(float(w.marking.views[0].outline[:, 0].max()),
                         800.0)
        self.assertEqual(w.listbox.get(0), "old   (partial, frame 3)")
        on_disk = items.load(w.items_path())
        self.assertEqual(float(on_disk[0].outline[:, 0].max()), 800.0)
        self.assertEqual([v.partial for v in on_disk], [True, False])
        self.assertFalse(w.history.can_undo())    # loading is not a move


if __name__ == "__main__":
    unittest.main()
