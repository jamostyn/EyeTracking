# Gaze Items

Says which item a person wearing Pupil Labs Neon glasses was looking at,
and when. The program finds everyday objects in the glasses' video itself
(laptops, phones, keyboards, cups, books and about 75 other kinds),
follows each one through the whole video as the head moves, matches the
gaze against them, and writes a list of looks: item, start, end. Things
it has no name for can be added by drawing a box round them once.

It has a second mode for a **screen that shows markers**: it finds the
screen in the video by its markers and gives every gaze sample a position
on the screen, in the screen's own pixels (see "Screen mode").

It runs on this computer only. It needs no Pupil Cloud account and no
Neon Player export: it reads the recording folder as it comes off the
phone.

## Getting the app

No Python needed. On https://github.com/jamostyn/EyeTracking/releases
take the newest version's zip for your computer:

| Computer | File |
|---|---|
| Mac with an Apple chip (2020 on) | `GazeItems-…-mac-apple-silicon.zip` |
| Windows | `GazeItems-…-windows.zip` |

(The repository is public: anyone can open that page. There is no app for Macs with an Intel chip; they can run it from the source, below.)

**Mac.** Open the zip; drag `Gaze Items` to Applications; open it. The
app is not signed with an Apple developer account, so the first time the
Mac says it cannot be verified. Press Done, then System Settings →
Privacy & Security → scroll down → **Open Anyway**. Once only.

**Windows.** Right-click the zip → Extract All. In the `Gaze Items`
folder open `Gaze Items.exe` (keep it in its folder; it needs the files
beside it). Windows may say it "protected your PC": **More info → Run
anyway**. Once only.

Then go on at "Adding a new recording". The rest of this page reads the
same for the app, except the command-line parts, which are for running
from the source. How a version is shipped: [docs/RELEASING.md](docs/RELEASING.md).

## Adding a new recording

A recording has to get from the glasses' phone to this computer once.
Nothing is uploaded anywhere.

On the phone (Neon Companion app):

1. Open the recordings list.
2. Tap the recording, then the three dots beside it, then **Export**.
   (For several at once: select them and tap the download symbol at the
   bottom.) Confirm with **Yes**. The app puts a folder named after the
   recording's date and time, such as `2026-12-02-13-13-01`, in the
   phone's `Documents/Neon Export`.

From the phone to the Mac:

3. Plug the phone into the Mac with its USB cable. On the phone, pull
   down the notification shade, tap the "USB charging this device"
   notice, and choose **File transfer**.
4. A Mac cannot browse an Android phone by itself. Open **Android File
   Transfer** or **OpenMTP** on the Mac (whichever you used before) and
   go to `Documents/Neon Export`.
5. Drag the whole recording folder into the **`Inbox`** folder:
   `Inbox` in the data folder (below; with the downloaded app:
   `Documents/Gaze Items/Inbox`). Copy the folder as it is; do not
   rename or open the files inside. Several folders, or a folder of
   folders, can be dropped at once. **Scan inbox** makes the folder the
   first time it is clicked.

Then process it:

6. Double-click **Gaze Items.command** and click **Scan inbox**. Every
   recording in the Inbox is moved into `Recordings` and the list of
   recordings opens with the new ones selected. Select one and click
   **Open** (or double-click it). **Recordings…** opens the same list
   at any time.
7. Click **Find items** to have everyday objects found for you (or
   mark them yourself, see "Using it"), then **Track**: it follows the
   items listed and matches the gaze. Track finds nothing by itself:
   with no item listed the run has the gaze only, which is quick. How
   long depends on the computer and on how many angles are
   marked ("Reference angles"): on a ten-core Mac, with two items
   marked once each, the following went at 60 to 74 frames of a
   30-a-second video each second, so about half the video's length.
   When it
   finishes, **View results** opens the viewer.

The phone steps are as Pupil Labs' documentation describes them (read
2 Dec 2026); the app's wording may differ slightly by version.

### The Inbox and Recordings folders

```
Inbox/                 drop the phone's folders here, under any name
Recordings/
    2026-12-02_13-47-31_Sam_dd0c658f/     start, wearer, start of the id
        neon/              the phone's folder, exactly as dropped
        recording.json     a card: id, wearer, start, length, what the
                           dropped folder was called, when it came in
        items.json, gaze_items_output/, ...   what this program adds
        not_here.json, run_history.json       (see "An item that is not
                                              there" and "History")
        stepwise.json      the step being worked on ("Step by step")
        tracking_instances/    later tracking instances, one folder
                               each (see "Tracking instances")
```

- **Scan inbox moves, it does not copy**, so a recording is on the disk
  once. The start time in the folder's name is this computer's clock
  time; the wearer and id are the phone's.
- **The program never writes inside `neon`.** Everything it makes
  (items, results, the gaze correction) goes beside it. If a dropped
  folder already held such files from earlier work, they are lifted out
  beside `neon`, so the work comes along.
- **Nothing is brought in twice or overwritten.** A recording whose id
  is already in `Recordings`, a folder changed in the last ten seconds
  (it may still be copying), and a folder without the scene video's
  timestamps or the gaze files are left in the Inbox, and the list says
  which and why.
- **A recording can still live anywhere.** **Open recording…** opens any
  recording folder, in this layout or as it comes off the phone. A
  plain phone folder put in `Recordings` by hand is listed and opens
  too; to convert it, move it to the Inbox and scan.
- Both folders are kept out of version control.
- **Where the data folder is.** Everything the program makes for a person
  (`Inbox`, `Recordings`, `saved_items`, `fixation_runs`, `settings.json`,
  the log, the speed log) lives in one data folder. Run from the source,
  it is the project folder unless another is chosen, by the first line of
  a file named `data_folder.local.txt` in the project folder, or by the
  environment variable `GAZE_ITEMS_DATA` (which wins). Chosen, it holds
  all of those, for the source and for a built app alike. A built app
  with none chosen keeps them in the usual places (see "Getting the
  app"). The tests always use a throwaway folder.

## Using it

1. Double-click **Gaze Items.command**. A Terminal window opens for a
   moment and closes by itself once the app has started. (If the app
   cannot start, that window stays and says why.) The app reopens on the
   recording, the frame and the mode it was closed on; **Open
   recording…** starts in the folder the last recording was in.
2. **Recordings…** and pick the recording from the list, or **Open
   recording…** and pick its folder wherever it is (a folder in
   `Recordings`, or one as exported from the Neon Companion app, e.g.
   `2026-12-02-13-13-01`).
3. **Track**. It follows the items listed and says what the gaze was
   on. With no item listed (none marked, no saved item chosen) it finds
   none by itself: the run then has the gaze (corrected, if the video
   shows a fixation screen), the blinks and the check sheet, and the
   status line and the summary say there were no items. Nothing is
   looked for in the video then, so it is quick: under a second for a
   95-second recording, measured (the first Track of a recording also
   looks through it for a fixation screen, once). While
   it runs, the line beside the bar says how far it has got and roughly how
   long is left ("Tracking…  42%  about 3 min left"; the time is worked
   out from how fast this run has gone so far, and is not shown for the
   first few seconds). When it finishes a summary opens, and **Open
   results folder** shows the files. Nothing is saved until a run
   finishes: closing the app part-way loses that run. For a long video,
   see "Step by step" below.

   A run takes most of the computer's processor. Two things keep the
   computer usable meanwhile:
   - **Every run is at low priority.** Other programs are served first
     and the run takes what is left, so nothing is lost when the
     computer is otherwise idle. It gives way, not completely: see
     "Checked, and not". (On Windows the whole app is lowered for the
     length of the run, its window too.)
   - **"While tracking, use"**, a box at the top right (in the row
     with Tracking instance), says how much a run may take: **all
     cores** (quickest), **half the cores** or **one core**. The results
     are the same whichever is chosen, only the time differs. The choice
     is remembered, and holds for Find items and Batch too. A run
     already going keeps the choice it started with.

   **"Search"**, beside it, says which frames Track looks for the items
   in: **every frame** (as always), **every 2nd frame** or **every 3rd
   frame**. The frames between use the outlines of the last frame
   searched, so an outline can be one or two frames (33 or 67 ms) old;
   finding the items is most of a run, and it is done for half or a
   third of the frames. What it costs was tried on real recordings (see
   "Checked, and not"): with a few large items, next to nothing; with
   many small items close together, about one gaze sample in five got
   another answer, mostly the item next door, so search every frame for
   those. The summary of a run that searched fewer frames says so. The
   choice is remembered and holds for Batch and Step by step; screen
   mode always uses every frame.
4. **View results** opens the viewer (below). It works for any recording
   that has been tracked, today or earlier: open the recording and the
   button is live.

**Find items** looks through the video for everyday objects itself
(about half a minute for a two-minute video). The list on the right then
shows what was found; click an entry to see the frame it was found on,
with its box.

- **Remove selected** drops an entry you do not want (the detector also
  finds things that are not interesting, and now and then names something
  that is not there).
- **Rename selected…** fixes a wrong name: the detector calls a tablet a
  "laptop" and may call a wallet a "cell phone". Giving two entries the
  SAME name makes them one item, which is how to join two entries that
  are really one thing.
- **Partial on/off (selected)** marks the selected entry as showing
  only part of its item (see "At the edge of the picture").
- The list is in the order of the frames, whichever order the entries
  were made in. An item's first entry is still the one made first; the
  others say "angle".
- **To add something it did not find, or to outline something more
  exactly**, move the slider to a frame that shows the thing fully and
  uncovered, then **click round its edge, dot by dot**. A line joins the
  dots as you go. **Click the first dot again** (it gets a ring round it
  once there are three dots) and the shape closes and asks what it is
  (see "Naming a shape" below).
  - Right-click takes back the last dot. Escape abandons the shape.
  - Dragging, instead of clicking, makes a plain box. A box is not the
    end of it: right-click one of its edges to add a corner there, and
    drag the corners.
  - A line just above the picture says all this in short, and while a
    shape is under way it says how many dots are down and what comes
    next.
  - A shape belongs to the frame it was drawn on: moving the slider
    part-way through abandons it.
  - A thing that looks different from another side can be outlined again
    on a second frame under the same name.
  - To replace a found item's box with a drawn shape: remove the entry,
    then draw the shape and give it the same name.

The items are saved in `items.json` inside the recording folder. Track
uses that file if it exists; delete it (or use Find items) to have the
items found afresh.

### If it is slow: the speed log

Tick **Speed log** (top right) before a run and the app keeps a small
text file of what the run did with the computer: `speed_log_<date>_
<time>.txt` in the **Speed logs** folder beside Inbox and Recordings
(in `Documents/Gaze Items`). The summary at the end of the run gives the
file's full name. Send that file to whoever looks after the app.

It holds the computer (system, cores, memory), the app's version, what
kind of job it was and the cores it was allowed, the video's size and
length, how many items and views, and then a line every five seconds:
the stage, the frames done and how many a second, how many cores this
app kept busy, how busy the whole computer was (every program
together), and the most memory the app has held. It ends with the
seconds each stage took and the seconds of each kind of work (reading
the video, finding features, fitting the views). It holds **no file
names, folder names or item names**.

How it is read: the app's cores against the whole computer's busy share
shows whether other programs had the processor; few cores busy on an
idle computer means it was waiting, on the disk or the video; the kinds
of work show whether the cost was the frames or the number of views.

The lines are written as they come, so a run that hangs or is closed
still leaves its log. The box is not remembered: it is off each time the
app opens. Keeping a log does not change the results.

### Step by step: a long video a minute at a time

A long video takes a long time to track, and a mistake in the items
shows only at the end. Above the Track button, **Track: Whole video /
Step by step** chooses how Track goes. Step by step, the video is cut
into steps of a minute (a last piece under 15 seconds joins the step
before it), and the row shows which one is being worked on: "Step 2 of
7 (1:00 to 2:00)".

1. Mark the items and the angles you already know you want.
2. **Track this step** follows only that step's frames. When it is done
   the viewer opens at the step's first frame.
3. Look through the step. Correct what is wrong (drag an outline, draw
   a missed item, mark one "not here", or add an angle in the main
   window), then **Track again**: the same step is tracked afresh.
4. When the step is right, **Step ▶** goes to the next (and **◀ Step**
   back), and the main window's picture goes to its first frame.
5. When enough steps have been right to trust the items, **Done: track
   the whole video** goes back to Whole video and tracks all of it.
   There is no need to go through every step first.

- **The results folder always covers the whole video as far as it has
  been tracked.** A step's run writes that step's frames afresh and
  keeps every other frame as the last run left it; a frame never
  tracked has nothing found in it. So the totals in the viewer and in
  `summary.txt` are low until the whole video is tracked, and the
  summary says which frames the run tracked.
- **An angle added for a later step can change what an earlier step
  would find.** The earlier steps are not tracked again until the whole
  video is. That last run is the one to keep.
- **A step's run is not added to the History** (its numbers are of a
  part), **writes no annotated video**, and takes its check sheet from
  the step's own frames.
