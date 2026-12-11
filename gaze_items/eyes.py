"""
The eyes: the glasses' eye-camera video, what the glasses worked out
about each eye, and pictures that put the two together.

Files used, among the phone's files (recording.data_folder):
  Neon Sensor Module v1 ps1.mp4   both eye cameras side by side, 384 x
                                  192, about 200 pictures a second
  Neon Sensor Module v1 ps1.time  int64 nanoseconds per picture
  eye_state ps1.raw, .time        per sample and eye: pupil diameter
                                  (mm), the eyeball's centre and the
                                  direction the eye points (the "optical
                                  axis"), and in newer recordings the
                                  eyelids' angles and opening
  eye_state.dtype                 that file's fields, in order
  calibration.bin                 where each eye camera sits and how its
                                  lens maps (recording.calibration)

Three pictures (`panel` stacks whichever are asked for):
  the eyes        the eye video's picture for a moment (`Eyes.picture`)
  the overlay     drawn on it (`draw_overlay`): each pupil's outline and
                  each eye's upper and lower lid, placed FROM THE DATA,
                  so they sit on the real pupil and lids only if the
                  data agree with the video
  pupil size      no video: two discs the size of the pupils
                  (`pupil_picture`), left eye on the left

How the data are put on the picture. Eyeball centre and optical axis
are in millimetres in the scene camera's frame (x right, y down, z
forward, as Pupil document). Pupil Labs do not publish how to draw them
on the eye video; what is here was worked out on five real recordings
(2 Dec 2026, Companion 2.9.31 and 2.9.54, one wearer, one module),
comparing with the pupil found by its darkness in 300 pictures spread
over each:
  - calibration.bin's eye-camera matrix places the camera in the scene
    camera's frame (camera to scene), the LEFT eye is the left half of
    the picture, and nothing is flipped. Of the 32 ways of reading it
    (which eye, which direction, which flip; tried on one of the five)
    this one misses the seen pupil by 2 to 4 pixels; the next best by
    8 or more.
  - the pupil sits PUPIL_FROM_CENTRE_MM from the eyeball's centre along
    the optical axis. 12 mm is the distance at which the drawn pupil
    MOVES as the seen one does when the eye turns (least scatter about
    its own steady offset, all five recordings and both eyes together;
    11.75 to 12.25 do as well, 10.4 and 13 clearly worse). It is this
    program's estimate, not Pupil's. It is deliberately not chosen to
    make the drawn pupil sit ON the seen one: see the next point.
  - what is left is a STEADY offset, the same in all five recordings:
    the drawn pupil is about 3 pixels (0.5 mm) to the nose side of the
    seen one in the left eye and about 10 pixels (1.7 mm) in the right.
    That is in the data, not the drawing. In all five the two eyeball
    centres are 63.0 mm apart, which is the eye distance the Companion
    app assumes when the wearer's profile gives none (info.json:
    "wearer_ied": 63.0). Eyes further apart than that would be drawn
    too near the nose, as these are. An earlier version used 13 mm,
    which hid the left eye's offset and not the right's.
  - a lid is drawn as the arc where a plane through the eyeball's
    centre, tilted by the lid's angle about the left-right axis, meets a
    ball of the same radius. How far the arc runs to each side
    (LID_REACH) is a drawing choice; the data give only the angle.
"""

import ast
import collections
import glob
import os

import cv2
import numpy as np

from gaze_items import recording

EYE_VIDEO = "Neon Sensor Module v1 ps*.mp4"
EYE_TIMES = "Neon Sensor Module v1 ps*.time"
SIDES = ("left", "right")
HALF_WIDTH = 192                         # one eye's share of the picture
HALF_X = {"left": 0, "right": HALF_WIDTH}
PUPIL_FROM_CENTRE_MM = 12.0
LID_REACH = np.radians(50)               # a lid arc's half-width
MAX_GAP_SECONDS = 0.05     # a picture or sample further off in time than
                           # this is not shown for the moment asked for
STEP_AHEAD = 60            # pictures read through instead of seeking
COLOURS = {"pupil": (80, 255, 80), "top": (255, 170, 60),
           "bottom": (255, 90, 255)}                    # BGR
PX_PER_MM = 14.0           # the pupil-size picture's scale
PUPIL_HEIGHT = 150         # its height

Eye = collections.namedtuple(
    "Eye", "centre axis pupil_mm lid_top lid_bottom aperture_mm")
Eye.__doc__ = """One eye at one moment. centre, axis: (3,) arrays, mm
and a unit direction, scene camera frame. lid_top, lid_bottom: radians
above straight ahead (None when the recording has no eyelid data)."""
Camera = collections.namedtuple("Camera", "matrix distortion rotation place")
Camera.__doc__ = """An eye camera: its lens (matrix, distortion) and its
pose in the scene camera's frame (rotation's columns are the camera's
axes; place is where it sits, mm)."""


