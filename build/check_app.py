"""Run the BUILT app's self-test and say what it found. Used by the build
on GitHub straight after the app is built; exits 1 if the app is missing,
does not finish, or fails any check, which stops it being shipped.

Usage (from the project folder):  python build/check_app.py
"""

import os
import subprocess
import sys

MAC_APP = os.path.join("dist", "Gaze Items.app", "Contents", "MacOS",
                       "Gaze Items")
WINDOWS_APP = os.path.join("dist", "Gaze Items", "Gaze Items.exe")
REPORT = "selftest.txt"
TIMEOUT_SECONDS = 300


def main() -> int:
    app = WINDOWS_APP if sys.platform.startswith("win") else MAC_APP
    if not os.path.exists(app):
        print(f"The built app is not there: {app}")
        return 1
    if os.path.exists(REPORT):
        os.remove(REPORT)
    try:
        # A windowed app has nowhere to print, so it writes its report.
        code = subprocess.call([app, "self-test", "--report", REPORT],
                               timeout=TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        print(f"The built app did not finish its self-test in "
              f"{TIMEOUT_SECONDS} s.")
        return 1
    if os.path.exists(REPORT):
        with open(REPORT, encoding="utf-8") as f:
            report = f.read()
        print(report)
    else:
        report = ""
        print("The built app wrote no report.")
    return 0 if code == 0 and "ALL CHECKS PASSED" in report else 1


if __name__ == "__main__":
    sys.exit(main())
