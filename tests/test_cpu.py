"""How much of the computer a job takes (gaze_items/cpu.py): low
priority for the length of a job, and a cap on cores when asked for.
What the system is asked for depends on the system, so the priority
tests say what they need and are skipped elsewhere; the build on GitHub
runs them on Windows and both kinds of Mac."""

import concurrent.futures
import sys
import unittest

import cv2
import numpy as np

from gaze_items import cpu, tracker
from tests import synthetic

# OpenCV's own threads before any test here has run a job: what every
# job must leave behind. (Read inside a test it could already be the
# one thread a job that did not tidy up had left.)
THREADS = cv2.getNumThreads()


def _in_new_thread(ask):
    """What `ask` answers in a thread started now, the way
    tracker.features_ahead starts its own."""
    with concurrent.futures.ThreadPoolExecutor(
            1, initializer=cpu.ease_thread) as pool:
        return pool.submit(ask).result()


class TestCores(unittest.TestCase):
    def test_how_many_cores_and_frames_at_once_each_level_allows(self):
        """Catches half rounding to nothing on a small computer, "one"
        still fanning out, no core left for the fitting, more than eight
        frames at once on a big computer, and a level nobody defined
        (a damaged settings file) stopping the job instead of meaning
        all."""
        for level, count, cores, at_once in (
                (cpu.ALL, 10, 10, 8), (cpu.HALF, 10, 5, 4),
                (cpu.ONE, 10, 1, 1), (cpu.ALL, 2, 2, 1),
                (cpu.HALF, 3, 1, 1), (cpu.HALF, 1, 1, 1),
                (cpu.ALL, 32, 32, 8), (cpu.HALF, 32, 16, 8),
                ("lots", 10, 10, 8)):
            self.assertEqual(cpu.cores(level, count), cores, (level, count))
            self.assertEqual(cpu.at_once(level, count), at_once,
                             (level, count))
        self.assertEqual(cpu.valid("lots"), cpu.ALL)
        self.assertEqual(set(cpu.LABELS), set(cpu.LEVELS))
        self.assertEqual(len(set(cpu.LABELS.values())), len(cpu.LEVELS))

    def test_a_capped_job_keeps_to_its_cores_and_all_is_put_back(self):
        """Catches the cap not reaching the tracker's threads, OpenCV
        still fanning out under each of them (it kept 5 to 10 cores busy
        by itself, measured), an uncapped job being slowed, and the cap
        outliving the job: also one that fails, and one started while
        another runs."""
        threads, free = cv2.getNumThreads(), tracker.at_once()
        self.assertEqual((threads, free), (THREADS, cpu.at_once(cpu.ALL)))
        with cpu.eased(cpu.ALL):
            self.assertEqual((cv2.getNumThreads(), tracker.at_once()),
                             (threads, free))
        with cpu.eased(cpu.HALF):
            self.assertEqual(cv2.getNumThreads(), 1)
            self.assertEqual(tracker.at_once(), cpu.at_once(cpu.HALF))
        self.assertEqual((cv2.getNumThreads(), tracker.at_once()),
                         (threads, free))
        with self.assertRaises(ValueError):
            with cpu.eased(cpu.ONE):
                self.assertEqual((cv2.getNumThreads(), tracker.at_once()),
                                 (1, 1))
                raise ValueError("the job failed")
        self.assertEqual((cv2.getNumThreads(), tracker.at_once()),
                         (threads, free))
        with cpu.eased(cpu.ONE):
            with cpu.eased(cpu.ALL):       # shares the first one's level
                self.assertEqual(tracker.at_once(), 1)
            self.assertEqual((cv2.getNumThreads(), tracker.at_once()),
                             (1, 1))       # the first is still running
        self.assertEqual((cv2.getNumThreads(), tracker.at_once()),
                         (threads, free))

    def test_a_job_kept_to_one_core_starts_no_thread_for_features(self):
        """Measured before this: "one core" kept two busy, one fitting
        and one finding the next frame's features. Catches that coming
        back, a picture losing its place or its features on the way, a
        missing picture being searched, and a job that is not capped
        losing its threads."""
        import threading
        seen = []
        real = tracker._features_of
        tracker._features_of = lambda picture, params: (
            seen.append(threading.current_thread()), int(picture[0, 0]))[1]
        self.addCleanup(lambda: setattr(tracker, "_features_of", real))
        pictures = [(n, None if n == 3 else np.full((4, 4), n, np.uint8))
                    for n in range(8)]
        with cpu.eased(cpu.ONE):
            got = list(tracker.features_ahead(iter(pictures)))
        self.assertEqual([(key, found) for key, _p, found in got],
                         [(n, None if n == 3 else n) for n in range(8)])
        self.assertEqual(set(seen), {threading.current_thread()})
        del seen[:]
        list(tracker.features_ahead(iter(pictures)))        # not capped
        self.assertNotIn(threading.current_thread(), seen)

    def test_the_features_are_the_same_at_every_level(self):
        """The cap must change the time, never the answers. Catches a
        capped run finding other features than a free one."""
        gray = tracker.to_gray(synthetic.frame_of(
            synthetic.desk(), synthetic.view_of(shift=(12, 5))))
        points, descriptors = tracker.features(gray)
        self.assertGreater(len(points), 100)
        for level in (cpu.HALF, cpu.ONE):
            with cpu.eased(level):
                again = tracker.features(gray)
            self.assertTrue(np.array_equal(points, again[0]), level)
            self.assertTrue(np.array_equal(descriptors, again[1]), level)