class EyeError(ValueError):
    pass


def cameras(data_path) -> dict:
    """{side: Camera} from the recording's calibration; {} without one."""
    record = recording.calibration(data_path)
    if record is None:
        return {}
    out = {}
    for side in SIDES:
        pose = np.float64(record[f"{side}_extrinsics_affine_matrix"])
        out[side] = Camera(np.float64(record[f"{side}_camera_matrix"]),
                           np.float64(
                               record[f"{side}_distortion_coefficients"]),
                           pose[:3, :3], pose[:3, 3])
    return out


def project(points_mm, camera) -> np.ndarray:
    """Points in the scene camera's frame (mm) -> pixels in that eye
    camera's own picture (one half of the eye video). NaN for points
    behind the camera."""
    points = np.float64(points_mm).reshape(-1, 3)
    seen = (points - camera.place) @ camera.rotation
    out = np.full((len(points), 2), np.nan)
    front = seen[:, 2] > 1e-6
    if front.any():
        pixels, _ = cv2.projectPoints(
            seen[front].reshape(-1, 1, 3), np.zeros(3), np.zeros(3),
            camera.matrix, camera.distortion)
        out[front] = pixels.reshape(-1, 2)
    return out


def pupil_centre(eye) -> np.ndarray:
    return eye.centre + PUPIL_FROM_CENTRE_MM * eye.axis


def pupil_ring(eye, points=48) -> np.ndarray:
    """The pupil's edge in space: a circle of its diameter, facing along
    the optical axis."""
    axis = eye.axis / np.linalg.norm(eye.axis)
    across = np.cross(axis, [0.0, 1.0, 0.0])
    across /= np.linalg.norm(across)
    up = np.cross(axis, across)
    turn = np.linspace(0, 2 * np.pi, points, endpoint=False)
    return pupil_centre(eye) + eye.pupil_mm / 2 * (
        np.outer(np.cos(turn), across) + np.outer(np.sin(turn), up))


def lid_arc(eye, angle, points=40) -> np.ndarray:
    """A lid's edge in space, for a lid `angle` radians above straight
    ahead (y is down, so up is -y)."""
    sweep = np.linspace(-LID_REACH, LID_REACH, points)
    direction = np.stack([np.sin(sweep), -np.sin(angle) * np.cos(sweep),
                          np.cos(angle) * np.cos(sweep)], axis=1)
    return eye.centre + PUPIL_FROM_CENTRE_MM * direction


def outlines(eye, camera) -> dict:
    """{"pupil" | "top" | "bottom": (n, 2) pixels in that eye's half}.
    Lids are left out when the recording has none."""
    out = {"pupil": project(pupil_ring(eye), camera)}
    if eye.lid_top is not None and eye.lid_bottom is not None:
        out["top"] = project(lid_arc(eye, eye.lid_top), camera)
        out["bottom"] = project(lid_arc(eye, eye.lid_bottom), camera)
    return out


def draw_overlay(picture, state, eye_cameras, zoom=1.0) -> np.ndarray:
    """Draw each eye's outlines on the eye video's picture (in place;
    `zoom` when the picture has been enlarged). Returns the picture."""
    for side in SIDES:
        eye, camera = state.get(side), eye_cameras.get(side)
        if eye is None or camera is None:
            continue
        for part, line in outlines(eye, camera).items():
            if np.isnan(line).any():
                continue
            placed = np.int32(np.round((line + [HALF_X[side], 0]) * zoom))
            cv2.polylines(picture, [placed], part == "pupil", COLOURS[part],
                          1, cv2.LINE_AA)
    return picture


