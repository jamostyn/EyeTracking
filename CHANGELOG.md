# Changes

What changed in each shipped version, newest first. The release
flow (RELEASING.md) uses a version's section as the notes of its release on GitHub.

## Unreleased

- **Object in a region.** Outline a region (a table top, a tray, any shape) and an object once; the
  app finds both in every frame and writes where the object was in the region, frame by frame: in
  real units with the camera's tilt undone for a four-cornered region of known size or the marked
  screen, or in pixels of the frame you outlined it on for any other shape. Also inside or outside,
  the distance to the edge, and how each was found. A plan of the region shows the object's path.
  New files only (`region.json`, `region_output/`); nothing you saved changes.

## 0.3.1 — 2026-12-19

Trackpad scrolling now works everywhere. Nothing you saved needs changing.

- **Trackpad two-finger scrolling now works in every panel, table and list on the Mac.** It scrolls every
  list, table, text box and scrolling panel (the viewer's side column and item rows too), as the
  mouse wheel does. A scrolling panel now scrolls with the pointer anywhere over it, not only over
  its background, and a gesture moves it as far as the fingers move. Over a drop-down, the wheel
  still picks its value and leaves the panel where it is.

## 0.3.0 — 2026-12-18

Tables now copy as real tables, and text boxes can be selected and copied. Nothing you saved
needs changing.

- **Tables copy as tables.** Every table (the viewer's Looks and Items, Recordings, Batch,
  History) can be copied with a right-click (**Copy row**, **Copy whole table** with its
  headings) or Cmd+C / Ctrl+C (the selected rows, or the whole table when none is selected). A
  copied table pastes as a table into Word, Pages, Google Docs, Excel, Google Sheets and email.
- **Read-only text can be copied.** The run's summary, the help text, History's views and the
  Pupil Cloud comparison can be selected and copied with the keyboard or a right-click.

## 0.2.0 — 2026-12-13

Since 0.1.0 the app has been made kinder to a computer you are also using, to small screens, and
to moving around. Nothing you saved with 0.1.0 (items, runs, settings) needs changing: open it
in this version as it is.

- **A run goes easy on the computer.** Every run now works at low priority, so other programs
  are served first. A box at the top right, "While tracking, use", lets a run take all the
  cores (quickest), half of them or one; the results are the same, only the time differs.
- **Search every 2nd or 3rd frame.** A new "Search" choice makes a run look for the items in
  only some of the frames, which is faster; the frames between use the last outlines found. For
  many small items close together search every frame; the run's summary says what was chosen.
- **Speed log.** Tick "Speed log" before a run to keep a small text file of what the run did
  with the computer, to send to whoever looks after the app if a run is slow.
- **One data folder.** Everything the app makes (recordings, saved items, runs, settings, logs)
  can live in one folder you choose, by the setting described in the README.
- **Back and Forward.** The main window and the results viewer each have Back and Forward
  buttons at the top left (Cmd+[ and Cmd+] on a Mac, Alt+Left and Alt+Right on Windows) that
  retrace where you were: the recording, the mode, the frame and the selected item, or in the
  viewer the moment. They only move; they never change corrections, and they are separate from
  Undo and Redo. Sliding or playing is not recorded; jumps are. To make room, the open recording's name
  moved from the top row to a line of its own just below it.
- **Windows can no longer be made too small.** Every window and box now has a smallest
  size worked out from what is in it, so nothing is cut off or hidden behind something else;
  long lists and texts scroll, and the buttons stay in view. Windows open no bigger than the screen.
  Very long names and messages are cut with "…" where they are shown, and wrapped lines no longer lose their ends.
- **Buttons grouped by what they act on.** Batch moved up beside Recordings and Scan inbox;
  Fixation screen is set apart from the Mode choice; Saved items has its own group beside
  Save to library; the side panel's buttons sit in groups for the list, the frame on show and
  the selected item. Find items, Undo and Redo share one row; in the viewer, "Undo this
  frame's corrections" is set apart from the buttons for the whole run.
- **Licence notices.** The app now carries, in its `notices` folder, the licences of the
  detector model and of the libraries it is built from.

## 0.1.0 — 2026-12-08

The first version.

- **Step by step.** A long video can be tracked a minute at a time:
  track a step, look at it in the viewer, correct, track it again, go
  on to the next; "Done" tracks the whole video. Each step's run is
  saved when it finishes.
- **Progress.** While a run goes, the window says how far it has got
  and roughly how long is left.
- **Batch.** Several recordings can be tracked in one go for chosen
  saved items, each in a tracking instance of its own called "Batch";
  a report says what each run found.
- **Outlines to check.** The viewer points out outlines whose shape is
  like none of their item's angles (amber handles, a line on the
  timeline, buttons to step through them), and greys the ones a
  correction made since has probably fixed.
