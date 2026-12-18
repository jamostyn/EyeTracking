# Shipping a version

The code lives at https://github.com/jamostyn/EyeTracking (public since
8 Dec 2026; builds on GitHub's standard machines are free for a public
repository, by GitHub's billing pages read that day).
A shipped version is a **release** there: a page with two zips (each with a `.sha256` file) people
download — the app for Apple Silicon Macs and Windows (no Intel Mac build).
Nobody who downloads one needs Python or anything else installed.

## To ship

Releases happen by themselves when ready: everything requested is built,
`dev-tests` is green on both systems, and any data conversion passed its review. Then:

1. Raise the version in `gaze_items/__init__.py` (0.2.0 → 0.2.1 for
   fixes, 0.3.0 for new things).
2. Add a section for it at the top of `CHANGELOG.md`:
   `## 0.2.1 — 2026-12-14`, then what changed, in words a user of the
   app would understand. This becomes the text of the release page.
3. Commit (the release tool refuses unsaved changes).
4. `python3 tools/release.py 0.2.1`. It refuses if the version is not
   three numbers, is not higher than every release in the public repository or is lower than one
   the changelog lists, the changelog has no text under it, the tests fail on the copy
   that would be published, or the publish check finds data, a private word or a private path. It copies
   only the shippable files into a clean clone of EyeTracking
   (kept in the workspace's scratch folder), commits as the GitHub no-reply address, tags `v0.2.1`, and STOPS,
   printing the two push commands.
5. Check the outgoing files, then run the two printed commands (the first pushes `main`, the second the tag).
   The tag starts the release workflow.
6. Read the result with `python3 tools/ci_status.py --tag v0.2.1` (at most once every 90 seconds).

The first release (0.2.0) is the first commit of `main` in the new, empty EyeTracking: no history comes with it.
Until main exists the public repository's default branch is `dev-tests`; Jack sets it to `main`
on GitHub (Settings, Branches) so the repository's front page shows the released files. Releases
do not depend on that.

A shipped version is never changed afterwards. A fix is the next version.
The earlier 0.1.0 (8 Dec 2026) was shipped by a script that no longer exists, from the repository
that was then deleted and recreated empty (its release page went with it); versions after it
are numbered from it, and the first release from the new repository is 0.2.0.

## What the workflows on GitHub do

The build is one workflow, `.github/workflows/package.yml`, that two others call, so a release does nothing
a test push has not already done:

- `tests.yml`: every push to `dev-tests` (`tools/push_tests.py`). Runs the package workflow with no tag:
  nothing is released, the zips and their `.sha256` files are kept with the run for 7 days.
- `release.yml`: only a version tag (the only way to release), four jobs. **draft** makes a draft GitHub
  release for the tag with the changelog's text for that version (or reuses the one that exists). **package**
  is the package workflow with the tag: it attaches the zips to the draft; it skips the Tk check and the test suite
  when **tested** (a small job before it) found a successful `dev-tests` run on a commit with exactly the same files
  (apart from the `__version__` line), so run `tools/push_tests.py` after the last commit of the release and wait for it to pass.
  **publish** runs only if the draft
  job and both builds succeeded; it checks that the release holds both zips and both `.sha256` files, then
  publishes it as the latest release. If anything failed, the release stays a draft; fix it, raise the
  version and release again.

The package workflow, once on an Apple-chip Mac and once on Windows: with a tag, checks it equals the
program's version; installs the pinned libraries (`requirements.txt`) and app builder (`requirements-build.txt`);
fetches the detector's model file; checks Tk starts; runs the **whole** test suite (skipped in a release whose files dev-tests passed; window tests included;
`build/test_times.py` lists the slowest); collects the libraries' licence files (`build/collect_notices.py`);
builds the app (`build/gaze_items.spec`, with PyInstaller); **runs the built app's own self-test**
(`build/check_app.py`); zips it as `GazeItems-<tag>-mac-apple-silicon.zip` or `GazeItems-<tag>-windows.zip`
(`test` instead of the tag for a test push); writes the zip's SHA-256 beside it (`<zip>.sha256`, text
`<hash>  <zip name>`) and checks that file against the zip (`build/check_sha256.py`).

The self-test (`gaze_items/selftest.py`) uses every part the app needs — feature
finding, following an item, reading a marker, the detector and its model
file, writing and reading video, the licence notices, the window toolkit — without opening a
window. It exists because the usual way for a built app to be broken is a
file left out of it, which the tests on the source cannot see.

Versions are pinned (`requirements.txt`, `requirements-build.txt`): raise them on purpose,
and a test push shows whether the new ones build before a release is made.

## What goes into the app, and under what licences

Inside the app: the program, the detector's model file, `notices/` (this project's
`notices/THIRD_PARTY_NOTICES.md` and `APACHE-2.0.txt`, and the libraries' own licence files
collected at build time into `notices/libraries/`, git-ignored). Never in it: recordings, participant data, settings,
logs, speed logs, saved items, the owner's private word list: the spec lists
exactly the model and the notices as data, the data lives in the person's own folder, and the
public repository's publish check refuses data files and private words.
Licences (checked 2026-12-13): the model (YOLOX from the OpenCV Zoo) is Apache 2.0, which
allows giving it away unchanged with its licence text; OpenCV is Apache 2.0 and its Python package
carries FFmpeg and other libraries under the LGPL and BSD-style licences, as separate files in the app
(replaceable, as the LGPL asks); NumPy is BSD-3 (and others of the same kind); Pillow is MIT-CMU;
PyInstaller's bootloader is GPL with an exception for the apps it builds. All allow giving the app away
with their notices, which `notices/` carries. The apps are not signed.

## Where a built app keeps things

Its own files (the model) are inside the app. What it writes — which
recording was open, and `gaze_items.log` if it fails to start — goes in
the user's own folder: `~/Library/Application Support/Gaze Items` on a
Mac, `%APPDATA%\Gaze Items` on Windows. Results are written beside the
recording, as from the source.

## Not done

- **The apps are not signed.** Signing is what stops the "cannot be
  verified" warnings on first opening (README, "Getting the app"). For
  Macs it needs an Apple Developer account (99 USD a year) and a
  notarising step in the build; for Windows a code-signing certificate.
- **No installer and no automatic updates.** A new version is a new
  download that replaces the old app (not built).
- **Linux**: no app is built. It runs from the source there.
- The repository is public, so its releases can be downloaded by
  anyone. There is no licence file: others may read the code but have
  no stated right to reuse it.
