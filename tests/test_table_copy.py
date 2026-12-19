"""Tables copy as tables, and every table and read-only text box can be copied
(gaze_items/table_copy.py, copying.py; the dev choice in settings.py and
dev_only/table_format.py). No window: tables are stood in for, and the system
clipboard's writer is the edge that is stood in for."""

import ast
import json
import os
import subprocess
import sys
import tempfile
import shutil
import types
import unittest
from pathlib import Path
from unittest import mock

from gaze_items import copying, settings, table_copy


class FakeTree:
    """Stands in for a ttk Treeview: columns with headings, rows, a selection.
    Rows are read the way copying reads them (Tk's own call)."""

    def __init__(self, headings, rows, selected=()):
        self.columns = [f"c{n}" for n in range(len(headings))]
        self.headings = dict(zip(self.columns, headings))
        self.rows = {str(n): [str(v) for v in row] for n, row in enumerate(rows)}
        self.selected = tuple(selected)
        self.plain = None
        self.tk = types.SimpleNamespace(call=self._call, splitlist=tuple)

    def _call(self, _widget, what, item, option):
        assert (what, option) == ("item", "-values")
        return tuple(self.rows[item])

    def __getitem__(self, key):
        assert key == "columns"
        return self.columns

    def heading(self, column, option):
        assert option == "text"
        return self.headings[column]

    def get_children(self):
        return tuple(self.rows)

    def selection(self):
        return self.selected

    def clipboard_clear(self):
        self.plain = ""

    def clipboard_append(self, text):
        self.plain += text


class _Copies(unittest.TestCase):
    """Stands in for the system clipboard's writer; self.copied gets
    (plain, html, rtf) for each copy."""
    ok = True

    def setUp(self):
        self.copied = []

        def write(widget, plain, html=None, rtf=None, on_done=None):
            self.copied.append((plain, html, rtf))
            on_done(self.ok)

        patch = mock.patch.object(copying.clipboard, "write", write)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(table_copy.use_table_format, None)


class TestWhatIsCopied(_Copies):
    def test_a_whole_table_is_a_real_table_with_its_headings(self):
        """Catches a table copied as tab text only (pasted into a document it
        is one line of words), or without its headings."""
        tree = FakeTree(["Item", "Looks"], [["cup", 3], ["pen", 1]])
        copying.copy_whole(tree)
        plain, html, rtf = self.copied[0]
        self.assertEqual(plain, "Item\tLooks\ncup\t3\npen\t1")
        self.assertIn("<th", html)
        self.assertIn("cup", html)
        self.assertIn("\\trowd", rtf)

    def test_the_key_copies_the_selection_else_the_whole_table(self):
        """Catches Cmd/Ctrl+C copying nothing when no row is picked (the joints
        table's key copied the whole table before), or the headings landing on
        top of a few picked rows."""
        tree = FakeTree(["Item", "Looks"], [["cup", 3], ["pen", 1]], ["1"])
        copying.copy_selected(tree)
        tree.selected = ()
        copying.copy_selected(tree)
        self.assertEqual([c[0] for c in self.copied],
                         ["pen\t1", "Item\tLooks\ncup\t3\npen\t1"])

    def test_copy_row_takes_the_row_under_the_pointer(self):
        tree = FakeTree(["Item"], [["cup"], ["pen"]], ["0"])
        copying.copy_row(tree, "1")
        copying.copy_row(tree, "")             # nothing under the pointer
        self.assertEqual([c[0] for c in self.copied], ["pen"])

    def test_cells_are_copied_as_shown(self):
        """Catches cells read through tree.item(), which turns "007" into 7."""
        tree = FakeTree(["Folder"], [["007"]])
        copying.copy_whole(tree)
        self.assertEqual(self.copied[0][0], "Folder\n007")

    def test_the_joints_table_keeps_its_frame_line_first(self):
        """Catches the body run's copy losing which frame it is of; its text is
        the same as before tables were copied as tables."""
        tree = FakeTree(["Part", "Joint"], [["right arm", "right wrist"]])
        copying.copy_whole(tree, title=table_copy.joints_title(10, 0.4))
        plain, html, _rtf = self.copied[0]
        self.assertEqual(plain, "frame 10\t0.400 s\nPart\tJoint\n"
                                "right arm\tright wrist")
        self.assertIn("frame 10", html)


class TestAFailedCopy(_Copies):
    ok = False

    def test_the_plain_text_is_put_there_instead(self):
        """Catches a failed formatted copy leaving the clipboard empty."""
        tree = FakeTree(["Item"], [["cup"]])
        copying.copy_whole(tree)
        self.assertEqual(tree.plain, "Item\ncup")


