"""The box that asks what a finished shape is (gaze_items/name_box.py),
and its wiring in the main window. (Its wiring in the results viewer is
in test_adjust.py.) Windows are withdrawn and never shown; `ask`, which
puts the box on the screen and waits, is stood in for."""

import types
import unittest

from gaze_items import items, name_box, viewer, window
from tests.test_editing import _Windowed
from tests.test_viewer import press


class TestTheBox(unittest.TestCase):
    def setUp(self):
        import tkinter as tk
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display available for tkinter")
        self.root.withdraw()
        self.addCleanup(self.root.destroy)

    def _box(self, names):
        box = name_box.NameBox(self.root, names, show=False)
        self.addCleanup(lambda: box.win.winfo_exists() and box.win.destroy())
        return box

    def test_the_names_offered_are_each_item_once_in_order(self):
        """Catches an item with three angles getting three buttons, the
        order being shuffled (so a button is not where it was last
        time), and a blank name getting a button."""
        self.assertEqual(
            name_box.options(["card", "blank", "card"], ["note", " ", "card",
                                                         None, " pen "]),
            ["card", "blank", "note", "pen"])
        box = self._box(["card", "blank", "card", "note"])
        self.assertEqual([b.cget("text") for b in box.buttons],
                         ["card", "blank", "note"])
        self.assertEqual(self._box([]).buttons, [])

    def test_a_button_names_the_shape_in_one_click(self):
        """Asked for: "quickly select existing options". Catches every button
        giving the last name (a loop's variable caught late), the box
        staying up after a choice, and a choice not reaching the
        caller."""
        box = self._box(["card", "blank", "note"])
        self.assertIsNone(box.result)
        box.buttons[1].invoke()
        self.assertEqual(box.result, "blank")
        self.assertFalse(box.win.winfo_exists())

    def test_the_field_makes_a_new_name_and_no_name_is_no_answer(self):
        """Asked for: "at the bottom is text field with new object button".
        Catches an empty field naming an item "" (or closing the box),
        spaces round the name being kept, Return in the field doing
        nothing (typing a name and Return is how it worked before), and
        Esc or the close button giving a name."""
        box = self._box(["card"])
        self.assertEqual(box.new_button.cget("text"), name_box.NEW_BUTTON)
        box.text.set("   ")
        box.new_button.invoke()
        self.assertTrue(box.win.winfo_exists())
        self.assertIsNone(box.result)
        box.text.set("  pen ")
        box.new_button.invoke()
        self.assertEqual(box.result, "pen")
        self.assertFalse(box.win.winfo_exists())

        box = self._box(["card"])
        box.text.set("mug")
        press(box.entry, "<Return>")
        self.assertEqual(box.result, "mug")
        self.assertFalse(box.win.winfo_exists())

        box = self._box(["card"])
        box.text.set("mug")
        press(box.win, "<Escape>")
        self.assertIsNone(box.result)
        self.assertFalse(box.win.winfo_exists())
        box = self._box(["card"])
        box.text.set("mug")
        box.cancel()                             # the close button
        self.assertIsNone(box.result)


class TestInTheMainWindow(_Windowed):
    def _asking(self, answer):
        """A main window whose name box is stood in for: `self.offered`
        holds the names each ask was given."""
        w = self._window()
        self.offered = []
        w.ask_name = lambda parent, names: (
            self.offered.append(list(names)), answer)[1]
        return w

    def _mouse(self, w, start, end=None):
        w._press(types.SimpleNamespace(x=start[0], y=start[1]))
        end = end or start
        w._motion(types.SimpleNamespace(x=end[0], y=end[1]))
        w._release(types.SimpleNamespace(x=end[0], y=end[1]))

    def _views(self, w):
        return [(v.name, v.frame) for v in items.load(w.items_path())]

    def test_both_windows_ask_with_the_box(self):
        """Catches a window left asking with the plain type-it-in box:
        the tests stand the box in, so nothing else would notice."""
        w = self._window()
        self.assertIs(w.ask_name, name_box.ask)
        v = viewer.Viewer(self.root, self.loaded)
        v.win.withdraw()
        self.addCleanup(v.close)
        self.assertIs(v.ask_name, name_box.ask)

    def test_a_finished_shape_is_offered_the_items_there_are(self):
        """Asked for: "when the AOI is complete ... it first pops up a menu
        with the existing options". Catches the box coming up before the
        shape is closed, the names offered being stale or missing (the
        item just added not offered next time), the answer not naming
        the shape, and a dragged box not asking the same way."""
        w = self._asking("card")
        w.show_frame(30)
        for dot in ((500, 60), (600, 60), (600, 140), (500, 140)):
            self._mouse(w, dot)
        self.assertEqual(self.offered, [])
        self._mouse(w, (501, 61))                # on the first dot: closed
        self.assertEqual(self.offered, [["card", "blank", "note"]])
        self.assertEqual(self._views(w)[3:], [("card", 30)])

        w.ask_name = lambda parent, names: (
            self.offered.append(list(names)), "pen")[1]
        self._mouse(w, (500, 300), (600, 380))   # a box
        self.assertEqual(self._views(w)[3:], [("card", 30), ("pen", 30)])
        self._mouse(w, (620, 300), (700, 380))
        self.assertEqual(self.offered[1:], [["card", "blank", "note"],
                                            ["card", "blank", "note", "pen"]])

    def test_no_answer_gives_the_shape_up(self):
        """Catches a shape with the box closed being kept under no name,
        or left half-drawn on the picture."""
        w = self._asking(None)
        w.show_frame(30)
        self._mouse(w, (500, 300), (600, 380))
        self.assertEqual(len(self.offered), 1)
        self.assertEqual(len(self._views(w)), 3)
        self.assertEqual(w.draft.points, [])


if __name__ == "__main__":
    unittest.main()
