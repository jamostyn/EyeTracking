"""Turn a failed test run's log into GitHub error annotations, which anyone can read without signing in.

    python build/failed_tests.py tests.log

When Python itself was stopped (a test stuck for too long, or a crash), the first annotation holds
what kept changing just before (tests/window_checks.py prints it), the line that says it was
stopped and the stack of every thread. After it, one annotation per failing test: its name, where
in the tests it failed, and everything its assertion said (the window checks say one finding per
line). GitHub keeps ten; past that, the last one names the tests that did not fit. Used by
tests.yml. The same idea as Tutoring Software's tools/failed_tests.py (own copy, see KNOWLEDGE.md).
"""
import re
import sys
from pathlib import Path

# How faulthandler starts its report: a stuck test (tests/__init__.py), or a crash.
STOPPED = re.compile(r"Timeout \([\d:.]+\)!|Fatal Python error|Windows fatal exception")
EVENT_COUNTS = "BUSIEST WIDGETS"    # tests/window_checks.py starts its list with this
HEADER = re.compile(r"^(FAIL|ERROR): (.*)")
BLOCK_END = re.compile(r"^(={70}|-{70}$|Ran \d+ tests?)")
WHERE = re.compile(r'File ".*[\\/](tests[\\/][^"]*)", line (\d+)')
STACK_LINES = 60        # enough for every thread of a window test
MOST = 10               # GitHub keeps ten error annotations per step and drops the rest
MESSAGE_CHARS = 3000    # of one test's message; the rest is cut with a note


def annotation(title, text):
    # A carriage return left inside a line (a test id read from a CRLF file) is shown, not dropped.
    text = text.replace("%", "%25").replace("\r", "\\r").replace("\n", "%0A")
    return f"::error title={title}::{text}"


def failing_tests(lines):
    """[(header, where, message)] for each FAIL / ERROR block of a unittest log. `where` is
    'tests/file.py line N' (the last frame inside the tests); `message` is the exception line
    and all that follows it. Either is '' when the log has none."""
    out, at = [], None          # at: None outside a traceback, "stack", or "message"
    for line in lines:
        head = HEADER.match(line)
        if head:
            out.append([line, "", []])
            at = None
        elif not out:
            continue
        elif BLOCK_END.match(line):
            at = None
        elif line.startswith("Traceback"):
            at, out[-1][2] = "stack", []      # of chained errors, the last one
        elif at == "stack" and line and not line[0].isspace():
            at = "message"
        if at == "stack" and WHERE.search(line):
            path, number = WHERE.search(line).groups()
            out[-1][1] = f"{path.replace(chr(92), '/')} line {number}"
        if at == "message":
            out[-1][2].append(line)
    return [(header, where, "\n".join(message).strip())
            for header, where, message in out]


def stopped(lines):
    """The report of a run that was stopped ('' if it was not), taken out of `lines`."""
    # The last one: Windows can report an exception that the program then survives.
    start = max((i for i, line in enumerate(lines) if STOPPED.search(line)), default=None)
    if start is None:
        return ""
    said = lines[start:start + STACK_LINES]
    del lines[start:start + STACK_LINES]
    counts = max((i for i, line in enumerate(lines[:start]) if EVENT_COUNTS in line), default=None)
    if counts is not None:
        end = next((i for i in range(counts, start) if not lines[i].strip()), start)
        said = lines[counts:end] + said
    return "\n".join(said)


def annotations(log):
    # Only "\n" ends a line (Windows adds "\r" before it): splitlines() would also break at a stray
    # "\r" inside a line and hide it, e.g. a test id ending in one (it then names only its class).
    lines = [line.removesuffix("\r") for line in log.split("\n")]
    why = stopped(lines)
    found = [annotation("Python was stopped", why)] if why else []
    tests = failing_tests(lines)
    room = MOST - len(found)
    shown = tests if len(tests) <= room else tests[:room - 1]
    for header, where, message in shown:
        if len(message) > MESSAGE_CHARS:
            message = message[:MESSAGE_CHARS] + "\n... (cut)"
        text = "\n".join(p for p in (header + (f"   [{where}]" if where else ""), message) if p)
        found.append(annotation("Failing test", text))
    if len(shown) < len(tests):
        found.append(annotation(f"{len(tests) - len(shown)} more failing tests",
                                "\n".join(header for header, _, _ in tests[len(shown):])))
    return found


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print("\n".join(annotations(Path(sys.argv[1]).read_text(encoding="utf-8", errors="replace"))))
