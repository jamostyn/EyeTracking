# Gaze Items: data formats

Contents: where formats are described · Object in a region (region.json, object_in_region.csv, run.json, summary.txt).

## Where formats are described
This file is the home of the formats added from 2026-12-21 on. The older ones are described where
they were made, and are not repeated here:
- `items.json`: `gaze_items/items.py` (docstring).
- The objects run's csv files (`item_positions.csv`, `gaze_items.csv`, `looks.csv`, `blinks.csv`):
  `gaze_items/pipeline.py` and README, "Using it" and "Exporting the gaze".
- Screen mode's files (`screen_layout.json`, `screen_gaze.csv`, `screen_positions.csv`): `gaze_items/screen.py`,
  `gaze_items/screen_pipeline.py` and README, "Screen mode".
- `timestamp [ns]` and `recording id` in every csv: README, "Timestamps: matching these files to Pupil's".

## Object in a region
Code: `gaze_items/region.py` (set-up, measuring), `gaze_items/region_pipeline.py` (the run, the files).
All in the tracking instance's folder: the recording folder for the first instance, else
`tracking_instances/<name>/` in it (`gaze_items/instances.py`).

### region.json (what the person set up)
Written by the "Object in a region" box when Find in every frame is pressed; read by the run and the
`region` command. Written beside, then renamed over the old one. A file with a higher `v` than this
version knows is never overwritten and not used.

| Key | Type | Meaning |
|---|---|---|
| `v` | int | Format version, 1. Missing reads as 1. |
| `region` | string or null | The region item's name (items.json). Null for `markers`. |
| `object` | string | The object item's name. |
| `kind` | string | `corners`, `markers` or `outline`. |
| `width`, `height` | number or null | Real size: required for `corners`, optional for `markers` (null: the layout's units), null for `outline`. |
| `units` | string | What width and height are in (`mm`, `cm`, `m`, `in` or typed); empty when no size. |

Region and object are item NAMES: renaming an item means choosing it again. The region is followed by
its first whole (not partial) view; for `corners` that view must have exactly four corners.
A `markers` region uses the recording's `screen_layout.json` (shared by all instances).

### region_output/object_in_region.csv (one row per video frame)
One row for every frame timestamp of the recording, in order, also where the video has no picture
(then the row says `lost`). Columns, in this order:

| Column | Meaning |
|---|---|
| `recording id` | The recording's id. |
| `timestamp [ns]` | The frame's own timestamp from the recording's `.time` file (the phone's clock, ns since 1970). |
| `frame` | Frame number, from 0. |
| `time_s` | Seconds from the first frame, from those timestamps. Frames are unevenly spaced: take durations from these, never from frame counts. |
| `region`, `object` | Names as set up; `screen` for a markers region. |
| `kind` | `corners`, `markers` or `outline`. |
| `units` | What `x`, `y` and `edge_distance` are in: the typed units (`units not given` if blank), `screen px` (markers with no size), or `px of frame N` (outline: pixels of frame N, where the region was outlined). |
| `x`, `y` | The object's position in the region. Origin and axes per kind, below. Blank when the region or the object was not found. |
| `inside` | 1 inside the region's shape, 0 outside, blank when not placed. |
| `edge_distance` | Distance to the nearest edge of the region's shape, in `units`: positive inside, negative outside; blank when not placed. |
| `region_found_by` | `direct`, `nearby`, `flow` (followed by its look, tracker.py), `markers`, `tracked`, `one marker` (markers region, screen_pipeline.py), or `lost`. |
| `object_found_by` | `direct`, `nearby`, `flow`, or `lost`. |
| `object_in_view` | Share of the object's outline inside the picture, 0 to 1; blank when lost. |
| `object_x_px`, `object_y_px` | The object's point in the picture (video pixels): the center of its outline as found, cut to the picture. |
| `region_outline_px` | The region's outline in the picture, "x,y x,y ..." (corners: its four corners clockwise from its own top left; outline: the whole outline, also beyond the picture's edge; markers: the screen's corners). |
| `object_outline_px` | The object's outline as found, cut to the picture. |

Origin and axes:
- `corners`: the region's corner nearest the top left of the picture on the frame it was outlined on;
  x along the top edge (width), y along the side (height). Camera tilt and lens bend undone.
- `markers`: the screen's top left; x right, y down; the layout's pixels, scaled to the real size if given.
- `outline`: the top left of the upright box round the outline on the frame it was outlined on; x right,
  y down, in that frame's pixels. Not corrected for the camera's tilt on that frame.

### region_output/run.json (what the last run used)
`{"v": 1, "setup": {...region.json's keys...}, "units": "...", "shape": [[x, y], ...], "when": "YYYY-MM-DD HH:MM"}`.
`shape` is the region's outline in `units` (a rectangle for corners and markers). The box reads it back
to show the last result; the csv alone does not say the region's shape.

### region_output/summary.txt
The set-up, the units, and how many frames had the region, the object and both found, and how many
placed frames were inside. Percentages are shares of frames, not of time. With nothing placed there is
no share inside.

All three output files are replaced by each run (written beside, then renamed), and describe the
set-up and outlines as they were when it ran.
