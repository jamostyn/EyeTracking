"""
"This item is not here": frames where an item is known NOT to be in the
picture, whatever the tracker makes of them. No window code.

The tracker sometimes puts an item where there is none: on something
that looks like it, or on the place it used to be. A SPAN says an item
is absent from one frame to another (both included). The spans are kept
in not_here.json beside the items file:

  {"not_here": [{"name": "mug", "first": 120, "last": 310}]}

and the next Track gives no outline, and so counts no look, for that
item in those frames (pipeline.py). They are set in the results viewer
(viewer.py), which can also take them back.
"""

import collections
import json
import os

FILE_NAME = "not_here.json"

# An item absent from frame `first` to frame `last`, both included.
Span = collections.namedtuple("Span", "name first last")


class AbsentError(ValueError):
    pass


def path_beside(items_path) -> str:
    """Where the spans for an items file are kept."""
    return os.path.join(os.path.dirname(items_path), FILE_NAME)


def tidy(spans) -> list:
    """The spans with each item's overlapping or touching ones joined,
    in order of item then frame."""
    out = []
    for span in sorted(spans):
        last = out[-1] if out else None
        if (last is not None and last.name == span.name
                and span.first <= last.last + 1):
            out[-1] = Span(last.name, last.first, max(last.last, span.last))
        else:
            out.append(Span(span.name, int(span.first), int(span.last)))
    return out


def add(spans, name, first, last) -> list:
    """The spans with `name` absent from `first` to `last` as well."""
    first, last = sorted((int(first), int(last)))
    return tidy(list(spans) + [Span(name, first, last)])


def covering(spans, name, frame):
    """The span that says `name` is absent in `frame`, or None."""
    for span in spans:
        if span.name == name and span.first <= frame <= span.last:
            return span
    return None


def names_at(spans, frame) -> set:
    """The items absent in `frame`."""
    return {s.name for s in spans if s.first <= frame <= s.last}


def without_span(spans, name, frame) -> list:
    """The spans less the whole one covering `frame` for `name`."""
    gone = covering(spans, name, frame)
    return [s for s in spans if s is not gone]


def without_frame(spans, name, frame) -> list:
    """The spans with `name` no longer absent in `frame` alone: a span
    covering it is cut in two round it."""
    out = []
    for span in spans:
        if span.name != name or not span.first <= frame <= span.last:
            out.append(span)
            continue
        if span.first < frame:
            out.append(Span(name, span.first, frame - 1))
        if frame < span.last:
            out.append(Span(name, frame + 1, span.last))
    return out


def renamed(spans, old, new) -> list:
    return tidy(Span(new if s.name == old else s.name, s.first, s.last)
                for s in spans)


def hide(locations, spans, frame) -> dict:
    """One frame's {name: Location or None} with the absent items None."""
    gone = names_at(spans, frame)
    if not gone:
        return locations
    return {name: None if name in gone else location
            for name, location in locations.items()}


def stretch(locations_by_frame, name, frame, shown=None) -> tuple:
    """(first, last) frame of the unbroken run of frames round `frame`
    in which `name` has an outline: the stretch a wrong find usually
    lasts. `shown(frame)`, if given, is that frame's locations as they
    are on show; else the run's own are used."""
    def there(n):
        locations = shown(n) if shown else locations_by_frame[n]
        return locations.get(name) is not None
    first = last = int(frame)
    while first > 0 and there(first - 1):
        first -= 1
    while last < len(locations_by_frame) - 1 and there(last + 1):
        last += 1
    return first, last


def load(path) -> list:
    """The spans in a not_here.json; none if there is no such file.
    Raises AbsentError for one that cannot be read."""
    if not os.path.exists(path):
        return []
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
        return tidy(Span(str(e["name"]), int(e["first"]), int(e["last"]))
                    for e in data["not_here"])
    except (OSError, ValueError, KeyError, TypeError) as e:
        raise AbsentError(
            f"Could not read {path}: {e!r}. Delete it to start again with "
            "no item marked \"not here\".") from e


def save(path, spans) -> None:
    """Write the spans; with none, the file is removed."""
    spans = tidy(spans)
    if not spans:
        if os.path.exists(path):
            os.remove(path)
        return
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"not_here": [{"name": s.name, "first": s.first,
                                 "last": s.last} for s in spans]},
                  f, indent=1)
