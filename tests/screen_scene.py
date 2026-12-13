"""
A made-up screen showing markers, for the screen-mode tests: its layout,
its picture, and that picture as a camera sees it over the made-up desk.

The screen is 1280 x 800 with six tag36h11 markers down its sides, drawn
the way the gang experiment draws them: on a white square, the tag turned
half a turn from OpenCV's numbering (the AprilTag reference way up).
`turned=False` draws them OpenCV's way instead, for the test that the
corner order is worked out and not assumed.
"""

import cv2
import numpy as np

from gaze_items import screen
from tests import synthetic

WIDTH, HEIGHT = 1280, 800
CELL = 16
BLACK = 8 * CELL                     # a marker's black square
SIDE = BLACK + 2 * CELL              # its white square
_ROWS = (0, (HEIGHT - SIDE) // 2, HEIGHT - SIDE)
# id -> top-left of its white square
_SQUARES = {0: (0, _ROWS[0]), 1: (WIDTH - SIDE, _ROWS[0]),
            2: (WIDTH - SIDE, _ROWS[2]), 3: (0, _ROWS[2]),
            4: (0, _ROWS[1]), 5: (WIDTH - SIDE, _ROWS[1])}


def layout() -> screen.Layout:
    return screen.from_data({
        "screen": [WIDTH, HEIGHT],
        "markers": [{"id": i, "black": [x + CELL, y + CELL, BLACK, BLACK]}
                    for i, (x, y) in _SQUARES.items()]})


def picture(turned=True, cover=()) -> np.ndarray:
    """The screen's picture. Markers in `cover` are blanked out."""
    rng = np.random.default_rng(5)
    shown = np.full((HEIGHT, WIDTH, 3), 12, np.uint8)
    # Something on the screen for a follower to know it by.
    middle = shown[40:HEIGHT - 40, SIDE + 40:WIDTH - SIDE - 40]
    for _ in range(120):
        x = int(rng.integers(0, middle.shape[1] - 60))
        y = int(rng.integers(0, middle.shape[0] - 40))
        cv2.putText(middle, chr(int(rng.integers(65, 91))), (x, y + 30),
                    cv2.FONT_HERSHEY_SIMPLEX, float(rng.uniform(0.8, 1.8)),
                    tuple(int(c) for c in rng.integers(90, 255, 3)), 2)
    family = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_APRILTAG_36h11)
    for marker, (x, y) in _SQUARES.items():
        if marker in cover:
            continue
        tag = cv2.aruco.generateImageMarker(family, marker, BLACK)
        if turned:
            tag = np.rot90(tag, 2)
        shown[y:y + SIDE, x:x + SIDE] = 255
        shown[y + CELL:y + CELL + BLACK, x + CELL:x + CELL + BLACK] = \
            cv2.cvtColor(np.ascontiguousarray(tag), cv2.COLOR_GRAY2BGR)
    return shown


def to_frame(shift=(0.0, 0.0), angle_deg=0.0, scale=0.5) -> np.ndarray:
    """The transform from screen pixels to a camera frame's pixels: the
    screen at `scale`, centred in the frame plus `shift`, seen from
    `angle_deg` round to one side."""
    a = np.radians(angle_deg)
    focal = 900.0
    corners = np.float32([[0, 0], [WIDTH, 0], [WIDTH, HEIGHT], [0, HEIGHT]])
    seen = []
    for x, y in corners:
        dx, dy = (x - WIDTH / 2) * scale, (y - HEIGHT / 2) * scale
        depth = focal + dx * np.sin(a)
        seen.append([synthetic.FRAME[0] / 2 + shift[0]
                     + focal * dx * np.cos(a) / depth,
                     synthetic.FRAME[1] / 2 + shift[1] + focal * dy / depth])
    return cv2.getPerspectiveTransform(corners, np.float32(seen))


def frame(shown, transform) -> np.ndarray:
    """The camera's frame: the desk, with the screen standing on it."""
    out = synthetic.frame_of(synthetic.desk(), synthetic.view_of())
    cv2.warpPerspective(shown, transform, synthetic.FRAME, dst=out,
                        flags=cv2.INTER_AREA,
                        borderMode=cv2.BORDER_TRANSPARENT)
    return out


def in_frame(points, transform) -> np.ndarray:
    return cv2.perspectiveTransform(
        np.float32(points).reshape(-1, 1, 2), transform).reshape(-1, 2)
