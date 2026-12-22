"""
Command line:

  python -m gaze_items                       open the window (mark items,
                                             run the tracking)
  python -m gaze_items --detach [--close-terminal TTY]
                                             open the window as a process
                                             of its own and return at once
                                             (what "Gaze Items.command"
                                             runs); with TTY, close that
                                             Terminal window afterwards
  python -m gaze_items track RECORDING [--video] [--items items.json]
                                             [--out FOLDER] [--every N]
                                             [--cores all|half|one]
                                             [--speed-log FILE]
                                             [--margin PIXELS]
                                             with no RECORDING/items.json
                                             the run has no items: gaze,
                                             blinks and gaze correction
                                             only (run `find` first to
                                             have items found)
  python -m gaze_items find RECORDING        only find the items and save
                                             them as RECORDING/items.json
  python -m gaze_items download-model        fetch the detector (once)
  python -m gaze_items screen RECORDING [--layout FILE] [--video]
                                             screen mode: find the screen
                                             by its markers and turn gaze
                                             into screen pixels. FILE is a
                                             screen_layout.json or a gang-
                                             experiment Experiment_Log.csv;
                                             it is copied into RECORDING
  python -m gaze_items region RECORDING [--instance NAME]
                                             where the object was in the
                                             region, every frame, as set
                                             up in the window (Object in
                                             a region; region.json in the
                                             tracking instance's folder;
                                             the first instance unless
                                             named)
  python -m gaze_items export RECORDING FORM out.csv [--screen]
                                             write a finished run's gaze as
                                             one csv. FORM: fixations (one
                                             row per fixation), samples
                                             (one row per gaze sample) or
                                             looks (one row per look at an
                                             item). --screen: the screen
                                             run, not the objects run
  python -m gaze_items self-test [--report FILE]
                                             check, without opening a
                                             window, that everything the
                                             app needs is there and works
                                             (what a built app is checked
                                             with before it is shipped)
  python -m gaze_items --version
  python -m gaze_items --dev [--detach]      open the window with the dev
                                             features too (Body mode);
                                             only in a copy that has them
                                             (gaze_items/dev_only)
  python -m gaze_items --dev download-body-models
                                             fetch Body mode's two model
                                             files (once; dev)
  python -m gaze_items --dev body RECORDING  Body mode from the command
                                             line (dev)
  python -m gaze_items frame RECORDING N out.jpg
                                             save frame N with a pixel
                                             grid, for marking items by hand

RECORDING is the recording's folder as exported from the Neon Companion
app. See README.md.
"""

import argparse
import sys

import os

from gaze_items import cpu, detect, discover, items, looks, pipeline
from gaze_items import recording, speedlog
from gaze_items import export, results, screen, screen_pipeline
from gaze_items import instances, region, region_pipeline


def _progress(done, total):
    print(f"\r  frame {done} of {total}", end="", file=sys.stderr, flush=True)


def _frame(args) -> int:
    import cv2
    rec = recording.load(args.recording)
    cap = cv2.VideoCapture(rec.video_path)
    cap.set(cv2.CAP_PROP_POS_FRAMES, args.number)
    ok, frame = cap.read()
    cap.release()
    if not ok:
        print(f"The video has no frame {args.number}.", file=sys.stderr)
        return 1
    h, w = frame.shape[:2]
    for x in range(0, w, 100):
        cv2.line(frame, (x, 0), (x, h), (0, 255, 255), 1)
        cv2.putText(frame, str(x), (x + 2, 14), cv2.FONT_HERSHEY_SIMPLEX,
                    0.45, (0, 255, 255), 1)
    for y in range(0, h, 100):
        cv2.line(frame, (0, y), (w, y), (0, 255, 255), 1)
        cv2.putText(frame, str(y), (2, y + 14), cv2.FONT_HERSHEY_SIMPLEX,
                    0.45, (0, 255, 255), 1)
    cv2.imwrite(args.out, frame)
    print(f"Wrote {args.out}")
    return 0


DEV_COMMANDS = ("download-body-models", "body")
NO_DEV = ("This copy of Gaze Items has no dev features (a released copy "
          "leaves them out).")


