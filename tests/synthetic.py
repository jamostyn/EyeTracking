"""
A made-up recording with known answers, for the tests: a textured "desk"
with three items on it, filmed by a camera that moves, written out in the
Neon native layout (video, frame times, gaze, worn).

The items, on the desk (desk pixels, x, y, w, h):
  card    a busy patterned card             -> found by its own features
  blank   a plain grey square with a border -> few features of its own;
          found by what surrounds it
  note    a second patterned card, near the desk's right edge

The camera's view of the desk at time t is a known transform (`view_of`),
so the true outline of every item in every frame is known (`true_quad`).
"""

import atexit
import json
import os
import shutil
import tempfile

import cv2
import numpy as np

# A made-up recording takes seconds to write and to track, and dozens of
# test classes want the same one. Each kind is therefore BUILT ONCE per
# test run, in a master folder, and every class that wants it gets its
# own copy of that folder (so one class cannot spoil another's).
_masters = {}       # kind -> (its master folder, what its builder gave)


def master(kind, build) -> tuple:
    """(the master folder of `kind`, what `build(folder)` returned),
    building it the first time it is asked for. The folder is removed
    when the test run ends."""
    if kind not in _masters:
        folder = tempfile.mkdtemp(prefix=f"gaze_items_master_{kind}_")
        atexit.register(shutil.rmtree, folder, ignore_errors=True)
        _masters[kind] = (folder, build(folder))
    return _masters[kind]


def copy_of(kind, build) -> tuple:
    """(a fresh folder holding a copy of the master of `kind`, what its
    builder gave). The caller removes the folder."""
    folder, kept = master(kind, build)
    tmp = tempfile.mkdtemp(prefix="gaze_items_")
    shutil.copytree(folder, tmp, dirs_exist_ok=True)
    return tmp, kept

DESK = (1400, 1000)                       # width, height
FRAME = (800, 600)
FPS = 30.0
ITEMS = {"card": (300, 300, 220, 160),
         "blank": (700, 520, 150, 150),
         "note": (1120, 250, 200, 150)}
START_NS = 1_796_000_000_000_000_000
RECORDING_ID = "made-up-0000-recording"


def _stamps(count, hz, seed, even=False) -> np.ndarray:
    """Timestamps for `count` samples at `hz` a second, each up to a
    fifth of a millisecond off its even place (the first exactly on
    START_NS). A real recording's are uneven like this, so a timestamp
    worked out from a rounded time, or taken from a neighbouring sample,
    is not the sample's own. `even` leaves them exactly even."""
    off = np.random.default_rng(seed).integers(-200_000, 200_001, count)
    off[0] = 0
    if even:
        off[:] = 0
    return START_NS + (np.arange(count) * 1e9 / hz).astype(np.int64) + off


def _pattern(rng, w, h):
    """A busy patch: random blocks and strokes, unlike any other."""
    patch = np.full((h, w, 3), 235, np.uint8)
    for _ in range(40):
        x, y = int(rng.integers(0, w - 12)), int(rng.integers(0, h - 12))
        size = int(rng.integers(8, 34))
        colour = tuple(int(c) for c in rng.integers(0, 220, 3))
        cv2.rectangle(patch, (x, y), (x + size, y + size), colour, -1)
    for _ in range(25):
        a = (int(rng.integers(0, w)), int(rng.integers(0, h)))
        b = (int(rng.integers(0, w)), int(rng.integers(0, h)))
        cv2.line(patch, a, b, tuple(int(c) for c in rng.integers(0, 255, 3)), 2)
    return patch


