"""What a built app runs when it is opened: the same entry as
`python -m gaze_items`. If it fails before a window can say so, the
reason is written to the app's log (there is no Terminal to print to)."""

import sys
import traceback


def main() -> int:
    try:
        from gaze_items.__main__ import main as run
        return run()
    except Exception:
        try:
            import os
            from gaze_items import settings
            os.makedirs(settings.DATA, exist_ok=True)
            with open(os.path.join(settings.DATA, "gaze_items.log"), "a",
                      encoding="utf-8") as log:
                log.write(traceback.format_exc() + "\n")
        except Exception:
            pass
        raise


if __name__ == "__main__":
    sys.exit(main())
