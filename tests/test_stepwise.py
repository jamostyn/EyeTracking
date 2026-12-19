"""Tracking a step at a time (gaze_items/stepwise.py, pipeline.run with
`only`), and the percentage and time left shown while a run goes.
Windows are withdrawn and never shown; no update() is called."""

import csv
import os
import shutil
import tempfile
import unittest

import numpy as np

from gaze_items import (absent, instances, items, pipeline, results, runs,
                        settings, stepwise, viewer, window)
from gaze_items.absent import Span
from tests import slow, synthetic
from tests.test_editing import _Windowed, _life_size
from tests.test_looks_and_pipeline import _Recorded

STEP = (20, 55)            # the frames the step runs below track


class TestSteps(unittest.TestCase):
    def test_the_steps_cover_every_frame_once_a_minute_at_a_time(self):
        """Catches a frame in two steps or in none (a gap in the
        results, or a frame tracked twice), steps cut by frame count
        rather than by the clock, and a stub of a last step."""
        times = np.arange(0, 200, 1 / 30)             # 200 s at 30 a second
        steps = stepwise.steps(times)
        # 3:20: the last 20 s make a step of their own...
        self.assertEqual(steps, [(0, 1800), (1800, 3600), (3600, 5400),
                                 (5400, 6000)])
        # ...but 10 s left over are joined to the step before.
        self.assertEqual(stepwise.steps(np.arange(0, 190, 1 / 30)),
                         [(0, 1800), (1800, 3600), (3600, 5700)])
        short = stepwise.steps(np.arange(0, 130, 1 / 30))
        self.assertEqual(short, [(0, 1800), (1800, 3900)])
        # Uneven frames (the camera drops some): cut by the clock.
        uneven = np.concatenate([np.arange(0, 60, 1 / 30),
                                 np.arange(60, 150, 1 / 10)])
        self.assertEqual(stepwise.steps(uneven),
                         [(0, 1800), (1800, 2400), (2400, 2700)])
        self.assertEqual(stepwise.steps(np.arange(0, 20, 1 / 30)), [(0, 600)])
        # Shorter than the shortest step there may be: still one step.
        self.assertEqual(stepwise.steps(np.arange(0, 10, 1 / 30)), [(0, 300)])
        self.assertEqual(stepwise.steps([]), [])

    def test_a_step_is_named_by_its_number_and_its_times(self):
        """Catches the label counting from 0, or giving frames where a
        person wants minutes."""
        times = np.arange(0, 200, 1 / 30)
        steps = stepwise.steps(times)
        self.assertEqual(stepwise.label(steps, 1, times),
                         "Step 2 of 4 (1:00 to 2:00)")
        self.assertEqual(stepwise.label(steps, 3, times),
                         "Step 4 of 4 (3:00 to 3:20)")
        self.assertEqual([stepwise.step_of(steps, f)
                          for f in (0, 1799, 1800, 5999)], [0, 0, 1, 3])

    def test_the_step_worked_on_is_remembered_and_never_past_the_end(self):
        """Catches the place being lost when the app is closed, a
        damaged file stopping the app, and a step remembered from when
        the video had more of them (another instance's) pointing past
        the end."""
        folder = tempfile.mkdtemp(prefix="gaze_steps_")
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        self.assertEqual(stepwise.load(folder, 5), (0, False))
        stepwise.save(folder, 3)
        self.assertEqual(stepwise.load(folder, 5), (3, True))
        self.assertEqual(stepwise.load(folder, 2), (1, True))
        stepwise.save(folder, 3, on=False)       # back to the whole video
        self.assertEqual(stepwise.load(folder, 5), (3, False))
        for damaged in ("{", "[1]", '{"step": "x"}'):
            with open(os.path.join(folder, stepwise.FILE_NAME), "w",
                      encoding="utf-8") as f:
                f.write(damaged)
            self.assertEqual(stepwise.load(folder, 5), (0, False))


