# Shipping a version

The code lives at https://github.com/jamostyn/EyeTracking (public since
8 Dec 2026; builds on GitHub's standard machines are free for a public
repository, by GitHub's billing pages read that day).
A shipped version is a **release** there: a page with two zips people
download — the app for Apple Silicon Macs and Windows (no Intel Mac build).
Nobody who downloads one needs Python or anything else installed.

## To ship

**There is no release script right now.** `build/release.sh` pushed from the
project's old own history, which is gone, and was retired on 11 Dec 2026.
EyeTracking is being recreated empty (its old public history named a private
folder; the old v0.1.0 release goes with it). `tools/push_tests.py` already
works from the empty repository; the release tool (`tools/release.py`, built
on `tools/public_repo.py` like Autobattler Helper's) is part 2. The steps it
will follow:

1. Raise the version in `gaze_items/__init__.py` (0.1.0 → 0.1.1 for
   fixes, 0.2.0 for new things).
2. Add a section for it at the top of `CHANGELOG.md`:
   `## 0.1.1 — 2026-12-09`, then what changed, in words a user of the
   app would understand. This becomes the text of the release page.
3. Commit.
4. Run the release tool (it refuses if the changelog has no section, the
   version was shipped, or the tests fail; the tag starts the GitHub build).

A shipped version is never changed afterwards. A fix is the next version.

## What the build on GitHub does

`.github/workflows/build.yml`, once on each of the two systems:
installs what the app needs, fetches the detector's model file, runs the
tests (with `build/test_times.py`, which then lists the slowest ones in
the log), builds the app (`build/gaze_items.spec`, with PyInstaller), then
**runs the built app's own self-test** (`build/check_app.py`) and only if
every check passes zips it and attaches it to the release. The self-test
(`gaze_items/selftest.py`) uses every part the app needs — feature
finding, following an item, reading a marker, the detector and its model
file, writing and reading video, the window toolkit — without opening a
window. It exists because the usual way for a built app to be broken is a
file left out of it, which the tests on the source cannot see.

To build and check the apps without shipping anything:

```
gh workflow run "Build apps"
```

The zips are then kept with that run (Actions tab → the run →
Artifacts) for 90 days, and no release is touched.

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
  download that replaces the old app.
- **Linux**: no app is built. It runs from the source there.
- The repository is public, so its releases can be downloaded by
  anyone. There is no licence file: others may read the code but have
  no stated right to reuse it.