class TestCommandLine(unittest.TestCase):
    def test_the_command_line_runs_gently_on_the_cores_asked_for(self):
        """Catches `track` run from a terminal outside cpu.eased (full
        priority), `--cores` not reaching the run, and a failed run
        leaving the cap on."""
        from gaze_items import __main__ as cli, items, pipeline
        seen = []

        def run(*given, **named):
            seen.append((cpu._jobs, cpu.at_once()))
            raise items.ItemsError("no such recording")
        real = pipeline.run
        pipeline.run = run
        self.addCleanup(setattr, pipeline, "run", real)
        self.assertEqual(cli.main(["track", "nowhere", "--cores", "one"]), 1)
        self.assertEqual(cli.main(["track", "nowhere"]), 1)
        self.assertEqual(seen, [(1, 1), (1, cpu.at_once(cpu.ALL))])
        # ... and keeps a speed log when asked, of a failed run too.
        import os
        import tempfile
        from gaze_items import speedlog
        with tempfile.TemporaryDirectory() as folder:
            log = os.path.join(folder, "log.txt")
            self.assertEqual(cli.main(["track", "nowhere", "--cores", "half",
                                       "--speed-log", log]), 1)
            with open(log, encoding="utf-8") as f:
                text = f.read()
        self.assertIn("job: track (command line)", text)
        self.assertIn("cores allowed: " + cpu.LABELS[cpu.HALF], text)
        self.assertIn("in all:", text)
        self.assertFalse(speedlog.on())
        self.assertEqual((cpu._jobs, cpu.at_once(), cv2.getNumThreads()),
                         (0, cpu.at_once(cpu.ALL), THREADS))


class TestNoClass(unittest.TestCase):
    def test_a_thread_with_no_class_is_lowered_and_given_the_default(self):
        """The system's answers are played here, so this runs on every
        system. Catches a thread with no class (0) being taken for one
        that is low already and left at full strength, and "putting
        back" a class of 0, which macOS refuses: the thread would stay
        low for good."""
        now, asked = [0], []

        def set_class(wanted):
            asked.append(wanted)
            now[0] = wanted
            return True
        for name, fake in (("_thread_class", lambda: now[0]),
                           ("_set_thread_class", set_class),
                           ("_process_class", lambda: None)):
            real = getattr(cpu, name)
            setattr(cpu, name, fake)
            self.addCleanup(setattr, cpu, name, real)
        self.assertEqual(cpu.priority(), cpu.NORMAL)
        with cpu.eased():
            self.assertEqual((now[0], cpu.priority()),
                             (cpu._QOS_UTILITY, cpu.LOW))
        self.assertEqual(asked, [cpu._QOS_UTILITY, cpu._QOS_DEFAULT])
        self.assertEqual(cpu.priority(), cpu.NORMAL)
        self.assertEqual(cpu.describe(), "thread class 0x15")