- **A stopped run loses one step at most**, since each step's run saves
  when it finishes.
- The choice and the step are remembered for each tracking instance, in
  `stepwise.json` beside `items.json`. Objects mode only.

### Tracking instances: several goes at one recording

A recording can be tracked more than once, each go kept apart. Under
the recording's name (Objects mode):

- **Tracking instance** (a drop-down): the instance being worked on.
  Everything in the window — the item list, the angles, Saved items,
  Track, View results, Open results folder — is that instance's. Pick
  another and the window shows that one's instead.
- **New tracking instance…** asks for a name (it suggests "Tracking 2",
  "Tracking 3", …) and starts an empty one: no items, no angles, no
  saved items chosen, no results. The instance you were on is left
  exactly as it was; pick it in the drop-down to go back.

Each instance has its own items and angles, its own choice of saved
items, and its own results. All instances share the recording, the gaze
correction from the fixation screen, and screen mode (which has one set
of results; the drop-down is greyed out there, and while a run is going
on). Undo does not reach back into another instance. Changing instance
closes an open results viewer, whose title names the instance it shows.

The window reopens on the instance last worked on. The first instance,
"Tracking 1", is the recording as it was before there were instances:
its files stay where they were (`items.json` and `gaze_items_output`
in the recording folder). Later ones are in
`tracking_instances/<name>/` there, each with its own `items.json` and
`gaze_items_output`. A name is a folder's name, so letters, digits,
spaces, `-` and `_` only. There is no button to rename or delete an
instance: to delete one, remove its folder.

### Naming a shape

Whenever a shape is finished, in the main window or in the results
viewer, a small box comes up by the mouse:

- **a button for every item there already is** (each item once, in the
  order of the list). One click names the shape after that item: in the
  main window that makes it one more angle of the item;
- under them **a field and a "New item" button** for a name not used
  yet. Type the name and press the button or Return.

Typing a name an item already has is the same as pressing its button.
Closing the box, or Esc, gives the shape up. The buttons are the items
in this recording's list (in the viewer: the run's items and any drawn
since); items saved for other recordings ("Saved items") that are not
among them are not offered.

## Reference angles

An item is learned from the frame it was found or marked on. Seen from
well round to one side it no longer looks the same, and tracking loses
it. Give the tracker more angles to work from:

1. With the items listed, move the slider to a frame that shows them
   from another side.
2. Click **Add this angle**. Every item that can be found in that frame
   is learned from that side too, and appears in the list again with
   that frame's number. A message says which items were added and which
   were not found there.
3. Repeat on as many frames as you like. Each new angle also lets the
   next one reach further round, so work outwards: a frame a little to
   the side first, then one further.

Tracking then tries every angle of every item on every frame and uses
the one that fits best. So every angle costs time on every frame:
measured on one real recording, on one core of a busy machine, 150
frames went at 8.4 frames a second with 3 views, 6.3 with 11 and 3.8
with 39 (about 4 ms a frame for each extra view). (Those figures are
from before tracking began to use several cores for each frame's
features; that part is now two to three times as fast, the part each
view adds is as it was.) The time for a run is
the video's length times that, so both count: a longer video and more
angles each make it slower. Removing angles that add nothing (the
History shows which runs gained) and not writing the annotated video
are the two ways to save time that cost no accuracy.

**Where to look for a new angle: suggested frames.** The glasses record
how the head is turned, about 100 times a second. Where the head has
turned at least 10 degrees away from every earlier suggestion and then
kept still for a fifth of a second, that frame is SUGGESTED: a short
violet tick on the top half of the strip. **◀ Suggested** and
**Suggested ▶** step through them; a click on a tick goes to it. A
suggestion goes away once a frame where the head pointed within 10
degrees of it holds a view, so what is left is what the angles do not
cover yet. They are places to look, not angles: the frame may show
nothing new, and it is still you who presses **Add this angle**. What
the movement data cannot see is the wearer walking round a thing with
the head held the same way, or the thing itself being moved. A
recording without the glasses' movement file has no suggestions.

**Seeing where the angles are, and getting to them.** Under the slider
is a strip the length of the video with a tick on every frame that
holds something: yellow where an item was first found or marked, teal
where there are only angles. The white line is the frame on show, and
beside the strip it says how many such frames there are.

- Click a tick to go to that frame. **◀ Angle** and **Angle ▶** step to
  the previous and next one.
- Clicking an entry in the list also goes to its frame. The entries on
  the frame on show are tinted, and angle entries say "angle".
- On the frame, an item's first outline is drawn yellow and an angle's
  teal, each with a small handle on every corner.

**Changing an angle.** Go to its frame, then:

- **adjust it**: drag a corner handle to where it should be. The change
  is saved when you let go. (This works on any outline, not only
  angles.)
- **delete it**: **Remove this angle** takes back every angle on the
  frame; or select one entry and **Remove selected**.

- **Check the outlines** on a frame after adding it. Each was put there
  by carrying the item's shape over from an angle already known; if one
  does not sit on its item, remove that entry and outline the item by
  hand on that frame under the same name.
- An item **not found** in the frame but plainly in the picture looks too
  different from there: outline it by hand on that frame under the same
  name, or first add an angle part of the way round.
- **Remove this angle** never removes an item's first entry, which is
  the item itself. **Remove selected** removes one entry, whichever it
  is.
- More angles make tracking a little slower (each is one more thing to
  try per frame).

## Saved items: the same thing in several videos

An item marked in one recording is known only there. To look for it in
other recordings, save it:

1. In the recording that shows it, select it in the list and press
   **Save to library…**. Every angle of that item goes into the library,
   under the name you give.
2. To **combine angles from two videos**: open the second video, mark
   the item there (and add angles as usual), select it, press Save to
   library… and give it the *same name* as before. The saved item now
   holds the angles from both. Saving again from a frame already saved
   updates that angle rather than doubling it.
3. In a new video press **Saved items…** and tick the ones to look for.
   Then Track. They are followed beside whatever is listed for that
   video; if the video has an item of the same name, the two are one
   item, known from both.

With saved items ticked and nothing else listed, Track looks only for
them: it does not go finding everyday objects by itself (press Find
items if you want those too).

A saved item found poorly in a new video is helped by an angle from
that video: go to a frame that shows it and press Add this angle (it
looks for the saved items too), or correct its outline in the results.

The library is a folder on this computer (`saved_items` beside the
program when run from the source; in the app's data folder for the
downloaded app). Each saved item is a folder holding the whole frame of
every angle and its outline. **Delete** in the Saved items box removes
one for good. Which saved items a recording looks for is kept in that
recording's folder (`saved_items.json`).

What to expect: an item is recognised by its surface detail, so it is
found in another video when it looks much the same there — same side,
similar light, not much smaller. Not tried on two real videos yet.

## Batch: several recordings in one go

Track has three ways of going: **Whole video**, **Step by step** (both
above the Track button, for the recording that is open) and **Batch…**
beside them, for several recordings at once.

1. Save the items to look for (see "Saved items" above). A batch looks
   for saved items only.
2. **Batch…** lists every recording in `Recordings` on the left and
   every saved item on the right. Click to choose; Ctrl/Cmd-click or
   Shift-click chooses several. Tick **Also write the annotated
   videos** if you want them (slower). **Run**.
