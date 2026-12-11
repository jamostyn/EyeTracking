"""Adding and removing an outline's nodes by right-click (nodes.py), and
undo and redo (history.py), in the main window and the results viewer.
Windows are withdrawn and never shown; no update() is called."""

import os
import shutil
import unittest

import numpy as np

from gaze_items import history, items, nodes, settings, viewer, window
from gaze_items.adjust import Adjustments
from gaze_items.marking import Marking
from tests.test_viewer import _Tracked

SQUARE = np.float32([[100, 100], [300, 100], [300, 300], [100, 300]])


class TestNodes(unittest.TestCase):
    def test_a_new_node_goes_on_the_edge_between_its_two_neighbours(self):
        """Asked for: "create a new node at that point between the other two
        nodes". Catches the node being put at the pointer rather than on
        the line, at the end of the list rather than between the two
        nodes (the outline then crosses itself), on the wrong edge, and
        the closing edge (last node back to the first) being left out."""
        index, place = nodes.nearest_edge(SQUARE, (200, 103), 6)
        self.assertEqual((index, place), (1, (200.0, 100.0)))
        self.assertEqual(nodes.with_node(SQUARE, index, place).tolist(),
                         [[100, 100], [200, 100], [300, 100], [300, 300],
                          [100, 300]])
        index, place = nodes.nearest_edge(SQUARE, (297, 250), 6)
        self.assertEqual((index, place), (2, (300.0, 250.0)))
        index, place = nodes.nearest_edge(SQUARE, (98, 180), 6)   # closing
        self.assertEqual((index, place), (4, (100.0, 180.0)))
        self.assertEqual(nodes.with_node(SQUARE, index, place)[-1].tolist(),
                         [100, 180])
        self.assertIsNone(nodes.nearest_edge(SQUARE, (200, 110), 6))
        self.assertIsNone(nodes.nearest_edge(SQUARE, (200, 200), 6))
        # Beyond the end of an edge is not on it.
        self.assertIsNone(nodes.nearest_edge(SQUARE, (320, 100), 6))
        # Two edges in reach (a thin shape): the nearer one.
        thin = np.float32([[0, 0], [100, 0], [100, 8], [0, 8]])
        self.assertEqual(nodes.nearest_edge(thin, (50, 5), 6),
                         (3, (50.0, 8.0)))

    def test_a_right_click_removes_a_node_or_adds_one_never_both(self):
        """Catches a click on a node adding a second node on top of it,
        the wrong node going, and a triangle losing a node (it would no
        longer be a shape)."""
        self.assertEqual(nodes.edited(SQUARE, (302, 98), 9, 6).tolist(),
                         [[100, 100], [300, 300], [100, 300]])
        self.assertEqual(len(nodes.edited(SQUARE, (200, 100), 9, 6)), 5)
        self.assertIsNone(nodes.edited(SQUARE, (200, 200), 9, 6))
        triangle = SQUARE[:3]
        self.assertIsNone(nodes.edited(triangle, (100, 100), 9, 6))
        self.assertEqual(nodes.hint(SQUARE, (302, 98), 9, 6),
                         ("remove", (300.0, 100.0)))
        self.assertEqual(nodes.hint(SQUARE, (200, 97), 9, 6),
                         ("add", (200.0, 100.0)))
        self.assertIsNone(nodes.hint(SQUARE, (200, 200), 9, 6))
        self.assertIsNone(nodes.hint(triangle, (100, 100), 9, 6))
        # A corner of one outline lying on the edge of another: the click
        # is for the corner (it could not otherwise be removed).
        other = SQUARE + (104, -200)                 # a corner at (204, 100)
        self.assertEqual(
            nodes.pick({"a": SQUARE, "b": other}, (200, 100), 9, 6),
            ("b", "remove", (204.0, 100.0)))
        self.assertEqual(
            nodes.pick({"a": SQUARE, "b": other}, (150, 100), 9, 6),
            ("a", "add", (150.0, 100.0)))


