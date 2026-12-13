"""Run the tests and say where the time went.

    python build/test_times.py

The same tests as  python -m unittest discover -s tests -t .  (and the
same pass or fail), followed by the slowest tests and the slowest class
set-ups. A set-up is the time between one test ending and the next
starting: making a recording, tracking it. That is where this suite's
time went once (two thirds of it, the same recording made again for
thirty classes), so it is counted apart.

The build on GitHub runs the tests this way, so each system's log shows
its own slow spots.
"""

import collections
import os
import sys
import time
import unittest

SHOWN = 8           # how many of each to list
SLOW_SECONDS = 5.0  # anything this slow is marked


class Timed(unittest.TextTestResult):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.tests = []                          # (seconds, the test's id)
        self.setups = collections.Counter()      # class -> seconds before
        self._ended = time.perf_counter()        # its tests, in all

    def startTest(self, test):
        self._began = time.perf_counter()
        kind = type(test)
        self.setups[f"{kind.__module__}.{kind.__name__}"] += \
            self._began - self._ended
        super().startTest(test)

    def stopTest(self, test):
        self._ended = time.perf_counter()
        self.tests.append((self._ended - self._began, test.id()))
        super().stopTest(test)


def report(result, total) -> str:
    in_tests = sum(seconds for seconds, _ in result.tests)
    lines = ["", f"{len(result.tests)} tests in {total:.0f} s: "
             f"{in_tests:.0f} s inside tests, "
             f"{sum(result.setups.values()):.0f} s setting up between them."]
    for title, rows in (
            ("Slowest set-ups", result.setups.most_common(SHOWN)),
            ("Slowest tests", [(name, seconds) for seconds, name
                               in sorted(result.tests, reverse=True)[:SHOWN]])):
        lines.append(title + ":")
        lines += [f"  {seconds:6.1f} s  {name}"
                  + ("   <- slow" if seconds >= SLOW_SECONDS else "")
                  for name, seconds in rows]
    return "\n".join(lines)


def main() -> int:
    top = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    sys.path.insert(0, top)
    suite = unittest.defaultTestLoader.discover(
        os.path.join(top, "tests"), top_level_dir=top)
    began = time.perf_counter()
    result = unittest.TextTestRunner(resultclass=Timed, verbosity=2).run(suite)
    print(report(result, time.perf_counter() - began))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
