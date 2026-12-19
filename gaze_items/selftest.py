"""
Check, without opening a window, that everything the app needs is present
and works: the computer-vision library and its feature finder, the item
follower, the marker reader, the detector and its model file, video
reading and writing, and the window toolkit.

It exists for built apps. A built app is a folder of several hundred
files put together by a packaging tool, and the usual way for one to be
broken is for a file to have been left out. That cannot be seen from the
source; it shows only when the built app runs. So each build runs
"Gaze Items self-test" and is not shipped unless every check passes.
From the source, `python -m gaze_items self-test` runs the same checks.
"""

import os
import sys
import tempfile
import traceback

import cv2
import numpy as np


def _scene():
    """A made-up desk with a patterned card on it: (picture, the card's
    corners)."""
    rng = np.random.default_rng(3)
    base = rng.integers(110, 200, (150, 200, 3), dtype=np.uint8)
    picture = cv2.resize(base, (800, 600), interpolation=cv2.INTER_CUBIC)
    for _ in range(150):
        centre = (int(rng.integers(0, 800)), int(rng.integers(0, 600)))
        cv2.circle(picture, centre, int(rng.integers(4, 14)),
                   tuple(int(c) for c in rng.integers(30, 250, 3)), -1)
    x, y, w, h = 300, 220, 200, 150
    card = np.full((h, w, 3), 235, np.uint8)
    for _ in range(45):
        cx, cy = int(rng.integers(0, w - 30)), int(rng.integers(0, h - 30))
        size = int(rng.integers(8, 30))
        cv2.rectangle(card, (cx, cy), (cx + size, cy + size),
                      tuple(int(c) for c in rng.integers(0, 220, 3)), -1)
    picture[y:y + h, x:x + w] = card
    return picture, np.float32([[x, y], [x + w, y], [x + w, y + h],
                                [x, y + h]])


def check_features():
    from gaze_items import tracker
    picture, _corners = _scene()
    points, _descriptors = tracker.features(tracker.to_gray(picture))
    assert len(points) > 100, f"only {len(points)} features found"
    return f"OpenCV {cv2.__version__}, {len(points)} features"


def check_follower():
    from gaze_items import items, tracker
    picture, corners = _scene()
    move = cv2.getRotationMatrix2D((400, 300), 9, 1.08)
    move[:, 2] += (25, -15)
    moved = cv2.warpAffine(picture, move, (800, 600))
    truth = cv2.transform(corners.reshape(-1, 1, 2), move).reshape(-1, 2)
    follower = tracker.Tracker([items.View("card", 0, corners)], {0: picture})
    found = follower.update(moved)["card"]
    assert found is not None, "the card was not found"
    error = float(np.linalg.norm(found.outline - truth, axis=1).max())
    assert error < 6.0, f"the card's outline is {error:.1f} px off"
    return f"item followed to within {error:.1f} px"


def check_markers():
    from gaze_items import screen
    family = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
    page = np.full((400, 400), 255, np.uint8)
    page[100:300, 100:300] = cv2.aruco.generateImageMarker(family, 3, 200)
    found = screen.MarkerFinder().find(page)
    assert list(found) == [3], f"markers read: {sorted(found)}"
    return "marker read"


def check_detector():
    from gaze_items import detect
    assert os.path.exists(detect.MODEL_PATH), (
        f"the detector file is missing: {detect.MODEL_PATH}")
    picture, _corners = _scene()
    found = detect.Detector().detect(picture)
    return f"detector ran ({len(found)} things named in a made-up picture)"


def check_video():
    picture, _corners = _scene()
    folder = tempfile.mkdtemp(prefix="gaze_items_selftest_")
    path = os.path.join(folder, "clip.mp4")
    try:
        writer = cv2.VideoWriter(path, cv2.VideoWriter_fourcc(*"mp4v"), 30.0,
                                 (800, 600))
        for _ in range(5):
            writer.write(picture)
        writer.release()
        reader = cv2.VideoCapture(path)
        frames = 0
        while reader.read()[0]:
            frames += 1
        reader.release()
    finally:
        if os.path.exists(path):
            os.remove(path)
        os.rmdir(folder)
    assert frames == 5, f"wrote 5 frames, read back {frames}"
    return "video written and read back"


