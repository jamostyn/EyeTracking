"""
Find everyday objects in a picture with a pretrained detector, so items
do not have to be marked by hand.

The detector is YOLOX-S from OpenCV's model zoo (opencv_zoo,
object_detection_yolox_2022nov.onnx, Apache 2.0), run by OpenCV itself --
no other software is needed. It knows the 80 kinds of thing in the COCO
set (CLASSES): laptops, phones, keyboards, cups, books, people and so on.
It does NOT know anything else: a wallet, a pen, a stapler are invisible
to it, and it puts the nearest kind it knows on some things (a tablet may
come back as "laptop" or "book").

The scene camera is wide and objects are small in it, so a picture is
searched whole and again in four overlapping quarters at higher
magnification (`detect`), and the finds are merged.
"""

import collections
import hashlib
import os
import urllib.request

import cv2
import numpy as np

from gaze_items.settings import BUNDLE

MODEL_NAME = "object_detection_yolox_2022nov.onnx"
MODEL_URL = ("https://github.com/opencv/opencv_zoo/raw/main/models/"
             "object_detection_yolox/" + MODEL_NAME)
MODEL_SHA256 = ("c5c2d13e59ae883e6af3b45daea64af4833a4951c92d116ec270d9ddbe"
                "998063")
MODEL_PATH = os.path.join(BUNDLE, "models", MODEL_NAME)

CLASSES = (
    "person", "bicycle", "car", "motorcycle", "airplane", "bus", "train",
    "truck", "boat", "traffic light", "fire hydrant", "stop sign",
    "parking meter", "bench", "bird", "cat", "dog", "horse", "sheep", "cow",
    "elephant", "bear", "zebra", "giraffe", "backpack", "umbrella",
    "handbag", "tie", "suitcase", "frisbee", "skis", "snowboard",
    "sports ball", "kite", "baseball bat", "baseball glove", "skateboard",
    "surfboard", "tennis racket", "bottle", "wine glass", "cup", "fork",
    "knife", "spoon", "bowl", "banana", "apple", "sandwich", "orange",
    "broccoli", "carrot", "hot dog", "pizza", "donut", "cake", "chair",
    "couch", "potted plant", "bed", "dining table", "toilet", "tv",
    "laptop", "mouse", "remote", "keyboard", "cell phone", "microwave",
    "oven", "toaster", "sink", "refrigerator", "book", "clock", "vase",
    "scissors", "teddy bear", "hair drier", "toothbrush")

INPUT = 640                       # the model's picture size, square
STRIDES = (8, 16, 32)
MIN_SCORE = 0.45                  # how sure the detector must be
NMS_IOU = 0.5                     # same kind, overlapping this much: one thing
SAME_THING_IOU = 0.7              # ANY kinds overlapping this much: one thing
TILE_SHARE = 0.6                  # each quarter covers this share each way

Detection = collections.namedtuple("Detection", "kind score box")  # x, y, w, h


class DetectError(RuntimeError):
    pass


def download_model(path=MODEL_PATH, url=MODEL_URL,
                   sha256=MODEL_SHA256) -> str:
    """Fetch a model file (the detector by default, about 36 MB) and check
    it is the file expected. `sha256` None: a file whose checksum is not
    known yet is kept, and the caller says so (file_sha256 gives it)."""
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + ".part"
    urllib.request.urlretrieve(url, tmp)
    if sha256 is not None and file_sha256(tmp) != sha256:
        os.remove(tmp)
        raise DetectError(
            f"The downloaded {os.path.basename(path)} is not the file "
            "expected (its checksum differs), so it was not kept.")
    os.replace(tmp, path)
    return path


def file_sha256(path) -> str:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).hexdigest()


def _grid():
    """The model reports each box relative to a cell of three grids (one
    per stride); these are every cell's position and size, in order."""
    cells, sizes = [], []
    for stride in STRIDES:
        n = INPUT // stride
        xs, ys = np.meshgrid(np.arange(n), np.arange(n))
        cells.append(np.stack((xs, ys), 2).reshape(-1, 2))
        sizes.append(np.full((n * n, 1), stride))
    return np.concatenate(cells), np.concatenate(sizes)


_CELLS, _CELL_SIZES = _grid()


