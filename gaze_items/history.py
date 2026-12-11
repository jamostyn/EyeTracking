"""
Undo and redo for edits, with no window code.

A History holds the state now, the states before it (at most LIMIT: the
moves that can be undone) and the states undone (which can be redone).
Undoing does not forget what was undone, however far back it goes; the
redo steps are dropped only when a DIFFERENT change is made from there,
because that change starts a new line of edits the old steps no longer
follow from. Recording a state equal to the one held is no move at all.

States are whatever the caller hands over, compared with `same`; they
must not be changed afterwards (hand over copies).
"""

LIMIT = 10


class History:
    def __init__(self, state, same=None, limit=LIMIT):
        self.state = state
        self._same = same or (lambda a, b: a == b)
        self._limit = limit
        self._undo = []
        self._redo = []

    def record(self, state) -> bool:
        """The state after an edit. False (nothing kept) if it is the
        state already held."""
        if self._same(state, self.state):
            return False
        self._undo.append(self.state)
        del self._undo[:-self._limit]
        self._redo = []
        self.state = state
        return True

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    def undo(self):
        """Step back; the state to show, or None with nothing to undo."""
        if not self._undo:
            return None
        self._redo.append(self.state)
        self.state = self._undo.pop()
        return self.state

    def redo(self):
        """Step forward again; the state to show, or None."""
        if not self._redo:
            return None
        self._undo.append(self.state)
        del self._undo[:-self._limit]
        self.state = self._redo.pop()
        return self.state
