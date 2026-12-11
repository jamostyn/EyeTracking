"""
The shape being clicked out, drawn on a tk canvas: its dots joined up,
the first dot ringed once clicking it would close the shape, and a
dashed line from the last dot to the pointer. Used by the main window
and by the results viewer, so a shape under way looks the same in both.
What a click means is marking.Draft's business, not this file's.
"""

from gaze_items import items
from gaze_items.marking import CLOSE_RADIUS_PX, FIRST_COLOUR

TAG, RUBBER_TAG = "draft", "rubber"


def draw_draft(canvas, points, scale, colour=FIRST_COLOUR) -> None:
    """Redraw the dots (`points`, VIDEO pixels; `scale` is canvas pixels
    per video pixel)."""
    canvas.delete(TAG)
    dots = [(x * scale, y * scale) for x, y in points]
    if len(dots) > 1:
        canvas.create_line(*[v for dot in dots for v in dot],
                           fill=colour, width=2, tags=TAG)
    for i, (x, y) in enumerate(dots):
        r = 4
        canvas.create_oval(x - r, y - r, x + r, y + r,
                           fill=colour, outline="", tags=TAG)
        if i == 0 and len(dots) >= items.MIN_POINTS:
            r = CLOSE_RADIUS_PX
            canvas.create_oval(x - r, y - r, x + r, y + r,
                               outline=colour, tags=TAG)


def draw_rubber(canvas, points, scale, pointer, colour=FIRST_COLOUR) -> None:
    """A dashed line from the last dot to the pointer (canvas pixels),
    while a shape is under way; nothing with no dots."""
    canvas.delete(RUBBER_TAG)
    if points:
        x, y = points[-1]
        canvas.create_line(x * scale, y * scale, pointer[0], pointer[1],
                           fill=colour, dash=(4, 3), tags=RUBBER_TAG)
