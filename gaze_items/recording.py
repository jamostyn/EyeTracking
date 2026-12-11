"""
Read a Pupil Labs Neon recording as it comes off the phone (the "native"
folder: no Pupil Cloud, no Neon Player export needed).

The recording folder is either the phone's folder itself, or a folder
from this program's own Recordings (catalog.py) that keeps the phone's
folder inside it as "neon": `data_folder` says where the phone's files
are, and `Recording.path` stays the outer folder, where everything this
program adds is written.

Files used, all among the phone's files:
  Neon Scene Camera v1 ps1.mp4    the scene video
  Neon Scene Camera v1 ps1.time   one int64 per video frame: when it was
                                  taken, nanoseconds since 1970
  gaze ps1.raw                    float32 x, y per gaze sample, in scene
                                  video pixels (gaze.dtype says so)
  gaze ps1.time                   int64 nanoseconds per gaze sample
  worn ps1.raw                    uint8 per gaze sample: glasses on (optional)
  calibration.bin                 the scene camera's lens: its camera
                                  matrix and distortion coefficients
                                  (optional; used to undo the lens's curve)
  info.json                       the recording's id (optional)

Times are handed out in SECONDS SINCE THE FIRST VIDEO FRAME, so they read
like a position in the video; `start_unix` turns them back into clock time.
Gaze taken before the first frame has a small negative time. Observed on
recordings made 2 Dec 2026 (Companion app 2.9.31): 200 gaze samples and
30 frames a second, 1600 x 1200 video.
"""

import ast
import collections
import glob
import json
import os

import numpy as np

# The names Pupil's own exports give these columns: the first two as in
# Neon Player's gaze_positions_on_surface and surface_positions files,
# the start and end as in fixations.csv and blinks.csv of Pupil's
# timeseries export (docs.pupil-labs.com/neon/data-collection/data-format,
# both read 3 Dec 2026). Every csv this program writes carries them, so
# its rows can be matched to Pupil's by timestamp.
ID_COLUMN = "recording id"
STAMP_COLUMN = "timestamp [ns]"
START_COLUMN = "start timestamp [ns]"
END_COLUMN = "end timestamp [ns]"

# In a folder brought in from the inbox (catalog.py), the phone's own
# files are kept untouched in this subfolder.
RAW_FOLDER = "neon"
SCENE_VIDEO = "Neon Scene Camera v1 ps*.mp4"

# calibration.bin, as Pupil Labs lay it out (their pl-neon-recording
# library): 803 bytes. Checked 2 Dec 2026 against a real file: the size
# matches and the serial in it is the module serial in info.json.
_CALIBRATION = np.dtype([
    ("version", "u1"), ("serial", "S6"),
    ("scene_camera_matrix", "(3,3)d"),
    ("scene_distortion_coefficients", "8d"),
    ("scene_extrinsics_affine_matrix", "(4,4)d"),
    ("right_camera_matrix", "(3,3)d"),
    ("right_distortion_coefficients", "8d"),
    ("right_extrinsics_affine_matrix", "(4,4)d"),
    ("left_camera_matrix", "(3,3)d"),
    ("left_distortion_coefficients", "8d"),
    ("left_extrinsics_affine_matrix", "(4,4)d"),
    ("crc", "u4")])


class RecordingError(ValueError):
    """The folder is not a recording this can read; the message says what
    is missing in words a researcher can act on."""


class Recording:
    def __init__(self, path, video_path, frame_times, gaze_times, gaze_xy,
                 worn, start_unix, gaze_ns=None, camera_matrix=None,
                 distortion=None, recording_id="", zero_ns=None,
                 frame_ns=None, data_path=None):
        self.path = path
        self.video_path = video_path
        self.frame_times = frame_times        # seconds, one per frame
        self.gaze_times = gaze_times          # seconds, one per sample
        self.gaze_xy = gaze_xy                # (n, 2) scene pixels
        self.raw_gaze_xy = None               # the glasses' own, once
                                              # gaze_xy has been corrected
                                              # (calibrate.py)
        self.worn = worn                      # (n,) bool
        self.start_unix = start_unix          # seconds since 1970 at time 0
        self.gaze_ns = gaze_ns                # the samples' own timestamps
        self.camera_matrix = camera_matrix    # 3 x 3, or None if unknown
        self.distortion = distortion          # 8 coefficients, or None
        self.recording_id = recording_id
        # The first frame's own timestamp: time 0, exactly.
        self.zero_ns = (int(round(start_unix * 1e9)) if zero_ns is None
                        else int(zero_ns))
        self.frame_ns = frame_ns              # the frames' own timestamps
        self.data_path = data_path or path    # where the phone's files are

    def ns_at(self, seconds) -> int:
        """A time in this recording as a timestamp on the recording's own
        clock: nanoseconds since 1970, the number Pupil's files carry as
        "timestamp [ns]". Exact for the time of a sample or a frame."""
        return self.zero_ns + int(round(float(seconds) * 1e9))

    def sample_ns(self, index) -> int:
        """A gaze sample's own timestamp."""
        if self.gaze_ns is not None:
            return int(self.gaze_ns[index])
        return self.ns_at(self.gaze_times[index])

    def frame_stamp(self, index) -> int:
        """A video frame's own timestamp."""
        if self.frame_ns is not None:
            return int(self.frame_ns[index])
        return self.ns_at(self.frame_times[index])

    def frame_at(self, seconds):
        """The index of the frame on show at each of `seconds` (the last
        frame taken at or before it; the first frame for earlier times)."""
        index = np.searchsorted(self.frame_times, seconds, side="right") - 1
        return np.clip(index, 0, len(self.frame_times) - 1)