def desk(covered=(), absent=(), changed=()) -> np.ndarray:
    """The desk as seen from straight above. Items in `covered` are
    painted over with a flat hand-coloured block; items in `absent` are
    not there at all (the bare desk shows); items in `changed` are in
    their place with a different pattern on them (a screen showing
    something else)."""
    rng = np.random.default_rng(7)
    w, h = DESK
    base = rng.integers(120, 200, (h // 4, w // 4, 3), dtype=np.uint8)
    picture = cv2.resize(base, (w, h), interpolation=cv2.INTER_CUBIC)
    for _ in range(260):                  # scratches, stains, clutter
        centre = (int(rng.integers(0, w)), int(rng.integers(0, h)))
        colour = tuple(int(c) for c in rng.integers(40, 250, 3))
        if rng.random() < 0.5:
            cv2.circle(picture, centre, int(rng.integers(4, 18)), colour, -1)
        else:
            cv2.putText(picture, chr(int(rng.integers(65, 91))), centre,
                        cv2.FONT_HERSHEY_SIMPLEX, float(rng.uniform(0.6, 1.6)),
                        colour, 2)
    for i, (name, (x, y, iw, ih)) in enumerate(ITEMS.items()):
        if name in absent:
            continue
        if name == "blank":
            cv2.rectangle(picture, (x, y), (x + iw, y + ih), (128, 128, 128), -1)
            cv2.rectangle(picture, (x, y), (x + iw, y + ih), (40, 40, 40), 3)
        else:
            picture[y:y + ih, x:x + iw] = _pattern(
                np.random.default_rng((900 if name in changed else 100) + i),
                iw, ih)
        if name in covered:
            cv2.rectangle(picture, (x - 10, y - 10), (x + iw + 10, y + ih + 10),
                          (150, 170, 215), -1)
    return picture


def view_of(shift=(0.0, 0.0), turn_deg=0.0, zoom=1.0) -> np.ndarray:
    """The transform from desk pixels to frame pixels for a camera looking
    at desk point (500 + shift) and turned and zoomed about it."""
    cx, cy = 500 + shift[0], 450 + shift[1]
    rotate = cv2.getRotationMatrix2D((cx, cy), turn_deg, zoom)
    rotate[0, 2] += FRAME[0] / 2 - cx
    rotate[1, 2] += FRAME[1] / 2 - cy
    return np.vstack([rotate, [0, 0, 1]])


def view_from_side(angle_deg, shift=(0.0, 0.0)) -> np.ndarray:
    """The transform for a camera that has moved round to one side of the
    desk by `angle_deg` (0 is straight on), still looking at desk point
    (500 + shift): what is on the far side shrinks and closes up, as it
    does in a real picture taken from an angle."""
    cx, cy = 500 + shift[0], 450 + shift[1]
    a = np.radians(angle_deg)
    focal = 900.0                      # pixels: a moderately wide lens
    desk = np.float32([[cx - 300, cy - 200], [cx + 300, cy - 200],
                       [cx + 300, cy + 200], [cx - 300, cy + 200]])
    seen = []
    for x, y in desk:
        dx, dy = x - cx, y - cy
        depth = focal + dx * np.sin(a)          # further away on one side
        seen.append([FRAME[0] / 2 + focal * dx * np.cos(a) / depth,
                     FRAME[1] / 2 + focal * dy / depth])
    return cv2.getPerspectiveTransform(desk, np.float32(seen))


def frame_of(picture, transform) -> np.ndarray:
    return cv2.warpPerspective(picture, transform, FRAME,
                               borderValue=(30, 30, 30))


def desk_quad(name) -> np.ndarray:
    x, y, w, h = ITEMS[name]
    return np.float32([[x, y], [x + w, y], [x + w, y + h], [x, y + h]])


def true_quad(name, transform) -> np.ndarray:
    return cv2.perspectiveTransform(
        desk_quad(name).reshape(-1, 1, 2), transform).reshape(4, 2)


def desk_shape(name, shares) -> np.ndarray:
    """A shape on an item: `shares` are (across, down) positions within
    the item's rectangle, 0 to 1, in order round the shape; returned in
    desk pixels."""
    x, y, w, h = ITEMS[name]
    return np.float32([[x + a * w, y + d * h] for a, d in shares])


def true_shape(name, shares, transform) -> np.ndarray:
    return cv2.perspectiveTransform(
        desk_shape(name, shares).reshape(-1, 1, 2), transform).reshape(-1, 2)


# The card with its bottom-right corner cut off (five corners), and an L
# down its left side and along its bottom (six, not convex).
def corner_gap(a, b) -> float:
    """How far apart two outlines are, whatever corner each starts on
    and however many each has: the furthest any corner of one is from
    the nearest corner of the other. Infinite if either is empty."""
    a, b = np.float32(a).reshape(-1, 2), np.float32(b).reshape(-1, 2)
    if not len(a) or not len(b):
        return float("inf")
    apart = np.linalg.norm(a[:, None, :] - b[None, :, :], axis=2)
    return float(max(apart.min(axis=1).max(), apart.min(axis=0).max()))


CUT_CORNER = ((0, 0), (1, 0), (1, 0.6), (0.6, 1), (0, 1))
ELL = ((0, 0), (0.4, 0), (0.4, 0.6), (1, 0.6), (1, 1), (0, 1))


def write_recording(folder, frames, gaze, worn=None, gaze_hz=200.0,
                    recording_id="", even_times=False) -> str:
    """Write frames (pictures) and gaze ((n, 2) frame pixels, one sample
    every 1 / gaze_hz s from the first frame's time, give or take a
    fifth of a millisecond) as a Neon recording folder; returns the
    folder. `recording_id`, if given, goes in its info.json.
    `even_times` leaves the timestamps exactly even."""
    os.makedirs(folder, exist_ok=True)
    writer = cv2.VideoWriter(
        os.path.join(folder, "Neon Scene Camera v1 ps1.mp4"),
        cv2.VideoWriter_fourcc(*"mp4v"), FPS, FRAME)
    for picture in frames:
        writer.write(picture)
    writer.release()
    frame_ns = _stamps(len(frames), FPS, 1, even_times)
    frame_ns.astype("<i8").tofile(
        os.path.join(folder, "Neon Scene Camera v1 ps1.time"))
    gaze = np.asarray(gaze, np.float32)
    gaze_ns = _stamps(len(gaze), gaze_hz, 2, even_times)
    gaze_ns.astype("<i8").tofile(os.path.join(folder, "gaze ps1.time"))
    gaze.astype("<f4").tofile(os.path.join(folder, "gaze ps1.raw"))
    worn = np.ones(len(gaze), np.uint8) * 255 if worn is None else worn
    np.asarray(worn, np.uint8).tofile(os.path.join(folder, "worn ps1.raw"))
    if recording_id:
        with open(os.path.join(folder, "info.json"), "w",
                  encoding="utf-8") as f:
            json.dump({"recording_id": recording_id}, f)
    return folder


def write_fixations(folder, spans, saccades=True, own_layout=False) -> None:
    """Add the glasses' fixations file to a recording folder: one
    fixation per (start, end) seconds in `spans`, with the saccade
    between each two when `saccades`. `own_layout` writes fixations.dtype
    with the fields in another order (the file must then be read by it)."""
    fields = [("event_type", "<i4"), ("start_timestamp_ns", "<i8"),
              ("end_timestamp_ns", "<i8"), ("start_gaze_x", "<f4"),
              ("start_gaze_y", "<f4"), ("end_gaze_x", "<f4"),
              ("end_gaze_y", "<f4"), ("mean_gaze_x", "<f4"),
              ("mean_gaze_y", "<f4"), ("amplitude_pixels", "<f4"),
              ("amplitude_angle_deg", "<f4"), ("mean_velocity", "<f4"),
              ("max_velocity", "<f4")]
    if own_layout:
        fields = fields[1:3] + fields[:1] + fields[3:]
        with open(os.path.join(folder, "fixations.dtype"), "w",
                  encoding="utf-8") as f:
            f.write("[\n" + "".join(f'("{n}", "{t[1:] == "i4" and "int32" or t[1:] == "i8" and "int64" or "float32"}"),\n'
                                    for n, t in fields) + "]\n")
    events = []
    for k, (start, end) in enumerate(spans):
        if saccades and k:
            events.append((0, spans[k - 1][1], start))
        events.append((1, start, end))
    rows = np.zeros(len(events), dtype=fields)
    for row, (kind, start, end) in zip(rows, events):
        row["event_type"] = kind
        row["start_timestamp_ns"] = START_NS + int(round(start * 1e9))
        row["end_timestamp_ns"] = START_NS + int(round(end * 1e9))
        row["mean_gaze_x"], row["mean_gaze_y"] = 111.0, 222.0
    rows.tofile(os.path.join(folder, "fixations ps1.raw"))
    rows["start_timestamp_ns"].astype("<i8").tofile(
        os.path.join(folder, "fixations ps1.time"))


def write_info(folder, recording_id=RECORDING_ID, start_ns=START_NS,
               seconds=4.0, wearer="Ada") -> None:
    """The phone's info.json and wearer.json for a recording folder
    (`wearer` None: no wearer file)."""
    with open(os.path.join(folder, "info.json"), "w", encoding="utf-8") as f:
        json.dump({"recording_id": recording_id, "start_time": int(start_ns),
                   "duration": int(seconds * 1e9),
                   "module_serial_number": "619453",
                   "app_version": "2.9.31-prod"}, f)
    if wearer is not None:
        with open(os.path.join(folder, "wearer.json"), "w",
                  encoding="utf-8") as f:
            json.dump({"uuid": "made-up-wearer", "name": wearer}, f)


# --- the eyes -------------------------------------------------------------------
# Two made-up eye cameras, each below and in front of its eye and looking
# back at it, and two eyes that turn and whose pupils change size. The
# eye video shows each pupil as a white disc where a plain pinhole camera
# (`eye_pixel`, written out here, not taken from the program) sees it,
# the left eye in the left half. A bar along the top of every picture
# gives the picture's number (`eye_picture_number`).

EYE_HZ = 200.0
EYE_FRAME = (384, 192)
EYE_FOCAL = 150.0
EYE_CENTRES = {"left": (-32.0, 14.0, -34.0), "right": (32.0, 14.0, -34.0)}
EYE_CAMERA_PLACES = {"left": (-20.0, 34.0, -4.0), "right": (22.0, 33.0, -5.0)}
PUPIL_OUT_MM = 12.0        # pupil's distance from the eyeball's centre
                           # (must be the program's: test_eyes checks the
                           # drawn outline lands on this pupil)
BAR_ROWS, BAR_STEP, BAR_COUNT = 8, 8, 48


def eye_camera(side):
    """(rotation, place): the camera's axes as columns, and where it is,
    in the scene camera's frame (x right, y down, z forward; mm)."""
    place = np.float64(EYE_CAMERA_PLACES[side])
    ahead = np.float64(EYE_CENTRES[side]) + [0, 0, PUPIL_OUT_MM] - place
    ahead /= np.linalg.norm(ahead)
    right = np.cross([0.0, 1.0, 0.0], ahead)
    right /= np.linalg.norm(right)
    return np.stack([right, np.cross(ahead, right), ahead], axis=1), place


def eye_pixel(side, point_mm):
    """Where that eye's camera sees a point (pixels in its own half), and
    how far in front of the camera the point is (mm)."""
    rotation, place = eye_camera(side)
    x, y, z = rotation.T @ (np.float64(point_mm) - place)
    half = EYE_FRAME[0] / 4
    return (np.float64([EYE_FOCAL * x / z + half, EYE_FOCAL * y / z + half]),
            float(z))


def eye_at(side, seconds) -> dict:
    """The made-up eye at a moment: where it points, its pupil's size
    (the two eyes differ, so one taken for the other shows), its lids."""
    left = side == "left"
    yaw = 0.25 * np.sin(2 * np.pi * seconds) + (0.0 if left else 0.06)
    pitch = 0.10 * np.cos(2 * np.pi * seconds)
    axis = np.float64([np.sin(yaw) * np.cos(pitch), np.sin(pitch),
                       np.cos(yaw) * np.cos(pitch)])
    return {"centre": np.float64(EYE_CENTRES[side]), "axis": axis,
            "pupil_mm": 3.0 + seconds if left else 5.5 - 0.5 * seconds,
            "lid_top": 0.45 if left else 0.50,
            "lid_bottom": -0.35 if left else -0.30,
            "aperture_mm": 9.0 if left else 9.5}


def pupil_seen(side, seconds):
    """(centre pixel in that eye's half, radius in pixels) of the pupil's
    disc in the made-up eye video."""
    eye = eye_at(side, seconds)
    pixel, depth = eye_pixel(side, eye["centre"] + PUPIL_OUT_MM * eye["axis"])
    return pixel, EYE_FOCAL * eye["pupil_mm"] / 2 / depth


def eye_picture(number) -> np.ndarray:
    seconds = number / EYE_HZ
    picture = np.full((EYE_FRAME[1], EYE_FRAME[0], 3), 70, np.uint8)
    for side, offset in (("left", 0), ("right", EYE_FRAME[0] // 2)):
        (x, y), radius = pupil_seen(side, seconds)
        cv2.circle(picture, (int(round(x)) + offset, int(round(y))),
                   int(round(radius)), (255, 255, 255), -1)
    picture[:2 * BAR_ROWS] = 0
    for row, value in ((0, number % BAR_COUNT), (1, number // BAR_COUNT)):
        picture[row * BAR_ROWS:(row + 1) * BAR_ROWS,
                value * BAR_STEP:(value + 1) * BAR_STEP] = 255
    return picture


def eye_picture_number(picture) -> int:
    """The number written along the top of a made-up eye picture."""
    gray = picture[:, :, 1].astype(float)
    values = []
    for row in (0, 1):
        strip = gray[row * BAR_ROWS + 2:(row + 1) * BAR_ROWS - 2].mean(axis=0)
        values.append(int(np.argmax(
            strip[:BAR_COUNT * BAR_STEP].reshape(BAR_COUNT, BAR_STEP)
            .mean(axis=1))))
    return values[1] * BAR_COUNT + values[0]


def eye_fields(lids=True) -> list:
    fields = []
    for side in ("left", "right"):
        fields.append(f"pupil_diameter_{side}_mm")
        fields += [f"eyeball_center_{side}_{a}" for a in "xyz"]
        fields += [f"optical_axis_{side}_{a}" for a in "xyz"]
    if lids:
        for side in ("left", "right"):
            fields += [f"eyelid_angle_top_{side}",
                       f"eyelid_angle_bottom_{side}",
                       f"eyelid_aperture_{side}_mm"]
    return fields


def write_eyes(folder, seconds=1.5, video=True, state=True, lids=True,
               calibration=True, lead=0.0) -> str:
    """Add the eye cameras' files to a folder of phone files: the eye
    video and its timestamps, the eye-state file (with or without the
    eyelid fields) and the calibration. One picture and one sample every
    1 / EYE_HZ s, the first `lead` seconds before START_NS (in a real
    recording the eye files and the scene video do not start together).
    Picture and sample number n are the made-up eyes at n / EYE_HZ s."""
    from gaze_items import recording
    os.makedirs(folder, exist_ok=True)
    count = int(round(seconds * EYE_HZ))
    stamps = (START_NS - int(lead * 1e9)
              + np.arange(count) * int(1e9 / EYE_HZ)).astype("<i8")
    if video:
        writer = cv2.VideoWriter(
            os.path.join(folder, "Neon Sensor Module v1 ps1.mp4"),
            cv2.VideoWriter_fourcc(*"mp4v"), EYE_HZ, EYE_FRAME)
        for number in range(count):
            writer.write(eye_picture(number))
        writer.release()
        stamps.tofile(os.path.join(folder, "Neon Sensor Module v1 ps1.time"))
    if state:
        fields = eye_fields(lids)
        with open(os.path.join(folder, "eye_state.dtype"), "w",
                  encoding="utf-8") as f:
            f.write("[\n" + "".join(f'("{name}", "float32"),\n'
                                    for name in fields) + "]\n")
        rows = np.zeros(count, dtype=[(name, "<f4") for name in fields])
        for number in range(count):
            for side in ("left", "right"):
                eye = eye_at(side, number / EYE_HZ)
                rows[number][f"pupil_diameter_{side}_mm"] = eye["pupil_mm"]
                for k, a in enumerate("xyz"):
                    rows[number][f"eyeball_center_{side}_{a}"] = \
                        eye["centre"][k]
                    rows[number][f"optical_axis_{side}_{a}"] = eye["axis"][k]
                if lids:
                    rows[number][f"eyelid_angle_top_{side}"] = eye["lid_top"]
                    rows[number][f"eyelid_angle_bottom_{side}"] = \
                        eye["lid_bottom"]
                    rows[number][f"eyelid_aperture_{side}_mm"] = \
                        eye["aperture_mm"]
        rows.tofile(os.path.join(folder, "eye_state ps1.raw"))
        stamps.tofile(os.path.join(folder, "eye_state ps1.time"))
    if calibration:
        record = np.zeros(1, dtype=recording._CALIBRATION)
        record["scene_camera_matrix"] = [[800, 0, 400], [0, 800, 300],
                                         [0, 0, 1]]
        record["scene_extrinsics_affine_matrix"] = np.eye(4)
        half = EYE_FRAME[0] / 4
        for side in ("left", "right"):
            rotation, place = eye_camera(side)
            pose = np.eye(4)
            pose[:3, :3], pose[:3, 3] = rotation, place
            record[f"{side}_camera_matrix"] = [[EYE_FOCAL, 0, half],
                                               [0, EYE_FOCAL, half],
                                               [0, 0, 1]]
            record[f"{side}_extrinsics_affine_matrix"] = pose
        record.tofile(os.path.join(folder, "calibration.bin"))
    return folder


def write_blinks(folder, spans, own_layout=False, others=(),
                 in_order=True) -> None:
    """Add the glasses' blink file to a folder of phone files: one blink
    per (start, end) seconds in `spans`. `others`: (start, end) of rows
    of another event type, which are not blinks. `own_layout` writes
    blinks.dtype with the fields in another order. `in_order` False
    writes the rows as given instead of by their start."""
    fields = [("event_type", "<i4"), ("start_timestamp_ns", "<i8"),
              ("end_timestamp_ns", "<i8")]
    if own_layout:
        fields = fields[1:] + fields[:1]
        with open(os.path.join(folder, "blinks.dtype"), "w",
                  encoding="utf-8") as f:
            f.write("[\n" + "".join(
                f'("{name}", "{"int32" if kind == "<i4" else "int64"}"),\n'
                for name, kind in fields) + "]\n")
    events = [(4, s, e) for s, e in spans] + [(9, s, e) for s, e in others]
    if in_order:
        events.sort(key=lambda e: e[1])
    rows = np.zeros(len(events), dtype=fields)
    for row, (kind, start, end) in zip(rows, events):
        row["event_type"] = kind
        row["start_timestamp_ns"] = START_NS + int(round(start * 1e9))
        row["end_timestamp_ns"] = START_NS + int(round(end * 1e9))
    rows.tofile(os.path.join(folder, "blinks ps1.raw"))
    rows["start_timestamp_ns"].astype("<i8").tofile(
        os.path.join(folder, "blinks ps1.time"))


MOTION_HZ = 100.0


def heading_at(headings, seconds) -> float:
    """The head's turn (degrees, about the vertical) at `seconds`, for
    `headings` [(seconds, degrees), ...]: steady between the times
    given, held before the first and after the last."""
    times, degrees = zip(*headings)
    return float(np.interp(seconds, times, degrees))


def write_motion(folder, headings, seconds=4.0, own_layout=False,
                 zeros=0) -> None:
    """Add the glasses' movement file (imu ps1.raw) to a recording
    folder: MOTION_HZ samples a second from the first frame's time, the
    head turning about the vertical as `headings` says (heading_at).
    `own_layout` writes imu.dtype with the fields in another order (the
    file must then be read by it); `zeros` puts that many all-zero
    samples (no orientation) first."""
    fields = ([("timestamp_ns", "<i8")]
              + [(f"gyro_{axis}", "<f4") for axis in "xyz"]
              + [(f"accel_{axis}", "<f4") for axis in "xyz"]
              + [(f"quaternion_{part}", "<f4") for part in "wxyz"])
    if own_layout:
        fields = fields[:1] + fields[7:] + fields[1:7]
        with open(os.path.join(folder, "imu.dtype"), "w",
                  encoding="utf-8") as f:
            f.write(repr([(name, kind.replace("<i8", "int64").replace(
                "<f4", "float32")) for name, kind in fields]))
    count = int(seconds * MOTION_HZ)
    rows = np.zeros(count, dtype=np.dtype(fields))
    at = np.arange(count) / MOTION_HZ
    rows["timestamp_ns"] = START_NS + (at * 1e9).astype(np.int64)
    turn = np.radians([heading_at(headings, t) for t in at])
    rows["quaternion_w"], rows["quaternion_z"] = np.cos(turn / 2), np.sin(turn / 2)
    rows["gyro_z"] = np.degrees(np.gradient(turn, at))
    rows["accel_y"] = 1.0
    if zeros:
        rows = np.concatenate([np.zeros(zeros, dtype=rows.dtype), rows])
        rows["timestamp_ns"][:zeros] = START_NS
    rows.tofile(os.path.join(folder, "imu ps1.raw"))
