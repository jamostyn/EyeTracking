#!/bin/bash
# Double-click to open Gaze Items. The app is started on its own and this
# Terminal window then closes (gaze_items/launch.py). If the app cannot
# start, the window stays and says why.
cd "$(dirname "$0")" || exit 1
.venv/bin/python -m gaze_items --detach --close-terminal "$(tty)"
