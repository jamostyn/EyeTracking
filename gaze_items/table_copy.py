"""
What copying a table puts on the clipboard. No window code here
(copying.py does the copying; this decides what is copied).

A table is copied as a real table: tab-separated text (a spreadsheet takes
it as cells) with an HTML and an RTF version beside it, so a pasted table
stays a table in a document, a spreadsheet or an email. The shared
`tables` part writes the versions; `table_copy_format` says which ones,
for where the table is meant to go (tables.FORMATS). A released copy
always copies for a document; dev mode passes its setting in through
`use_table_format`.

What a copy takes:
  Cmd/Ctrl+C          the selected rows; with none selected, the whole
                      table with its headings (`key_copy`)
  Copy row            the row under the pointer
  Copy whole table    every row, the headings first (bold)
"""

from workspace_shared import use_part

tables = use_part("tables", "gaze_items")

FORMATS = tables.FORMATS            # (key, label): where a copied table goes
DEFAULT_FORMAT = "document"
KEYS = tuple(key for key, _label in FORMATS)
COPY_ROW, COPY_TABLE = "Copy row", "Copy whole table"

_read_format = [None]      # dev mode's setting reader; None: the default


def use_table_format(read) -> None:
    """Copied tables follow read() (a FORMATS key), read at each copy."""
    _read_format[0] = read


def valid_format(key) -> str:
    """`key` if it is one of FORMATS, else the default."""
    return key if key in KEYS else DEFAULT_FORMAT


def table_copy_format() -> str:
    """The format a table is copied in now: the setting's, or the default
    when there is no setting, it is unknown, or reading it fails."""
    read = _read_format[0]
    if read is None:
        return DEFAULT_FORMAT
    try:
        return valid_format(read())
    except Exception:            # a copy never fails over its setting
        return DEFAULT_FORMAT


def _text(value) -> str:
    return "" if value is None else str(value)


def table_of(headings, rows, title=None):
    """Rows as the shared table model: `title` (cells, e.g. the frame the
    rows belong to) and `headings` first, both bold header rows, when given."""
    head = [[tables.Cell(_text(v), True) for v in line]
            for line in (title, headings) if line]
    body = [[tables.Cell(_text(v)) for v in row] for row in rows]
    return tables.Table(head + body, len(head))


def flavours(headings, rows, fmt=None, title=None) -> dict:
    """What copying these rows puts on the clipboard: {plain, html, rtf}
    (None = left out), in `fmt` or the current format."""
    return tables.flavours(table_of(headings, rows, title),
                           valid_format(fmt) if fmt else table_copy_format())


def key_copy(selected, every, headings) -> tuple:
    """What Cmd/Ctrl+C copies: (headings or None, rows). The selected rows
    alone; with none selected, the whole table with its headings."""
    if selected:
        return None, list(selected)
    return list(headings), list(every)


def joints_title(frame, seconds) -> list:
    """The line above a body run's joints table: which frame, and when."""
    return [f"frame {frame}", f"{seconds:.3f} s"]