class TestPace(unittest.TestCase):
    def test_the_time_left_comes_from_how_fast_it_has_gone(self):
        """Asked for: "show percentage of progress and estimated time
        remaining". Catches the time left being the time gone, a guess
        from the first instant, and the percentage running past 100."""
        pace = stepwise.Pace(now=100.0)
        self.assertEqual(pace.text(0, 3000, 100.0), "0%")
        self.assertEqual(pace.text(30, 3000, 101.0), "1%")      # too early
        # 600 of 3000 in 60 s: 240 s to go.
        self.assertEqual(pace.text(600, 3000, 160.0),
                         "20%  about 4 min left")
        self.assertEqual(pace.text(2900, 3000, 390.0),
                         "97%  under a minute left")
        self.assertEqual(pace.text(3000, 3000, 400.0), "100%")
        self.assertEqual(pace.text(3100, 3000, 401.0), "100%")
        self.assertEqual(pace.text(5, 0, 401.0), "0%")          # no total

    def test_a_second_pass_is_timed_on_its_own(self):
        """After the tracking, writing the video reports from 0 again.
        Catches its time left being worked out from when the whole run
        began (far too long)."""
        pace = stepwise.Pace(now=0.0)
        pace.text(2970, 3000, 300.0)
        self.assertEqual(pace.text(0, 1000, 301.0), "0%")
        self.assertEqual(pace.text(500, 1000, 331.0),
                         "50%  under a minute left")

    def test_long_waits_are_said_in_hours(self):
        """Catches "about 95 min" for an hour and a half, and "about 0
        min"."""
        self.assertEqual(stepwise.time_text(49), "under a minute")
        self.assertEqual(stepwise.time_text(70), "about 1 min")
        self.assertEqual(stepwise.time_text(5700), "about 1 h 35 min")
        self.assertEqual(stepwise.time_text(3600), "about 1 h 00 min")


def _found(locations, name) -> list:
    return [n for n, found in enumerate(locations) if found[name] is not None]