def letterbox(picture):
    """The picture shrunk to fit the model's square, top-left, the rest
    grey; and the shrink factor (to map boxes back)."""
    h, w = picture.shape[:2]
    ratio = min(INPUT / h, INPUT / w)
    padded = np.full((INPUT, INPUT, 3), 114.0, np.float32)
    small = cv2.resize(picture, (int(w * ratio), int(h * ratio)),
                       interpolation=cv2.INTER_LINEAR)
    padded[:small.shape[0], :small.shape[1]] = small
    return padded, ratio


def decode(output, ratio, min_score=MIN_SCORE) -> list:
    """The model's raw output (n, 85) as Detections in the ORIGINAL
    picture's pixels, before any merging: each row is a box relative to
    its grid cell, how sure the model is there is a thing, and a score per
    kind."""
    out = np.array(output, np.float32)
    centre = (out[:, :2] + _CELLS) * _CELL_SIZES
    size = np.exp(out[:, 2:4]) * _CELL_SIZES
    scores = out[:, 4:5] * out[:, 5:]
    kinds = scores.argmax(axis=1)
    best = scores.max(axis=1)
    found = []
    for i in np.nonzero(best >= min_score)[0]:
        w, h = size[i] / ratio
        x, y = centre[i] / ratio - (w / 2, h / 2)
        found.append(Detection(CLASSES[kinds[i]], float(best[i]),
                               (float(x), float(y), float(w), float(h))))
    return found


def iou(a, b) -> float:
    """How much two boxes (x, y, w, h) overlap: shared area over the area
    they cover together."""
    x0, y0 = max(a[0], b[0]), max(a[1], b[1])
    x1 = min(a[0] + a[2], b[0] + b[2])
    y1 = min(a[1] + a[3], b[1] + b[3])
    shared = max(0.0, x1 - x0) * max(0.0, y1 - y0)
    union = a[2] * a[3] + b[2] * b[3] - shared
    return shared / union if union > 0 else 0.0


def merge(found) -> list:
    """One Detection per thing, surest first: of two boxes of the same
    kind overlapping by NMS_IOU, or of any kinds by SAME_THING_IOU (a
    laptop also called a tv), the surer is kept."""
    kept = []
    for d in sorted(found, key=lambda d: -d.score):
        if all(iou(d.box, k.box) < (NMS_IOU if d.kind == k.kind
                                    else SAME_THING_IOU) for k in kept):
            kept.append(d)
    return kept


def tiles(size) -> list:
    """(x, y, w, h) of the whole picture and of four overlapping quarters
    of it."""
    w, h = size
    tw, th = int(w * TILE_SHARE), int(h * TILE_SHARE)
    return [(0, 0, w, h)] + [(x, y, tw, th)
                             for y in (0, h - th) for x in (0, w - tw)]


def _cut_by(box, tile, size, slack=3) -> bool:
    """Whether a box found in a quarter runs up against an edge of that
    quarter that is INSIDE the picture: it is then only part of a thing,
    which another view shows whole."""
    x, y, w, h = box
    tx, ty, tw, th = tile
    return ((tx > 0 and x <= tx + slack) or (ty > 0 and y <= ty + slack)
            or (tx + tw < size[0] and x + w >= tx + tw - slack)
            or (ty + th < size[1] and y + h >= ty + th - slack))


class Detector:
    def __init__(self, model_path=MODEL_PATH):
        if not os.path.exists(model_path):
            raise DetectError(
                f"The detector file is missing ({model_path}). Fetch it "
                "once with:  .venv/bin/python -m gaze_items download-model")
        try:
            self.net = cv2.dnn.readNet(model_path)
        except cv2.error as e:
            raise DetectError(f"The detector file could not be read: {e}") \
                from e

    def _run(self, picture) -> list:
        """Detections in one picture (BGR), in its own pixels, unmerged."""
        padded, ratio = letterbox(cv2.cvtColor(picture, cv2.COLOR_BGR2RGB))
        self.net.setInput(np.transpose(padded, (2, 0, 1))[np.newaxis])
        return decode(self.net.forward()[0], ratio)

    def detect(self, frame) -> list:
        """The things in a frame, merged, surest first."""
        size = (frame.shape[1], frame.shape[0])
        found = []
        for tile in tiles(size):
            tx, ty, tw, th = tile
            for d in self._run(frame[ty:ty + th, tx:tx + tw]):
                box = (d.box[0] + tx, d.box[1] + ty, d.box[2], d.box[3])
                if not _cut_by(box, tile, size):
                    found.append(Detection(d.kind, d.score, box))
        return merge(found)
