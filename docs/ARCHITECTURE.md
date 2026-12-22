# Gaze Items: architecture

Contents: layers · part 1 (the core engine) · agreements · what is not mapped yet.
Mapped from the code on 2026-12-11. Part 1 is mapped and tested; the
rest is listed by name only and is part 2 of the onboarding.

## Layers (a module may import only from its own layer or below)
1. **Data and arithmetic, no windows**: `recording`, `items`, `looks`, `settings`, `cpu`,
   `computer`, `history` (Undo/Redo), `places` (Back/Forward; `nav_buttons` is its window side), `nodes`, `onscreen`, `marking`, `angles`, `motion`, `blinks`, `eyes`,
   `table_copy` (what a copied table puts on the clipboard; `copying` is its window side).
   Small self-contained parts (`workspace_shared/`):
   `tables` (the table model and its HTML/RTF/tab versions), `clipboard` (writes them to the system clipboard).
2. **Finding and following**: `tracker` (an item in every frame), `detect` (the detector
   and its model file), `discover` (finding items nobody marked), `absent`, `stepwise`, `speedlog`.
3. **A whole run**: `pipeline` (objects mode), `screen` + `screen_pipeline` (screen mode),
   `region` + `region_pipeline` (an object's place in a region: set-up and measuring, then the run),
   `fixation`/`fixation_seen`/`calibrate` (gaze correction), `runs`, `instances`, `library`, `batch`.
4. **Reading a finished run, export**: `results`, `export`, `cloud`, `review`, `adjust`, `catalog`.
5. **Windows (tkinter)**: `window` (main), `viewer`, `*_window`, `*_bar`, `name_box`, `drawing`,
   `fixation_window`, `window_fit` (smallest sizes, wrapping, scrolling: every window uses it), `copying` (every
   table and read-only text box is copyable through it); `launch` (start the app cut loose from Terminal); `__main__` (command line);
   `selftest` (headless check a built app must pass).
6. **Dev features** (`gaze_items/dev_only/`, never in a released copy; `--dev` on the command line; whether the
   folder is there is `__main__.dev_features`): Body mode: `body_model` (the one place MediaPipe is used),
   `body_parts` (landmarks -> part outlines, skeleton), `body_pipeline` (a run: writes Objects-form files via
   `pipeline.write_tables` plus `body_landmarks.csv`; `load` adds `.body` to Results), `body_mode` (its side panel and
   Track/View; the main window takes extra modes through `Window(modes=...)`). Released code knows only generic seams:
   `Window(modes)`, `settings.add_mode`, `Results.body` (drawn and tabled by the viewer when set),
   `pipeline.write_tables`, `pipeline._write_sheet(extra=)`. `table_format` (where copied tables are meant to be
   pasted: a submenu on every table's right-click menu, saved in the dev section of settings.json; switched on by
   `dev_only.start()`; released code knows `table_copy.use_table_format` and `copying.menu_extras`).
   Tests: `tests/dev_only/` (also never shipped).
The tests mirror this: `tests/test_<module>.py`; `tests/window_checks.py` looks over shown windows (GitHub only);
`build/failed_tests.py` turns a failed run's log into GitHub notes; `tests/synthetic.py` and `screen_scene.py` make the
made-up recordings every pipeline test uses.

## Part 1: the core engine (objects mode, no windows)
Question it answers: which item was the person looking at, when.

| Module | Owns | May depend on |
|---|---|---|
| `recording.py` | Reading a Neon recording folder (video, frame times, gaze, worn flags, lens, id); all times in seconds since the first frame; the Pupil column names (`ID_COLUMN`, `STAMP_COLUMN`) | numpy |
| `items.py` | The items file `items.json`: names, outlines, views, partial views | nothing of ours |
| `looks.py` | Gaze point -> item (smaller outline wins, 25 px margin); runs of samples -> looks; totals per item | numpy, cv2 |
| `tracker.py` | Finding each item in each frame (features, nearby, optical flow) | `cpu`, `speedlog` |
| `pipeline.py` | One recording start to finish; writes `item_positions.csv`, `gaze_items.csv`, `looks.csv`, `blinks.csv`, `summary.txt`, `check_sheet.jpg`, `annotated.mp4`, `run_history.json` | layers 1-2, `runs`, `calibrate` |
| `results.py` | Reads a finished run back from those csv files (a run from last week opens like one made now) | `pipeline`, `looks`, `recording` |
| `settings.py` | Where files live: the app's own (BUNDLE), what it writes (DATA), the person's recordings (FILES); the one data-folder setting | nothing of ours |
| `speedlog.py`, `computer.py` | The speed log (what a job did with the computer) | `settings` |

## Agreements (two places that must match) and the test that guards each
| Agreement | Test |
|---|---|
| `items.json` written by `items.save` is read back by `items.load` (partial flag included) | `test_looks_and_pipeline.TestItemsFile` |
| Smaller outline wins; margin; glasses off is no gaze | `TestItemAt`, `TestAssign` |
| A look needs `min_seconds`, a gap ends it | `TestLooks` |
| The csv files `pipeline` writes are the ones `results` reads (`NEEDED`) and the viewer, export and Pupil Cloud code expect; every csv carries "recording id" and "timestamp [ns]" | `TestWholeRun`, `test_timestamps.TestObjectTimestamps` |
| Times are seconds from the first frame; frame on show = last frame at or before | `test_timestamps`, `TestRecording` |
| A built app and the source find the model, settings and log in the right places; the data folder setting moves all of them | `test_release.TestWhereFilesLive` |
| The self-test lists every check and passes from the source | `test_release.TestSelfTest` |
| `object_in_region.csv` and `run.json` written by `region_pipeline.run` are read back by `region_pipeline.load` (the box's last result); formats in DATA_FORMATS.md | `test_region_pipeline` (written), `test_window_fit.TestDialogs.test_the_object_in_a_region_box` (shown, GitHub only) |
| The build workflow keeps its order (model, tests, build, check, attach) and has no Intel Mac; the test workflow runs only on `dev-tests` | `test_release` |
| What is published never holds data, video, models, private notes or private words | `test_publish_check` (not published) |
| The app's `workspace_shared/` copy matches its source | `test_shared_copy` (not published) |
| Every table and read-only text box is made copyable; the dev section of settings.json survives a save | `test_table_copy` |

## Not mapped yet (part 2)
Layers 3-5 apart from the above: screen mode, gaze correction (`fixation*`, `calibrate`), batch and
saved items, instances and the history of runs, Pupil Cloud comparison, export, all windows, the
launchers, and the release flow (`tools/release.py` and `.github/workflows/release.yml`).
