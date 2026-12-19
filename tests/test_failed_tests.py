"""What a failed GitHub run says about itself (build/failed_tests.py): the logs need a sign-in,
so its annotations are all that can be read later."""

import importlib.util
import os
import unittest

from tests import window_checks

TOOL = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    "build", "failed_tests.py")
EQUALS, DASHES = "=" * 70, "-" * 70
FAILED = f"""\
test_a (tests.test_x.A.test_a) ... FAIL
{EQUALS}
FAIL: test_a (tests.test_x.A.test_a)
Catches a made-up mistake.
{DASHES}
Traceback (most recent call last):
  File "D:\\a\\App\\tests\\test_x.py", line 12, in test_a
    self.fail(text)
AssertionError: 2 findings
batch box: 50% cut off

batch box: a overlaps b

{EQUALS}
ERROR: test_b (tests.test_x.A.test_b)
{DASHES}
Traceback (most recent call last):
  File "/a/App/tests/test_x.py", line 20, in test_b
    boom()
  File "/a/App/gaze_items/x.py", line 3, in boom
    raise KeyError('k')
KeyError: 'k'

{DASHES}
Ran 5 tests in 1.0s

FAILED (failures=1, errors=1)
"""


class TestTheReport(unittest.TestCase):
    def setUp(self):
        spec = importlib.util.spec_from_file_location("failed_tests", TOOL)
        self.tool = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.tool)

    def test_every_line_a_failing_test_said_is_kept(self):
        """Catches only the first line of a message being kept (2026-12-13:
        seven windows had findings and the report said "AssertionError:")."""
        first, second = self.tool.annotations(FAILED)
        self.assertEqual(
            first, "::error title=Failing test::FAIL: test_a (tests.test_x.A.test_a)"
            "   [tests/test_x.py line 12]%0AAssertionError: 2 findings%0A"
            "batch box: 50%25 cut off%0A%0Abatch box: a overlaps b")
        self.assertIn("[tests/test_x.py line 20]%0AKeyError: 'k'", second)
        self.assertNotIn("Ran 5", second)
        many = self.tool.annotations(FAILED * 7)        # GitHub keeps ten
        self.assertEqual(len(many), 10)
        self.assertIn("title=5 more failing tests::", many[-1])
        # A Windows log ends lines in CRLF; a test id read with a carriage return
        # still in it was reported as its class name only (2026-12-18 probe).
        lost = ("ERROR: TestWindow\r (unittest.loader._FailedTest.TestWindow\r)\n" + DASHES
                + "\nTraceback (most recent call last):\n  File \"loader.py\", line 1\n"
                "AttributeError: module 'tests.test_x' has no attribute 'TestWindow\r'\n")
        only, = self.tool.annotations(lost.replace("\n", "\r\n"))
        self.assertIn("ERROR: TestWindow\\r (unittest.loader._FailedTest.TestWindow\\r)", only)
        self.assertIn("no attribute 'TestWindow\\r'", only)
        self.assertEqual(self.tool.annotations(FAILED.replace("\n", "\r\n")), [first, second])

    def test_a_stuck_run_says_which_widgets_were_busy_and_where(self):
        """Catches the list of busiest widgets being lost, so that a
        freeze is reported again without what kept it going."""
        counts = window_checks.Events.__new__(window_checks.Events)
        counts.about = "Tk 8.6"
        counts.seen = window_checks.collections.Counter({("resized", ".!box.!canvas"): 90210})
        log = ("test_c ... " + counts.busiest()
               + "\n\nTimeout (0:02:00)!\nThread 0x1 (most recent call first):\n"
               '  File "/a/tests/test_x.py", line 40 in settle\n')
        only, = self.tool.annotations(log)
        self.assertIn("90210 resized .!box.!canvas", only)
        self.assertIn("Timeout (0:02:00)!%0AThread 0x1", only)
        self.assertIn("line 40 in settle", only)


if __name__ == "__main__":
    unittest.main()