def dev_features():
    """The dev features (gaze_items/dev_only), or None in a copy without
    them. Dev mode is asked for on the command line only (--dev)."""
    try:
        from gaze_items import dev_only
    except ImportError:
        return None
    return dev_only


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m gaze_items", description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--version", action="store_true")
    parser.add_argument("--detach", action="store_true")
    parser.add_argument("--dev", action="store_true")
    parser.add_argument("--close-terminal", metavar="TTY")
    sub = parser.add_subparsers(dest="command")
    track = sub.add_parser("track")
    track.add_argument("recording")
    track.add_argument("--items")
    track.add_argument("--out")
    track.add_argument("--video", action="store_true")
    track.add_argument("--every", type=int, default=1)
    track.add_argument("--margin", type=float, default=looks.MARGIN_PX)
    on_screen = sub.add_parser("screen")
    on_screen.add_argument("recording")
    on_screen.add_argument("--layout")
    on_screen.add_argument("--out")
    on_screen.add_argument("--video", action="store_true")
    find = sub.add_parser("find")
    find.add_argument("recording")
    in_region = sub.add_parser("region")
    in_region.add_argument("recording")
    in_region.add_argument("--instance")
    for heavy in (track, on_screen, find, in_region):
        heavy.add_argument("--cores", choices=cpu.LEVELS, default=cpu.ALL)
        heavy.add_argument("--speed-log", metavar="FILE")
    sub.add_parser("download-model")
    sub.add_parser("download-body-models")
    on_body = sub.add_parser("body")
    on_body.add_argument("recording")
    out = sub.add_parser("export")
    out.add_argument("recording")
    out.add_argument("form", choices=[f[0] for f in export.FORMATS])
    out.add_argument("out")
    out.add_argument("--screen", action="store_true")
    check = sub.add_parser("self-test")
    check.add_argument("--report")
    frame = sub.add_parser("frame")
    frame.add_argument("recording")
    frame.add_argument("number", type=int)
    frame.add_argument("out")
    args = parser.parse_args(argv)
    if args.version:
        from gaze_items import __version__
        print(__version__)
        return 0
    dev = None
    if args.dev or args.command in DEV_COMMANDS:
        dev = dev_features()
        if dev is None:
            print(NO_DEV, file=sys.stderr)
            return 1
        if args.command in DEV_COMMANDS:
            return dev.command(args)
    if args.command == "self-test":
        from gaze_items import selftest
        return selftest.main(args.report)
    try:
        # Low priority, and no more cores than asked for (cpu.py).
        level = getattr(args, "cores", cpu.ALL)
        with cpu.eased(level), speedlog.recording(
                getattr(args, "speed_log", None),
                {"job": f"{args.command} (command line)",
                 "cores allowed": cpu.LABELS[cpu.valid(level)]}):
            if args.command == "track":
                result = pipeline.run(args.recording, args.items, args.out,
                                      args.video, max(1, args.every),
                                      args.margin, progress=_progress)
                print("\n" + result.summary)
                print(f"Results are in {result.out_dir}")
                return 0
            if args.command == "frame":
                return _frame(args)
            if args.command == "region":
                folder = instances.folder(
                    args.recording,
                    args.instance or instances.FIRST)
                run = region_pipeline.run(args.recording, folder,
                                          progress=_progress)
                print("\n" + run.summary)
                print(f"Results are in {run.out_dir}")
                return 0
            if args.command == "find":
                rec = recording.load(args.recording)
                found = discover.find_and_save(
                    rec, os.path.join(rec.path, pipeline.ITEMS_NAME),
                    progress=_progress)
                print("\n" + discover.report_text(found))
                return 0
            if args.command == "export":
                folder = os.path.join(
                    args.recording, screen_pipeline.OUTPUT_NAME if args.screen
                    else results.OUTPUT_NAME)
                rows = export.write(args.recording, folder, args.form, args.out)
                print(f"Wrote {rows} rows to {args.out}")
                return 0
            if args.command == "download-model":
                print(f"Wrote {detect.download_model()}")
                return 0
            if args.command == "screen":
                if args.layout:               # keep it with the recording
                    screen.save(screen_pipeline.layout_path(args.recording),
                                screen.load(args.layout))
                run = screen_pipeline.run(args.recording, out_dir=args.out,
                                          video=args.video, progress=_progress)
                print("\n" + run.summary)
                print(f"Results are in {run.out_dir}")
                return 0
    except (recording.RecordingError, items.ItemsError,
            detect.DetectError, screen.LayoutError,
            export.ExportError, region.RegionError) as e:
        print(f"\nCould not run: {e}", file=sys.stderr)
        return 1
    if args.detach:
        from gaze_items import launch
        return launch.detach(args.close_terminal, dev=dev is not None)
    from gaze_items import window
    if dev is not None:
        dev.start()
    return window.main(modes=() if dev is None else dev.modes())


if __name__ == "__main__":
    sys.exit(main())
