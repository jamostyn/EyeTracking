"""
The History box: every run made on the recording (or tracking instance)
being worked on, the set of views each had, and what it found. All the
work is runs.py's; this only shows it.

  the table   one row per run, oldest first: when, how many views, what
              was added or taken away since the run before, the share of
              frames the items were found in (mean over items), the
              share of gaze that was on an item, time looked at, looks
  the chart   the share of frames found, run by run: a thick line for
              the mean, a thin one per item. The scale runs just round
              the values, not from 0, so a small gain can be seen
  below       the run picked in the table: each item's numbers, how
              much each moved since the run before, and the views
              (item and frame) that run had
"""

import tkinter as tk
from tkinter import ttk

from gaze_items import copying, runs, window_fit

TITLE = "Gaze items: history"
PALETTE = ("#4e9af1", "#f1a14e", "#5fc97a", "#e0607e", "#b48af0",
           "#c9a227", "#2aa7a1", "#f08a5d", "#7f8b97", "#8fae2c")
MEAN_COLOUR = "#17171c"
MEAN_TAG = "mean"                # the mean line's tag on the chart
RUNS_SIZE = (1000, 680)          # the size it opens at, or the screen's if smaller
MARGIN = (52, 14, 170, 30)       # left, top, right (the key), bottom
RUN_COLUMNS = (("run", "Run", 40), ("when", "When", 140),
               ("views", "Views", 50), ("change", "Since the run before", 230),
               ("found", "Found", 60), ("gaze", "Gaze on items", 95),
               ("seconds", "Looked at", 75), ("looks", "Looks", 50))
ITEM_COLUMNS = (("item", "Item", 150), ("found", "Found", 60),
                ("moved", "Change", 70), ("seconds", "Looked at", 75),
                ("looks", "Looks", 50), ("by", "Found by", 220))


def percent(share) -> str:
    return "-" if share is None else f"{100 * share:.1f}%"


def points(share) -> str:
    """A change in a share, in percentage points."""
    return "new" if share is None else f"{100 * share:+.1f}"


def place(index, share, n_runs, low, high, width, height) -> tuple:
    """Where run `index` (from 0) with a `share` sits on a chart `width`
    by `height` whose scale runs from `low` to `high`."""
    left, top, right, bottom = MARGIN
    span_x = max(width - left - right, 1)
    span_y = max(height - top - bottom, 1)
    x = left + (span_x * index / (n_runs - 1) if n_runs > 1 else span_x / 2)
    y = top + span_y * (high - share) / max(high - low, 1e-9)
    return x, y


def views_text(run) -> str:
    """The views a run had, by item: "phone: frames 426, 900 (partial)"."""
    by_item = {}
    for name, frame, partial in runs.angles(run):
        by_item.setdefault(name, []).append(
            f"{frame} (partial)" if partial else str(frame))
    lines = [f"{name}: frame{'s' if len(frames) != 1 else ''} "
             + ", ".join(frames) for name, frames in by_item.items()]
    if run.get("saved"):
        lines.append("Saved items looked for: " + ", ".join(run["saved"]))
    for name, first, last in run.get("not_here", []):
        lines.append(f"{name} marked not here, frames {first} to {last}")
    return "\n".join(lines)


