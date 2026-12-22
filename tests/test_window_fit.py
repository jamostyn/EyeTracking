"""Windows never hide or overlap anything (gaze_items/window_fit.py).

- What can be told without a window runs everywhere: every window is measured by window_fit, and
  a wrapped text keeps to the room its label has.
- Every window and dialog (the full-screen fixation screen excepted: participants see it, and it
  stays as it is) is opened over the shown main window, as in the app, filled with long texts and
  many items, made its smallest size and looked over (tests/window_checks.py). That puts windows
  on the screen, so it runs only on GitHub's test machines (env GITHUB_ACTIONS), never on the developer's
  computer.
"""

import ast
import datetime
import os
import shutil
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import numpy as np

from gaze_items import (batch_window, catalog_window, items, library_window,
                        name_box, recording, region, region_pipeline,
                        region_window, runs, runs_window, viewer, window,
                        window_fit)
from tests import STUCK_AFTER_S, synthetic, window_checks
from tests.test_cloud import SPANS, _CloudFiles
from tests.test_editing import _Windowed
from tests.test_runs import WHEN, _rows, _views

ON_GITHUB = bool(os.environ.get("GITHUB_ACTIONS"))
LONG = ("a very long line of status that goes on and on, much further than "
        "any window is wide, naming things such as a recording and its steps, " * 4)


class _Label:
    """Stands in for a ttk label with 12 and 10 pixels of padding and 7 pixel wide digits."""

    def __init__(self):
        self.options = {"font": "made-up", "padding": (12, 4, 10, 4), "wraplength": ""}
        self.tk = types.SimpleNamespace(call=lambda *_: 7)
        self.cget = self.options.get
        self.configure = lambda **options: self.options.update(options)
        self.winfo_fpixels = float
        self.winfo_toplevel = types.SimpleNamespace      # no window built: refit does nothing

    def bind(self, _event, handler, add=None):
        self.resized = handler


class TestWithoutAWindow(unittest.TestCase):
    def test_a_wrapped_text_keeps_to_the_room_inside_its_label(self):
        """Catches text wrapped at the label's full width, padding included (the
        end of every line cut off), and a label that asks for less room than
        the width it wraps at (both so until 2026-12-13)."""
        label = _Label()
        window_fit.wrap_label(label, minimum=160)
        self.assertGreaterEqual(label.options["width"] * 7, 160)
        label.resized(types.SimpleNamespace(width=500))
        self.assertEqual(label.options["wraplength"], 500 - 22)

    def test_a_row_that_is_too_narrow_says_what_each_control_asks_for(self):
        """Catches a failed run naming only the row's total (two rounds of
        guessing which control to move), or the numbers cut off in the report."""
        def widget(kind, text, width, kids=(), **packed):
            return types.SimpleNamespace(
                cget=lambda _option: text, winfo_class=lambda: kind,
                winfo_manager=lambda: "pack", pack_info=lambda: packed,
                winfo_children=lambda: kids, winfo_reqwidth=lambda: width,
                winfo_reqheight=lambda: 20, winfo_height=lambda: 20,
                winfo_width=lambda: min(width, 1240), winfo_ismapped=lambda: True,
                winfo_x=lambda: 0, winfo_y=lambda: 0)

        kids = [widget("TButton", f"Button {n}", 110 + n, side="left", padx=gaps)
                for n, gaps in enumerate([0, 10, (6, 0), "16 4"] * 3)]
        row = widget("TFrame", "a row", 1300, kids, side="top", padx=0)
        with mock.patch.object(window_checks, "_text_width", lambda _label: 0):
            found = window_checks.problems(widget("Tk", "", 1240, [row]))
        said = window_checks.report(found, types.SimpleNamespace(about="Tk"))
        self.assertIn("is 1240x20 but needs 1300x20", said)
        for asked in ("110+0", "111+20", "112+6", "113+20", "121+20"):
            self.assertIn(asked, said)

    def test_every_window_gets_its_size_from_window_fit(self):
        """Catches a new window or box that is never measured (it can be made so
        small that its buttons vanish), and a typed-in smallest size or wrap width."""
        package = Path(window_fit.__file__).parent
        for path in package.glob("*.py"):
            if path.name in ("fixation_window.py", "window_fit.py"):
                continue
            text = path.read_text(encoding="utf-8")
            self.assertNotIn(".minsize(", text, path.name)
            self.assertNotIn("wraplength=", text, path.name)     # wrap_label does it
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.FunctionDef):
                    body = ast.get_source_segment(text, node)
                    if "tk.Toplevel(" in body or "tk.Tk(" in body and "Window(" not in body:
                        self.assertIn("window_fit.fit(", body, f"{path.name}: {node.name}")