- **Beside Pupil Cloud.** With Pupil Cloud's csv files in a
  `pupil_cloud` folder inside the recording, the viewer can draw Pupil
  Cloud's gaze as a blue ring, say which of its areas of interest the
  eye is on and line them on the timeline, pair its areas with items,
  and compare every fixation's answer from both.
- **Faster tracking.** The slowest part of following items (finding
  each frame's features) now uses several of the computer's cores at
  once: more than twice as fast on a ten-core Mac, with the same
  answers.
- **Suggested frames.** The strip marks frames where the head, by the
  glasses' movement data, had turned somewhere new and settled: places
  to look for a new angle, with buttons to step through them.

- **Objects.** Find items finds everyday objects in the glasses' video
  (about 80 kinds); Track follows each through the video as the head
  moves and lists which was looked at and when. Items can also be
  outlined by hand, as a box or a clicked-out shape.
- **Gaze only.** Track with no item listed finds none by itself: the
  run has the gaze, the blinks and the gaze correction, and is quick.
- **Reference angles.** Any frame can be added as another angle of the
  items in it; a strip under the slider shows where the angles are, and
  outlines can be adjusted by dragging their corners.
- **Screen with markers.** For a screen showing AprilTag markers: gives
  every gaze sample a position on the screen in the screen's own pixels.
- **Tracking instances.** A recording can have several separate goes
  at it, each with its own items, angles, saved items and results:
  "New tracking instance…" starts an empty one, and a drop-down picks
  the one being worked on.
- **Naming a shape.** A finished shape brings up a box with a button
  for every item there already is, and a field with "New item" for a
  new name, in place of typing the name every time.
- **Viewer.** The video with outlines and gaze drawn on, the looks in
  order, totals per item, a timeline, and (screen mode) the gaze on the
  screen drawn flat. Buttons and the arrow keys step one frame at a
  time.
- **Corners, Undo and Redo.** Right-click an outline's edge to add a
  corner, or a corner to remove it; the last 10 changes can be undone
  and redone.
- **Saved items.** Keep an item for other recordings, combine its
  angles from several videos, and choose which saved items each video
  looks for.
- **Correcting results.** In the viewer, drag an outline right on any
  frame where it is wrong; it becomes another angle of that item for the
  next run. Right-click the picture off every outline's edge for **New
  item…**, then click round a thing or drag a box and name it: a new
  item for the next run, or an angle of one the run missed there.
- **Not here.** In the viewer, right-click inside an outline that is
  not of its item at all and mark the item "not here" for that frame,
  for the stretch of frames it was found in, or for the whole video.
  The next run gives it no outline and no looks there.
- **Outlines stay in the picture.** An item that runs off the edge of
  the picture is outlined flat along that edge, and nothing can be
  dragged or drawn past it, so every corner can be reached. A view
  showing only part of its item can be marked **partial** (and is, by
  itself, when its outline lies along the edge): it is used only where
  no whole view of the item fits. A view partly off the picture no
  longer stops a run.
- **History.** Every run is recorded with the views it had and what it
  found. **History…** lists the runs and charts the share of frames
  each item was found in, run by run, to show what each set of angles
  bought.
- **List in frame order.** The items list is in the order of the
  frames, not the order the entries were made in.
- **Export.** The gaze as one csv file: the fixations in order, the
  position at every timestamp, or the looks at items.
- **Fixation screen.** Shows 10 dots between markers; a recording that
  films it has its gaze corrected from them when it is tracked, with or
  without items. The viewer says what the correction was, can draw the
  original gaze beside the corrected, and outlines the fixation screen
  while it is in view. A fixation screen whose showing is not saved on
  this computer is named in the summary.
- **Blinks.** The glasses' own blink list is read: the viewer says
  **Blink** while one is going on and marks them on the timeline; a
  tracked recording gets `blinks.csv` and a `blink id` on every gaze
  sample taken during a blink.
- **Eyes.** In the viewer, tick boxes show the eye cameras' picture for
  the moment on show, outlines of the pupils and lids drawn on it from
  the glasses' data (to see whether the data line up with the video),
  and two discs the size of the pupils.
- **Inbox and Recordings.** Drop the phone's folders in `Inbox` and
  click **Scan inbox**: each recording is moved into its own tidy folder
  in `Recordings` (phone files in `neon`, this program's files beside
  them) and listed. Nothing is brought in twice or overwritten.
- **Timestamps that match Pupil's.** Every csv carries `recording id`
  and `timestamp [ns]` (start and end for fixations and looks): the
  recording's own values under Pupil's own column names, so the files
  join to Pupil's own exports without converting.
- Reads a Neon recording as it comes off the phone; nothing is uploaded.
- Apps for Mac (Apple Silicon and Intel) and Windows.