class TestHistory(unittest.TestCase):
    def test_the_last_ten_moves_can_be_undone_and_no_more(self):
        """Asked for: "keep track of the last 10 moves". Catches fewer than
        ten being kept, the oldest being kept in place of the newest, and
        a state recorded twice counting as a move."""
        h = history.History(0)
        for n in range(1, 16):
            self.assertTrue(h.record(n))
        self.assertFalse(h.record(15))
        self.assertEqual([h.undo() for _ in range(10)],
                         [14, 13, 12, 11, 10, 9, 8, 7, 6, 5])
        self.assertIsNone(h.undo())
        self.assertFalse(h.can_undo())
        self.assertEqual(h.state, 5)

    def test_redo_lasts_until_a_different_change_is_made(self):
        """Asked for: "don't erase the redo steps until a different change has
        been made from the undo point". Catches redo being lost by a
        further undo, by redoing part of the way, or by "recording" the
        state already on show (a save with nothing changed); and redo
        surviving a real change, which would bring back edits that no
        longer follow from what is there."""
        h = history.History("a")
        for state in "bcd":
            h.record(state)
        self.assertEqual((h.undo(), h.undo(), h.undo()), ("c", "b", "a"))
        self.assertEqual((h.redo(), h.redo()), ("b", "c"))
        self.assertEqual(h.undo(), "b")
        self.assertFalse(h.record("b"))            # nothing changed
        self.assertTrue(h.can_redo())
        self.assertEqual((h.redo(), h.redo()), ("c", "d"))
        self.assertIsNone(h.redo())
        self.assertEqual((h.undo(), h.undo()), ("c", "b"))
        self.assertTrue(h.record("x"))             # a different change
        self.assertFalse(h.can_redo())
        self.assertIsNone(h.redo())
        self.assertEqual((h.undo(), h.redo()), ("b", "x"))


def _life_size(canvas):
    """Make a hidden window's picture life-size (one canvas pixel per
    video pixel), so that "near an edge" means what it does on a screen.
    A hidden window's canvas is one pixel wide."""
    canvas.winfo_width = lambda: 800
    canvas.winfo_height = lambda: 600


class _Windowed(_Tracked):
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

    def _window(self):
        w = window.Window(self.root, restore=False)
        _life_size(w.canvas)
        path = os.path.join(self.folder, window.ITEMS_NAME)
        shutil.copy(self.items_path, path)
        self.addCleanup(lambda: os.path.exists(path) and os.remove(path))
        w.open_recording(self.folder)
        w.show_frame(0)
        self.assertAlmostEqual(w.scale, 1.0)
        return w

    def _saved(self, w):
        return [(v.name, v.frame, len(v.outline))
                for v in items.load(w.items_path())]