@unittest.skipUnless(ON_GITHUB, "shows windows: runs only on GitHub")
class _Fits(_Windowed):
    def setUp(self):
        super().setUp()
        limit = mock.patch.object(window_fit, "screen_limit", window_checks.laptop_limit)
        limit.start()
        self.addCleanup(limit.stop)
        self.found = []
        # An error in a handler is only printed by Tk; here it is a finding.
        self.root.report_callback_exception = lambda _kind, error, _trace: \
            self.found.append(f"error in a handler: {error!r}")
        self.events = window_checks.Events(self.root, STUCK_AFTER_S - 20)
        self.addCleanup(self.events.stop)
        # A pointer resting on a widget must not draw a tip into the window being checked.
        region_window.tooltip.set_delay(10 ** 6)
        self.addCleanup(region_window.tooltip.set_delay, None)
        # The main window is up before any box opens over it, as in the app.
        self.root.deiconify()
        self.assertTrue(window_checks.settle(self.root, self.events),
                        "the main window did not come up")

    def check(self, win, name):
        self.found += [f"{name}: {f}" for f in window_checks.check(win, self.events)]

    def closes(self, win):
        self.addCleanup(lambda: win.winfo_exists() and win.destroy())
        return win

    def finish(self):
        if self.found:
            self.fail(window_checks.report(self.found, self.events))


class TestMainWindow(_Fits):
    def _window(self):
        w = super()._window()
        # _life_size made the picture say it is 800x600; here its real size counts.
        del w.canvas.winfo_width, w.canvas.winfo_height
        return w

    def test_the_main_window_in_both_modes_at_its_smallest_size(self):
        """Catches a control cut off or overlapped when the window is as small as it can be,
        with 80 items, a long status, a long recording name and a long saved-items line, in
        each mode, and a window that needs more than a 1280 x 720 screen."""
        w = self._window()
        for n in range(80):
            w.listbox.insert("end", f"item number {n} with a long name")
        w.status_var.set(LONG)
        w.recording_var.set(window_fit.shorten(LONG, window.NAME_LONGEST)
                            + "   123456 frames, 4115 s")
        w.saved_var.set(window_fit.shorten(LONG, window.SAVED_LONGEST))
        w.how_var.set(max(window.HOW_IDLE, window.HOW_FEW, window.HOW_CLOSE, key=len))
        self.check(w.root, "main window, items")
        w.mode.set(window.settings.MODE_SCREEN)
        w._mode_changed()
        w.layout_var.set(LONG)
        self.check(w.root, "main window, screen with markers")
        w.mode.set(window.settings.MODE_OBJECTS)
        w._mode_changed()
        self.check(w.root, "main window, back to items")
        self.finish()

    def test_the_summary_box(self):
        """Catches a summary box with no scrollbars, or bigger than the screen."""
        w = self._window()
        w._show_summary("a line of the summary " * 20 + "\n" + "\n".join(
            f"line {n}" for n in range(300)))
        self.check(self.closes(w.summary_window), "summary box")
        self.finish()


class TestDialogs(_Fits):
    def _entries(self, n):
        return [types.SimpleNamespace(
            path=f"/r/{i}", start_ns=1_700_000_000_000_000_000 + i, wearer="a wearer",
            seconds=90.0, name=f"recording folder {i} with a long name", tracked=bool(i % 2))
            for i in range(n)]

    def test_the_batch_box(self):
        """Catches the Run and Close buttons pushed out by 60 recordings and 60 saved items,
        and the long line above them cutting off."""
        rows = [(f"saved item {i} with a long name", 3, ["x"]) for i in range(60)]
        with mock.patch.object(batch_window.catalog, "entries",
                               lambda home=None: self._entries(60)), \
                mock.patch.object(batch_window.library, "rows", lambda folder=None: rows):
            box = batch_window.BatchBox(self.root, lambda *a: None)
        self.closes(box.win)
        box.said_var.set(LONG)
        self.check(box.win, "batch box")
        self.finish()

    def test_the_recordings_box(self):
        """Catches the buttons pushed out by 60 recordings, and a long scan report cutting off."""
        with mock.patch.object(catalog_window.catalog, "entries",
                               lambda home=None: self._entries(60)):
            box = catalog_window.RecordingsBox(self.root, lambda p: None, said=LONG * 3)
        self.check(self.closes(box.win), "recordings box")
        self.finish()

    def test_the_saved_items_box(self):
        """Catches OK and Cancel pushed out by 60 saved items, and long names cutting off."""
        for count, name in ((60, "saved items box"), (0, "saved items box, nothing saved")):
            rows = [(f"saved item {i} " + "long " * 30, 3, ["x", "y"]) for i in range(count)]
            with mock.patch.object(library_window.library, "rows", lambda folder=None: rows):
                box = library_window.SavedItemsBox(self.root, [], lambda names: None)
            self.check(self.closes(box.win), name)
            box.win.destroy()
        self.finish()

    def test_the_name_box(self):
        """Catches the name buttons growing wider and taller than the screen with 150 items."""
        box = name_box.NameBox(self.root, [f"item {i} " + "x" * 50 for i in range(150)])
        self.check(self.closes(box.win), "name box")
        self.finish()

    def test_the_object_in_a_region_box(self):
        """Catches Find in every frame or Close pushed out, or a long item name or reason
        cutting off, in each region kind's set-up (four corners with a size, five corners,
        the marked screen with a long layout line), and the result with 3,000 frames whose
        path leaves the region, at the box's smallest size."""
        long_name = "item " + "with a very long name " * 4
        views = [items.View(long_name + "four", 0, items.box_quad(10, 10, 200, 100)),
                 items.View(long_name + "five", 3, np.float32(
                     [[0, 0], [90, 0], [120, 40], [60, 90], [0, 60]])),
                 items.View("cup", 0, items.box_quad(40, 40, 30, 30))]
        folder = self.enterContext(tempfile.TemporaryDirectory())
        host = types.SimpleNamespace(
            _busy=False, region_views=lambda: views, work_folder=lambda: folder,
            layout_text=lambda: "Layout: " + LONG, layout_chosen=lambda: False,
            choose_layout=lambda parent=None: None, start_region=lambda setup: None,
            open_folder=lambda path: None)
        box = region_window.RegionBox(self.root, host)
        self.closes(box.win)
        for choice in (views[0].name, views[1].name, region.SCREEN_CHOICE):
            box.region_var.set(choice)
            box._region_chosen()
            self.check(box.win, f"region box, set-up, {choice[-20:]}")
        rows = [region_pipeline.Row(n, n / 30, n, 200.0 * np.sin(n / 300),
                                    50 + 80.0 * np.cos(n / 200), n % 3 != 0, 1.0,
                                    "direct", "direct", 1.0, None, None, None)
                for n in range(3000)]
        box.show_result(region_pipeline.RegionRun(
            folder, region.Setup(long_name, "cup", region.KIND_CORNERS, 120.0, 80.0, "cm"),
            "cm", region.rectangle(120, 80), rows, "", "2026-12-21 10:00"))
        self.check(box.win, "region box, result")
        self.finish()

    def test_what_is_added_to_a_scrolling_area_later_can_be_reached(self):
        """Catches content added after the window was built (the viewer's eye pictures) lying
        past the end of what the area scrolls to, or wider than the area."""
        box = self.closes(window_checks.tk.Toplevel(self.root))
        holder, inner = window_fit.scrolled(box, max_height=120)
        holder.pack(fill="both", expand=True)
        for n in range(3):
            window_checks.ttk.Label(inner, text=f"row {n}").pack(anchor="w")
        window_fit.fit(box)
        self.check(box, "scrolling area")
        for n in range(40):
            window_checks.ttk.Label(inner, text=f"a wider row, added later, {n}").pack(anchor="w")
        window_fit.refit(box)
        self.check(box, "scrolling area with more in it")
        self.finish()