def _one(path, pattern, what):
    found = sorted(glob.glob(os.path.join(path, pattern)))
    if not found:
        raise RecordingError(
            f"No {what} in {path} (looked for \"{pattern}\"). It should be "
            "the recording's own folder, as exported from the Neon "
            "Companion app.")
    if len(found) > 1:
        raise RecordingError(
            f"{path} has {len(found)} files matching \"{pattern}\": a "
            "recording in several parts. Only single-part recordings are "
            "read so far.")
    return found[0]


def data_folder(path) -> str:
    """Where a recording folder's phone files are: its "neon" subfolder
    when that holds the scene video, else the folder itself."""
    inner = os.path.join(path, RAW_FOLDER)
    if glob.glob(os.path.join(inner, SCENE_VIDEO)):
        return inner
    return path


def calibration(data_path):
    """The whole calibration record (scene and eye cameras) from the
    phone's files, or None when there is none that can be read."""
    try:
        data = np.fromfile(os.path.join(data_path, "calibration.bin"),
                           dtype=_CALIBRATION)
    except (OSError, ValueError):
        return None
    return data[0] if len(data) == 1 else None


def _calibration(path):
    """(camera matrix, distortion coefficients) of the scene camera, or
    (None, None) when the recording has no readable calibration."""
    data = calibration(path)
    if data is None:
        return None, None
    return (data["scene_camera_matrix"].copy(),
            data["scene_distortion_coefficients"].copy())