@slow
class TestAStepRun(_Recorded):
    """The made-up recording (120 frames; the card is in the picture
    in frames 0 to 59 and 90 on), tracked whole, and then frames 20 to
    54 alone with the card marked "not here" in the whole video."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.empty = os.path.join(cls.tmp, "empty")
        cls.work = os.path.join(cls.tmp, "work")
        os.makedirs(cls.empty)
        os.makedirs(cls.work)
        cls.own_items = os.path.join(cls.work, "items.json")
        shutil.copy(cls.items_path, cls.own_items)
        cls.whole = cls._run(video=True)
        cls.video = os.path.join(cls.whole.out_dir, "annotated.mp4")
        cls.video_then = os.path.getmtime(cls.video)
        cls.history_then = runs.load(cls.work)
        absent.save(absent.path_beside(cls.own_items),
                    [Span("card", 0, 119)])
        cls.reports, cls.read = [], []
        real = pipeline.read_frames          # to see which frames it reads
        pipeline.read_frames = lambda path, wanted: (
            cls.read.append(list(wanted)), real(path, wanted))[1]
        try:
            cls.step = cls._run(video=True, only=STEP, progress=lambda done,
                                total: cls.reports.append((done, total)))
        finally:
            pipeline.read_frames = real

    @classmethod
    def _run(cls, **how):
        return pipeline.run(cls.folder, cls.own_items, work_folder=cls.work,
                            library_folder=cls.empty,
                            fixation_folder=cls.empty, **how)

    def test_only_the_steps_frames_are_tracked_and_the_rest_is_kept(self):
        """Asked for: "it only processes the first chunk at first, then you
        review it ... then, you reprocess that chunk". Catches a step's
        run wiping what the other frames had, the step's own frames
        keeping the old answer, the step cut a frame short or long at
        either end, another item's frames being lost, and the files
        being of the step alone (the viewer needs the whole video)."""
        self.assertEqual(_found(self.whole.locations, "card"),
                         list(range(60)) + list(range(90, 120)))
        kept = [n for n in _found(self.whole.locations, "card")
                if not STEP[0] <= n < STEP[1]]
        self.assertEqual(_found(self.step.locations, "card"), kept)
        for n in (0, 19, 55, 59, 100):
            self.assertLess(synthetic.corner_gap(
                self.step.locations[n]["card"].outline,
                self.whole.locations[n]["card"].outline), 0.1)
        self.assertEqual(_found(self.step.locations, "blank"),
                         _found(self.whole.locations, "blank"))
        read = results.load(self.folder, self.step.out_dir)
        self.assertEqual(read.n_frames, 120)
        self.assertEqual(_found(read.locations, "card"), kept)
        # The first second's look at the card is in frames the step did
        # not touch: still there.
        self.assertEqual([round(l.start, 1) for l in read.looks
                          if l.item == "card"], [0.0])

    def test_the_step_is_tracked_from_its_own_first_picture(self):
        """The camera pans 1.5 pixels a frame. Catches the step being
        tracked from the video's first picture, or one picture early or
        late: every outline in it would sit that far off."""
        rec = pipeline.recording.load(self.folder)
        _names, alone = pipeline.follow(rec, items.load(self.own_items),
                                        only=STEP)
        self.assertEqual(_found(alone, "card"), list(range(*STEP)))
        self.assertEqual(len(alone), 120)
        for n in range(*STEP):
            self.assertLess(synthetic.corner_gap(
                alone[n]["card"].outline,
                self.whole.locations[n]["card"].outline), 0.75, n)
        # With every third frame searched, the step's first is searched.
        _names, thirds = pipeline.follow(rec, items.load(self.own_items),
                                         every=3, only=STEP)
        self.assertEqual(_found(thirds, "card"), list(range(*STEP)))

    def test_progress_counts_the_step_not_the_video(self):
        """Catches a one-minute step of a half-hour video showing 3%
        when it is done, and its time left worked out for the whole."""
        self.assertEqual(self.reports, [(0, 35), (30, 35)])

    def test_a_step_is_not_a_run_in_the_history_and_writes_no_video(self):
        """Catches a step's low figures (most frames untracked) going
        in the history as if the angles had got worse, the annotated
        video being written again for every step, and the summary not
        saying that only a part was tracked."""
        self.assertEqual(runs.load(self.work), self.history_then)
        self.assertEqual(len(self.history_then), 1)
        self.assertEqual(os.path.getmtime(self.video), self.video_then)
        self.assertIn("tracked frames 20 to 54 only (0:01 to 0:02)",
                      self.step.summary)
        self.assertNotIn("only (", self.whole.summary)

    def test_the_check_sheet_shows_the_step(self):
        """Catches the sheet of a step's run showing twelve frames of
        which the step holds one."""
        self.assertEqual(pipeline.sheet_frames(120),
                         [5, 15, 25, 35, 45, 55, 65, 75, 85, 95, 105, 115])
        of_step = pipeline.sheet_frames(120, STEP)
        self.assertEqual(len(set(of_step)), 12)
        self.assertEqual((min(of_step), max(of_step)), (21, 53))
        self.assertEqual(self.read[-1], of_step)   # the last thing read

    def test_rows_for_a_frame_before_the_first_do_not_fit(self):
        """Catches a results file with frame -1 being read onto the
        video's last frame."""
        row = {"item": "card", "frame": "-1", "found": "0"}
        with self.assertRaises(IndexError):
            pipeline.positions_from_rows([row], 10)
        names, where = pipeline.positions_from_rows(
            [dict(row, frame="9")], 10)
        self.assertEqual((names, where[9], where[0]),
                         (["card"], {"card": None}, {"card": None}))

    def test_with_no_earlier_results_the_other_frames_have_nothing(self):
        """The first step of all. Catches it failing for want of
        results to keep, results that do not fit the video (another
        recording's) stopping it, and an item renamed since the earlier
        run coming back under its old name."""
        folder = os.path.join(self.tmp, "fresh")
        os.makedirs(folder)
        path = os.path.join(folder, "items.json")
        views = items.load(self.items_path)
        items.save(path, views)
        first = pipeline.run(self.folder, path, work_folder=folder,
                             library_folder=self.empty,
                             fixation_folder=self.empty, only=STEP)
        self.assertEqual(first.names, ["card", "blank", "note"])
        self.assertEqual(_found(first.locations, "card"), list(range(*STEP)))
        self.assertEqual(results.load(self.folder, first.out_dir).n_frames,
                         120)
        # Renamed: the next step's run knows "square", not "blank".
        items.save(path, [v._replace(name="square") if v.name == "blank"
                          else v for v in views])
        second = pipeline.run(self.folder, path, work_folder=folder,
                              library_folder=self.empty,
                              fixation_folder=self.empty, only=(60, 90))
        self.assertEqual(second.names, ["card", "square", "note"])
        self.assertEqual(_found(second.locations, "card"),
                         list(range(*STEP)))                # kept
        self.assertEqual(_found(second.locations, "square"), [])
        self.assertEqual(_found(second.locations, "note"),
                         list(range(60, 90)))
        # Results of a longer video in the way: begun again, not failed.
        with open(os.path.join(first.out_dir, "item_positions.csv"),
                  "a", encoding="utf-8") as f:
            f.write("x,0,500,9.0,card,0,,,,,\n")
        third = pipeline.run(self.folder, path, work_folder=folder,
                             library_folder=self.empty,
                             fixation_folder=self.empty, only=(60, 90))
        self.assertEqual(_found(third.locations, "card"), [])
        self.assertEqual(_found(third.locations, "note"),
                         list(range(60, 90)))


