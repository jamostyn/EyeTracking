"""Windows never hide or overlap anything (gaze_items/window_fit.py).

Every window and dialog (the full-screen fixation screen excepted: participants see it, and it
stays as it is) is built with a long status and many items. Two kinds of check:
- In a hidden window (everywhere the tests run, skipped in the agent sandbox): the smallest
  size is at least what the content asks for and never more than the screen. A hidden window
  that was never shown is not laid out, so nothing about positions can be read from it.
- Positions (every control fully inside its window and none overlapping or squeezed) are read
  from a REAL, shown window, set to its smallest size. That puts a window on the screen, so it
  runs only on GitHub's test machines (env GITHUB_ACTIONS), never on the developer's computer.
Findings are collected, one short line each, and reported together at the end of the test, so
one run names every window that has a problem.
"""

import datetime
import os
import shutil
import time
import types
import unittest
from unittest import mock

from gaze_items import (batch_window, catalog_window, library_window,
                        name_box, runs, runs_window, viewer, window, window_fit)
from tests.test_editing import _Windowed
from tests.test_runs import WHEN, _rows, _views

SMALL_SCREEN = (1280, 720)        # the smallest screen a window has to fit
ON_GITHUB = bool(os.environ.get("GITHUB_ACTIONS"))
SHOW_WAIT_S = 10                  # longest wait for a window to be shown and settled
LONG = ("a very long line of status that goes on and on, much further than "
        "any window is wide, naming things such as a recording and its steps, " * 4)


def settle(win):
    """Let the pending re-measuring (window_fit.refit) happen."""
    for _ in range(3):
        win.update_idletasks()
        time.sleep(window_fit.REFIT_DELAY_MS / 1000 + 0.02)
        win.update()


def show_and_wait(win, size=None):
    """Put the window on the screen (GitHub only) and wait, at most SHOW_WAIT_S, until it is
    shown and has stopped changing size (and has `size`, when given). Returns its size."""
    try:
        win.transient("")          # a dialog of a hidden window would stay hidden with it
    except Exception:
        pass
    win.deiconify()
    if size:
        win.geometry(f"{size[0]}x{size[1]}")
    end = time.monotonic() + SHOW_WAIT_S
    seen, still = None, 0
    while time.monotonic() < end:
        win.update()
        now = (win.winfo_width(), win.winfo_height())
        still = still + 1 if now == seen and win.winfo_viewable() else 0
        seen = now
        if still >= 5 and (size is None or now == tuple(size)):
            break
        time.sleep(0.05)
    return seen


class _Fits(_Windowed):
    def setUp(self):
        super().setUp()
        self.problems = []

    def report(self):
        """Fail with every finding of this test, one per line."""
        if self.problems:
            self.fail("\n" + "\n".join(self.problems))

    def check(self, win, name):
        """The window's smallest size, and (on GitHub) the window at that size."""
        settle(win)
        need = (win.winfo_reqwidth(), win.winfo_reqheight())
        limit = window_fit.screen_limit(win)
        smallest = tuple(int(v) for v in win.wm_minsize())
        wanted = tuple(min(n, m) for n, m in zip(need, limit))
        if smallest[0] < wanted[0] or smallest[1] < wanted[1]:
            self.problems.append(f"{name}: smallest size {smallest} is below what its content asks for {need}")
        if smallest[0] > limit[0] or smallest[1] > limit[1]:
            self.problems.append(f"{name}: smallest size {smallest} is larger than the screen allows {limit}")
        if not ON_GITHUB:
            return          # positions need a shown window: never on the developer's computer
        size = show_and_wait(win, smallest)
        if size != smallest:
            self.problems.append(f"{name}: at its smallest size {smallest} the window is {size}")
        self._inside_and_apart(win, win, name)

    def _inside_and_apart(self, win, parent, name):
        kids = [c for c in parent.winfo_children()
                if c.winfo_manager() in ("pack", "grid", "place")
                and c.winfo_class() != "Toplevel"]
        boxes = []
        for c in kids:
            x, y, w, h = c.winfo_x(), c.winfo_y(), c.winfo_width(), c.winfo_height()
            where = f"{name}: {c.winfo_class()} {c}"
            if x < 0 or y < 0:
                self.problems.append(f"{where} starts outside the window")
            if x + w > parent.winfo_width():
                self.problems.append(f"{where} is cut off on the right")
            if y + h > parent.winfo_height():
                self.problems.append(f"{where} is cut off at the bottom")
            if w < c.winfo_reqwidth() or h < c.winfo_reqheight():
                self.problems.append(
                    f"{where} is squeezed to {w}x{h}, it asks for {c.winfo_reqwidth()}x{c.winfo_reqheight()}")
            boxes.append((c, x, y, x + w, y + h))
        for i, (a, ax1, ay1, ax2, ay2) in enumerate(boxes):
            for b, bx1, by1, bx2, by2 in boxes[i + 1:]:
                if min(ax2, bx2) - max(ax1, bx1) > 0 and min(ay2, by2) - max(ay1, by1) > 0:
                    self.problems.append(f"{name}: {a} overlaps {b}")
        for c in kids:
            self._inside_and_apart(win, c, name)

    def starts_on_the_screen(self, win, wanted, name):
        if wanted[0] > SMALL_SCREEN[0] or wanted[1] > SMALL_SCREEN[1]:
            self.problems.append(f"{name}: asks to open at {wanted}, more than 1280x720")
        w, h = (int(v) for v in win.wm_geometry().split("+")[0].split("x"))
        if w > win.winfo_screenwidth() or h > win.winfo_screenheight():
            self.problems.append(f"{name}: opens at {w}x{h}, larger than the screen")

    def _hide(self, box):
        box.withdraw()
        self.addCleanup(lambda: box.winfo_exists() and box.destroy())