class TestFormats(_Copies):
    def test_released_copies_are_for_a_document(self):
        self.assertEqual(table_copy.table_copy_format(), "document")

    def test_the_dev_choice_is_followed_and_a_bad_one_is_the_default(self):
        """Catches the setting ignored, or an unknown or failing one stopping
        the copy."""
        table_copy.use_table_format(lambda: "spreadsheet")
        tree = FakeTree(["Item"], [["cup"]])
        copying.copy_whole(tree)
        self.assertIsNone(self.copied[-1][2])                  # no RTF
        for bad in (lambda: "nonsense", lambda: 1 / 0):
            table_copy.use_table_format(bad)
            self.assertEqual(table_copy.table_copy_format(), "document")

    def test_no_window_code_in_the_table_logic(self):
        """Catches table_copy.py loading tkinter (it must run headless)."""
        out = subprocess.run(
            [sys.executable, "-c", "import sys, gaze_items.table_copy; "
             "print('tkinter' in sys.modules)"],
            capture_output=True, text=True, cwd=Path(__file__).parent.parent)
        self.assertEqual(out.stdout.strip(), "False", out.stderr)


class TestTheDevSetting(unittest.TestCase):
    def setUp(self):
        folder = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        self.path = os.path.join(folder, "settings.json")

    def stored(self):
        with open(self.path, encoding="utf-8") as f:
            return json.load(f)

    def test_it_is_kept_in_the_dev_section_and_survives_a_save(self):
        """Catches the choice written among the released settings, or lost
        the next time the app saves its own (save kept only its own keys)."""
        key = settings.TABLE_COPY_FORMAT
        self.assertEqual(settings.get_dev(key, self.path), "document")
        settings.set_dev(key, "email", self.path)
        settings.save({"last_frame": 5}, self.path)
        self.assertEqual(self.stored()["dev"], {key: "email"})
        self.assertNotIn(key, self.stored())
        self.assertEqual(settings.get_dev(key, self.path), "email")
        self.assertEqual(settings.load(self.path)["last_frame"], 5)

    def test_choices_come_from_the_shared_formats(self):
        self.assertEqual(settings.TABLE_COPY_CHOICES,
                         tuple(k for k, _ in table_copy.tables.FORMATS))
        with self.assertRaises(ValueError):
            settings.set_dev(settings.TABLE_COPY_FORMAT, "nonsense", self.path)

    def test_an_odd_file_reads_as_the_default(self):
        """Catches a hand-edited or older file stopping the app: a section
        that is not a table, an unknown choice, or no section (an older
        version saved over it)."""
        for stored in ({"dev": "email"}, {"dev": {"table_copy_format": "x"}},
                       {"last_frame": 3}):
            with open(self.path, "w", encoding="utf-8") as f:
                json.dump(stored, f)
            self.assertEqual(
                settings.get_dev(settings.TABLE_COPY_FORMAT, self.path),
                "document", stored)


class TestEverythingShownCanBeCopied(unittest.TestCase):
    def test_every_table_and_text_box_is_made_copyable(self):
        """Catches a new table or read-only text box nobody can copy from
        (workspace rule: all shown text can be copied)."""
        package = Path(copying.__file__).parent
        for path in [*package.glob("*.py"), *package.glob("dev_only/*.py")]:
            text = path.read_text(encoding="utf-8")
            for node in ast.walk(ast.parse(text)):
                if isinstance(node, ast.FunctionDef):
                    body = ast.get_source_segment(text, node)
                    where = f"{path.name}: {node.name}"
                    if "ttk.Treeview(" in body:
                        self.assertIn("copyable_table(", body, where)
                    if "tk.Text(" in body:
                        self.assertIn("copyable_text(", body, where)

    def test_right_click_on_each_system(self):
        self.assertIn("<Button-2>", copying.context_clicks("darwin"))
        self.assertIn("<Control-Button-1>", copying.context_clicks("darwin"))
        self.assertEqual(copying.context_clicks("win32"), ("<Button-3>",))


class TestDevChoice(unittest.TestCase):
    def setUp(self):
        try:
            from gaze_items.dev_only import table_format
        except ImportError:
            self.skipTest("a copy without dev features")
        self.table_format = table_format

    def test_dev_mode_offers_every_format_and_follows_the_saved_one(self):
        """Catches the dev choice missing a format, or copies not following it."""
        self.addCleanup(table_copy.use_table_format, None)
        self.addCleanup(copying.menu_extras.clear)
        self.assertEqual([k for k, _ in self.table_format.choices()],
                         list(settings.TABLE_COPY_CHOICES))
        with mock.patch.object(settings, "get_dev", lambda key, path=None: "plain"):
            self.table_format.install()
            self.table_format.install()            # once is enough
            self.assertEqual(table_copy.table_copy_format(), "plain")
        self.assertEqual(copying.menu_extras, [self.table_format.add_choices])


if __name__ == "__main__":
    unittest.main()
