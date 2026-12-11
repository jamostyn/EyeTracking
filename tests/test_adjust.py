"""Correcting outlines in the results viewer, and drawing new items
there (gaze_items/adjust.py and its wiring in viewer.py and window.py).
Windows are withdrawn and never shown; no update() is called; the menu
and the name box, which would come up on the screen, are stood in for."""

import os
import shutil
import unittest

import numpy as np

from gaze_items import (items, marking, pipeline, settings, tracker, viewer,
                        window)
from gaze_items.adjust import WHOLE, Adjustments
from tests.test_viewer import _Tracked, press


def _at(outline):
    return tracker.Location(np.float32(outline), tracker.METHOD_DIRECT, 50,
                            1.0, 1.0)


BIG = [[100, 100], [500, 100], [500, 400], [100, 400]]
SMALL = [[200, 200], [300, 200], [300, 300], [200, 300]]     # on the big one
FRAME = {"book": _at(BIG), "phone": _at(SMALL), "mug": None}


class TestTakingHold(unittest.TestCase):
    def test_a_press_takes_the_nearest_corner_else_the_outline_it_is_in(self):
        """Catches a corner out of reach being taken, the first corner in
        reach rather than the nearest, a press inside two outlines moving
        the big one under the small one, and an item not in the frame
        being offered."""
        a = Adjustments()
        self.assertEqual(a.grab(7, FRAME, (104, 97), 9), ("book", 0))
        self.assertEqual(a.grab(7, FRAME, (296, 205), 9), ("phone", 1))
        self.assertEqual(a.grab(7, FRAME, (250, 250), 9), ("phone", WHOLE))
        self.assertEqual(a.grab(7, FRAME, (450, 350), 9), ("book", WHOLE))
        self.assertIsNone(a.grab(7, FRAME, (700, 700), 9))
        self.assertIsNone(a.grab(7, FRAME, (90, 90), 9))       # 14 px off
        # Two corners in reach: the nearer.
        close = {"a": _at([[0, 0], [10, 0], [10, 10], [0, 10]])}
        self.assertEqual(a.grab(7, close, (8, 1), 9), ("a", 1))

    def test_a_corner_goes_to_the_mouse_and_a_whole_outline_goes_with_it(self):
        """Catches every corner moving with one, a whole outline jumping
        to the mouse rather than moving as far as it has, the correction
        showing on other frames, and a second drag starting from the
        run's outline rather than the corrected one."""
        a = Adjustments()
        a.drag(7, "book", 2, np.float32(BIG), (500, 400), (540, 430))
        moved = a.shown(7, FRAME)["book"].outline
        self.assertEqual(moved.tolist(),
                         [[100, 100], [500, 100], [540, 430], [100, 400]])
        self.assertEqual(a.shown(8, FRAME)["book"].outline.tolist(), BIG)
        self.assertIsNone(a.shown(7, FRAME)["mug"])
        # Now take the corrected outline by its new corner.
        self.assertEqual(a.grab(7, FRAME, (538, 428), 9), ("book", 2))
        a.drag(7, "phone", WHOLE, np.float32(SMALL), (250, 250), (270, 240))
        self.assertEqual(a.shown(7, FRAME)["phone"].outline.tolist(),
                         [[220, 190], [320, 190], [320, 290], [220, 290]])
        self.assertEqual(a.count(), 2)
        self.assertEqual(sorted(a.on_frame(7)), ["book", "phone"])