class TestInTheMainWindow(_Windowed):
    def test_right_click_adds_a_corner_on_an_edge_and_removes_one(self):
        """The unprocessed view. Catches the click being read in canvas
        pixels, an outline on another frame being changed, nothing being
        saved, a right-click while a shape is being clicked out editing
        an outline instead of taking back the dot, and the pointer
        showing nothing (or the wrong thing) before the click."""
        w = self._window()
        card = w.marking.views[0].outline.copy()
        middle = (card[0] + card[1]) / 2
        self.assertEqual(w.show_hint(tuple(middle + (0, 3)))[0], "add")
        self.assertEqual(len(w.canvas.find_withtag("hint")), 1)
        self.assertTrue(w.right_click_at(tuple(middle + (0, 3))))
        now = w.marking.views[0].outline
        self.assertEqual(len(now), 5)
        np.testing.assert_allclose(now[1], middle, atol=0.6)
        np.testing.assert_allclose(now[[0, 2, 3, 4]], card, atol=0.01)
        self.assertEqual(self._saved(w)[0], ("card", 0, 5))
        self.assertEqual(len(w.marking.views[2].outline), 5)   # note: frame 75

        self.assertEqual(w.show_hint(tuple(now[1] + (2, 2)))[0], "remove")
        self.assertTrue(w.right_click_at(tuple(now[1] + (2, 2))))
        np.testing.assert_allclose(w.marking.views[0].outline, card,
                                   atol=0.01)
        self.assertFalse(w.right_click_at((5, 5)))            # bare desk
        w.show_hint(tuple(middle))
        w.show_hint(tuple(middle + (1, 0)))
        self.assertEqual(len(w.canvas.find_withtag("hint")), 1)
        self.assertIsNone(w.show_hint((5, 5)))
        self.assertEqual(w.canvas.find_withtag("hint"), ())
        # The card is marked on frame 0. On frame 75 its edge is not there.
        w.show_frame(75)
        self.assertIsNone(w.show_hint(tuple(middle)))
        self.assertFalse(w.right_click_at(tuple(middle)))
        self.assertEqual(len(w.marking.views[0].outline), 4)
        w.show_frame(0)

        w.click_at((400, 30))                 # a shape under way
        w.click_at((450, 30))
        self.assertFalse(w.right_click_at(tuple(middle)))
        self.assertEqual(len(w.draft.points), 1)
        self.assertEqual(len(w.marking.views[0].outline), 4)
        self.assertIsNone(w.show_hint(tuple(middle)))

    def test_every_kind_of_change_can_be_undone_and_redone(self):
        """Through the window, with the items file read back at each
        step. Catches a kind of change that Undo does not know about, the
        file being left at the undone state's successor, Redo being wiped
        by an Undo, Redo surviving a new change, and the buttons being
        live with nothing to do."""
        w = self._window()
        start = self._saved(w)
        self.assertEqual(str(w.undo_button.cget("state")), "disabled")
        card = w.marking.views[0].outline.copy()
        w.right_click_at(tuple((card[0] + card[1]) / 2))       # 1 add corner
        w.grab_at(tuple(card[2]))                               # 2 drag one
        w.drag_to(tuple(card[2] + (15, 10)))
        w.drop()
        w.rename_item(1, "square")                              # 3 rename
        w.listbox.selection_set(2)
        w.remove_selected()                                     # 4 remove
        after = self._saved(w)
        self.assertEqual(after, [("card", 0, 5), ("square", 0, 4)])
        self.assertEqual(str(w.undo_button.cget("state")), "normal")

        self.assertTrue(w.undo())                               # note back
        self.assertEqual(self._saved(w)[2][0], "note")
        self.assertEqual(w.listbox.size(), 3)
        self.assertTrue(w.undo())                               # blank again
        self.assertEqual(self._saved(w)[1][0], "blank")
        self.assertTrue(w.undo())                               # corner back
        np.testing.assert_allclose(
            items.load(w.items_path())[0].outline[3], card[2], atol=0.2)
        self.assertTrue(w.undo())
        self.assertEqual(self._saved(w), start)
        self.assertFalse(w.undo())
        self.assertEqual(str(w.undo_button.cget("state")), "disabled")
        self.assertEqual(str(w.redo_button.cget("state")), "normal")

        for _ in range(4):
            self.assertTrue(w.redo())
        self.assertEqual(self._saved(w), after)
        self.assertFalse(w.redo())
        w.undo()
        w.undo()
        w.rename_item(0, "ace")                  # a different change
        self.assertFalse(w.redo())
        self.assertEqual(str(w.redo_button.cget("state")), "disabled")
        self.assertEqual([r[0] for r in self._saved(w)],
                         ["ace", "blank", "note"])

    def test_undoing_the_only_item_removes_the_file_and_redo_restores_it(self):
        """Catches Undo leaving an items file that says the item is still
        there (Track would follow it), and opening another recording
        carrying the old one's history across."""
        w = self._window()
        w.listbox.selection_set(0)
        for _ in range(3):
            w.listbox.selection_clear(0, "end")
            w.listbox.selection_set(0)
            w.remove_selected()
        self.assertFalse(os.path.exists(w.items_path()))
        self.assertTrue(w.undo())
        self.assertEqual(self._saved(w), [("note", 75, 5)])
        self.assertTrue(w.redo())
        self.assertFalse(os.path.exists(w.items_path()))
        w.undo()
        w.open_recording(self.folder)
        self.assertFalse(w.undo())
        self.assertFalse(w.redo())
        self.assertEqual(self._saved(w), [("note", 75, 5)])


