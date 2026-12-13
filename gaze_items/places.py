"""
Back and Forward through the places a person has been, with no window code.

A Places holds the places visited in order and where in that order the
person is now. Going somewhere new (`visit`) adds a step after the current
one and drops the Forward steps, like a browser. Moving about inside a
place (playing, dragging) is `note`: it changes the current place without
making a step, so Back returns to where the person really was, not to
where they arrived. A place equal to the one it would follow is no step.
`back` and `forward` only move along the steps; they change nothing else.
Places that no longer exist are skipped: the caller gives `exists`, a test
of a place, to `back`, `forward`, `can_back` and `can_forward`.

Places are whatever the caller hands over, compared with `same`; they must
not be changed afterwards (hand over tuples or copies).
"""

LIMIT = 100


class Places:
    def __init__(self, same=None, limit=LIMIT):
        self._same = same or (lambda a, b: a == b)
        self._limit = limit
        self._steps = []
        self._at = -1

    @property
    def current(self):
        """The place the person is at, or None before the first."""
        return self._steps[self._at] if self._steps else None

    def visit(self, place) -> bool:
        """A new place was gone to. False (no step) if it is the place
        already held, or None."""
        if place is None:
            return False
        if self._steps and self._same(place, self.current):
            self._steps[self._at] = place
            return False
        del self._steps[self._at + 1:]
        self._steps.append(place)
        del self._steps[:-self._limit]
        self._at = len(self._steps) - 1
        return True

    def note(self, place) -> None:
        """Where the person is now, with no step made (the frame playing
        or dragging has reached). The first place noted is the first."""
        if place is None:
            return
        if self._steps:
            self._steps[self._at] = place
        else:
            self.visit(place)

    def _reach(self, direction, exists):
        """The index of the nearest place that way which exists and
        differs from the current one, or None."""
        here = self.current
        i = self._at + direction
        while 0 <= i < len(self._steps):
            place = self._steps[i]
            if (here is None or not self._same(place, here)) and (
                    exists is None or exists(place)):
                return i
            i += direction
        return None

    def can_back(self, exists=None) -> bool:
        return self._reach(-1, exists) is not None

    def can_forward(self, exists=None) -> bool:
        return self._reach(1, exists) is not None

    def back(self, exists=None):
        """Step back; the place to show, or None with nowhere to go."""
        return self._move(-1, exists)

    def forward(self, exists=None):
        """Step forward again; the place to show, or None."""
        return self._move(1, exists)

    def _move(self, direction, exists):
        i = self._reach(direction, exists)
        if i is None:
            return None
        self._at = i
        return self.current
