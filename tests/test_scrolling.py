"""Every scrolling area scrolls with the mouse wheel and trackpad gestures, through the shared
scroll part (a Mac's newer Tk sends two-finger scrolling as <TouchpadScroll>, which a window that
binds only the wheel ignores)."""

import ast
import inspect
import unittest
from pathlib import Path
from unittest import mock

from gaze_items import viewer, window_fit
from tests import window_checks
from tests.test_window_fit import _Fits

OWN_BINDINGS = ("<MouseWheel>", "<Button-4>", "<Button-5>", "<TouchpadScroll>")
SCROLLING_WIDGETS = ("ttk.Treeview(", "tk.Text(", "tk.Listbox(")


class _Widget:
    def __init__(self, kind):
        self.winfo_class = lambda: kind


class TestWithoutAWindow(unittest.TestCase):
    def test_a_drop_down_keeps_the_wheel_and_everything_else_scrolls_the_panel(self):
        """Catches a wheel over a drop-down both changing its value and scrolling the panel, and
        a wheel over the panel's labels and buttons doing nothing."""
        self.assertFalse(window_fit.scrolls_panel(_Widget("TCombobox")))
        for kind in ("TLabel", "TButton", "TFrame", "Canvas"):
            self.assertTrue(window_fit.scrolls_panel(_Widget(kind)), kind)
        self.assertTrue(window_fit.scrolls_panel(None))

    def test_every_scrolling_area_goes_through_the_shared_part(self):
        """Catches a new table, list, text box or scrolling panel bound to the wheel by hand
        (trackpad gestures would not scroll it on a Mac), or one with no scrolling at all."""
        package = Path(window_fit.__file__).parent
        for path in [*package.glob("*.py"), *package.glob("dev_only/*.py")]:
            text = path.read_text(encoding="utf-8")
            for binding in OWN_BINDINGS:
                self.assertNotIn(binding, text, path.name)
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.FunctionDef):
                    body = ast.get_source_segment(text, node)
                    if any(kind in body for kind in SCROLLING_WIDGETS):
                        self.assertTrue("add_bars(" in body or "scroll.add(" in body,
                                        f"{path.name}: {node.name}")
        for function in (window_fit.add_bars, window_fit.scrolled):
            self.assertIn("scroll.add(", inspect.getsource(function), function.__name__)
        source = Path(viewer.__file__).read_text(encoding="utf-8")
        self.assertIn("scroll.add(self.timeline", source)


class TestScrollingInAWindow(_Fits):
    def _panel(self, rows=60):
        box = self.closes(window_checks.tk.Toplevel(self.root))
        holder, inner = window_fit.scrolled(box, max_height=120)
        holder.pack(fill="both", expand=True)
        choice = window_checks.ttk.Combobox(inner, values=["a", "b"], state="readonly")
        choice.pack(anchor="w")
        labels = [window_checks.ttk.Label(inner, text=f"row {n}") for n in range(rows)]
        for label in labels:
            label.pack(anchor="w")
        window_fit.fit(box)
        box.geometry("+300+300")        # clear of the main window, so the pointer spot is the box's
        box.lift()
        box.focus_force()               # Tk hands wheel events to the window with the focus
        self.assertTrue(window_checks.settle(self.root, self.events), "the box did not settle")
        return holder.canvas, labels[0], choice

    def _send(self, widget, sequence, delta):
        x, y = widget.winfo_rootx() + 2, widget.winfo_rooty() + 2
        self.assertIs(widget.winfo_containing(x, y), widget,
                      "the test's pointer position is not over the widget")
        widget.event_generate(sequence, delta=delta, x=2, y=2, rootx=x, rooty=y, when="now")

    def test_the_wheel_scrolls_a_panel_from_anywhere_inside_it(self):
        """Catches a panel that scrolls only over its empty background (the old binding was on
        the panel itself, not on what is inside it)."""
        canvas, label, _choice = self._panel()
        with mock.patch.object(window_fit, "pointer_widget", lambda _w: label):
            self._send(label, "<MouseWheel>", -120)
        self.assertGreater(canvas.yview()[0], 0, "the wheel over a row did not scroll the panel")
        self.finish()

    def test_the_wheel_over_a_drop_down_leaves_the_panel_where_it_is(self):
        canvas, label, choice = self._panel()
        with mock.patch.object(window_fit, "pointer_widget", lambda _w: choice):
            self._send(choice, "<MouseWheel>", -120)
        self.assertEqual(canvas.yview()[0], 0, "the wheel over a drop-down scrolled the panel")
        with mock.patch.object(window_fit, "pointer_widget", lambda _w: label):
            self._send(label, "<MouseWheel>", -120)     # the same event over a row does arrive
        self.assertGreater(canvas.yview()[0], 0, "no wheel event reached the panel at all")
        self.finish()

    def test_a_trackpad_gesture_moves_the_panel_as_far_as_the_fingers(self):
        """Catches gestures ignored on a Mac's newer Tk (they arrive as <TouchpadScroll>)."""
        if float(self.root.tk.call("info", "patchlevel")[:3]) < 9:
            self.skipTest("this Tk sends trackpad scrolling as the wheel")
        canvas, label, _choice = self._panel()
        before = canvas.canvasy(0)
        fingers = 3 * window_fit.SCROLL_STEP_PX
        with mock.patch.object(window_fit, "pointer_widget", lambda _w: label):
            self._send(label, "<TouchpadScroll>", (-fingers) & 0xFFFF)   # y in the low 16 bits
        self.assertEqual(canvas.canvasy(0) - before, fingers)
        self.finish()


if __name__ == "__main__":
    unittest.main()
