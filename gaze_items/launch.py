"""
Start the window cut loose from the Terminal that launched it, and close
that Terminal window.

Double-clicking "Gaze Items.command" opens a Terminal window to run it.
Run the plain way, that window stays for as long as the app is open, and
closing it closes the app. Instead the app is started as a process of its
own (a new session: no Terminal attached, so nothing ties it to the
window), its messages go to a log file, and a small AppleScript -- also
cut loose -- closes the launching window a moment later, once the shell
in it has finished.

If the app dies at once (a broken install) the window is NOT closed and
the reason is printed in it.
"""

import os
import re
import subprocess
import sys
import time

from gaze_items.settings import DATA, PROJECT

LOG_PATH = os.path.join(DATA, "gaze_items.log")
START_WAIT_SECONDS = 1.5
CLOSE_DELAY_SECONDS = 1


def close_script(tty):
    """AppleScript that closes the Terminal window showing `tty`, or None
    if `tty` is not a terminal's name. Only a window with a single tab is
    closed: a launch typed into one tab of a working window must not take
    the other tabs with it."""
    if not tty or not re.fullmatch(r"/dev/ttys?\d+", tty):
        return None
    return f'''delay {CLOSE_DELAY_SECONDS}
tell application "Terminal"
    repeat with w in windows
        if (count of tabs of w) is 1 then
            if tty of tab 1 of w is "{tty}" then
                close w
                exit repeat
            end if
        end if
    end repeat
end tell'''


def detach(tty=None, popen=subprocess.Popen, sleep=time.sleep,
           out=sys.stdout, dev=False) -> int:
    """Start the app on its own (with its dev features if `dev`); then,
    if it is still alive after a moment and `tty` names the launching
    Terminal window, have that window closed. Returns 0, or 1 if the app
    died at once."""
    with open(LOG_PATH, "w", encoding="utf-8") as log:
        app = popen([sys.executable, "-m", "gaze_items"]
                    + (["--dev"] if dev else []), cwd=PROJECT,
                    stdin=subprocess.DEVNULL, stdout=log, stderr=log,
                    start_new_session=True)
    waited = 0.0
    while waited < START_WAIT_SECONDS and app.poll() is None:
        sleep(0.1)
        waited += 0.1
    if app.poll() not in (None, 0):
        print("Gaze Items did not start. What it said:", file=out)
        try:
            with open(LOG_PATH, encoding="utf-8") as log:
                print(log.read()[-2000:], file=out)
        except OSError:
            pass
        return 1
    script = close_script(tty)
    if script is not None:
        popen(["osascript", "-e", script], stdin=subprocess.DEVNULL,
              stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
              start_new_session=True)
    return 0
