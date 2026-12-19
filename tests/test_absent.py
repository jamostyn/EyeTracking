"""Marking an item "not here" (gaze_items/absent.py): the spans, a run
that honours them, and the results viewer's menu. Windows are withdrawn
and never shown; no update() is called."""

import csv
import os
import shutil
import tempfile
import unittest

import cv2
import numpy as np

from gaze_items import absent, adjust, items, pipeline, recording, tracker, viewer
from gaze_items.absent import Span
from tests import slow, synthetic
from tests.test_editing import _Windowed, _life_size
from tests.test_looks_and_pipeline import _Recorded

SQUARE = np.float32([[100, 100], [300, 100], [300, 300], [100, 300]])


class TestSpans(unittest.TestCase):
    def test_spans_of_one_item_that_meet_are_one_span(self):
        """Catches the list growing a span per click on a run of frames,
        two items' spans being joined, a gap between spans being filled,
        and a span given backwards being lost."""
        spans = absent.add([], "mug", 10, 20)
        spans = absent.add(spans, "mug", 21, 30)          # touching
        spans = absent.add(spans, "mug", 25, 40)          # overlapping
        spans = absent.add(spans, "cup", 15, 12)          # backwards
        spans = absent.add(spans, "mug", 50, 50)          # apart
        self.assertEqual(spans, [Span("cup", 12, 15), Span("mug", 10, 40),
                                 Span("mug", 50, 50)])
        self.assertEqual(absent.covering(spans, "mug", 40), Span("mug", 10, 40))
        self.assertIsNone(absent.covering(spans, "mug", 41))
        self.assertIsNone(absent.covering(spans, "cup", 30))
        self.assertEqual(absent.names_at(spans, 13), {"cup", "mug"})
        self.assertEqual(absent.names_at(spans, 45), set())

    def test_an_item_is_brought_back_for_a_span_or_for_one_frame(self):
        """Catches bringing back one frame taking the whole span with it
        (or leaving that frame in), a frame at the span's end leaving an
        empty span behind, and another item's span going too."""
        spans = [Span("cup", 0, 99), Span("mug", 10, 40)]
        self.assertEqual(absent.without_span(spans, "mug", 25),
                         [Span("cup", 0, 99)])
        self.assertEqual(absent.without_span(spans, "mug", 41), spans)
        self.assertEqual(absent.without_frame(spans, "mug", 25),
                         [Span("cup", 0, 99), Span("mug", 10, 24),
                          Span("mug", 26, 40)])
        self.assertEqual(absent.without_frame(spans, "mug", 10),
                         [Span("cup", 0, 99), Span("mug", 11, 40)])
        self.assertEqual(absent.without_frame([Span("mug", 7, 7)], "mug", 7),
                         [])

    def test_the_stretch_is_the_unbroken_run_of_frames_it_was_found_in(self):
        """Catches the stretch running through a frame the item was not
        found in, stopping one short at either end, or leaving the
        video."""
        there = tracker.Location(SQUARE, "direct", 20, 1.0, 1.0)
        found = [1, 1, 0, 1, 1, 1, 0, 1]
        frames = [{"mug": there if f else None, "cup": there} for f in found]
        self.assertEqual(absent.stretch(frames, "mug", 4), (3, 5))
        self.assertEqual(absent.stretch(frames, "mug", 0), (0, 1))
        self.assertEqual(absent.stretch(frames, "mug", 7), (7, 7))
        self.assertEqual(absent.stretch(frames, "cup", 4), (0, 7))
        hidden = absent.hide(frames[4], [Span("mug", 4, 4)], 4)
        self.assertIsNone(hidden["mug"])
        self.assertIs(hidden["cup"], there)
        self.assertIs(absent.hide(frames[4], [Span("mug", 5, 9)], 4),
                      frames[4])

    def test_the_spans_are_kept_in_a_file_beside_the_items(self):
        """Catches the spans not surviving a restart, an empty list
        leaving a stale file behind (the item would stay hidden), and a
        file that cannot be read being taken for "no spans" (the run
        would quietly bring the wrong outlines back)."""
        folder = tempfile.mkdtemp(prefix="gaze_absent_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        path = absent.path_beside(os.path.join(folder, "items.json"))
        self.assertEqual(os.path.dirname(path), folder)
        self.assertEqual(absent.load(path), [])
        absent.save(path, [Span("mug", 30, 40), Span("mug", 10, 20)])
        self.assertEqual(absent.load(path),
                         [Span("mug", 10, 20), Span("mug", 30, 40)])
        absent.save(path, [])
        self.assertFalse(os.path.exists(path))
        with open(path, "w", encoding="utf-8") as f:
            f.write('{"not_here": [{"name": "mug"}]}')
        with self.assertRaises(absent.AbsentError):
            absent.load(path)


class TestInTheCorrections(unittest.TestCase):
    def test_an_item_not_here_has_no_outline_and_no_correction(self):
        """Catches the outline still being shown (or still being
        grabbable), a correction made earlier in those frames being
        saved as an angle of something that is not there, and other
        frames or items losing theirs."""
        there = tracker.Location(SQUARE, "direct", 20, 1.0, 1.0)
        frame = {"mug": there, "cup": there}
        a = adjust.Adjustments()
        a.drag(5, "mug", 0, SQUARE, (100, 100), (90, 90))
        a.drag(9, "mug", 0, SQUARE, (100, 100), (90, 90))
        a.not_here("mug", 3, 6)
        self.assertIsNone(a.shown(5, frame)["mug"])
        self.assertIsNotNone(a.shown(5, frame)["cup"])
        self.assertIsNotNone(a.shown(7, frame)["mug"])
        self.assertEqual(sorted(a.changed), [(9, "mug")])
        self.assertEqual(a.grab(5, frame, (200, 200), 9), ("cup", adjust.WHOLE))
        self.assertEqual(a.absent_here(5), [Span("mug", 3, 6)])
        self.assertEqual(a.absent_here(7), [])

    def test_drawing_it_there_or_undoing_brings_it_back(self):
        """Catches a shape drawn on a frame its item is "not here" in
        being thrown away by the next Track, the rest of the span going
        with that frame, and Undo's state leaving the spans out."""
        a = adjust.Adjustments(spans=[Span("mug", 3, 6)])
        before = a.state()
        self.assertTrue(a.add(4, "mug", SQUARE))
        self.assertEqual(a.absent, [Span("mug", 3, 3), Span("mug", 5, 6)])
        self.assertIsNotNone(a.shown(4, {"mug": None})["mug"])
        self.assertFalse(adjust.same_state(before, a.state()))
        a.restore(before)
        self.assertEqual((a.changed, a.absent), ({}, [Span("mug", 3, 6)]))
        self.assertTrue(adjust.same_state(before, a.state()))
        self.assertTrue(a.bring_back("mug", 5))
        self.assertFalse(a.bring_back("mug", 5))
        self.assertEqual(a.absent, [])


class TestTheTrackerForgets(unittest.TestCase):
    def test_an_item_is_not_carried_on_from_a_frame_it_was_not_in(self):
        """The second frame is too blurred to know the card by; it can
        only be carried there from the frame before. Catches an item
        marked "not here" being carried, by that step, into the frames
        after its span."""
        desk = synthetic.desk()
        frame = synthetic.frame_of(desk, synthetic.view_of())
        view = items.View("card", 0, synthetic.true_quad(
            "card", synthetic.view_of()))
        blurred = cv2.GaussianBlur(synthetic.frame_of(
            desk, synthetic.view_of(shift=(4, 2))), (0, 0), 14)
        track = tracker.Tracker([view], {0: frame})
        track.update(frame)
        self.assertEqual(track.update(blurred)["card"].method,
                         tracker.METHOD_FLOW)
        track = tracker.Tracker([view], {0: frame})
        track.update(frame)
        track.forget("card")
        self.assertIsNone(track.update(blurred)["card"])


@slow
class TestARun(_Recorded):
    """The made-up recording, tracked with the card marked "not here"
    in frames 20 to 40 (the eye is on the card until frame 30)."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.work = os.path.join(cls.tmp, "work")
        os.makedirs(cls.work)
        cls.own_items = os.path.join(cls.work, "items.json")
        shutil.copy(cls.items_path, cls.own_items)
        absent.save(absent.path_beside(cls.own_items), [Span("card", 20, 40)])
        cls.result = pipeline.run(cls.folder, cls.own_items,
                                  work_folder=cls.work)

    def _rows(self, name):
        with open(os.path.join(self.result.out_dir, name), newline="",
                  encoding="utf-8") as f:
            return list(csv.DictReader(f))

    def test_the_item_has_no_outline_and_no_look_in_those_frames(self):
        """Asked for: "delete a view completely in the results if the object
        it thinks is there is actually not in the scene". Catches the
        span being ignored by the run, cutting a frame short or long at
        either end, hiding another item, and gaze still being counted on
        the item while it is "not here"."""
        by = {(int(r["frame"]), r["item"]): r["found"]
              for r in self._rows("item_positions.csv")}
        self.assertEqual({by[(n, "card")] for n in range(20, 41)}, {"0"})
        self.assertEqual((by[(19, "card")], by[(41, "card")]), ("1", "1"))
        self.assertEqual({by[(n, "blank")] for n in range(20, 41)}, {"1"})
        on_card = [int(r["frame"]) for r in self._rows("gaze_items.csv")
                   if r["item"] == "card"]
        self.assertTrue(on_card)
        self.assertLess(max(on_card), 20)
        card_looks = [l for l in self.result.looks if l.item == "card"]
        self.assertEqual(len(card_looks), 1)
        self.assertLess(card_looks[0].end, 20 / synthetic.FPS + 0.02)
        self.assertIn("card 20-40", self.result.summary)

    def test_frames_that_reuse_an_earlier_answer_honour_it_too(self):
        """With every third frame searched, frame 20 shows frame 18's
        answer. Catches the span being applied only to the frames that
        were searched."""
        rec = recording.load(self.folder)
        _names, locations = pipeline.follow(
            rec, items.load(self.own_items), every=3,
            spans=[Span("card", 20, 40)])
        self.assertEqual([locations[n]["card"] is None
                          for n in (18, 19, 20, 40, 41, 42)],
                         [False, False, True, True, False, False])

    def test_a_spans_file_that_cannot_be_read_stops_the_run(self):
        """Catches a damaged file being read as "nothing is marked not
        here": the run would bring the wrong outlines back unasked."""
        folder = os.path.join(self.tmp, "bad")
        os.makedirs(folder)
        path = os.path.join(folder, "items.json")
        shutil.copy(self.items_path, path)
        with open(absent.path_beside(path), "w", encoding="utf-8") as f:
            f.write("not json")
        with self.assertRaises(items.ItemsError) as caught:
            pipeline.run(self.folder, path, work_folder=folder)
        self.assertIn(absent.FILE_NAME, str(caught.exception))


class TestInTheMainWindow(_Windowed):
    def test_renaming_an_item_takes_its_not_here_stretches_along(self):
        """Catches a renamed item's stretches staying under the old
        name: the next Track would bring the wrong outlines back."""
        w = self._window()
        path = absent.path_beside(w.items_path())
        absent.save(path, [Span("card", 5, 9), Span("blank", 1, 2)])
        self.addCleanup(lambda: os.path.exists(path) and os.remove(path))
        index = [v.name for v in w.marking.views].index("card")
        self.assertTrue(w.rename_item(index, " wallet "))
        self.assertEqual(absent.load(path),
                         [Span("blank", 1, 2), Span("wallet", 5, 9)])
        self.assertFalse(w.rename_item(index, "  "))
        self.assertEqual(absent.load(path),
                         [Span("blank", 1, 2), Span("wallet", 5, 9)])


def _labels(v) -> list:
    return [v.menu.entrycget(i, "label")
            for i in range(v.menu.index("end") + 1)
            if v.menu.type(i) == "command"]


def _choose(v, label) -> None:
    for i in range(v.menu.index("end") + 1):
        if v.menu.type(i) == "command" \
                and v.menu.entrycget(i, "label") == label:
            v.menu.invoke(i)
            return
    raise AssertionError(f"no menu entry {label!r} among {_labels(v)}")


class TestInTheViewer(_Windowed):
    def setUp(self):
        super().setUp()
        self.items_copy = os.path.join(self.tmp, f"items_{self.id()}.json")
        shutil.copy(self.items_path, self.items_copy)
        self.spans_path = absent.path_beside(self.items_copy)
        self.addCleanup(lambda: os.path.exists(self.spans_path)
                        and os.remove(self.spans_path))

    def _viewer(self):
        v = viewer.Viewer(self.root, self.loaded, items_path=self.items_copy)
        v.win.withdraw()
        _life_size(v.canvas)
        self.posted = []
        v.post_menu = self.posted.append     # it would come up on screen
        v.ask_name = lambda parent, names: None
        self.addCleanup(lambda: v.win.winfo_exists() and v.close())
        v.show_frame(15)
        return v

    def _inside(self, v, name):
        return tuple(v.results.locations[v.frame_number][name].outline
                     .mean(axis=0))

    def test_a_stretch_the_run_on_show_already_had_is_not_news(self):
        """Catches the viewer opening on results whose run already
        honoured a stretch and saying "1 stretch marked not here ...
        Track again" with nothing waiting for a Track; and that stretch
        being counted with one marked now."""
        absent.save(self.spans_path, [Span("card", 100, 110)])
        v = self._viewer()
        self.assertNotIn("not here", v.adjust_var.get())
        self.assertEqual(v.adjust_row.winfo_manager(), "")
        v.mark_not_here("blank", 15, 15)
        self.assertIn("1 stretch marked not here", v.adjust_var.get())

    def test_a_right_click_inside_an_outline_offers_not_here(self):
        """Catches the menu not offering it, offering it for the wrong
        item, the stretch being some other run of frames, the outline
        staying on show, nothing being saved for the next Track, and
        frames outside the stretch losing the item."""
        v = self._viewer()
        first, last = absent.stretch(v.results.locations, "card", 15)
        self.assertEqual((first, last), (0, 59))
        v.right_click_at(self._inside(v, "card"))
        self.assertEqual(len(self.posted), 1)
        self.assertEqual(_labels(v), [
            viewer.NEW_ITEM, "card is not here: this frame",
            "card is not here: frames 0 to 59",
            "card is not here: the whole video"])
        _choose(v, "card is not here: frames 0 to 59")
        self.assertIsNone(v.adjust.shown(15, v.results.locations[15])["card"])
        self.assertIsNotNone(
            v.adjust.shown(15, v.results.locations[15])["blank"])
        self.assertIsNotNone(
            v.adjust.shown(100, v.results.locations[100])["card"])
        self.assertEqual(absent.load(self.spans_path), [Span("card", 0, 59)])
        self.assertIn("1 stretch marked not here", v.adjust_var.get())
        self.assertEqual(v.adjust_row.winfo_manager(), "pack")
        # The outline is gone, so the same place is bare picture now.
        self.assertFalse(v.press_at(self._inside(v, "card")))

    def test_this_frame_only_and_the_whole_video(self):
        """Catches "this frame" taking the stretch, and "the whole
        video" stopping at the stretch's end."""
        v = self._viewer()
        v.right_click_at(self._inside(v, "card"))
        _choose(v, "card is not here: this frame")
        self.assertEqual(v.adjust.absent, [Span("card", 15, 15)])
        v.show_frame(16)
        # The stretch on offer now begins after the frame taken out.
        v.right_click_at(self._inside(v, "card"))
        self.assertIn("card is not here: frames 16 to 59", _labels(v))
        _choose(v, "card is not here: the whole video")
        self.assertEqual(v.adjust.absent, [Span("card", 0, 119)])
        self.assertIsNone(
            v.adjust.shown(100, v.results.locations[100])["card"])

    def test_it_is_brought_back_from_the_menu_or_by_undo(self):
        """Catches there being no way back once the outline (the thing
        to right-click) has gone, Bring back leaving the file as it was,
        and Undo and Redo not covering "not here"."""
        v = self._viewer()
        v.right_click_at(self._inside(v, "card"))
        _choose(v, "card is not here: frames 0 to 59")
        v.show_frame(30)
        v.right_click_at((400, 560))                     # bare picture
        self.assertEqual(_labels(v), [
            viewer.NEW_ITEM, "Bring card back (not here, frames 0 to 59)"])
        _choose(v, "Bring card back (not here, frames 0 to 59)")
        self.assertEqual(v.adjust.absent, [])
        self.assertFalse(os.path.exists(self.spans_path))
        self.assertIsNotNone(
            v.adjust.shown(30, v.results.locations[30])["card"])
        self.assertTrue(v.undo())
        self.assertEqual(absent.load(self.spans_path), [Span("card", 0, 59)])
        self.assertTrue(v.undo())
        self.assertEqual(v.adjust.absent, [])
        self.assertTrue(v.redo())
        self.assertEqual(v.adjust.absent, [Span("card", 0, 59)])
        # Outside the span the menu does not offer to bring it back.
        v.show_frame(100)
        v.right_click_at((400, 560))
        self.assertEqual(_labels(v), [viewer.NEW_ITEM])

    def test_a_correction_there_goes_and_a_reopened_viewer_remembers(self):
        """Catches an outline corrected and then marked "not here"
        staying in the items file as an angle, and the spans not being
        read when the viewer is opened again (the old run's outline
        would be back on show, and Bring back would have nothing to
        offer)."""
        v = self._viewer()
        card = v.results.locations[15]["card"].outline
        v.press_at(tuple(card[0]))
        v.drag_to((card[0][0] - 12, card[0][1] - 12))
        v.drop()
        self.assertIn(("card", 15), [(x.name, x.frame)
                                     for x in items.load(self.items_copy)])
        v.right_click_at(self._inside(v, "card"))
        _choose(v, "card is not here: this frame")
        self.assertNotIn(("card", 15), [(x.name, x.frame)
                                        for x in items.load(self.items_copy)])
        v.close()
        again = self._viewer()
        self.assertEqual(again.adjust.absent, [Span("card", 15, 15)])
        self.assertIsNone(
            again.adjust.shown(15, again.results.locations[15])["card"])
        self.assertFalse(again.history.can_undo())
        self.assertNotIn("not here", again.adjust_var.get())


if __name__ == "__main__":
    unittest.main()