class TestBecomingAngles(unittest.TestCase):
    def setUp(self):
        self.base = [items.View("book", 3, np.float32(BIG)),
                     items.View("phone", 3, np.float32(SMALL))]

    def test_a_correction_is_a_new_angle_unless_the_item_is_marked_there(self):
        """Catches a correction on the item's own reference frame being
        added as a second view on it (the item then has two outlines
        there), one elsewhere replacing the item's first view, and the
        other views being reordered or lost."""
        a = Adjustments()
        a.drag(40, "book", 0, np.float32(BIG), (100, 100), (90, 80))
        a.drag(3, "phone", 1, np.float32(SMALL), (300, 200), (310, 195))
        views = a.views(self.base)
        self.assertEqual([(v.name, v.frame) for v in views],
                         [("book", 3), ("phone", 3), ("book", 40)])
        self.assertEqual(views[0].outline.tolist(), BIG)
        self.assertEqual(views[1].outline.tolist(),
                         [[200, 200], [310, 195], [300, 300], [200, 300]])
        self.assertEqual(views[2].outline[0].tolist(), [90, 80])
        # Asking again adds nothing more.
        self.assertEqual(len(a.views(views)), 3)

    def test_taking_a_correction_back_leaves_things_as_they_were(self):
        """Catches an undone correction staying in the items file as an
        angle, and one made on a reference frame leaving the corrected
        outline behind."""
        a = Adjustments()
        a.drag(40, "book", 0, np.float32(BIG), (100, 100), (90, 80))
        a.drag(3, "phone", 1, np.float32(SMALL), (300, 200), (310, 195))
        written = a.views(self.base)
        self.assertEqual(a.undo(3), ["phone"])
        self.assertEqual(a.undo(40), ["book"])
        self.assertEqual(a.undo(40), [])
        back = a.views(written)
        self.assertEqual([(v.name, v.frame, v.outline.tolist())
                          for v in back],
                         [("book", 3, BIG), ("phone", 3, SMALL)])
        self.assertEqual(a.count(), 0)


class TestDrawnShapes(unittest.TestCase):
    def test_a_drag_is_told_from_a_click_and_a_slip_makes_no_shape(self):
        """Catches a click that wobbles a few pixels drawing a box, a box
        dragged up or leftwards coming out inside-out or not at all, and
        a sliver or a two-dot "shape" being kept as an item."""
        self.assertFalse(marking.is_drag((10, 10), (15, 5)))
        self.assertTrue(marking.is_drag((10, 10), (16, 10)))
        self.assertTrue(marking.is_drag((10, 10), (10, 4)))
        box = [[10, 20], [50, 20], [50, 80], [10, 80]]
        for start, end in (((10, 20), (50, 80)), ((50, 80), (10, 20)),
                           ((50, 20), (10, 80))):
            self.assertEqual(marking.box_outline(start, end).tolist(), box)
        self.assertIsNone(marking.box_outline((0, 0), (11, 50)))
        self.assertIsNone(marking.box_outline((0, 0), (50, 11)))
        self.assertIsNone(marking.shape_outline([(0, 0), (50, 50)]))
        self.assertIsNone(marking.shape_outline([(0, 0), (50, 5), (90, 0)]))
        self.assertEqual(
            marking.shape_outline([(0, 0), (50, 5), (30, 40)]).tolist(),
            [[0, 0], [50, 5], [30, 40]])

    def test_a_drawn_shape_is_a_new_item_an_angle_or_a_correction(self):
        """Catches a shape drawn where the run had nothing not being
        shown (or shown on every frame), one named after an item already
        found there being added beside it rather than replacing its
        outline, a nameless shape being kept, an item the run has being
        counted as new, and the shape not being saved as a view."""
        a = Adjustments()
        pen = [[600, 100], [700, 100], [700, 200], [600, 200]]
        mug = [[20, 20], [80, 20], [80, 90], [20, 90]]
        phone = [[210, 210], [320, 210], [320, 320], [210, 320]]
        self.assertFalse(a.add(3, "  ", pen))
        self.assertFalse(a.add(3, "pen", None))
        self.assertEqual(a.count(), 0)
        self.assertTrue(a.add(3, " pen ", pen))      # the run has no "pen"
        self.assertTrue(a.add(3, "mug", mug))        # not found in this frame
        self.assertTrue(a.add(3, "phone", phone))    # found: its outline goes
        shown = a.shown(3, FRAME)
        self.assertEqual(sorted(shown), ["book", "mug", "pen", "phone"])
        for name, outline in (("pen", pen), ("mug", mug)):
            self.assertEqual(shown[name].method, tracker.METHOD_DRAWN)
            self.assertEqual(shown[name].outline.tolist(), outline)
        self.assertEqual(shown["phone"].method, tracker.METHOD_DIRECT)
        self.assertEqual(shown["phone"].outline.tolist(), phone)
        self.assertEqual(shown["book"].outline.tolist(), BIG)
        self.assertNotIn("pen", a.shown(4, FRAME))
        self.assertIsNone(a.shown(4, FRAME)["mug"])
        self.assertEqual(a.drawn(["book", "phone", "mug"]), 1)
        self.assertEqual(a.grab(3, FRAME, (602, 101), 9), ("pen", 0))
        views = a.views([items.View("book", 0, np.float32(BIG))])
        self.assertEqual([(v.name, v.frame, v.outline.tolist())
                          for v in views],
                         [("book", 0, BIG), ("pen", 3, pen), ("mug", 3, mug),
                          ("phone", 3, phone)])
        self.assertEqual(sorted(a.undo(3)), ["mug", "pen", "phone"])
        self.assertEqual([(v.name, v.frame) for v in a.views(views)],
                         [("book", 0)])