def info(data_path) -> dict:
    """What the phone wrote about the recording (info.json), with the
    wearer's name added as "wearer_name" when wearer.json gives it. {}
    when there is no readable info.json."""
    try:
        with open(os.path.join(data_path, "info.json"),
                  encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            return {}
    except (OSError, ValueError):
        return {}
    try:
        with open(os.path.join(data_path, "wearer.json"),
                  encoding="utf-8") as f:
            data["wearer_name"] = str(json.load(f).get("name", ""))
    except (OSError, ValueError, AttributeError):
        pass
    return data


def _recording_id(path) -> str:
    return str(info(path).get("recording_id", ""))


def load(path) -> Recording:
    if not os.path.isdir(path):
        raise RecordingError(f"{path} is not a folder.")
    outer, path = path, data_folder(path)
    video = _one(path, SCENE_VIDEO, "scene video")
    frame_ns = np.fromfile(
        _one(path, "Neon Scene Camera v1 ps*.time", "scene video timestamps"),
        dtype="<i8")
    gaze_ns = np.fromfile(_one(path, "gaze ps*.time", "gaze timestamps"),
                          dtype="<i8")
    xy = np.fromfile(_one(path, "gaze ps*.raw", "gaze file"), dtype="<f4")
    if len(xy) != 2 * len(gaze_ns):
        raise RecordingError(
            f"The gaze file holds {len(xy)} numbers for {len(gaze_ns)} "
            "samples; expected two (x, y) per sample.")
    if len(frame_ns) == 0 or len(gaze_ns) == 0:
        raise RecordingError(f"{path} has no video frames or no gaze.")
    worn_files = glob.glob(os.path.join(path, "worn ps*.raw"))
    worn = (np.fromfile(worn_files[0], dtype=np.uint8) > 0
            if len(worn_files) == 1 else np.ones(len(gaze_ns), bool))
    if len(worn) != len(gaze_ns):
        worn = np.ones(len(gaze_ns), bool)
    zero = int(frame_ns[0])
    camera_matrix, distortion = _calibration(path)
    return Recording(outer, video, (frame_ns - zero) / 1e9,
                     (gaze_ns - zero) / 1e9, xy.reshape(-1, 2), worn,
                     zero / 1e9, gaze_ns, camera_matrix, distortion,
                     _recording_id(path), zero, frame_ns, path)


# One fixation as the glasses' own software found it: start and end in
# seconds from the first frame and as the recording's own timestamps,
# and the mean gaze position during it (scene pixels).
Fixation = collections.namedtuple("Fixation", "start end start_ns end_ns x y")

# fixations.dtype as the Companion app wrote it on 2 Dec 2026 (app
# 2.9.31), used when a recording lacks that file. event_type 1 is a
# fixation, 0 the saccade between two.
_FIXATIONS = [("event_type", "int32"), ("start_timestamp_ns", "int64"),
              ("end_timestamp_ns", "int64"), ("start_gaze_x", "float32"),
              ("start_gaze_y", "float32"), ("end_gaze_x", "float32"),
              ("end_gaze_y", "float32"), ("mean_gaze_x", "float32"),
              ("mean_gaze_y", "float32"), ("amplitude_pixels", "float32"),
              ("amplitude_angle_deg", "float32"),
              ("mean_velocity", "float32"), ("max_velocity", "float32")]
FIXATION_EVENT = 1


# One blink as the glasses' own software found it: start and end in
# seconds from the first frame and as the recording's own timestamps.
Blink = collections.namedtuple("Blink", "start end start_ns end_ns")

# blinks.dtype as the Companion app wrote it on 2 Dec 2026 (app 2.9.31).
# Every row of the five recordings looked at had event_type 4.
_BLINKS = [("event_type", "int32"), ("start_timestamp_ns", "int64"),
           ("end_timestamp_ns", "int64")]
BLINK_EVENT = 4


def _events(rec, name, layout):
    """The rows of one of the Companion app's event files ("fixations",
    "blinks"), read by the file's own description of its fields
    (<name>.dtype) or, without one, by `layout`. None when the recording
    has no such file. Raises RecordingError when it cannot be read."""
    found = sorted(glob.glob(os.path.join(rec.data_path,
                                          f"{name} ps*.raw")))
    if len(found) != 1:
        return None
    try:
        with open(os.path.join(rec.data_path, f"{name}.dtype"),
                  encoding="utf-8") as f:
            layout = [tuple(field) for field in ast.literal_eval(f.read())]
    except (OSError, ValueError, SyntaxError):
        pass
    try:
        rows = np.fromfile(found[0], dtype=np.dtype(layout))
        rows["event_type"], rows["start_timestamp_ns"]     # must be there
        rows["end_timestamp_ns"]
        return rows
    except (TypeError, ValueError, KeyError, OSError) as e:
        raise RecordingError(
            f"The {name} file in {rec.path} cannot be read: {e!r}.") from e


def blinks(rec):
    """The recording's blinks, in order, from the file the Companion app
    writes with the recording (the glasses' own blink detector, which
    works from how far the eyelids are open). None when the recording
    has no such file: older app versions, or eye state switched off.
    Raises RecordingError when the file cannot be read."""
    rows = _events(rec, "blinks", _BLINKS)
    if rows is None:
        return None
    kept = rows[rows["event_type"] == BLINK_EVENT]
    return [Blink((int(r["start_timestamp_ns"]) - rec.zero_ns) / 1e9,
                  (int(r["end_timestamp_ns"]) - rec.zero_ns) / 1e9,
                  int(r["start_timestamp_ns"]), int(r["end_timestamp_ns"]))
            for r in kept]


def fixations(rec) -> list:
    """The recording's fixations, in order, from the file the Companion
    app writes beside the gaze (the glasses' own fixation detector, which
    allows for head movement). Raises RecordingError if the recording has
    none: older app versions did not write it."""
    rows = _events(rec, "fixations", _FIXATIONS)
    if rows is None:
        raise RecordingError(
            f"{rec.path} has no fixations file (\"fixations ps1.raw\"). "
            "The Neon Companion app writes it with the recording; older "
            "versions of the app did not.")
    try:
        kept = rows[rows["event_type"] == FIXATION_EVENT]
        return [Fixation((int(r["start_timestamp_ns"]) - rec.zero_ns) / 1e9,
                         (int(r["end_timestamp_ns"]) - rec.zero_ns) / 1e9,
                         int(r["start_timestamp_ns"]),
                         int(r["end_timestamp_ns"]),
                         float(r["mean_gaze_x"]), float(r["mean_gaze_y"]))
                for r in kept]
    except (TypeError, ValueError, KeyError) as e:
        raise RecordingError(
            f"The fixations file in {rec.path} cannot be read: {e!r}.") from e