class TestInTheViewer(_Windowed):
    def _viewer(self):
        self.items_copy = os.path.join(self.tmp, f"items_{self.id()}.json")
        shutil.copy(self.items_path, self.items_copy)
        v = viewer.Viewer(self.root, self.loaded, items_path=self.items_copy)
        v.win.withdraw()
        _life_size(v.canvas)
        # A right-click on bare picture brings a menu up on the screen.
        v.post_menu = lambda at: None
        v.ask_name = lambda parent, names: None
        self.addCleanup(lambda: v.win.winfo_exists() and v.close())
        v.show_frame(15)
        self.assertAlmostEqual(v.scale, 1.0)
        return v

    def _angles(self):
        return [(x.name, x.frame, len(x.outline))
                for x in items.load(self.items_copy)[3:]]

    def test_right_click_edits_corners_in_the_results_too(self):
        """The processed view. Catches the edit not being saved as an
        angle, the run's outline (not the corrected one) being edited the
        second time, and a press inside an outline -- reachable here,
        with the picture life-size -- not moving it whole."""
        v = self._viewer()
        card = v.results.locations[15]["card"].outline.copy()
        middle = (card[1] + card[2]) / 2
        self.assertEqual(v.show_hint(tuple(middle))[0], "add")
        self.assertTrue(v.right_click_at(tuple(middle)))
        self.assertEqual(self._angles(), [("card", 15, 5)])
        second = (card[2] + card[3]) / 2
        self.assertTrue(v.right_click_at(tuple(second)))
        self.assertEqual(self._angles(), [("card", 15, 6)])
        self.assertEqual(v.show_hint(tuple(middle))[0], "remove")
        self.assertTrue(v.right_click_at(tuple(middle)))
        self.assertEqual(self._angles(), [("card", 15, 5)])
        self.assertFalse(v.right_click_at((790, 590)))

        centre = card.mean(axis=0)
        self.assertTrue(v.press_at(tuple(centre)))
        v.drag_to(tuple(centre + (10, 5)))
        v.drop()
        moved = items.load(self.items_copy)[3].outline
        np.testing.assert_allclose(moved[0], card[0] + (10, 5), atol=0.2)
        np.testing.assert_allclose(moved[1], card[1] + (10, 5), atol=0.2)

    def test_corrections_can_be_undone_and_redone(self):
        """Catches Undo leaving the angle in the items file, Redo lost
        after undoing everything (the row with the buttons used to hide
        when no correction was left), and Redo surviving a new
        correction."""
        v = self._viewer()
        card = v.results.locations[15]["card"].outline.copy()
        blank = v.results.locations[15]["blank"].outline.copy()
        v.play()                         # no hints over a playing video
        self.assertIsNone(v.show_hint(tuple((card[0] + card[1]) / 2)))
        v.pause()
        v.right_click_at(tuple((card[0] + card[1]) / 2))        # 1
        self.assertEqual(str(v.redo_button.cget("state")), "disabled")
        self.assertEqual(str(v.undo_button.cget("state")), "normal")
        v.press_at(tuple(blank[0]))                             # 2
        v.drag_to(tuple(blank[0] - (8, 6)))
        v.drop()
        self.assertEqual(self._angles(), [("card", 15, 5), ("blank", 15, 4)])
        self.assertTrue(v.undo())
        self.assertEqual(self._angles(), [("card", 15, 5)])
        self.assertTrue(v.undo())
        self.assertEqual(self._angles(), [])
        self.assertFalse(v.undo())
        self.assertEqual(str(v.redo_button.cget("state")), "normal")
        self.assertEqual(v.adjust_row.winfo_manager(), "pack")
        self.assertTrue(v.redo())
        self.assertTrue(v.redo())
        self.assertEqual(self._angles(), [("card", 15, 5), ("blank", 15, 4)])
        np.testing.assert_allclose(items.load(self.items_copy)[4].outline[0],
                                   blank[0] - (8, 6), atol=0.2)
        v.undo()
        v.right_click_at(tuple((card[2] + card[3]) / 2))   # a different one
        self.assertFalse(v.redo())
        self.assertEqual(self._angles(), [("card", 15, 6)])
        v.undo_frame()                                     # also a move
        self.assertEqual(self._angles(), [])
        self.assertTrue(v.undo())
        self.assertEqual(self._angles(), [("card", 15, 6)])


if __name__ == "__main__":
    unittest.main()
