"""The speed log (gaze_items/speedlog.py) and what the computer says
about itself for it (gaze_items/computer.py). The system's readings are
real in TestComputer (the build on GitHub runs it on Windows and both
kinds of Mac) and played everywhere else."""

import datetime
import os
import shutil
import tempfile
import time
import unittest

from gaze_items import computer, speedlog


class TestComputer(unittest.TestCase):
    def test_the_computer_can_be_read_on_this_system(self):
        """Catches a reading that fails or is nonsense on one of the
        systems the app is built for (each is read its own way): no
        memory, more busy time than time, counts that run backwards."""
        self.assertGreaterEqual(computer.cores(), 1)
        self.assertGreater(computer.total_memory(), 1e8)
        self.assertGreater(computer.most_memory(), 1e6)
        self.assertLess(computer.most_memory(), computer.total_memory() * 4)
        first = computer.busy_ticks()
        self.assertEqual(len(first), 2)
        self.assertTrue(0 <= first[0] <= first[1], first)
        later, until = first, time.monotonic() + 5.0
        while later[1] == first[1] and time.monotonic() < until:
            sum(range(20000))
            later = computer.busy_ticks()
        self.assertGreater(later[1], first[1])
        self.assertGreaterEqual(later[0], first[0])
        share = computer.busy_share(first, later)
        self.assertTrue(0.0 <= share <= 1.0, share)
        said = computer.describe()
        self.assertIn(f"{computer.cores()} cores", said)
        self.assertIn("GB", said)
        self.assertNotIn(os.path.expanduser("~"), said)

    def test_the_busy_share_between_two_readings(self):
        """Catches the share taken from one reading (it is a count since
        the computer started), a division by no time passed, and a
        counter that has wrapped round giving a share below nothing."""
        self.assertAlmostEqual(computer.busy_share((10, 100), (40, 200)), 0.3)
        self.assertEqual(computer.busy_share((10, 100), (200, 200)), 1.0)
        for before, after in ((None, (1, 2)), ((1, 2), None),
                              ((10, 100), (10, 100)),      # no time passed
                              ((900, 1000), (5, 2000)),    # busy wrapped
                              ((10, 5000), (40, 200))):    # total wrapped
            self.assertIsNone(computer.busy_share(before, after))


class Played:
    """The clock and the computer, as a test says they are."""

    def __init__(self):
        self.now, self.cpu, self.ticks = 100.0, 7.0, (100, 1000)
        self.busy_share = computer.busy_share

    def clock(self):
        return self.now

    def cpu_clock(self):
        return self.cpu

    def busy_ticks(self):
        return self.ticks

    def most_memory(self):
        return 2.5e9

    def describe(self):
        return "a made-up computer; 10 cores; 16.0 GB"