class TestInTheViewer(_Tracked):
    def setUp(self):
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display available for tkinter")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)
        self.items_copy = os.path.join(self.tmp, f"items_{self.id()}.json")
        shutil.copy(self.items_path, self.items_copy)
        self.said = []

    def _viewer(self, **more):
        v = viewer.Viewer(self.root, self.loaded, items_path=self.items_copy,
                          on_adjusted=lambda: self.said.append("adjusted"),
                          **more)
        v.win.withdraw()
        # Neither may come up on the screen, whatever a test does.
        v.post_menu = lambda at: None
        v.ask_name = lambda parent, names: None
        self.addCleanup(lambda: v.win.winfo_exists() and v.close())
        return v

    def _canvas(self, v, point):
        return point[0] * v.scale, point[1] * v.scale

    def _drawing(self, **more):
        """A viewer paused on frame 15 with its picture one and a half
        times life size (a hidden window's canvas is one pixel wide), so
        that screen pixels and video pixels cannot be mixed up unseen.
        The menu and the name box are stood in for: `self.menus` holds
        where the menu was asked to come up, `self.asked` each time a
        name was asked for, `self.offered` the names the box was given
        each time, and `self.name` is the answer given."""
        v = self._viewer(**more)
        v.canvas.winfo_width = lambda: 1200
        v.canvas.winfo_height = lambda: 900
        v.show_frame(15)
        self.assertAlmostEqual(v.scale, 1.5)
        self.menus, self.asked, self.offered, self.name = [], [], [], None
        v.post_menu = self.menus.append
        v.ask_name = lambda parent, names: (
            self.asked.append(True), self.offered.append(list(names)),
            self.name)[2]
        return v

    def _click(self, v, point):
        v.press_at(self._canvas(v, point))
        v.drop()

    def _box(self, v, start, end):
        v.press_at(self._canvas(v, start))
        v.drag_to(self._canvas(v, end))
        v.drop()

    def _saved(self):
        return [(x.name, x.frame) for x in items.load(self.items_copy)]

    def test_a_right_click_off_every_outline_offers_a_new_item(self):
        """Asked for: "when i right click a spot without a line or dot, there
        is a pop up to create a new object". Catches the menu coming up
        on an edge or a corner (where a right-click already means
        something), not coming up inside an outline, coming up where the
        mouse is not, drawing starting before the menu is used, the
        video playing on under it, and a viewer with nowhere to save
        offering it."""
        v = self._drawing()
        card = v.results.locations[15]["card"].outline
        self.assertTrue(v.right_click_at(
            self._canvas(v, (card[0] + card[1]) / 2)))      # edge: a corner
        self.assertTrue(v.right_click_at(self._canvas(v, card[2])))
        self.assertTrue(v.right_click_at(self._canvas(v, card[1])))
        # Three corners left: this one cannot be spared, and is no place
        # for the menu either.
        self.assertFalse(v.right_click_at(self._canvas(v, card[0])))
        self.assertEqual(self.menus, [])

        self.assertFalse(v.right_click_at(self._canvas(v, (480, 90)),
                                          (900, 500)))      # bare desk
        blank = v.results.locations[15]["blank"].outline.mean(axis=0)
        self.assertFalse(v.right_click_at(self._canvas(v, blank), (7, 8)))
        self.assertEqual(self.menus, [(900, 500), (7, 8)])
        self.assertIsNone(v.draft)
        self.assertEqual(v.menu.entrycget(0, "label"), viewer.NEW_ITEM)
        v.menu.invoke(0)
        self.assertIsNotNone(v.draft)
        self.assertEqual(v.adjust_var.get(), viewer.DRAWING_TEXT)
        self.assertEqual(v.adjust_row.winfo_manager(), "pack")

        v.stop_drawing()
        v.play()
        v.right_click_at(self._canvas(v, (480, 90)), (1, 2))
        self.assertFalse(v.playing)
        self.assertEqual(len(self.menus), 3)

        plain = viewer.Viewer(self.root, self.loaded)
        plain.win.withdraw()
        self.addCleanup(plain.close)
        plain.post_menu = self.menus.append
        self.assertFalse(plain.right_click_at((1, 1)))
        self.assertFalse(plain.start_drawing())
        self.assertIsNone(plain.draft)
        self.assertEqual(len(self.menus), 3)

    def test_clicking_round_a_thing_draws_and_names_a_new_item(self):
        """Asked for: "then i can draw a new item into frame". Catches dots
        kept in screen pixels, a press on another outline's corner taking
        hold of it instead of putting a dot down, the shape closing away
        from its first dot, the name asked before it is closed, nothing
        saved, the new item shown on other frames, its corners not being
        correctable afterwards, Undo not taking it back, a drag with dots
        already down drawing a box over them, the corner rings showing
        while drawing, and the first dot not being ringed for closing."""
        v = self._drawing()
        self.name = "pen"
        dots = [[430, 60], [540, 60], [540, 130], [430, 130]]
        card = v.results.locations[15]["card"].outline
        v.start_drawing()
        self.assertFalse(v.press_at(self._canvas(v, card[0])))
        v.drag_to(self._canvas(v, card[0] + (2, 1)))        # a wobble
        v.drop()
        self.assertEqual(v.adjust.count(), 0)
        np.testing.assert_allclose(v.draft.points, [card[0] + (2, 1)],
                                   atol=0.01)
        v.right_click_at((5, 5))                 # takes the dot back
        self.assertEqual((v.draft.points, self.menus), ([], []))
        for dot in dots:
            self._click(v, dot)
        # The dots, the line through them and the ring round the first.
        self.assertEqual(len(v.canvas.find_withtag("draft")), 6)
        self.assertIsNone(v.show_hint(
            self._canvas(v, (card[0] + card[1]) / 2)))      # on an edge
        self.assertEqual(len(v.canvas.find_withtag("rubber")), 1)
        self.assertEqual(v.canvas.find_withtag("hint"), ())
        # 9 video pixels from the first dot is 13.5 on the screen: out of
        # reach of it, so one more dot (though the mouse was dragged
        # there: with dots down a drag is no box); a right-click takes it
        # back.
        self._box(v, (300, 300), (430, 69))
        self.assertEqual(len(v.draft.points), 5)
        self.assertEqual(v.draft.points[-1], (430.0, 69.0))
        v.right_click_at((5, 5))
        self.assertEqual((len(v.draft.points), self.asked), (4, []))
        self.assertEqual(self._saved()[3:], [])

        self._click(v, (432, 62))                # on the first dot: closed
        self.assertEqual(self.asked, [True])
        self.assertIsNone(v.draft)
        self.assertEqual(self._saved()[3:], [("pen", 15)])
        np.testing.assert_allclose(items.load(self.items_copy)[3].outline,
                                   dots, atol=0.01)
        self.assertEqual(self.said, ["adjusted"])
        self.assertIn("1 new item drawn", v.adjust_var.get())
        self.assertNotIn("corrected", v.adjust_var.get())
        self.assertEqual(len(v.canvas.find_withtag("handle")), 12)
        self.assertEqual(v.canvas.find_withtag("draft"), ())
        v.show_frame(16)
        self.assertEqual(len(v.canvas.find_withtag("handle")), 8)
        v.show_frame(15)

        self.assertTrue(v.press_at(self._canvas(v, dots[2])))
        v.drag_to(self._canvas(v, (555, 140)))
        v.drop()
        self.assertEqual(self._saved()[3:], [("pen", 15)])
        self.assertEqual(items.load(self.items_copy)[3].outline[2].tolist(),
                         [555, 140])
        self.assertTrue(v.undo())
        self.assertEqual(items.load(self.items_copy)[3].outline[2].tolist(),
                         dots[2])
        self.assertTrue(v.undo())
        self.assertEqual(self._saved()[3:], [])
        self.assertTrue(v.redo())
        self.assertEqual(self._saved()[3:], [("pen", 15)])
        v.start_drawing()
        self._click(v, (100, 100))
        self.assertTrue(v.undo())                # stops the drawing too
        self.assertIsNone(v.draft)

    def test_dragging_draws_a_box_and_a_slip_or_no_name_draws_nothing(self):
        """Catches the box read in screen pixels or only when dragged
        down and right, a slip of a drag becoming an item, a shape with
        no name being kept (or the main window told of nothing), and a
        shape named after an item the run missed here being counted as a
        new item rather than one more angle of that one, and the name box
        not offering the run's items or the one drawn a moment ago."""
        v = self._drawing()
        self.name = "patch"
        v.start_drawing()
        v.press_at(self._canvas(v, (540, 500)))
        v.drag_to(self._canvas(v, (420, 380)))
        self.assertEqual(len(v.canvas.find_withtag("draft")), 1)   # the box
        v.drop()
        self.assertEqual(self._saved()[3:], [("patch", 15)])
        self.assertEqual(
            items.load(self.items_copy)[3].outline.tolist(),
            [[420, 380], [540, 380], [540, 500], [420, 500]])
        self.assertIsNone(v.draft)

        self.asked = []
        v.start_drawing()
        self._box(v, (100, 500), (108, 560))     # 8 video pixels wide
        self.assertEqual(self.asked, [])
        self.assertEqual(v.draft.points, [])     # still drawing
        self.name = None                         # the name box cancelled
        self._box(v, (100, 500), (160, 560))
        self.assertEqual(self.asked, [True])
        self.assertIsNone(v.draft)
        self.assertEqual(self._saved()[3:], [("patch", 15)])
        self.assertEqual(self.said, ["adjusted"])

        self.name = "note"                       # the run has no note here
        self.assertIsNone(v.results.locations[15]["note"])
        v.start_drawing()
        self._box(v, (100, 500), (160, 560))
        self.assertEqual(self._saved()[3:], [("patch", 15), ("note", 15)])
        self.assertEqual(self.offered, [["card", "blank", "note"],
                                        ["card", "blank", "note", "patch"],
                                        ["card", "blank", "note", "patch"]])
        self.assertIn("1 outline corrected and saved as new angles and "
                      "1 new item drawn", v.adjust_var.get())

    def test_a_shape_under_way_belongs_to_its_frame(self):
        """Catches dots left on the picture after the video has moved on
        (the shape would be saved on a frame it was not drawn on), Esc
        not stopping the drawing, a redraw of the same frame (the
        window being resized) throwing the dots away, and the line that
        says what to do not showing until something has been corrected."""
        v = self._drawing()
        for leave in (lambda: v.step_frame(1), lambda: press(v.win, "<Escape>"),
                      v.play, lambda: v.seek(2.0)):
            v.pause()
            v.start_drawing()
            # What to do is said, though nothing is corrected yet.
            self.assertEqual(v.adjust_row.winfo_manager(), "pack")
            self._click(v, (430, 60))
            v.show_frame()                       # as when the window resizes
            self.assertEqual(len(v.draft.points), 1)
            self.assertEqual(len(v.canvas.find_withtag("draft")), 1)
            leave()
            self.assertIsNone(v.draft)
            self.assertEqual(v.canvas.find_withtag("draft"), ())
        v.pause()
        self.assertEqual(v.adjust_row.winfo_manager(), "")
        self.assertEqual((v.adjust.count(), self.asked), (0, []))
        v.start_drawing()
        v.right_click_at((5, 5))                 # no dot to take: stops
        self.assertIsNone(v.draft)

    def test_a_drawn_item_is_looked_for_by_the_next_run(self):
        """What the feature is for. Catches the saved shape being one the
        tracker cannot use, or the new item not reaching the next run."""
        v = self._drawing()
        self.name = "patch"
        v.start_drawing()
        self._box(v, (420, 380), (540, 500))
        again = pipeline.run(self.folder, self.items_copy,
                             out_dir=os.path.join(self.tmp, "drawn"))
        self.assertEqual(again.names, ["card", "blank", "note", "patch"])
        box = np.float32([[420, 380], [540, 380], [540, 500], [420, 500]])
        np.testing.assert_allclose(again.locations[15]["patch"].outline, box,
                                   atol=3)
        # The camera pans 1.5 pixels a frame: 30 frames on, 45 to the left.
        np.testing.assert_allclose(again.locations[45]["patch"].outline,
                                   box - (45, 0), atol=4)

    def test_dragging_a_corner_saves_the_outline_as_an_angle(self):
        """Through the window's own handlers. Catches the drag being read
        in canvas pixels, the frame being the wrong one, nothing being
        saved until the viewer closes, the main window not being told,
        and a press with no drag saving an angle nobody made."""
        v = self._viewer()
        v.show_frame(15)
        before = v.results.locations[15]["card"].outline.copy()
        corner = before[2]
        self.assertTrue(v.press_at(self._canvas(v, corner)))
        v.drop()                                   # pressed, not dragged
        self.assertEqual(len(items.load(self.items_copy)), 3)
        self.assertEqual(self.said, [])

        self.assertTrue(v.press_at(self._canvas(v, corner)))
        v.drag_to(self._canvas(v, corner + (30, 20)))
        v.drop()
        views = items.load(self.items_copy)
        self.assertEqual([(x.name, x.frame) for x in views],
                         [("card", 0), ("blank", 0), ("note", 75),
                          ("card", 15)])
        np.testing.assert_allclose(views[3].outline[2], corner + (30, 20),
                                   atol=0.2)
        np.testing.assert_allclose(views[3].outline[0], before[0], atol=0.2)
        self.assertEqual(self.said, ["adjusted"])
        self.assertIn("1 outline corrected", v.adjust_var.get())
        # The picture shows the corrected outline, with handles on it.
        self.assertEqual(len(v.canvas.find_withtag("handle")),
                         sum(len(l.outline) for l in
                             v.results.locations[15].values()
                             if l is not None))
        centres = [((c[0] + c[2]) / 2, (c[1] + c[3]) / 2)
                   for c in map(v.canvas.coords,
                                v.canvas.find_withtag("handle"))]
        wanted = self._canvas(v, corner + (30, 20))
        self.assertLess(min(abs(x - wanted[0]) + abs(y - wanted[1])
                            for x, y in centres), 1e-3)
        v.undo_frame()
        self.assertEqual(len(items.load(self.items_copy)), 3)
        self.assertEqual(self.said, ["adjusted", "adjusted"])

    def test_handles_show_only_while_paused_and_only_where_allowed(self):
        """Catches handles drawn over a playing video, a press while
        playing not pausing it, and a screen run or a viewer with no
        items file accepting corrections it has nowhere to save."""
        v = self._viewer()
        v.show_frame(15)
        v.play()
        v.show_frame(16)
        self.assertEqual(v.canvas.find_withtag("handle"), ())
        v.press_at((0, 0))
        self.assertFalse(v.playing)
        self.assertNotEqual(v.canvas.find_withtag("handle"), ())

        plain = viewer.Viewer(self.root, self.loaded)
        plain.win.withdraw()
        self.addCleanup(plain.close)
        plain.show_frame(15)
        self.assertFalse(plain.can_adjust())
        self.assertFalse(plain.press_at(self._canvas(
            plain, plain.results.locations[15]["card"].outline[0])))
        self.assertEqual(plain.canvas.find_withtag("handle"), ())

    def test_the_corrected_outline_is_used_by_the_next_run(self):
        """What the feature is for. Catches the saved angle being
        unusable by the tracker, and Track again not being passed on."""
        asked = []
        v = self._viewer(on_retrack=lambda: asked.append("track"))
        v.show_frame(100)
        outline = v.results.locations[100]["card"].outline
        self.assertTrue(v.press_at(self._canvas(v, outline[0])))
        v.drag_to(self._canvas(v, outline[0] + (6, 4)))
        v.drop()
        v.retrack()
        self.assertEqual(asked, ["track"])
        self.assertFalse(v.win.winfo_exists())
        views = items.load(self.items_copy)
        self.assertEqual((views[-1].name, views[-1].frame), ("card", 100))
        expected = outline.copy()
        expected[0] += (6, 4)
        np.testing.assert_allclose(views[-1].outline, expected, atol=0.2)
        again = pipeline.run(self.folder, self.items_copy,
                             out_dir=os.path.join(self.tmp, "again"))
        self.assertEqual(again.names, ["card", "blank", "note"])
        found = again.locations[100]["card"]
        self.assertIsNotNone(found)

    def test_the_main_window_takes_up_the_corrections(self):
        """Catches the main window still holding the old items, so that
        its next save silently drops the corrections; and its viewer
        having nowhere to save, or not starting Track."""
        saved_path = settings.PATH
        settings.PATH = os.path.join(self.tmp, "settings.json")
        self.addCleanup(lambda: setattr(settings, "PATH", saved_path))
        w = window.Window(self.root, restore=False)
        w.open_recording(self.folder)
        shutil.copy(self.items_path, w.items_path())
        self.addCleanup(os.remove, w.items_path())
        w.reload_items()
        self.assertEqual(len(w.marking.views), 3)
        tracked = []
        w.track = lambda: tracked.append(True)
        opened = w.view_results()
        opened.win.withdraw()
        self.assertTrue(opened.can_adjust())
        opened.show_frame(15)
        corner = opened.results.locations[15]["blank"].outline[0]
        opened.press_at((corner[0] * opened.scale, corner[1] * opened.scale))
        opened.drag_to(((corner[0] - 12) * opened.scale,
                        (corner[1] - 9) * opened.scale))
        opened.drop()
        self.assertEqual([(x.name, x.frame) for x in w.marking.views],
                         [("card", 0), ("blank", 0), ("note", 75),
                          ("blank", 15)])
        self.assertEqual(w.listbox.size(), 4)
        opened.retrack()
        self.assertEqual(tracked, [True])


if __name__ == "__main__":
    unittest.main()