class TestPriority(unittest.TestCase):
    def setUp(self):
        """Start from normal priority. Not every test run does: on
        GitHub's machines (10 Dec 2026) the tests were started low
        already, on Windows and on the Intel Mac, and every test here
        failed before it began. So normal is asked for first and put
        back afterwards."""
        if cpu.priority() is None:
            self.skipTest("this system has no priority this module changes")
        thread, process = cpu._thread_class(), cpu._process_class()
        if cpu.priority() != cpu.NORMAL and process is not None:
            cpu._set_process_class(cpu._NORMAL_CLASS)
            self.addCleanup(cpu._set_process_class, process)
        if cpu.priority() != cpu.NORMAL and thread is not None:
            cpu._set_thread_class(cpu._QOS_DEFAULT)
            self.addCleanup(cpu._set_thread_class, thread)
        if cpu.priority() != cpu.NORMAL:
            self.skipTest("could not start from normal priority: "
                          f"{cpu.describe()} (was thread {thread}, "
                          f"program {process})")

    def test_a_job_runs_at_low_priority_and_is_put_back(self):
        """The complaint was that nothing else could be done while a
        video was tracked. Catches a job left at normal priority, the
        low priority outliving the job (also one that fails, or one of
        two), and the tracker's own threads being left at normal: a
        thread on macOS does not take its starter's priority."""
        with cpu.eased():
            self.assertEqual(cpu.priority(), cpu.LOW)
            self.assertEqual(_in_new_thread(cpu.priority), cpu.LOW)
            with cpu.eased():
                self.assertEqual(cpu.priority(), cpu.LOW)
            self.assertEqual(cpu.priority(), cpu.LOW)
        self.assertEqual(cpu.priority(), cpu.NORMAL)
        self.assertEqual(_in_new_thread(cpu.priority), cpu.NORMAL)
        with self.assertRaises(ValueError):
            with cpu.eased():
                raise ValueError("the job failed")
        self.assertEqual(cpu.priority(), cpu.NORMAL)

    def test_the_threads_that_find_features_are_low_too(self):
        """Catches tracker.features_ahead starting its threads without
        handing them the job's priority: they do most of the work."""
        seen = []
        real = tracker._features_of
        tracker._features_of = lambda picture, params: seen.append(
            cpu.priority())
        self.addCleanup(lambda: setattr(tracker, "_features_of", real))
        pictures = [(n, np.zeros((4, 4), np.uint8)) for n in range(12)]
        with cpu.eased():
            list(tracker.features_ahead(iter(pictures), workers=3))
        self.assertEqual(seen, [cpu.LOW] * 12)

    def test_a_refusal_by_the_system_does_not_stop_the_job(self):
        """Catches a locked-down computer (the system says no) turning
        into a job that does not run, or into an error afterwards."""
        for name in ("_set_thread_class", "_set_process_class"):
            real = getattr(cpu, name)
            setattr(cpu, name, lambda wanted: False)
            self.addCleanup(setattr, cpu, name, real)
        ran = []
        with cpu.eased(cpu.HALF):
            ran.append(cpu.priority())
        self.assertEqual(ran, [cpu.NORMAL])
        self.assertEqual(cpu.priority(), cpu.NORMAL)

    @unittest.skipUnless(sys.platform == "darwin", "macOS's thread classes")
    def test_a_thread_that_left_the_classes_is_read_as_normal_mac(self):
        """A thread can step out of macOS's classes altogether (its
        class then reads 0) and may not come back. That was read as
        "low". Catches that, and a job failing on such a thread: the
        system refuses the change, and the job must run all the same."""
        import ctypes
        import threading
        got = []

        def stepped_out():
            class Param(ctypes.Structure):
                _fields_ = [("priority", ctypes.c_int),
                            ("pad", ctypes.c_char * 4)]
            lib = ctypes.CDLL(None)
            lib.pthread_self.restype = ctypes.c_void_p
            lib.pthread_setschedparam.argtypes = [
                ctypes.c_void_p, ctypes.c_int, ctypes.POINTER(Param)]
            lib.pthread_setschedparam(lib.pthread_self(), 1,    # SCHED_OTHER
                                      ctypes.byref(Param(31)))
            got.append((cpu._thread_class(), cpu.priority()))
            with cpu.eased():
                got.append("ran")
            got.append(cpu._thread_class())
        thread = threading.Thread(target=stepped_out)
        thread.start()
        thread.join()
        self.assertEqual(got, [(0, cpu.NORMAL), "ran", 0])

    @unittest.skipUnless(sys.platform == "darwin", "macOS's thread classes")
    def test_a_thread_somebody_already_lowered_is_left_alone_mac(self):
        """Catches a job RAISING a thread that was lower than the job's
        own class, and "putting back" a class it never changed."""
        was = cpu._thread_class()
        self.addCleanup(cpu._set_thread_class, was)
        self.assertTrue(cpu._set_thread_class(0x09))       # background
        with cpu.eased():
            self.assertEqual(cpu._thread_class(), 0x09)
        self.assertEqual(cpu._thread_class(), 0x09)

    @unittest.skipUnless(sys.platform == "win32", "Windows's classes")
    def test_a_class_somebody_already_chose_is_left_alone_windows(self):
        """Catches a job changing a class the person set themself (in
        Task Manager), and "putting back" a class it never changed."""
        was = cpu._process_class()
        self.addCleanup(cpu._set_process_class, was)
        self.assertTrue(cpu._set_process_class(cpu._IDLE))
        with cpu.eased():
            self.assertEqual(cpu._process_class(), cpu._IDLE)
        self.assertEqual(cpu._process_class(), cpu._IDLE)


if __name__ == "__main__":
    unittest.main()