class TestTheLog(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="gaze_items_speed_")
        self.addCleanup(shutil.rmtree, self.tmp, ignore_errors=True)
        self.path = os.path.join(self.tmp, "logs", "log.txt")
        self.played = Played()

    def _recording(self, **more):
        return speedlog.recording(
            self.path, {"job": "Tracking", "cores allowed": "half"},
            interval=None, clock=self.played.clock,
            cpu_clock=self.played.cpu_clock, readings=self.played, **more)

    def _lines(self):
        with open(self.path, encoding="utf-8") as f:
            return f.read().splitlines()

    def test_a_line_says_what_the_job_took_since_the_line_before(self):
        """The file somebody will be sent. Catches frames a second
        worked out from the job's start and not the last line (a job
        that slows down would look steady), this program's cores taken
        for the whole computer's share or the other way about, a stage's
        seconds lost or counted to the next stage, work of one kind not
        summed, a line kept back until the end (a job that hangs must
        still leave its log), and the head of the file missing."""
        p = self.played
        with self._recording() as log:
            speedlog.note("video", "800 x 600, 300 frames, 10 s")
            speedlog.stage("following the items")
            speedlog.frames(150, 300)
            p.now, p.cpu, p.ticks = 105.0, 27.0, (600, 2000)
            log.sample()
            self.assertEqual(self._lines()[-1], "\t".join(
                ["5", "following the items", "150", "300", "30.0", "4.0",
                 "50", "2.50"]))                   # on the disk already
            speedlog.frames(210, 300)
            p.now, p.cpu, p.ticks = 115.0, 37.0, (1500, 3000)
            log.sample()
            self.assertEqual(self._lines()[-1].split("\t")[4:7],
                             ["6.0", "1.0", "90"])
            p.now = 118.0
            speedlog.stage("writing the annotated video")
            speedlog.frames(90, 300)
            speedlog.add("finding features", 12.5)
            speedlog.add("finding features", 12.5)
            speedlog.add("fitting the views", 3.25)
            p.now, p.cpu, p.ticks = 120.0, 39.0, (1500, 3000)
        lines = self._lines()
        self.assertEqual(lines[0], "Gaze Items speed log")
        self.assertTrue(lines[1].startswith("written: 20"))
        self.assertIn("OpenCV", lines[2])
        self.assertEqual(lines[3:6], [
            "computer: a made-up computer; 10 cores; 16.0 GB",
            "job: Tracking", "cores allowed: half"])
        self.assertEqual(lines[7].split("\t"), list(speedlog.COLUMNS))
        self.assertEqual(lines[8], "# video: 800 x 600, 300 frames, 10 s")
        # The last line is written as the job ends; no ticks passed, so
        # the whole computer's share is left empty, not made up.
        self.assertEqual(lines[11].split("\t"), [
            "20", "writing the annotated video", "90", "300", "18.0",
            "0.4", "", "2.50"])
        self.assertEqual(lines[13:], [
            "in all: 20.0 s",
            "stages (seconds on the clock): following the items 18.0; "
            "writing the annotated video 2.0",
            "work (seconds, summed over threads): finding features 25.0; "
            "fitting the views 3.2"])

    def test_nothing_is_kept_unless_asked_and_a_job_never_stopped(self):
        """Catches a log kept when none was asked for, the work's notes
        failing when no log is open, the log staying open after a job
        that failed (the next job's notes would land in it), a second
        log opened inside a first taking it over, and a folder that
        cannot be written to stopping the job."""
        for tell in (lambda: speedlog.stage("x"),
                     lambda: speedlog.frames(1, 2),
                     lambda: speedlog.note("a", "b"),
                     lambda: speedlog.add("x", 1.0)):
            tell()                                  # no log: no error
        with speedlog.recording(None, {"job": "x"}) as log:
            self.assertIsNone(log)
            self.assertFalse(speedlog.on())
        self.assertFalse(os.path.exists(os.path.dirname(self.path)))
        with self.assertRaises(ValueError):
            with self._recording():
                self.assertTrue(speedlog.on())
                raise ValueError("the job failed")
        self.assertFalse(speedlog.on())
        self.assertTrue(self._lines()[-3].startswith("in all:"))
        with self._recording() as outer:
            other = os.path.join(self.tmp, "other.txt")
            with speedlog.recording(other, {}) as inner:
                self.assertIsNone(inner)
            self.assertTrue(speedlog.on())
            speedlog.stage("still the first")
            outer.sample()
        self.assertFalse(os.path.exists(other))
        self.assertIn("still the first", self._lines()[-5])

        blocked = os.path.join(self.tmp, "a file")
        open(blocked, "w").close()
        ran = []
        with speedlog.recording(os.path.join(blocked, "log.txt"), {},
                                interval=None):
            speedlog.stage("works anyway")
            ran.append(True)
        self.assertEqual(ran, [True])

    def test_lines_come_by_themselves_and_stop_with_the_job(self):
        """Catches the log having only its first and last line (nothing
        sampling as the job goes), and the sampling going on after the
        job, writing to a closed file."""
        with speedlog.recording(self.path, {}, interval=0.02) as log:
            time.sleep(0.3)
        self.assertFalse(log._thread.is_alive())
        rows = [line for line in self._lines()
                if line[:1].isdigit() and "\t" in line]
        self.assertGreaterEqual(len(rows), 4)

    def test_where_the_window_keeps_them(self):
        """Catches logs landing somewhere the person cannot find, and
        two jobs' logs taking the same name."""
        when = datetime.datetime(2026, 12, 10, 9, 5, 7)
        self.assertEqual(
            speedlog.new_path(self.tmp, when),
            os.path.join(self.tmp, "Speed logs",
                         "speed_log_2026-12-10_09-05-07.txt"))
        self.assertNotEqual(
            speedlog.new_path(self.tmp, when),
            speedlog.new_path(self.tmp,
                              when + datetime.timedelta(seconds=1)))


if __name__ == "__main__":
    unittest.main()