class TestInTheWindow(_Windowed):
    """The main window on the made-up recording (4 s), with steps of
    one second so that it has four."""

    def setUp(self):
        super().setUp()
        for name in (stepwise.FILE_NAME, instances.FOLDER_NAME):
            path = os.path.join(self.folder, name)
            self.addCleanup(lambda path=path: shutil.rmtree(
                path, ignore_errors=True) if os.path.isdir(path)
                else os.path.exists(path) and os.remove(path))
        self.shown = []                    # these would come up on screen
        for box in ("showerror", "showinfo", "showwarning"):
            real = getattr(window.messagebox, box)
            setattr(window.messagebox, box,
                    lambda *a, **k: self.shown.append(a))
            self.addCleanup(setattr, window.messagebox, box, real)

    def _window(self):
        w = window.Window(self.root, restore=False)
        _life_size(w.canvas)
        w.steps_bar.seconds, w.steps_bar.least = 1.0, 0.25
        path = os.path.join(self.folder, window.ITEMS_NAME)
        shutil.copy(self.items_path, path)
        self.addCleanup(lambda: os.path.exists(path) and os.remove(path))
        w.open_recording(self.folder)
        self.started = []
        w._start = lambda status, work, *args: self.started.append(
            (status, args))
        return w

    def test_track_follows_the_whole_video_until_step_by_step_is_chosen(self):
        """Asked for: "there need to be three processing modes ... stepwise
        ... whole video". Catches Track going step by step unasked, the
        step's frames not reaching the run, the button not saying which
        it will do, and the steps offered in screen mode (which has no
        items to correct)."""
        w = self._window()
        bar = w.steps_bar
        self.assertEqual(len(bar.steps), 4)
        self.assertEqual((bar.steps[0][0], bar.steps[-1][1]), (0, 120))
        self.assertIsNone(w._only())
        self.assertEqual(w.track_button.cget("text"), "Track")
        self.assertEqual(str(bar.next_button.cget("state")), "disabled")
        w.track()
        self.assertEqual(self.started[-1][0], "Tracking…")
        self.assertIsNone(self.started[-1][1][-2])

        bar.choose(stepwise.STEPS)
        self.assertEqual(w.track_button.cget("text"), "Track this step")
        self.assertEqual(bar.label_var.get(), "Step 1 of 4 (0:00 to 0:01)")
        self.assertEqual(str(bar.back_button.cget("state")), "disabled")
        self.assertEqual(str(bar.next_button.cget("state")), "normal")
        w.track()
        self.assertEqual(self.started[-1][0],
                         "Tracking step 1 of 4 (0:00 to 0:01)…")
        self.assertEqual(self.started[-1][1][-2], bar.steps[0])
        # What Track starts hands the step on to the run.
        seen = {}
        real = window.pipeline.run
        window.pipeline.run = lambda *a, **k: seen.update(k) or "a result"
        self.addCleanup(setattr, window.pipeline, "run", real)
        w._work(self.folder, w.items_path(), False, w.work_folder(), (30, 60))
        self.assertEqual(seen["only"], (30, 60))
        self.assertEqual(w._messages.get_nowait(), ("done", "a result"))

        w.mode.set(settings.MODE_SCREEN)
        w._mode_changed()
        self.assertIsNone(w._only())
        self.assertEqual(w.track_button.cget("text"), "Track")
        self.assertEqual(str(bar.next_button.cget("state")), "disabled")
        w.mode.set(settings.MODE_OBJECTS)
        w._mode_changed()
        self.assertEqual(w.track_button.cget("text"), "Track this step")

    def test_step_goes_on_and_back_and_the_picture_goes_with_it(self):
        """Asked for: "if it looks good, carry on to the next one". Catches
        Step moving past either end, Track still following the step
        left, and the main picture staying where it was (the step's
        frames are where angles are wanted next)."""
        w = self._window()
        bar = w.steps_bar
        bar.choose(stepwise.STEPS)
        self.assertFalse(bar.go(-1))
        self.assertTrue(bar.go(1))
        self.assertEqual(bar.label_var.get(), "Step 2 of 4 (0:01 to 0:02)")
        self.assertEqual(w.frame_number, bar.steps[1][0])
        w.track()
        self.assertEqual(self.started[-1][1][-2], bar.steps[1])
        self.assertTrue(bar.go(1))
        self.assertTrue(bar.go(1))
        self.assertFalse(bar.go(1))
        self.assertEqual(bar.step, 3)
        self.assertEqual(str(bar.next_button.cget("state")), "disabled")
        self.assertTrue(bar.go(-1))
        self.assertEqual(w.frame_number, bar.steps[2][0])

    def test_the_step_is_remembered_for_each_tracking_instance(self):
        """Catches the place being lost when the window is closed, and
        one instance's step (or its being step by step at all) carried
        into another."""
        w = self._window()
        w.steps_bar.choose(stepwise.STEPS)
        w.steps_bar.go(1)
        w.steps_bar.go(1)
        self.assertEqual(stepwise.load(self.folder, 4), (2, True))
        w.add_instance("Second")
        self.assertIsNone(w._only())
        self.assertEqual(w.steps_bar.step, 0)
        self.assertEqual(w.track_button.cget("text"), "Track")
        self.assertTrue(w.use_instance(instances.FIRST))
        self.assertEqual(w._only(), w.steps_bar.steps[2])

        again = self._window()
        self.assertEqual(again._only(), again.steps_bar.steps[2])
        self.assertEqual(again.track_button.cget("text"), "Track this step")

    def test_done_goes_back_to_the_whole_video_and_tracks_it(self):
        """Asked for: "after saying its done, process the whole video".
        Catches Done tracking the step once more, or leaving the window
        step by step for the next Track."""
        w = self._window()
        w.steps_bar.choose(stepwise.STEPS)
        w.steps_bar.go(1)
        # Back on the whole video the picture stays; step by step again,
        # it goes to the step.
        w.show_frame(5)
        w.steps_bar.choose(stepwise.WHOLE)
        self.assertEqual(w.frame_number, 5)
        w.steps_bar.choose(stepwise.STEPS)
        self.assertEqual(w.frame_number, w.steps_bar.steps[1][0])
        w.steps_bar.done()
        self.assertEqual(self.started[-1][0], "Tracking…")
        self.assertIsNone(self.started[-1][1][-2])
        self.assertEqual(w.track_button.cget("text"), "Track")
        self.assertEqual(stepwise.load(self.folder, 4), (1, False))

    def test_a_tracked_step_opens_in_the_viewer_at_its_first_frame(self):
        """Asked for: "then you review it and update angles if necessary.
        then, you reprocess that chunk". Catches the viewer opening at
        frame 0 of a half-hour video for a step far in, the summary box
        coming up over it, Track again there following something other
        than the step, and a second viewer left open on the older
        run."""
        w = self._window()
        bar = w.steps_bar
        bar.choose(stepwise.STEPS)
        bar.go(1)
        w.track()

        class Result:
            out_dir, summary = results.folder_for(self.folder), "card 100%"
        w._busy = True
        w.handle(("done", Result))
        first = w.viewer
        first.win.withdraw()
        self.addCleanup(lambda: first.win.winfo_exists() and first.close())
        self.assertFalse(w._busy)
        self.assertIsNone(w.summary_window)
        self.assertEqual(first.frame_number, bar.steps[1][0])
        self.assertIn("Step 2 of 4", first.win.title())
        self.assertIn("Step 2 of 4 (0:01 to 0:02) tracked",
                      w.status_var.get())
        first.retrack()
        self.assertFalse(first.win.winfo_exists())
        self.assertEqual(self.started[-1][1][-2], bar.steps[1])
        w._busy = True
        w.handle(("done", Result))
        second = w.viewer
        second.win.withdraw()
        self.addCleanup(lambda: second.win.winfo_exists() and second.close())
        third = w.view_results()
        third.win.withdraw()
        self.addCleanup(lambda: third.win.winfo_exists() and third.close())
        self.assertFalse(second.win.winfo_exists())
        # The whole video: the summary, and the viewer from the start.
        bar.choose(stepwise.WHOLE)
        w.track()
        w._busy = True
        w._show_summary = lambda text: setattr(w, "summary_window", text)
        w.handle(("done", Result))
        self.assertEqual(w.summary_window, "card 100%")
        self.assertEqual(w.status_var.get(), "Done.")
        whole = w.view_results()
        whole.win.withdraw()
        self.addCleanup(lambda: whole.win.winfo_exists() and whole.close())
        self.assertEqual(whole.frame_number, 0)
        self.assertNotIn("Step", whole.win.title())

    def test_the_viewer_opens_on_the_frame_asked_for(self):
        """Catches the frame asked for being ignored, and one past the
        video's end stopping the viewer from opening."""
        for asked, shown in ((45, 45), (500, 119)):
            v = viewer.Viewer(self.root, self.loaded, start_frame=asked)
            v.win.withdraw()
            self.addCleanup(lambda v=v: v.win.winfo_exists() and v.close())
            self.assertEqual(v.frame_number, shown)
            self.assertIn(f"frame {shown} of 119", v.time_var.get())

    def test_a_run_says_how_far_it_is_and_how_long_is_left(self):
        """Asked for: "also show percentage of progress and estimated time
        remaining for video processing". Catches the line not changing
        while the run goes, the time left of one run carried into the
        next, and the line left behind when the run ends."""
        w = window.Window(self.root, restore=False)
        w.open_recording(self.folder)
        now = [1000.0]
        w.clock = lambda: now[0]
        w.handle(("progress", 5, 10))             # no run begun: no line
        self.assertEqual(w.status_var.get(), "")
        w._start("Tracking…", lambda: None)
        w.handle(("progress", 0, 3000))
        self.assertEqual(w.status_var.get(), "Tracking…  0%")
        now[0] += 60
        w.handle(("progress", 600, 3000))
        self.assertEqual(w.status_var.get(),
                         "Tracking…  20%  about 4 min left")
        self.assertEqual(float(w.progress.cget("value")), 600.0)
        w.handle(("failed", ValueError("stopped")))
        self.assertEqual(w.status_var.get(), "Failed.")
        now[0] += 500
        w._start("Tracking…", lambda: None)
        w.handle(("progress", 0, 3000))
        now[0] += 30
        w.handle(("progress", 1500, 3000))
        self.assertEqual(w.status_var.get(),
                         "Tracking…  50%  under a minute left")
        w.handle(("failed", ValueError("stopped")))


if __name__ == "__main__":
    unittest.main()