class TestResultWindows(_CloudFiles, _Fits):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        synthetic.write_fixations(cls.folder, SPANS)
        cls.rec = recording.load(cls.folder)

    def setUp(self):
        super().setUp()
        self._clean()

    def test_the_viewer_and_its_boxes(self):
        """Catches the viewer growing 16 pixels taller per item (the rows now scroll past
        TIMELINE_ROWS_SHOWN), its side column and bars cut off with every bar on show, and the
        export and Pupil Cloud boxes with their buttons out of reach."""
        self._put_areas()
        self._put_gaze()
        with mock.patch.object(viewer, "TIMELINE_ROWS_SHOWN", 2):
            v = viewer.Viewer(self.root, self.loaded)
        self.addCleanup(lambda: v.win.winfo_exists() and v.close())
        v.cloud_bar.show_error = lambda text: self.found.append(f"Pupil Cloud: {text}")
        self.assertEqual(int(v.timeline.cget("height")), viewer.ROW_HEIGHT * 2 + 8)
        self.check(v.win, "viewer")
        v.correction_bar.frame.pack(fill="x", side="top", after=v.cloud_bar.frame)
        v.adjust_row.pack(fill="x", side="top", after=v._top)
        v.adjust_var.set(viewer.DRAWING_TEXT)
        v.review_var.set(LONG)
        v.cloud_bar.said_var.set(LONG)
        v.looking_var.set("Looking at: " + window_fit.shorten(LONG, viewer.LOOKING_LONGEST))
        # The picture is drawn again at every size, which would put the real texts back.
        with mock.patch.object(v, "show_frame"):
            self.check(v.win, "viewer, every bar and long texts")
        for box, name in ((v.export_dialog(), "export box"),
                          (v.cloud_bar.pair_box(), "Pupil Cloud pair box"),
                          (v.cloud_bar.compare_box(), "Pupil Cloud compare box")):
            self.check(self.closes(box), name)
            box.destroy()
        self.finish()

    def test_the_history_window_with_many_runs(self):
        """Catches the table, chart and views text cut off when short, tables with no
        scrollbars, and a window that opens taller than a 720 high screen."""
        folder = os.path.join(self.tmp, "runs_fit")
        shutil.rmtree(folder, ignore_errors=True)
        os.makedirs(folder)
        for minute in range(30):
            runs.record(folder, _views(*range(0, 40 + minute)), [], [],
                        _rows([(f"item {i}", 0.5) for i in range(30)]), 1800, 0.4,
                        WHEN + datetime.timedelta(minutes=minute))
        box = runs_window.RunsWindow(self.root, folder, label="Tracking 1")
        self.check(self.closes(box.win), "history window")
        self.finish()


if __name__ == "__main__":
    unittest.main()