class TestMainWindow(_Fits):
    def _many(self, w):
        for n in range(80):
            w.listbox.insert("end", f"item number {n} with a long name")
        w.status_var.set(LONG)
        w.recording_var.set(LONG)
        w.saved_var.set(window_fit.shorten(LONG, window.SAVED_LONGEST))
        w.how_var.set(LONG)

    def test_the_main_window_in_both_modes_at_its_smallest_size(self):
        """Catches a control cut off or overlapped when the window is as small as it can be,
        with 80 items, a long status, a long recording name and a long saved-items line, in
        each mode, and a window that opens bigger than a 1280 x 720 screen."""
        w = self._window()
        self.starts_on_the_screen(w.root, window.MAIN_SIZE, "main window")
        self._many(w)
        self.check(w.root, "main window, items")
        w.mode.set(window.settings.MODE_SCREEN)
        w._mode_changed()
        w.layout_var.set(LONG)
        self.check(w.root, "main window, screen with markers")
        w.mode.set(window.settings.MODE_OBJECTS)
        w._mode_changed()
        self.check(w.root, "main window, back to items")
        self.report()

    def test_the_summary_box(self):
        """Catches a summary box with no scrollbars, or bigger than the screen."""
        w = self._window()
        w._show_summary("a line of the summary " * 20 + "\n" + "\n".join(
            f"line {n}" for n in range(300)))
        self._hide(w.summary_window)
        self.starts_on_the_screen(w.summary_window, window.SUMMARY_SIZE, "summary box")
        self.check(w.summary_window, "summary box")
        self.report()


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
        self._hide(box.win)
        box.said_var.set(LONG)
        self.check(box.win, "batch box")
        self.report()

    def test_the_recordings_box(self):
        """Catches the buttons pushed out by 60 recordings, and a long scan report cutting off."""
        with mock.patch.object(catalog_window.catalog, "entries",
                               lambda home=None: self._entries(60)):
            box = catalog_window.RecordingsBox(self.root, lambda p: None, said=LONG)
        self._hide(box.win)
        self.check(box.win, "recordings box")
        self.report()

    def test_the_saved_items_box(self):
        """Catches OK and Cancel pushed out by 60 saved items, and long names cutting off."""
        rows = [(f"saved item {i} " + "long " * 30, 3, ["x", "y"]) for i in range(60)]
        with mock.patch.object(library_window.library, "rows", lambda folder=None: rows):
            box = library_window.SavedItemsBox(self.root, [], lambda names: None)
        self._hide(box.win)
        self.check(box.win, "saved items box")
        with mock.patch.object(library_window.library, "rows", lambda folder=None: []):
            empty = library_window.SavedItemsBox(self.root, [], lambda names: None)
        self._hide(empty.win)
        self.check(empty.win, "saved items box, nothing saved")
        self.report()

    def test_the_name_box(self):
        """Catches the name buttons growing wider and taller than the screen with 150 items."""
        box = name_box.NameBox(self.root, [f"item {i} " + "x" * 50 for i in range(150)],
                               show=False)
        self.addCleanup(lambda: box.win.winfo_exists() and box.win.destroy())
        self.check(box.win, "name box")
        self.report()


class TestResultWindows(_Fits):
    def test_the_viewer_with_a_timeline_that_scrolls(self):
        """Catches the viewer growing 16 pixels taller per item (the rows now scroll past
        TIMELINE_ROWS_SHOWN), its side column and bars cut off, and an export box with its
        buttons out of reach."""
        with mock.patch.object(viewer, "TIMELINE_ROWS_SHOWN", 2):
            v = viewer.Viewer(self.root, self.loaded)
        self._hide(v.win)
        self.addCleanup(lambda: v.win.winfo_exists() and v.close())
        self.starts_on_the_screen(v.win, viewer.VIEWER_SIZE, "viewer")
        self.assertEqual(int(v.timeline.cget("height")), viewer.ROW_HEIGHT * 2 + 8)
        v.review_var.set(LONG)
        v.looking_var.set("Looking at: " + LONG)
        self.check(v.win, "viewer")
        box = v.export_dialog()
        self._hide(box)
        self.check(box, "export box")
        self.report()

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
        self._hide(box.win)
        self.starts_on_the_screen(box.win, runs_window.RUNS_SIZE, "history window")
        self.check(box.win, "history window")
        self.report()


if __name__ == "__main__":
    unittest.main()