def pupil_picture(state, width=2 * HALF_WIDTH) -> np.ndarray:
    """Two discs the size of the pupils (PX_PER_MM pixels to the
    millimetre), the left eye's on the left, each with its diameter
    written under it."""
    shown = np.full((PUPIL_HEIGHT, width, 3), 28, np.uint8)
    for side in SIDES:
        x = int(width * (0.25 if side == "left" else 0.75))
        eye = state.get(side) if state else None
        known = eye is not None and np.isfinite(eye.pupil_mm)
        if known:
            radius = int(round(eye.pupil_mm / 2 * PX_PER_MM))
            cv2.circle(shown, (x, 62), radius, (12, 12, 12), -1, cv2.LINE_AA)
            cv2.circle(shown, (x, 62), radius, (235, 235, 235), 1,
                       cv2.LINE_AA)
        text = (f"{side[0].upper()}  {eye.pupil_mm:.1f} mm" if known
                else f"{side[0].upper()}  no data")
        size = cv2.getTextSize(text, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1)[0]
        cv2.putText(shown, text, (x - size[0] // 2, PUPIL_HEIGHT - 10),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.5, (235, 235, 235), 1,
                    cv2.LINE_AA)
    return shown


def panel(eyes, seconds, show_eyes, overlay, pupils):
    """The picture for the viewer's eye panel at `seconds`: the eye
    video (with the overlay if asked) above the pupil-size discs,
    whichever are asked for and can be had; None when nothing is."""
    state = eyes.state(seconds) if (overlay or pupils) else None
    parts = []
    if show_eyes and eyes.has_video:
        picture = eyes.picture(seconds)
        if picture is None:
            picture = np.zeros((HALF_WIDTH, 2 * HALF_WIDTH, 3), np.uint8)
        elif overlay and state:
            draw_overlay(picture, state, eyes.cameras)
        parts.append(picture)
    if pupils and eyes.has_state:
        parts.append(pupil_picture(state))
    return np.vstack(parts) if parts else None


def _one(data_path, pattern):
    found = sorted(glob.glob(os.path.join(data_path, pattern)))
    return found[0] if len(found) == 1 else None


def _nearest(times, seconds):
    """Index of the time nearest `seconds`, or None when the nearest is
    further off than MAX_GAP_SECONDS."""
    if len(times) == 0:
        return None
    i = int(np.clip(np.searchsorted(times, seconds), 1, len(times) - 1))
    i = i if abs(times[i] - seconds) < abs(times[i - 1] - seconds) else i - 1
    return i if abs(times[i] - seconds) <= MAX_GAP_SECONDS else None


class Eyes:
    """A recording's eye video and eye states. Times are seconds from
    the scene video's first frame, as everywhere else."""

    def __init__(self, rec):
        data = rec.data_path
        self.cameras = cameras(data)
        self.video_path = _one(data, EYE_VIDEO)
        times = _one(data, EYE_TIMES)
        self.picture_times = np.zeros(0)
        if self.video_path and times:
            self.picture_times = (np.fromfile(times, dtype="<i8")
                                  - rec.zero_ns) / 1e9
        self.has_video = len(self.picture_times) > 0
        self.states, self.state_times = self._read_states(data, rec)
        self.has_state = len(self.state_times) > 0
        self.has_lids = self.has_state and (
            "eyelid_angle_top_left" in self.states.dtype.names)
        self.can_overlay = (self.has_video and self.has_state
                            and bool(self.cameras))
        self._cap = None
        self._next = 0

    @staticmethod
    def _read_states(data, rec):
        raw, times = _one(data, "eye_state ps*.raw"), _one(
            data, "eye_state ps*.time")
        none = (np.zeros(0), np.zeros(0))
        if not raw or not times:
            return none
        try:
            with open(os.path.join(data, "eye_state.dtype"),
                      encoding="utf-8") as f:
                layout = np.dtype([tuple(field) for field in
                                   ast.literal_eval(f.read())])
            states = np.fromfile(raw, dtype=layout)
            stamps = np.fromfile(times, dtype="<i8")
        except (OSError, ValueError, SyntaxError, TypeError):
            return none
        if len(states) != len(stamps) or (
                "pupil_diameter_left_mm" not in (layout.names or ())):
            return none
        return states, (stamps - rec.zero_ns) / 1e9

    def why_not(self) -> str:
        """What is missing, in words; "" when everything is there."""
        missing = []
        if not self.has_video:
            missing.append("no eye video")
        if not self.has_state:
            missing.append("no eye-state file (pupil size, eye position)")
        if not self.cameras:
            missing.append("no camera calibration")
        return ("This recording has " + ", ".join(missing) + "."
                if missing else "")

    def picture_index(self, seconds):
        return _nearest(self.picture_times, seconds)

    def picture(self, seconds):
        """The eye video's picture nearest `seconds` (BGR), or None."""
        index = self.picture_index(seconds) if self.has_video else None
        if index is None:
            return None
        if self._cap is None:
            self._cap = cv2.VideoCapture(self.video_path)
            self._next = 0
        ahead = index - self._next
        if 0 <= ahead <= STEP_AHEAD:           # reading on is far quicker
            for _ in range(ahead):             # than seeking
                self._cap.grab()
        else:
            self._cap.set(cv2.CAP_PROP_POS_FRAMES, index)
        ok, frame = self._cap.read()
        self._next = index + 1
        return frame if ok else None

    def state(self, seconds) -> dict:
        """{side: Eye} for the sample nearest `seconds`; {} when there is
        none near."""
        index = _nearest(self.state_times, seconds) if self.has_state else None
        if index is None:
            return {}
        row, out = self.states[index], {}
        for side in SIDES:
            lids = ((float(row[f"eyelid_angle_top_{side}"]),
                     float(row[f"eyelid_angle_bottom_{side}"]),
                     float(row[f"eyelid_aperture_{side}_mm"]))
                    if self.has_lids else (None, None, None))
            out[side] = Eye(
                np.float64([row[f"eyeball_center_{side}_{a}"] for a in "xyz"]),
                np.float64([row[f"optical_axis_{side}_{a}"] for a in "xyz"]),
                float(row[f"pupil_diameter_{side}_mm"]), *lids)
        return out

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
