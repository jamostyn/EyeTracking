# The recipe for the built app (PyInstaller): run from the project folder
# with   python -m PyInstaller --noconfirm build/gaze_items.spec
# It makes  dist/Gaze Items.app  on a Mac and  dist/Gaze Items/  (holding
# Gaze Items.exe) on Windows. The detector's model file must be in
# models/ first (python -m gaze_items download-model): it goes inside the
# app, so the app needs no download when it is first opened. The licence
# notices of the model and the libraries (notices/) go inside it too; the
# libraries' own licence files are collected first:
#   python build/collect_notices.py
import os
import re

from PyInstaller.utils.hooks import collect_submodules

ROOT = os.path.dirname(SPECPATH)
MODEL = os.path.join(ROOT, "models", "object_detection_yolox_2022nov.onnx")
if not os.path.exists(MODEL):
    raise SystemExit("The detector file is missing. Run:  "
                     "python -m gaze_items download-model")
NOTICES = os.path.join(ROOT, "notices")
if not os.path.isdir(os.path.join(NOTICES, "libraries")):
    raise SystemExit("The libraries' licence files are missing. Run:  "
                     "python build/collect_notices.py")
with open(os.path.join(ROOT, "gaze_items", "__init__.py"),
          encoding="utf-8") as f:
    VERSION = re.search(r'^__version__ = "(.+)"', f.read(), re.M).group(1)

analysis = Analysis(
    [os.path.join(SPECPATH, "app_entry.py")],
    pathex=[ROOT],
    datas=[(MODEL, "models"), (NOTICES, "notices")],
    # Pillow finds Tk through this at run time; the builder cannot see it.
    # The shared parts (workspace_shared/, a copy kept in the project
    # folder) are loaded by name, so the builder cannot see them either.
    hiddenimports=["PIL._tkinter_finder",
                   *collect_submodules("workspace_shared")],
)
archive = PYZ(analysis.pure)
program = EXE(
    archive, analysis.scripts, [], exclude_binaries=True,
    name="Gaze Items", console=False,
)
folder = COLLECT(program, analysis.binaries, analysis.datas,
                 name="Gaze Items")
app = BUNDLE(
    folder, name="Gaze Items.app", bundle_identifier="app.gazeitems",
    info_plist={"CFBundleShortVersionString": VERSION,
                "CFBundleVersion": VERSION,
                "NSHighResolutionCapable": True},
)