3. The recordings are tracked one after another. The line beside the
   bar says which is going ("Batch: recording 2 of 5…  42%  about 3
   min left"; the time left is for that recording). When all are done
   a report lists, per recording, how much of the video each item was
   in view and how many looks it got, or why it was not tracked.
4. Open any of them from **Recordings…** and use **View results** as
   usual.

- **Each recording is tracked in a tracking instance of its own called
  "Batch"**, made the first time and reused after. Items, angles and
  results you made on that recording by hand (in "Tracking 1" or any
  other instance) are not touched; pick them under **Tracking
  instance** to go back.
- **A change made in one recording stays in that recording.** An
  outline corrected in the viewer, or an angle added, goes into that
  recording's Batch instance and is used the next time that recording
  is tracked (by Track, or by another batch). No other recording sees
  it. To give every recording an angle, save it to the library.
- **A batch sets which saved items each chosen recording's Batch
  instance looks for** to the ones chosen in the box, replacing an
  earlier batch's choice there.
- **One recording failing does not stop the rest.** Its reason is in
  the report.
- Nothing is saved for a recording until its run finishes, so stopping
  the app part-way loses the recording being tracked, not the ones
  already done.

## The viewer

- **The picture**: the video with every item outlined and the gaze drawn
  as a red circle. The item being looked at is thick and yellow.
- **Looking at**: the item under the gaze in the frame on show, or
  "nothing marked". **Blink** shows beside it, in red, while a blink is
  going on (see "Blinks" below).
- **Play / Pause**, speed (quarter to double), and a slider to move
  through the video. **◀ Frame** and **Frame ▶**, either side of Play,
  go one frame back or on, and so do the Left and Right arrow keys;
  playing stops when one is used.
- **The timeline** under the picture: one row per item, a coloured bar
  wherever it was looked at, and a white line for now. When the
  recording lists blinks, a last row, "blinks", has a mark for each.
  Click or drag on the timeline to go to that moment.
- **Looks**: every look in order with its start, end and length. The one
  going on is highlighted as the video plays; click any look to go to
  it. **◀ Look** and **Look ▶** step from look to look.
- **Items**: for each item, the share of the video it was in view, the
  total time it was looked at, the number of looks, the first look, and
  **Now**: whether it is in the picture in the frame on show, and how it
  was found (or "not found").
- **Eyes**, **Eye overlay**, **Pupil size** (tick boxes, top right):
  see "The eyes" below.
- **Pupil Cloud** (a row under the menu, only when the recording has a
  `pupil_cloud` folder): see "Beside Pupil Cloud" below.
- **Gaze correction** (a row under the menu, only when the run's gaze
  was corrected from a fixation screen, or the video was seen to show
  one): what the correction was, **Original gaze**, and the fixation
  screen outlined while it is in the picture. See "Fixation screen"
  below.

### Copying tables and text

Every table in the app (the viewer's Looks and Items, Recordings, Batch,
History) can be copied. Right-click a table for **Copy row** (the row
under the pointer) or **Copy whole table** (with its headings); Cmd+C on
a Mac, Ctrl+C on Windows, copies the selected rows, or the whole table
when none is selected. A copied table pastes as a table: into Word,
Pages or Google Docs as a table with borders, into Excel or Google
Sheets as cells, and into an email as a table.

Text boxes that cannot be typed in (the run's summary, the help text,
History's views, the Pupil Cloud comparison) can be selected and copied
too: click in one and use Cmd+C / Ctrl+C or Cmd+A / Ctrl+A, or right-click
for **Copy** and **Select all**.

### The eyes

Three tick boxes at the top right of the viewer put a panel above the
lists, for the moment the video is on:

- **Eyes**: the eye cameras' picture nearest that moment, the left eye
  on the left.
- **Eye overlay** (only while Eyes is ticked): drawn on that picture
  from the glasses' own numbers, a green outline of each pupil and each
  eye's upper (blue) and lower (pink) lid. Nothing is fitted to the
  picture, so the outlines sit on the pupil and lids only if the data
  line up with the video. That is what the overlay is for.
- **Pupil size**: no video. Two discs the size of the pupils (14 pixels
  to the millimetre), left eye on the left, with the diameter in
  millimetres under each. It works with Eyes off.

A box is greyed out when the recording lacks what it needs: the eye
video (`Neon Sensor Module v1 ps1.mp4`), the eye-state file
(`eye_state ps1.raw`; pupil size, eyeball position, eyelids), or the
camera calibration. When the moment has no eye picture or sample within
a twentieth of a second, the panel is dark and the discs say "no data".
The eye files do not start and stop with the scene video: on the real
recording checked they begin 0.7 s after its first frame, so the first
frames have no eye picture.

How the overlay is placed, and how far to trust it: Pupil Labs give the
eyeball's centre and the direction the eye points, in millimetres from
the scene camera, but do not publish how to draw them on the eye video.
This program's way was worked out on five real recordings (see
"Checked, and not"): the pupil is taken to sit 12 mm from the eyeball's
centre along that direction, and a lid is drawn as an arc at the lid's
angle on a ball of the same size. Both are this program's estimates,
not Pupil's. The 12 mm is the distance at which the drawn pupil MOVES
as the real one does when the eye turns; it was not chosen to make the
outline sit on the pupil.

**A steady sideways miss means the data, and most likely the eye
distance set on the phone.** On those five recordings the drawn pupil
follows the real one's movement to about 1.6 pixels, but sits about 3
pixels (0.5 mm) to one side of it in the left eye and about 10 pixels
(1.7 mm) in the right, the same in every recording, both towards the
nose. In all five the glasses' data put the two eyeballs 63.0 mm
apart, and each recording's `info.json` says `"wearer_ied": 63.0`:
that is the eye distance the Companion app assumes when the wearer's
profile gives none. Eyes further apart than 63 mm would be drawn too
near the nose, as these are. Pupil's documentation says the wearer's
eye distance, entered in the wearer profile before recording, improves
the eye positions and the pupil sizes in millimetres. So: measure it,
enter it in the Companion app, and the overlay on the next recording
shows whether that was the cause. This is not yet tried.

An outline that lags, jumps, or sits on the wrong eye is a different
fault, and also the data's.

### Blinks

The blinks are the glasses' own: the Companion app works them out from
how far the eyelids are open and writes them with the recording
(`blinks ps1.raw`). This program does not detect blinks itself; it
reads that list and

- shows **Blink** in the viewer while one is going on, and a mark per
  blink on the timeline's last row;
- writes `blinks.csv` in the results folder when the recording is
  tracked: one row per blink, with Pupil's own column names
  (`recording id`, `blink id`, `start timestamp [ns]`,
  `end timestamp [ns]`, `duration [ms]`) and the start and end in
  seconds;
- gives every gaze sample taken during a blink that blink's number, in
  a `blink id` column of `gaze_items.csv` (or `screen_gaze.csv`), empty
  outside blinks. The gaze during a blink is not to be trusted; this
  column is how to set those samples aside. The "gaze position at
  every timestamp" export carries it too;
- says how many there were, and how many a minute, in `summary.txt`.

A recording without a blink list (an older app, or eye state switched
off on the phone) gets no `blinks.csv` and no `blink id` column, and
`summary.txt` says so: "no list" is not "no blinks". Results tracked
before this was added have neither until Track is run again; the
viewer's Blink and timeline row work at once, since they read the
recording itself.

Looks and fixations are worked out as before; blinks are not taken out
of them.

Results go in `gaze_items_output` inside the recording folder (a later
tracking instance's go in that instance's own folder there):

| File | What it holds |
|---|---|
| `looks.csv` | One row per look: `recording id`, `start timestamp [ns]`, `end timestamp [ns]`, `item`, `start_s`, `end_s`, `duration_s`, `samples`, and `found_by` (how the item was mostly found during the look). This is the "they looked at this, from here to here" list. |
| `summary.txt` | Per item: the share of the video it was in view, total time looked at, number of looks, when it was first looked at. |
| `gaze_items.csv` | One row per gaze sample (200 a second): `recording id`, `timestamp [ns]`, time, video frame, gaze position, the item it was on (empty for none), and `blink id` (the blink it was taken in, empty outside blinks; only when the recording lists blinks). |
| `blinks.csv` | One row per blink, as the glasses found them: `recording id`, `blink id`, `start timestamp [ns]`, `end timestamp [ns]`, `duration [ms]`, `start_s`, `end_s`. Not written when the recording has no blink list. |
| `item_positions.csv` | One row per item per frame: `recording id`, the frame's `timestamp [ns]`, found or not, how, how much of it is inside the picture, and its outline in that frame as `x,y x,y …` (video pixels, in order round the shape). |
| `check_sheet.jpg` | Twelve frames with the outlines and the gaze drawn on. **Look at this first**: if the outlines are not on the items, the numbers mean nothing. |
| `annotated.mp4` | The whole video drawn the same way (if the box is ticked). |

Times are seconds from the first frame of the video.

In the pictures: green outline = found by the item's own appearance;
orange = found by its surroundings; magenta = carried from the frame
before; thick yellow = the item being looked at; red circle = the gaze.

### Adding and removing corners; Undo and Redo

In both the main window and the results viewer (paused):

- **Right-click an outline's edge** to add a corner at that place,
  between the two corners either end of that edge. Hovering shows a
  white ring where it would go.
- **Right-click a corner** to remove it (a red ring shows which). A
  shape keeps at least three corners.
- While a shape is being clicked out, right-click still takes back the
  last dot.
- In the results viewer, a right-click anywhere else brings up **New
  item…** (see "Drawing a new item in the results").

**Undo** and **Redo** (buttons, or Ctrl/Cmd+Z and Ctrl/Cmd+Shift+Z) step
through the last 10 changes. In the main window a change is anything
that alters the items: adding, removing or renaming one, moving a
corner, adding or removing a corner, adding or removing an angle,
Find items. In the viewer it is a correction. Undoing does not throw
away what was undone, however far back you go: Redo is cleared only when
you make a different change from there. Each window keeps its own
history, which starts afresh when a recording is opened.

### Back and Forward

Top left of the main window and of the results viewer: **Back** and
**Forward** (Cmd+[ and Cmd+] on a Mac, Alt+Left and Alt+Right on
Windows). They retrace where you were, like a browser, and change
nothing: no correction, item or result is touched, and they are not Undo
and Redo. Each window has its own pair. The open
recording's name is on a line of its own, under the top bar.

- Main window: a step is opening a recording, changing the mode, a
  click on the reference strip, the next or previous suggested or
  reference frame, and picking an item in the list. Sliding the frame is
  not a step: Back returns to the frame you had slid to. Going back to
  another recording opens it as when opened by hand (nothing is
  tracked); recordings no longer there are skipped. Both buttons are
  grey while a run goes.
- Results viewer: a step is a jump to a look or to a stretch to check,
  and a click on the timeline. Frame steps, playing and dragging are not.

### Correcting an outline in the results

Where the run has put an item plainly wrong in some frame, fix it there:
pause on that frame (a press on the picture pauses too). Every outline
has a handle on each corner. **Drag a handle** to move that corner, or
**drag the inside** of an outline to move it whole. Letting go saves the
corrected outline as one more angle of that item on that frame, in the
recording's `items.json` — the same thing "Add this angle" makes in the
main window, where it then shows on the strip and can be adjusted or
removed. Handles on a corrected outline are teal. **Undo this frame's
corrections** takes them back.

The looks and totals on show do not change: they were worked out from
the outlines as they were. **Track again** closes the viewer and runs
the tracking with the corrections, after which the item is known from
those frames too.

An item the run did not find in a frame has no outline to drag: draw
it there (next section) and give it the item's name. A wrong outline on
something else is corrected by moving it onto the item, if the item is
in the picture; if it is not in the picture at all, say so (see "An
item that is not there").

### Outlines to check

The viewer points out outlines that are probably wrong, so the frames
that need a look can be gone to instead of hunted for. An outline is
pointed out when its **shape** is like none of its item's logged
angles. Every outline a run draws is one of those angles carried into
the frame, so it should be that shape moved, turned, resized and a
little bent; one with a corner shot off, or folded up, is not.

- The outline has **amber corner handles**, its stretch of frames has a
  thin amber line over the item's row on the timeline, and a note at
  the top says which item ("Check: laptop (shape unlike its angles)").
  Away from such a frame the note counts the stretches there are.
- **◀ Check** and **Check ▶** go to the worst frame of the previous or
  next stretch.
- **After a correction** that frame is no longer pointed out, and every
  other outline of the item with the same wrong shape turns **grey**:
  "probably fixed". The correction is a new angle, which the next Track
  will know, so those frames likely come right by themselves. The Check
  buttons skip them. It is a guess: look again after Track again.
- A frame marked "not here" is not pointed out.

These are hints only: nothing in the results is changed by them. What
they cannot do: an outline of the right shape in the **wrong place** is
not caught; an outline partly off the picture, or with a side along its
edge, is not judged (the edge has cut its shape); a real angle that
looks unlike every logged one is pointed out until it is logged; and a
WRONG outline that has itself been saved as an angle makes every
outline like it pass, so a mistake corrected only partway spreads
unseen (this happened: see "Covered items" in docs/ROADMAP.md).

How unlike is measured: both outlines are centred and brought to one
size, one is turned onto the other as well as it will go, and what is
left is the typical distance between matching corners, as a share of
the shape's own size. 0 is the same shape; 0.2 or more is pointed out
(`review.FLAG_MISFIT`); within 0.1 of a corrected mistake is "probably
fixed" (`review.SAME_MISFIT`).

### Drawing a new item in the results

**Right-click the picture** anywhere that is not on an outline's edge
or corner (the bare picture, or the inside of an outline): a small menu
offers **New item…**. Choose it, then draw on the frame on show as in
the main window:

- **Click round the thing's edge**, dot by dot, and click the first dot
  (ringed once there are three) to close the shape; or
- **drag a box** round it.

The name box comes up (see "Naming a shape"), offering the run's items
and any drawn since, and the shape is saved in the recording's
`items.json` on that frame, like a correction:

- **a new name** makes a new item. It is drawn in teal on that frame
  only; the next Track looks for it through the whole video;
- **the name of an item the run did not find in that frame** gives that
  item one more angle there;
- **the name of an item the run did find in that frame** replaces its
  outline there.

While drawing, a line under the top bar says so; a press on another
outline puts a dot down rather than taking hold of it. Right-click takes
the last dot back, and with no dot down stops the drawing; Esc stops it
too, and so does moving to another frame or pressing Play. A box or
shape under 12 video pixels across is taken for a slip and not kept;
closing the name box without a name gives the shape up. Undo, Redo and
"Undo this frame's corrections" treat a drawn item like any correction,
and it can be dragged and its corners edited afterwards.

As with corrections, the looks, totals and timeline on show do not
change, and a new item is not in them, until **Track again**.

### An item that is not there

Sometimes the run outlines an item where there is none: on something
that looks like it, or where it used to be. **Right-click inside that
outline** (paused). Under "New item…" the menu offers, for that item:

- **is not here: this frame**;
- **is not here: frames A to B**, the unbroken run of frames round this
  one in which it has an outline, which is usually how long a wrong
  find lasts;
- **is not here: the whole video**.

The outline goes from the picture at once, and any correction of it in
those frames with it. The stretches are saved in `not_here.json` beside
`items.json`; the next Track gives the item no outline in those frames,
counts no look at it there, does not carry it on from them, and lists
them in the summary. As with corrections, the looks on show do not
change until **Track again**.

To take one back: Undo, or go to a frame inside the stretch and
right-click the picture, where the menu now offers **Bring … back**.
Drawing the item on a frame inside a stretch (New item…, with its name)
brings it back for that frame alone. Renaming an item in the main
window renames its stretches.

This says where an item is NOT; it does not teach the tracker what the
wrong thing was. After more angles are added, the same wrong find can
come back on other frames and need marking again.

### At the edge of the picture: partial views

Nothing can be put outside the picture. A corner being dragged stops at
the edge; a whole outline being moved stops when its first corner gets
there; a box or shape drawn past the edge ends at it. Where the run
finds an item that runs off the picture, its outline is cut along the
edge and lies flat against it, so every corner can be reached. An item
wholly outside the picture is "not found". Results and items files made
before this are cut the same way when they are opened.

An outline cut like that shows only PART of its item. Kept as a view,
it must not be taken for the whole thing, or the item would get that
half-outline everywhere. So a view can be **partial**:

- a partial view is used only where none of the item's whole views is
  recognised (each way of finding tries the whole views first);
- a new view with a side lying along the picture's edge starts as
  partial: a shape drawn to the edge, or a correction, in the viewer, of
  an outline that lies along it;
- **Partial on/off (selected)** in the main window sets it by hand, for
  the entry selected in the list, which then reads "(partial, frame N)".
  Use it too for an item half hidden behind something.

Before, Track refused to run when a view had most of its outline off
the picture. It now cuts the view to the picture, marks it partial and
runs. (A view WHOLLY outside the picture is still refused: remove it.)

### Beside Pupil Cloud

If you also ran the recording through Pupil Cloud, its answers can be
shown beside this program's.

1. In the recording's folder, make a folder called `pupil_cloud`.
2. Put the csv files Pupil Cloud gave you in it, under any names, in
   sub-folders or not. They are told apart by their columns:
   - **`gaze.csv`** (from any download): where Pupil Cloud puts the
     gaze in the scene video.
   - **`aoi_fixations.csv`** (from a Reference Image Mapper or Marker
     Mapper download with areas of interest drawn): which fixations
     landed on which area.
   - **`fixations.csv`**, if you have it: when each fixation was. Not
     needed when the recording holds the glasses' own fixations.
3. Open the results. A row "Pupil Cloud:" is under the menu.

A file may hold many recordings: only this recording's rows are used
(by the file's "recording id"). When a file has none, the row says so
("gaze.csv has nothing for this recording") and that box goes grey.

- **Gaze**: Pupil Cloud's gaze is drawn as a blue ring beside this
  program's red one. (On the one recording tried, Pupil Cloud's gaze
  is the glasses' own, sample for sample, so the ring sits on the red
  one: see "Checked, and not". Pupil Labs' page on the recording
  format (read 8 Dec 2026) says Pupil Cloud adds gaze "whenever" it was
  not worked out on the phone as it recorded; a recording like that,
  where the ring would show something new, was not tried.)
- **Areas**: the row says which of Pupil Cloud's areas the eye is
  resting on in the frame on show ("Pupil Cloud: on Laptop (= laptop)"),
  and the timeline gets a thin blue line under an item's row wherever
  Pupil Cloud has a fixation on the area paired with that item.
- **Pair areas…**: which of Pupil Cloud's areas is which item. To
  begin with, the ones with the same name are paired (capitals aside).
  An area can be set to "(no item)". Kept in
  `pupil_cloud/aoi_pairs.json`.
- **Compare…**: every fixation of this run beside Pupil Cloud's answer
  for it: how many got the same answer from both, a small table of
  which answer went with which (fixations and seconds), how far apart
  the two gazes are, and a button to save one row per fixation as a
  csv. "none" is a fixation on no area, or on no item.

How a fixation is matched: Pupil Cloud's file gives each fixation a
number. It is the fixation's place in the glasses' own list
(`fixations ps1.raw`), counting from 1; the comparison rests on that.
On the one recording it was checked on (15 Oct 2026: 3,884 fixations in
the list, numbers up to 3,884 in the file), 3,607 of the file's 3,626
durations are within 20 ms of the list's for that number (Pupil Cloud
rounds to 5 ms), against 55 and 66 within 5 ms with the numbering one
off either way (1,535 as it is). The other 19 are shorter in Pupil
Cloud's file, by 30 to 660 ms; why is not known. Pupil Cloud's gaze
file for the same recording marks each sample with its fixation's
number: for 3,881 of the 3,882 numbers in it, the first marked sample
is within 6 ms of that fixation's start in the glasses' list (3,804
for the end; none further than 15 ms).

What "the same answer" means: this program says which item most of the
fixation's gaze samples were on; Pupil Cloud says which areas the
fixation landed on. They agree when the item is one of the paired
areas' items, or when both say nothing. An area paired with no item
never agrees with an item.

## History: what each set of angles found

Every Track is added to a history, kept in `run_history.json` beside
`items.json` (one per tracking instance). **History…**, by View
results, opens it:

- **the table**: one row per run, oldest first: when, how many views it
  had, what was added or taken away since the run before (by frame),
  the share of frames the items were found in (the mean over items),
  the share of gaze samples that were on an item, the time looked at
  items, and the number of looks;
- **the chart**: the share of frames found, run by run: a thick line
  for the mean and a thin one per item. Its scale runs just round the
  values, not from 0, so a gain of a point or two can be seen. When the
  lines stop rising as angles are added, more angles are not helping;
- **below**: for the run picked in the table, each item's numbers, how
  far each moved since the run before (in percentage points), and the
  views that run had, by item and frame.

A run with exactly the views, saved items and "not here" stretches of
the run before it replaces that row rather than adding one. Each entry
holds the views in full, as `items.json` had them.

**These numbers say how much was found, not how much was right.** A
wrong outline counts as found, so a number can rise because an added
angle matches the wrong thing. Look at the results as well.

## Exporting the gaze

In the viewer, **Export…** writes the run's gaze as one csv file, in the
form you choose:

| Form | One row per | Columns |
|---|---|---|
| Fixations, in order | fixation | `recording id`, number, `start timestamp [ns]`, `end timestamp [ns]`, start, end, how long (seconds from the video's first frame), where the eye rested (video pixels), and what it was on |
| Gaze position at every timestamp | gaze sample (200 a second) | `recording id`, `timestamp [ns]`, time, frame, position (video pixels), glasses on or off, what it was on, and `blink id` when the run has it |
| Looks at items, in order | look at an item | `recording id`, number, `start timestamp [ns]`, `end timestamp [ns]`, item, start, end, how long. Objects only |

"What it was on" is the item's name (Objects) or `screen_x`, `screen_y`,
`on_screen` in the screen's own pixels (Screen with markers).

The fixations are the glasses' own: the Companion app works them out,
allowing for head movement, and writes them with the recording
(`fixations ps1.raw`). This program reads that file and adds what each
fixation was on (what most of its samples were on; for a screen, the
middle position). A recording without that file cannot give the
fixations export; the other two still work.

A **look** is not a fixation: it is an unbroken stretch of gaze on one
item and may hold several fixations.

### Timestamps: matching these files to Pupil's

Every csv this program writes (the results files and the exports, in
both modes) has two kinds of time:

- **`timestamp [ns]`** (for a fixation or a look, `start timestamp
  [ns]` and `end timestamp [ns]`), with **`recording id`** beside it.
  These are the recording's own: the same whole numbers, under the same
  column names, as in the files Pupil's software writes for that
  recording (`gaze.csv`, `fixations.csv` and `world_timestamps.csv` of
  its timeseries export; Neon Player's surface files). Pupil describes
  them as UTC nanoseconds. To put one of these files beside
  one of Pupil's, join on `recording id` and `timestamp [ns]`; nothing
  needs converting.
- `time_s`, `start_s`, `end_s`: seconds from the video's first frame,
  for reading by eye and for finding a moment in the viewer. The eye
  camera starts a moment before the scene camera, so the first gaze
  samples have small NEGATIVE times (0.22 s' worth in one recording);
  they are matched against the first frame.

Which timestamp a row carries:

| Row | Its timestamp |
|---|---|
| a gaze sample | that sample's, from `gaze ps1.time` (Pupil's `gaze.csv`) |
| a video frame (`item_positions.csv`, `screen_positions.csv`) | that frame's, from the scene video's `.time` file (Pupil's `world_timestamps.csv`) |
| a fixation | its start and end as the glasses wrote them (Pupil's `fixations.csv`) |
| a look | the timestamps of its first and last gaze samples |

A results folder tracked before this was added lacks the columns in its
own files; track again to get them. The exports add them either way
(a look's then to the nearest millisecond).

## Fixation screen: correcting the gaze

The glasses' gaze can sit a little off where the eye was. The fixation
screen measures that and takes it out.

1. Start the glasses recording.
2. Press **Fixation screen** (top right) and OK. The screen fills with
   light gray, six marker squares at its edges, and 10 dots, one at a
   time, 4 seconds each, at random places of a 4 x 3 grid (43 seconds in
   all). Look at the middle of each dot until it goes. Escape stops it.
3. Carry on with the task in the same recording.
4. **Track** that recording as usual (either mode). The program finds
   the fixation screen in the video by its markers, reads from the video
   when each dot was on, compares the gaze (from 0.8 s after a dot
   appears) with where the dot was, and corrects the whole recording's
   gaze before working out what was looked at.

Every showing has its own six marker numbers, saved in `fixation_runs`
beside the app's settings, so a video is linked to the showing it
filmed. Track on the computer that showed the dots (or copy that folder
across). If a video shows a fixation screen whose showing is not saved
on this computer, nothing can be corrected, and `summary.txt` says so:
the marker numbers it read, and the folder to copy that showing's file
into.

None of this needs items: a recording tracked with no item listed gets
its correction all the same.

**In the viewer** a row under the top one says what the correction was
(for example "shifted by (-24.0, +10.4) picture pixels", with the error
before and after). The red ring is the corrected gaze; tick **Original
gaze** to draw the glasses' own beside it as an orange ring. While the
fixation screen is in the picture its edge is outlined in light blue
and named, the dot on show is ringed, and the row says which dot
("Fixation screen in view: dot 3"). That outline is what the program
detected, frame by frame; a frame without it is one where the screen
was not found. The row is not there for a recording with no fixation
screen.

The first Track of a recording looks through the video once a second
for a fixation screen's markers (about a minute for half an hour of
video, measured) and keeps what it read in the recording folder
(`fixation_markers.json`), so later Tracks do not look again. Where the
screen was in each frame is kept there too (`fixation_screen.csv`). A
correction kept by an earlier version of the program has that file
added at its next Track.

The correction is a plain shift, or a shift with a stretch when that is
clearly better; each is judged on dots it was not fitted to, and if
neither brings the gaze nearer those dots the gaze is left alone.
`summary.txt` says what was done and the error before and after. In the
csv files `gaze_x`, `gaze_y` are then the corrected gaze and
`raw_gaze_x`, `raw_gaze_y` the glasses' own. The correction is kept in
the recording folder as `gaze_correction.json`: delete it to have it
worked out again, or set its `"kind"` to `"none"` to switch it off.

Tried on one real recording so far (see Checked, and not). A
correction learned at the screen's distance may be less right
for things much nearer or farther.

## Screen mode

For a task shown on a screen with AprilTag markers on it (as the gang
experiment shows with "Eye tracking" ticked). Instead of items, the
answer is a position: where on the screen, in screen pixels, the eye
was at every moment.

1. Choose **Screen with markers** at the top right of the window.
2. **Open recording…** as usual.
3. **Choose screen layout…** and pick the file that says where the
   markers are on the screen:
   - for a gang-experiment session, that session's `Experiment_Log.csv`
     (in its folder under the experiment's `Data`); the session must
     have been run with Eye tracking ticked;
   - otherwise a `screen_layout.json`:
     `{"screen": [width, height], "markers": [{"id": 0, "black": [x, y,
     w, h]}, ...]}`, each marker's black square in screen pixels.
   The layout is copied into the recording folder, so this is done once
   per recording. The panel then shows the screen's size and markers.
4. **Track**. It takes about half the length of the video.
5. **View results**: the video with the screen outlined and the gaze on
   it, and beside it the screen drawn flat with the gaze position in
   screen pixels and its trail.

Results go in `screen_output` inside the recording folder:

| File | What it holds |
|---|---|
| `screen_gaze.csv` | One row per gaze sample: `recording id`, `timestamp [ns]`, `time_s`, `frame`, gaze in the picture, **`screen_x`, `screen_y`** (screen pixels, origin top left; empty when the screen was not found), `on_screen`, `placed_by`, and `blink id` when the recording lists blinks. `blinks.csv` is written here too (see "Blinks"). |
| `screen_positions.csv` | One row per frame: `recording id`, the frame's `timestamp [ns]`, how the screen was placed, how many markers were found, how well they agreed, and the screen's corners in the picture. |
| `gaze_positions_on_surface_Screen.csv` | The same gaze in the form Neon Player exports (a share of the box round the markers), with the samples' own timestamps and the same columns, so software that reads Neon Player's surface export (the gang experiment's gaze import, for one) should read this. Not tried. |
| `summary.txt`, `check_sheet.jpg`, `annotated.mp4` | As in objects mode. |

How a frame's screen is placed (`placed_by`):

- **markers**: two or more markers were read and agree on one flat
  screen. This is the accurate case.
- **tracked**: too few markers were read (the head turned away, or
  blur), and the screen was followed by its look instead. Rougher; see
  the figures below. Filter on `placed_by` to leave these out.
- **one marker**: a single marker only. Rough.
- empty: the screen was not found; that gaze has no screen position.

The camera's lens bends straight lines. The recording carries the
camera's calibration, and it is used to undo that bend before the
screen is placed; without it the markers fit a flat screen about a third
worse.

## Object in a region

Where one item sits inside another, in every frame, in the region's own
units: a cup on a table top of known size, in centimetres from the
table's corner, with the camera's tilt undone. You outline the region
and the object once; both are then found in every frame.

1. In **Objects** mode, outline the region and the object as items (click
   round the edge, or drag a box). A region of known size needs exactly
   four corners.
2. Press **Object in a region…** (beside "Items marked").
3. Choose **1. Region** and **2. Object**. Under **3. Region size**:
   - a four-cornered item: **I know its real size**, then Width (the top
     edge as outlined), Height and Units; or **No real size**;
   - any other outline: nothing to type; positions are in pixels of the
     frame you outlined it on (see below);
   - **Screen found by markers**: the screen of Screen mode, found by its
     AprilTag markers (choose its layout here or in Screen mode); a real
     width and height are optional, else positions are in the layout's
     screen pixels.
4. **Find in every frame**. Every frame is searched, whatever Search
   says; "While tracking, use" applies. The box shows how far it is.
5. The result: how many frames had the object placed and how many of
   those were inside, and a plan of the region drawn to scale with the
   object's path (blue dot inside, orange square outside, the line
   broken where something was not found). **Open results folder** has
   the table. **Change set-up** goes back; finding again replaces the
   result. The box shows the last result when it opens again.

How each kind of region is measured:

- **Four corners, real size**: the four corners, as found in each frame,
  give the transform from the picture to a flat width x height rectangle
  (the lens bend undone first, as in Screen mode). Origin: the corner
  nearest the top left of the picture on the frame you outlined it on;
  x along the top edge, y down the side.
- **Screen found by markers**: as Screen mode places the screen (markers,
  then its look, then one marker), scaled to the real size if given.
- **Any outline** (or four corners with no real size): the region's
  shape has no known size, so positions are where the object would be on
  the frame you outlined the region on, in that frame's pixels, from the
  top left of the box round the outline; x right, y down. These are not
  corrected for the camera's tilt on that frame.

The object's position is the center of its outline as found, taken to lie
flat on the region. A tall object's center sits above the surface, so on
a tilted view its position is a little off. An object half off the
picture has the center of the half that shows (`object_in_view` says how
much showed). Frames an item is marked "not here" give it no position.

Results go in `region_output` in the tracking instance's folder:
`object_in_region.csv` (one row per video frame: time, position, inside
or outside, distance to the edge, how the region and the object were
found or `lost`, both in the picture), `run.json` and `summary.txt`.
Every column is described in `docs/DATA_FORMATS.md`.

Checked on made-up videos only (a tilting camera, the object moving out
of the region and back, frames where the object or everything is
hidden): every position placed was within 1% of the region's size of the
true one. Not yet tried on a real recording.

## How it decides

**What the items are** (`gaze_items/discover.py`, `detect.py`): the video
is looked at every two seconds. A pretrained detector (YOLOX, from
OpenCV's model zoo; the file is in `models/`) names the things it can
see. A thing it has seen before is recognised as the same item either by
its look or by sitting in the same place among its surroundings (so a
phone whose screen lights up stays one phone). A thing named only once
in the whole video is dropped as a probable mistake. Two entries of one
kind that keep being found on top of each other are joined. People are
left out: the follower works on things with a fixed appearance.

**Where an item is** (`gaze_items/tracker.py`), tried in this order for
every frame:

1. *direct* — features on the item itself are matched to the frame. This
   follows the item wherever it goes.
2. *nearby* — if the item has too few features of its own (plain, small,
   dark), features round it are matched instead. This is then checked:
   what is inside the outline must look like the item.
3. *flow* — if neither works but the item was found a moment ago, it is
   carried from the previous frame for up to half a second, with the same
   check.
4. Otherwise the item is **not found** in that frame: out of the picture,
   covered (a hand over it), moved and no longer recognisable, or too
   blurred. Nothing is guessed. Not every item is expected to be in every
   frame.

**What a look is** (`gaze_items/looks.py`): a gaze sample is on an item
if it is inside the item's outline or within 25 pixels of it (about a
degree and a half; gaze is never exact). On two items at once (a phone on
a book) it goes to the smaller. A look is an unbroken run on one item of
at least 60 ms; a gap of more than 100 ms ends it. Gaze recorded with the
glasses off is ignored.

## A drawn shape or a box?

A box takes in whatever lies in its corners: the desk round a mug, the
wall behind a laptop's lid. That background is then learned as part of
the item (the item may be "found" by its background after it has gone)
and gaze on it counts as gaze on the item. A shape drawn tight to the
thing avoids both: only what is inside the shape is learned, checked for
its look, and counted as looked at.

What a drawn shape does not do: it is still a flat outline. In each new
frame it is moved by one perspective transform, which is exactly right
for a flat thing (a phone lying down, a page, a screen) seen from a new
angle, and only roughly right for a solid one (a mug, a stapler): seen
from the other side, a solid thing's silhouette is a different shape,
and the outline does not know that. Mark such a thing from a second side
under the same name. The outline also cannot bend with a thing that
bends (a hand, a cable, a person).

## What it cannot do

- **It only finds the kinds of thing its detector knows** (the 80 in
  `detect.CLASSES`: laptop, cell phone, keyboard, mouse, book, cup,
  bottle, chair, tv, and so on). Anything else needs a box drawn once.
- **Its names are guesses.** Expect a tablet called "laptop", a wallet
  called "cell phone", an on-screen picture called "tv". Rename them.
- **People are not followed**, including whoever the wearer is talking
  to. Gaze on a person is reported as on nothing.
- **A thing carried about** (a phone in someone's hand) is found as a new
  item each time it settles, or not at all.
- **A thing never wholly inside the picture** is never picked up by
  itself. Outline what shows of it; that is kept as a partial view.
- **An item only found by its surroundings must not be moved** relative
  to them. If it is, it is reported as not found (when it no longer looks
  the same) rather than followed.
- **A look at a covered or missing item is not counted**, and the gaze is
  reported as on nothing. `summary.txt` gives each item's share of
  frames in view so this can be judged.
- **Flat or roughly flat items work best** (a screen, a phone, a book, a
  keyboard). A thing seen from a very different side than it was marked
  on needs a second view.
- **Very small or featureless items far from anything textured** are
  found rarely or not at all.
- One recording in several video parts is not read yet.

## How this compares with Pupil Labs' own tools

What Pupil Labs offer for "what was looked at", from their documentation
(read 2 Dec 2026; none of these was run here):

| Tool | Where it runs | What you provide | What it is for | Stated limits |
|---|---|---|---|---|
| **Surface Tracker** (Neon Player) / **Marker Mapper** (Cloud) | Player: this computer. Marker Mapper: Pupil Cloud | AprilTag markers placed round a surface | Gaze as a position on one flat surface (a screen, a page, a shelf front) | Needs markers in view (at least 2, 3 recommended); says nothing about objects without markers |
| **Reference Image Mapper** | Pupil Cloud only | A photo of the scene and a scanning video of it, up to 3 minutes | Gaze mapped onto the photo for a whole static scene; areas of interest are then drawn on the photo (polygons) and fixation counts and times per area are exported | "The scene must be feature-rich" and its features "relatively static"; if objects move or change appearance "the mapping can fail"; something covering the scene can give a false match |
| **Face Mapper** | Pupil Cloud | Nothing | Faces found in every frame; gaze on a face or not | Faces only; "on face" is inside the face's box |
| **Dynamic AOI with SAM2** (Alpha Lab) | Google Colab with a GPU, reading from Pupil Cloud | A click on each thing, on a few frames | A pixel-exact mask that follows any thing, moving or bending, through the video | "computationally intensive"; long videos may exceed the GPU's memory |
| **Map Gaze Onto Anything** (Alpha Lab) | Own code | Nothing, or a choice of detector | Object and pose detectors run on the video, gaze matched to what they find | Not read in detail here |

How this program differs:

- **It runs here, with no Cloud account, no markers and no scanning
  video.** Of Pupil Labs' tools only the Surface Tracker also runs
  offline, and that needs markers.
- **It follows a thing that is moved**, because it looks for the thing
  itself; the Reference Image Mapper assumes a scene that stays put.
- **It says "not found" when a thing is covered or gone**, where their
  documentation warns the Reference Image Mapper may then give a false
  match.
- **It is weaker on solid things and big changes of viewpoint.** The
  Reference Image Mapper builds a 3D model of the scene from the scan;
  this program only fits a flat transform to each thing. Walking round
  an object, or a scene with depth, is where theirs should do better.
- **It is weaker on things that bend or have no texture.** SAM2 follows
  a thing by its shape and gives its exact silhouette in every frame,
  people and hands included; this program needs printed detail on the
  thing or round it, and keeps one fixed outline.
- **For a screen, markers remain the better tool.** A marked surface
  gives a position on the screen to within a few pixels in every frame;
  this program gives "on the screen or not".
- **The numbers are not the same kind.** Pupil Cloud counts FIXATIONS in
  each area (its own fixation detector): number, total and average
  duration, time to first. This program counts LOOKS: unbroken runs of
  raw gaze samples on an item, 60 ms or longer. A long look may hold
  several fixations, so counts will differ; total time on an item should
  be closer. The fixations export gives each of the recording's own
  fixations its item, which is the same kind of number as Pupil
  Cloud's, and the viewer sets the two side by side ("Beside Pupil
  Cloud").
- **Nobody else has checked it.** It has been run on one recording.
  Their tools are used and maintained by many; neither their pages nor
  this one gives an accuracy figure for crediting a look to the right
  thing.

Which to use: a task on a screen, markers (Surface Tracker, offline). A
fixed room or shelf and a Cloud account, the Reference Image Mapper with
areas drawn on the photo. Things that move, bend, or are people: the
SAM2 route, if a GPU and Cloud are to hand. A quick answer on this
computer for things on a desk: this.

## Checked, and not

Checked on 2 Dec 2026:

- Eight items marked on one frame of a 114 s recording at a desk (laptop
  screen, keyboard, two phones, wallet, second laptop, tablet, external
  keyboard) were followed through all 3,414 frames, including a large
  head turn; the check sheet showed the outlines on the items. Speed:
  about 19 frames a second on this Mac.
- Accuracy against an independent measurement: the outline of the
  laptop's on-screen markers, as a marker detector found them, compared
  with the tracker's outline in the 111 sampled frames where the detector
  saw all four corner markers: corners differed by 1.4 pixels at the
  median, 2.8 at the 95th percentile, 4.1 at worst (the screen was about
  500 pixels wide in the picture).
- The check that drops stale outlines: on that recording right outlines
  scored 0.8 or more on likeness; outlines left where a covered or moved
  item used to be scored 0.06 to 0.21. The threshold is 0.35.
- Finding the items itself, on the same recording: 12 items in about
  30 s, among them the laptop, its keyboard, both phones, the tablet (as
  "laptop 2"), the neighbour's laptop (twice: closed and open), the
  wallet (as a "cell phone"), a small object as "mouse", and two
  on-screen pictures as "tv". Chairs and a few one-off names were
  dropped. "What it cannot do" above lists what that run got wrong.
- Reference angles, on a made-up desk filmed from further and further
  round to one side: marked straight on, a card was found by its own
  look out to 50 degrees and not at all at 72; with 50 and then 65
  degrees added as angles it was found at 72, its corners within 8
  pixels. On the real recording, adding the frame where the head is
  turned to the neighbour took under a second and gave that angle to 5
  of the 12 items (the ones in the picture there).
- Screen mode, on the same recording with its session's layout (a
  1728 x 1117 screen, six markers): the screen was placed by its markers
  in 97.2% of frames, followed by its look in 1.5%, and not found in
  1.2%; 99% of gaze samples got a screen position. The markers agreed
  on one flat screen to within 2.2 picture pixels (median).
- Screen mode against Neon Player's own surface export of that
  recording, sample by sample (22,154 samples in both): the two
  positions differ by 5.5 screen pixels at the median and 21 at the
  95th percentile; 97.5% are within 30 pixels; "on the surface or not"
  agrees for 99.99%. This program gave a position to 399 samples Neon
  Player gave none. For the 47 compared samples in frames where the
  screen was followed by its look, the difference was 32 pixels at the
  median and 189 at the 95th percentile.
- 100 automated tests on made-up videos with known answers (an item
  followed, out of view, half out, covered, taken away; drawn shapes
  that are not boxes; reference angles; looks and their timing; the two
  windows' logic; the viewer reading a run back; finding items with a
  stand-in detector; the launcher, with the app and Terminal stood in
  for; a made-up marker screen seen from an angle, with markers hidden
  and with the screen out of the picture; what is remembered between
  launches).
- The viewer was driven on the real recording's results without being
  shown: the right words came up for frames checked by eye in the check
  sheet (on the screen; on nothing marked while the head was turned
  away, with 2 of 8 items in view).

- The apps as built on GitHub (run 46978988652, commit 7da30d3): on
  Windows and on an Intel Mac all 115 tests passed and the built app
  passed its six self-checks (features, following, markers, detector
  with its model, video, window toolkit), with no window opened;
  the Apple Silicon build passed the same way on a second try (the first never got a machine from GitHub).
- The eye overlay, on five real recordings (3 Dec 2026; one wearer,
  one module, Companion app 2.9.31 and 2.9.54): in 300 pictures spread over each,
  the pupil was found in the picture by its darkness (in 114 to 296 of
  them per eye) and compared with where the overlay puts it.
  - Which eye is which half, which way the calibration is read, and
    whether anything is flipped (tried on one of the five): of the 32
    ways, the one used misses by 2 to 4 pixels; the next best by 8 or
    more.
  - The 12 mm: the drawn pupil's movement fits the seen one's best at
    12 mm (1.6 pixels of scatter, all recordings and both eyes
    together; 11.75 to 12.25 do as well; 2.1 at 10.4 mm, 1.9 at 13).
  - The steady miss at 12 mm, recording by recording: left eye 2.5 to
    3.6 pixels, right eye 7.9 to 10.1, each towards the nose. The two
    eyeball centres are 62.9 to 63.0 mm apart in every recording and
    `info.json` gives `"wearer_ied": 63.0` (Pupil's stated default).
    That the eye distance is the cause is an inference: one camera per
    eye cannot tell "further to the side" from "further forward".
  - Asking the eye video for 31 pictures out of order gave the right
    picture every time. Making the panel took about 21 ms a moment.
    The lids were only looked at by eye in enlarged pictures, not
    measured.
- Blinks, on the same five recordings (3 Dec 2026): the glasses list
  1, 17, 1, 7 and 1 blinks (0.3 to 16 a minute). The eye pictures at
  six listed blinks (five from one recording, the only one of another)
  show the eyes closing in each, fully in five and about halfway in
  one. The eye pictures at the ten deepest dips of the eyelid opening
  that are NOT listed, in those two recordings, show no blink. Of the
  27 listed blinks, 23 are also dips of the eyelid opening to under
  half its usual size. This program's reading of the list gives the
  same counts, and marks 0.1% to 5.6% of each recording's gaze samples
  as in a blink.
- The Inbox, on made-up recordings in temporary folders only (see "Not
  checked"). The recording already in `Recordings` in the old layout is
  listed and still opens.
- Timestamps against Pupil's own files (3 Dec 2026): for four real
  recordings with a Neon Player surface export, every one of the
  180,661 timestamps in Pupil's gaze files is one of that recording's
  sample timestamps as this program reads and writes them, every one of
  the 27,119 in Pupil's surface-position files is one of its frame
  timestamps, and the recording ids are the same. The names of the
  start and end columns are from Pupil's page on its export format; no
  Pupil `fixations.csv` was at hand to compare with.
- "Not here", the edge of the picture, partial views and the history
  (8 Dec 2026), on made-up recordings only:
  - a card marked "not here" in frames 20 to 40 had no outline in
    exactly those frames in the next run, was found again in frame 41,
    and no gaze sample or look was counted on it there;
  - a card half off the picture's left edge came out with two corners
    exactly on that edge and within 6 pixels of the part of it that
    was in the picture;
  - with a whole view from twice as far and a partial view of the very
    frame being searched (which matched better: 77 matches against 51),
    the whole view's outline was the one given; with neither marked
    partial, the half-outline was;
  - a view with 59% of its outline off the picture, which the tracker
    refuses as it stands, was cut, marked partial and tracked;
  - three runs, the second with the same views as the first and the
    third with one angle more, left two entries in the history, the
    second reading "+1 (frame 100)".
- Gaze rate of the four recordings in `Recordings` (8 Dec 2026), from
  their own timestamp files: three have gaze for every eye-camera
  picture (197 to 200 a second); the one made on 8 Dec has it for 78%
  (155 a second). See docs/ROADMAP.md.

- Step by step, on a made-up 4 s recording: a run of frames 20 to 54
  with an item marked "not here" took that item out of those 35 frames
  and left the other 85 as the whole-video run had them; the step's
  outlines were within 0.75 of a pixel of the whole run's on every
  frame (the camera pans 1.5 pixels a frame, so one frame out would
  show).
- A step on a real recording (8 Dec 2026, 39 views of 3 items, written
  to a scratch folder): frames 900 to 1,049 alone found the laptop in
  150 of 150 frames, the chair in 148 and the robot in 137, and left
  the other frames empty and the recording folder untouched. Speed for
  those frames on one core of a busy machine: 8.4 frames a second with
  3 views, 6.3 with 11, 3.8 with 39. The outlines were not looked at.
- Starting a step on the right frame, on the four real recordings
  (8 Dec 2026, read only): asking the video for a frame by number gave
  the frame AFTER it for some frames in three of the four (137 in
  three; 100, 300, 900, 1,799, 1,800, 3,600 and 10,000 in one or
  another; never more than one frame out, and right again at 30,000 and
  56,000). A step therefore reads forward to its first frame, which is
  exact and takes about a second per 1,500 frames skipped. See
  docs/ROADMAP.md for where the app still asks by number.

- Suggested frames, on the four real recordings (8 Dec 2026, read
  only): 48 suggestions in the 31-minute one (24 not yet covered by
  its 25 frames with views), 9 in the 60 s one (5 not covered), 3 and 2
  in the other two; worked out in under half a second each. Whether
  the suggested frames show a usefully different side was not looked
  at.

- Batch, on made-up recordings: two recordings tracked for one saved
  item each got a "Batch" instance with results and opened on it; a
  recording's own items, choice of saved items and results from before
  were unchanged after two batches; a view added in one recording's
  Batch instance was used at the next batch there and did not appear
  in the other; a folder that is not a recording was reported and the
  one after it still tracked.

- Outlines to check, on three real sets of results (8 Dec 2026, read
  only, by script): in the 2 Dec recording (3,414 frames, eight items)
  7 frames were pointed out, in 6 stretches; each of the 6 was drawn
  onto its frame and looked at, and all 6 were wrong. Good outlines
  there sat 0.01 to 0.08 from one of their item's angles (99 in 100
  under 0.17). In the 8 Dec "Simple" results (1,807 frames, one item,
  39 views by then) 23 frames in 12 stretches were pointed out, 3 of
  them already "probably fixed" by corrections on file; four of these
  wrong outlines had been looked at earlier (one corner shot off to
  the bottom right). A made-up correction of one of them, in memory
  only, turned all 12 grey: one mistake, many times. In the 15 Oct
  recording (56,336 frames) one frame was pointed out; it was not
  looked at. Working the flags out took under a quarter of a second.
  Borderline outlines at 0.15 to 0.18 also looked skewed, but the
  limit was left at 0.2, where nothing looked at was right.
- Beside Pupil Cloud, on one real recording (15 Oct 2026, read only,
  through a folder of links so nothing was written into it): the one
  tracked minute (60 to 120 s) has 119 fixations; 117 got the same
  answer from both (laptop and laptop, 52.8 s), 2 were on the laptop
  here and on no area in Pupil Cloud (0.3 s together). The gaze file to
  hand was another recording's, and the row said so. Reading both files
  (520,000 and 3,600 lines) took about a second.
- The same recording tracked whole (8 Dec 2026, 31 minutes, one angle
  set, nothing corrected by hand): 3,884 fixations, 3,595 (93%) with
  the same answer from both, 94% by time. Where they differ:

  | Pupil Cloud | This program | fixations | seconds | what was seen |
  |---|---|---|---|---|
  | none | laptop | 173 | 64 | all through the video; the gaze is well inside this program's laptop outline (about 100 pixels at the middle) |
  | laptop | none | 75 | 27 | 70 of them in frames where this program had lost the laptop; 48 in minute 17, 14 in minute 31 |
  | robot | laptop | 39 | 15 | the gaze is inside the laptop outline and about 100 pixels outside this program's robot outline |
  | robot | none | 2 | 1 | |

  Every fixation this program put on the robot (66), Pupil Cloud did
  too; Pupil Cloud has 107 on its Robot area. Six of the differing
  fixations were looked at on the picture (three "none / laptop", three
  "robot / laptop", spread through the video): in all six this
  program's outlines sit on the laptop and the robot, and the glasses'
  gaze is on the laptop's screen, in its upper half for the "robot"
  ones (the robot sits just behind the screen's top edge). So in those
  six this program's answer is the one the picture shows. Not known:
  where Pupil Cloud's own gaze was in them (it is worked out again in
  Pupil Cloud; no gaze file for this recording was to hand), or the
  shapes of its areas. Six frames are not the 212.
- Pupil Cloud's gaze for that recording (8 Dec 2026, its gaze.csv):
  all 369,918 samples have the recording's own timestamps and the
  recording's own positions (0.0 pixels apart; the first three checked
  by eye as well). So the two answers differ through the areas and the
  mapping, not the gaze: in 172 of the 173 "none / laptop" fixations
  and all 39 "robot / laptop" ones the gaze, Pupil Cloud's included, is
  inside this program's laptop outline, and in 3 of the 39 within 60
  pixels of its robot outline. That says who is right only as far as
  this program's outlines are right in those frames (six were looked
  at).
- Then 119 of the 289 differing fixations were looked at on the
  picture, picked to find this program's mistakes (all 39 "robot /
  laptop", the 30 "none / laptop" nearest the laptop outline's edge
  and 30 more spread through the rest, and 30 "laptop or robot /
  none"). Where Pupil Cloud's answer fits the picture better:
  - The laptop turned side-on while someone moves it (17:17 to 17:47)
    and again from 31:05: the eye is on the laptop, this program has
    lost it or outlines it wrongly. All 14 looked at in minute 17 are
    like this (the minute has 48), and 3 of those in minute 31; also
    two in blurred frames (19:09, 20:19).
  - A thing held in front of the laptop (27:10 to 27:12, two
    fixations, 1.4 s): the eye is on the thing in the hands; this
    program says laptop because the gaze is inside the outline.
  - Three at the very edge of the outline (0:00, 7:55, 17:14), which
    could be either.
  Where this program's fits better: every "robot / laptop" one (the
  gaze is on the upper part of the screen, in front of the robot; two
  at 26:42 are on the screen's top edge and could be either); 55 of
  the 60 "none / laptop" ones (gaze plainly on the screen or the
  keyboard); and 8 of the 30 "laptop / none" ones (camera covered by a
  hand in 3, gaze on the wearer's own hand beside the laptop in 5).
  The other 170 were not looked at.
- Tracking with several frames' features found at once (8 Dec 2026):
  on 600 frames of a real recording (two items, one angle each, this
  ten-core Mac, read only) 60 to 74 frames a second over four goes
  against 31 before, and 127 to 145 against 73 searching every third
  frame; every outline the same
  as before, to the last number, both ways. Not timed: a whole run with
  its files written, more angles, a machine with fewer cores.
- Low priority and the "While tracking, use" box (10 Dec 2026), on this ten-core Mac
  with real frames (8 views of 2 items), read only. The Mac was busy
  with other things throughout, so the speeds are rough. All cores: at
  most 6 cores busy, 25 frames a second (the best of four short goes);
  half: at most 4 busy, 20 a second; one: at most 1.5 busy, 8 a second
  (reading the video takes a little beside the one core). Every outline
  the same at all three. Ten ordinary busy programs, one a core, got
  61% of their work done beside tracking at normal priority and 81%
  beside tracking as it now runs (the best of two goes of 10 s): low
  priority gives way, but not all the way, which is what the box is
  for. The app's self-check says the priority was "normal before,
  low during a job, normal after". Not checked: whether low priority by
  itself slows a run on an idle computer (this one never was); how the
  computer feels to use meanwhile; Windows by hand. On GitHub's
  machines (run 48615483926) the tests lowered the priority and put it
  back on Windows and on both kinds of Mac; the self-check there says
  nothing either way, because those machines start everything at low
  priority already.
- Searching every 2nd or 3rd frame against every frame (10 Dec 2026),
  real recordings, read only: the gaze samples that got another answer,
  and the looks.

  | Recording | Samples changed (2nd / 3rd) | Looks (every / 2nd / 3rd) |
  |---|---|---|
  | 31 minutes, 8 views of 2 items, frames 1800-4799 | 1 and 8 of 19,741 (0.01%, 0.04%) | 4 / 4 / 4 |
  | the same, frames 30000-32999 | 46 and 2 of 19,630 (0.23%, 0.01%) | 4 / 5 / 4 |
  | 1 minute whole, 10 views of 4 items | 104 and 157 of 9,355 (1.1%, 1.7%) | 18 / 16 / 21 |
  | 15 s, 57 views of 53 small items side by side | 450 and 428 of 2,340 (19%, 18%) | 46 / 39 / 38 |

  The time on items moved by 0.4 s at most in the first three (of 41 to
  98 s). How much quicker it is was not measured this time (the Mac was
  too busy for times to mean anything); on 8 Dec every third frame went
  at 127 to 145 frames a second against 60 to 74.
- The speed log (10 Dec 2026): one kept of a real one-minute recording
  tracked whole on this Mac (every 2nd frame searched), a line every
  two seconds for that go: 32 lines, the five stages with their seconds
  (following the items 46.7 of 63.9), the three kinds of work, and it
  showed what was true of that hour: this app kept 3.7 cores busy on
  average while the whole computer was 71% busy (7 of its 10 cores), so
  other programs had about as much as the app. Not checked: a
  log from Windows read by a person (the system's readings are tested
  there on GitHub's machine); the box seen on a screen.

Not checked:
- **Beside Pupil Cloud has not been seen on a screen**: the row, the
  ring, the timeline lines and the two boxes. Pupil Cloud's gaze was
  compared on one recording, where it was the glasses' own; a recording
  where the two differ has not been found. The
  fixation numbering was checked on one recording; with Pupil Cloud's
  own `fixations.csv` in the folder its times are used instead, and
  that is tested on made-up files only.
- **Outlines to check have not been seen on a screen**, and whether a
  "probably fixed" frame really comes right at the next Track has not
  been tried on a real recording. The 0.2 and 0.1 come from two
  recordings.
- **Batch has not been run on real recordings or seen on a screen.**
  How long several real videos take in a row, and how the box reads
  with many recordings, are untried.
- **Suggested frames have not been seen on a screen**, and nobody has
  judged whether they are good places for angles. The 10 degrees and
  the fifth of a second are first guesses.
- **Step by step and the progress line have not been seen on a
  screen.** Tested without showing a window, on a made-up recording
  with one-second steps; one step was run on a real recording from a
  script (above), not from the window. Untried: how the row of
  buttons fits the window, whether a minute is the right length for a
  step, and how close the "time left" comes on a real run (it assumes
  the rest goes as fast as what is done).
- **"Not here", partial views, the edge of the picture, the list in
  frame order and the History box have not been seen on a screen or
  used on a real recording.** Tested without showing a window, on
  made-up recordings. Untried: where the right-click menu comes up and
  how its entries read with long names, how the chart looks with many
  items or many runs, and whether a partial view helps on a real item
  half off the picture. The history's numbers count frames FOUND; no
  real run's outlines were checked against them.

- **The eye panel has never been seen in the window.** Its pictures were
  made and looked at as image files, and the tick boxes are tested
  without showing the window. Unseen: how the panel sits above the
  lists, and whether playback stays smooth with it on.
- **The overlay's placement rests on one wearer and one module.** The
  12 mm and the steady miss may differ for other eyes or other glasses.
  Whether entering the wearer's eye distance on the phone removes the
  miss has not been tried. The lid arcs were not measured against the
  picture at all.
- **Whether the glasses miss blinks was only looked at in two
  recordings**, at the ten deepest unlisted eyelid dips. Three of the
  five recordings list a single blink in two to three minutes, which is
  few; the eyelid signal agrees with the list there, but both come from
  the same glasses.
- **The viewer's "New item…" menu and the name box have never come up
  on a screen, and no shape has been drawn in the viewer with a real
  mouse.** The tests stand both in where a shape is finished (they
  would appear on the screen) and press the name box's buttons without
  showing it; what they lead to is tested, on a made-up recording,
  where a box drawn on bare desk was then followed by the next run.
  Untried: where the menu and the box appear, how the box looks with
  many items, whether its field takes the keyboard at once, a
  two-finger click on a Mac trackpad, and Windows.
- **Tracking instances have not been used in the window on a
  screen**, nor on a real recording: the drop-down and the button are
  tested without showing the window, on a made-up recording (a run in a
  second instance left the first one's results as they were). The
  command line cannot work on a later instance.
- **Scan inbox has not moved a real recording.** Tested with made-up
  recordings in temporary folders on this Mac; not with a folder
  straight off the phone, not on Windows, and not with the Inbox on
  another disk than `Recordings` (a move between disks is a copy, then
  a delete).
- **The fixation screen has been filmed for real once** (8 Dec
  2026: a 95-second recording of it on a laptop screen). Track linked
  the video to its showing, used all 10 dots and chose a shift with a
  stretch: the gaze was 30.4 picture pixels from the dots, 6.3 after
  (on dots left out of the fit). Worked out again from the video for
  this check, the correction came out the same; dot by dot the gaze was
  24 to 38 pixels off before and 2 to 10 after. The viewer's drawing
  was made for four frames of it and looked at: the outline sits on the
  screen's edge, the corrected ring on the dot, the original ring below
  and left of it, and nothing is outlined once the screen
  is out of view. With no item listed that recording tracked in 36 s
  the first time (looking for the screen and placing it in 1,268
  frames) and under a second after. Not checked: the viewer's row on a
  real screen (nobody has seen it); a second recording, another screen
  or distance; whether the corrected gaze is better away from the
  fixation screen (it is only measured on the dots); the screen on
  Windows. Otherwise it is tested on a made-up film of its own picture.
- **One person has used a downloaded app** (a colleague, the
  Windows app of 0.1.0, 10 Dec 2026). By his account it opened, a drag
  drew a box, the name box came up and the box's four corners could be
  dragged. He found no way to draw anything but a box: the way is to
  click round the edge, and the only place the window said so was the
  end of the side panel's long text, which is below the window's bottom
  edge (the window opens 860 pixels tall and, measured on a Mac, needs
  1,486 to show that panel whole). The line above the picture was added
  for this, after 0.1.0; nobody has seen it on a screen. The Mac apps
  have not been downloaded and opened, and what the Mac and Windows
  warnings say on first opening is still unrecorded.
- **One version has been shipped** (0.1.0, 8 Dec 2026; its release page went
  when the repository was recreated, 11 Dec): the release
  script ran and the three zips were attached, each built app passing
  its self-test on GitHub's machine. None has been downloaded and
  opened yet.
- **Neither window has ever been opened on a screen.** Their logic is
  tested, but layout, playback smoothness and feel are unseen. If the
  main window misbehaves, the command line below does the tracking; the
  results are also plain files (`looks.csv`, `annotated.mp4`).
- **The launcher closing its Terminal window has not been run.** Its
  parts are tested and its AppleScript compiles, but trying it means
  opening and closing windows on the screen. If the window stays open,
  the app still works; say so and it can be looked at.
- Only one real recording, one room, one person. Other lighting, faster
  head movement, or 3D objects may do worse.
- How often a look is credited to the right item depends on the glasses'
  own accuracy, which was not measured here.

## Command line

From this folder:

```
.venv/bin/python -m gaze_items track RECORDING --video
.venv/bin/python -m gaze_items find RECORDING
.venv/bin/python -m gaze_items screen RECORDING --layout Experiment_Log.csv
.venv/bin/python -m gaze_items export RECORDING fixations out.csv
.venv/bin/python -m gaze_items region RECORDING
.venv/bin/python -m gaze_items frame RECORDING 426 frame426.jpg
```

`track` follows the items in `RECORDING/items.json`; with no such file
the run has no items (the gaze, the blinks and the gaze correction
only). `find` finds everyday objects and writes that file. `region` runs
"Object in a region" as set up in the window (`--instance NAME` for
another tracking instance). The command line works on the first
tracking instance only, unless named.

`--every 2` searches every second frame (twice as fast, outlines up to
one frame stale); `--cores half` (or `one`) keeps `track`, `screen` and
`find` to fewer cores, and all three run at low priority (see "Using
it", step 3); `--speed-log FILE` keeps a speed log of the run in FILE
(see "If it is slow"); `--margin 40` changes the slack round an item in
pixels; `--out FOLDER` writes the results somewhere else. `frame` saves
one frame with a pixel grid, for writing `items.json` by hand.

## Setting up on another computer

```
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python -m gaze_items download-model
.venv/bin/python -m unittest discover -s tests -t .
```

`download-model` fetches the detector once (36 MB, from OpenCV's model
zoo on GitHub) into `models/`, which is not kept in version control.

The tests take about two minutes. `.venv/bin/python build/test_times.py`
runs the same tests and then lists the slowest of them and the slowest
class set-ups, to see what a slow run is spending its time on.