class RunsWindow:
    def __init__(self, parent, folder, label=""):
        """`folder`: where the runs' history is kept. Raises
        runs.RunsError if it cannot be read."""
        self.runs = runs.load(folder)
        self.win = tk.Toplevel(parent)
        self.win.transient(parent)
        self.win.title(TITLE + (f": {label}" if label else ""))
        self.runs_tree = self._tree(self.win, RUN_COLUMNS, 4)
        self.runs_tree.holder.pack(fill="x", padx=10, pady=(10, 6))
        self.canvas = tk.Canvas(self.win, background="#ffffff", height=140,
                                width=300, highlightthickness=1,
                                highlightbackground="#c8c8c8")
        self.canvas.pack(fill="both", expand=True, padx=10)
        self.canvas.bind("<Configure>", lambda _e: self.draw_chart())
        self.picked_var = tk.StringVar(value="")
        picked = ttk.Label(self.win, textvariable=self.picked_var,
                           padding=(10, 8, 10, 2), justify="left")
        picked.pack(fill="x", anchor="w")
        window_fit.wrap_label(picked, variable=self.picked_var)
        self.items_tree = self._tree(self.win, ITEM_COLUMNS, 4)
        self.items_tree.holder.pack(fill="both", expand=True, padx=10)
        views_holder = ttk.Frame(self.win)
        views_holder.pack(fill="both", expand=True, padx=10, pady=(6, 10))
        self.views_text = tk.Text(views_holder, height=3, width=40, wrap="word",
                                  relief="flat", background="#f4f4f4")
        window_fit.add_bars(views_holder, self.views_text)
        copying.copyable_text(self.views_text)
        self.picked = None
        for number, when, views, change, found, gaze, seconds, looks \
                in runs.table(self.runs):
            self.runs_tree.insert(
                "", "end", iid=str(number - 1),
                values=(number, when, views, change, percent(found),
                        percent(gaze), f"{seconds:.1f} s", looks))
        self.runs_tree.bind("<<TreeviewSelect>>", self._run_picked)
        self.draw_chart()
        if self.runs:
            self.pick(len(self.runs) - 1)
        window_fit.fit(self.win, RUNS_SIZE)

    @staticmethod
    def _tree(parent, columns, height):
        """A table with its scrollbar; pack ``tree.holder``, not the tree."""
        holder = ttk.Frame(parent)
        tree = ttk.Treeview(holder, columns=[c[0] for c in columns],
                            show="headings", height=height,
                            selectmode="browse")
        for key, title, width in columns:
            tree.heading(key, text=title)
            tree.column(key, width=width, anchor="w")
        window_fit.add_bars(holder, tree)
        copying.copyable_table(tree)
        tree.holder = holder
        return tree

    def _run_picked(self, _event=None):
        chosen = self.runs_tree.selection()
        if chosen and int(chosen[0]) != self.picked:
            self.pick(int(chosen[0]))

    def pick(self, index) -> None:
        """Show run `index` (from 0) below the chart, and ring it on
        the chart."""
        self.picked = index
        if self.runs_tree.selection() != (str(index),):
            self.runs_tree.selection_set(str(index))
        run = self.runs[index]
        self.picked_var.set(f"Run {index + 1}, {run['when']}: "
                            f"{len(run['items'])} views")
        self.items_tree.delete(*self.items_tree.get_children())
        for name, found, moved, seconds, looks, by in runs.item_table(
                self.runs, index):
            self.items_tree.insert("", "end", values=(
                name, percent(found), points(moved) if index else "",
                f"{seconds:.1f} s", looks, by))
        self.views_text.configure(state="normal")
        self.views_text.delete("1.0", "end")
        self.views_text.insert("1.0", views_text(run))
        self.views_text.configure(state="disabled")
        self.draw_chart()

    def draw_chart(self) -> None:
        canvas = self.canvas
        canvas.delete("all")
        if not self.runs:
            return
        width, height = canvas.winfo_width(), canvas.winfo_height()
        lines = runs.series(self.runs)
        low, high = runs.axis([v for values in lines.values()
                               for v in values])
        n = len(self.runs)
        left, top, right, bottom = MARGIN

        def at(index, share):
            return place(index, share, n, low, high, width, height)

        for k in range(5):                         # the scale and its lines
            share = low + (high - low) * k / 4
            y = at(0, share)[1]
            canvas.create_line(left, y, width - right, y, fill="#e6e6e6")
            canvas.create_text(left - 6, y, anchor="e", fill="#555",
                               text=f"{100 * share:.0f}%")
        for i in range(n):
            canvas.create_text(at(i, low)[0], height - bottom + 6,
                               anchor="n", fill="#555", text=str(i + 1))
        canvas.create_text(left, height - 4, anchor="sw", fill="#555",
                           text="Run")
        for k, (name, values) in enumerate(lines.items()):
            mean = name == runs.MEAN
            colour = MEAN_COLOUR if mean else PALETTE[(k - 1) % len(PALETTE)]
            tag = MEAN_TAG if mean else name
            spots = [at(i, v) for i, v in enumerate(values) if v is not None]
            if len(spots) > 1:
                canvas.create_line(*[c for spot in spots for c in spot],
                                   fill=colour, width=3 if mean else 1,
                                   tags=("line", tag))
            for x, y in spots:
                r = 4 if mean else 2
                canvas.create_oval(x - r, y - r, x + r, y + r, fill=colour,
                                   outline=colour, tags=("dot", tag))
            key_y = top + 8 + 16 * k
            canvas.create_line(width - right + 14, key_y,
                               width - right + 34, key_y, fill=colour,
                               width=3 if mean else 1)
            canvas.create_text(width - right + 40, key_y, anchor="w",
                               text=name[:20], fill="#333", tags="key")
        if self.picked is not None and lines[runs.MEAN][self.picked] \
                is not None:
            x, y = at(self.picked, lines[runs.MEAN][self.picked])
            canvas.create_oval(x - 8, y - 8, x + 8, y + 8, outline="#d1483b",
                               width=2, tags="picked")