def check_priority():
    """A job runs at low priority and everything is put back after it."""
    from gaze_items import cpu
    before, threads = cpu.priority(), cv2.getNumThreads()
    with cpu.eased(cpu.ONE):
        during, capped = cpu.priority(), cv2.getNumThreads()
    after = cpu.priority()
    assert capped == 1, f"OpenCV kept {capped} threads when capped to one"
    assert cv2.getNumThreads() == threads, (
        f"OpenCV has {cv2.getNumThreads()} threads after, {threads} before")
    if before is None:
        return "no priority to lower on this system; the cap on cores works"
    assert during == cpu.LOW, f"priority during a job was {during}"
    assert after == before, f"priority was {before}, is {after} afterwards"
    return (f"{before} before, {during} during a job, {after} after "
            f"({cpu.describe()})")


def check_notices():
    """The licence notices the model and the libraries ask to travel with
    the app are in it (notices/ in the app's own files)."""
    from gaze_items.settings import BUNDLE
    folder = os.path.join(BUNDLE, "notices")
    for name in ("THIRD_PARTY_NOTICES.md", "APACHE-2.0.txt"):
        assert os.path.isfile(os.path.join(folder, name)), f"{name} is missing"
    if not getattr(sys, "frozen", False):
        return "the notices are there (the libraries' are collected at build time)"
    for library in ("opencv-python-headless", "numpy", "pillow", "python", "tcl-tk"):
        found = os.path.join(folder, "libraries", library)
        assert os.path.isdir(found) and os.listdir(found), (
            f"the licence files of {library} are missing")
    return "the notices and the libraries' licence files are there"


def check_table_copy():
    """The shared parts that copy tables (tables, clipboard) are in the app
    and write a table: they are loaded by name, so a build can leave them
    out unseen."""
    from gaze_items import table_copy
    from workspace_shared import use_part
    clipboard = use_part("clipboard", "gaze_items")
    copy = table_copy.flavours(["Item", "Looks"], [["cup", "3"]], "document")
    assert copy["plain"] == "Item\tLooks\ncup\t3", copy["plain"]
    assert "<table" in copy["html"] and "\\trowd" in copy["rtf"]
    assert clipboard.cf_html_build(copy["html"]).startswith(b"Version:")
    return "a table copies as text, HTML and RTF"


def check_toolkit():
    import tkinter
    from PIL import Image, ImageTk          # noqa: F401  (must import)
    return f"window toolkit present (Tk {tkinter.TkVersion})"


CHECKS = (("features", check_features), ("follower", check_follower),
          ("markers", check_markers), ("detector", check_detector),
          ("video", check_video), ("priority", check_priority),
          ("notices", check_notices), ("table copy", check_table_copy),
          ("window toolkit", check_toolkit))


def run(checks=CHECKS) -> tuple:
    """(lines saying what each check found, whether all passed)."""
    from gaze_items import __version__
    lines = [f"Gaze Items {__version__} self-test "
             f"({sys.platform}, Python {sys.version.split()[0]})"]
    passed = True
    for name, check in checks:
        try:
            lines.append(f"ok      {name}: {check()}")
        except Exception as e:             # every failure is reported
            passed = False
            lines.append(f"FAILED  {name}: {e!r}")
            lines.append(traceback.format_exc().strip().splitlines()[-1])
    lines.append("ALL CHECKS PASSED" if passed else "SELF-TEST FAILED")
    return lines, passed


def main(report=None) -> int:
    lines, passed = run()
    text = "\n".join(lines) + "\n"
    if report:
        with open(report, "w", encoding="utf-8") as f:
            f.write(text)
    print(text, end="")      # nothing to print to in a built windowed app
    return 0 if passed else 1
