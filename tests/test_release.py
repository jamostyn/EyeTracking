"""Shipping: the version, where a built app keeps its files, the self-test
a built app is checked with, and the build and release recipes
(build/, .github/workflows/build.yml). Nothing here builds an app,
touches GitHub, or opens a window."""

import contextlib
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

import gaze_items
from gaze_items import detect, selftest, settings

ROOT = settings.PROJECT


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def _load(name, *parts):
    spec = importlib.util.spec_from_file_location(
        name, os.path.join(ROOT, *parts))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestVersion(unittest.TestCase):
    def test_the_version_has_its_section_in_the_changelog(self):
        """The release script takes a version's notes from the changelog
        and refuses to ship without them. Catches the version being
        raised with nothing written about it (the release would be
        refused at the last moment), and a version that is not three
        numbers (the tag pattern the build listens for is v*)."""
        version = gaze_items.__version__
        self.assertRegex(version, r"^\d+\.\d+\.\d+$")
        sections = re.findall(r"^## (\S+) ", _read("CHANGELOG.md"), re.M)
        self.assertEqual(sections[0], version)


class TestWhereFilesLive(unittest.TestCase):
    def test_from_the_source_everything_is_in_the_project_folder(self):
        self.assertEqual(settings.locations(frozen=False, env={}),
                         (ROOT, ROOT))

    def test_one_setting_moves_everything_a_person_makes_out_of_the_code(self):
        """Recordings, saved items, runs, settings and the log must all
        follow the one data folder, in the source and in a built app.
        Catches a place that still writes beside the code (the person's
        data would then be committed or shipped), and the folder being
        read from the real environment when a stand-in is given."""
        chosen = os.path.abspath(os.path.join("elsewhere", "Gaze data"))
        env = {settings.DATA_ENV: chosen}
        self.assertEqual(settings.locations(frozen=False, env=env),
                         (ROOT, chosen))
        self.assertEqual(settings.files_home(frozen=False, env=env), chosen)
        _bundle, data = settings.locations(
            frozen=True, bundle="/Apps/x", platform="darwin", env=env,
            home="/Users/someone")
        self.assertEqual(data, chosen)
        self.assertEqual(settings.files_home(frozen=True, env=env), chosen)
        # The run under test really is pointed at a throwaway folder.
        self.assertEqual(settings.DATA, settings.FILES)
        self.assertNotEqual(settings.DATA, ROOT)
        self.assertEqual(settings.PATH,
                         os.path.join(settings.DATA, "settings.json"))

    def test_a_built_app_writes_to_the_users_folder_not_into_itself(self):
        """A downloaded app may sit where it cannot write (Applications,
        Program Files), and its own folder is replaced on every update.
        Catches settings being written inside the app, the model being
        looked for in the user's folder, and Windows without APPDATA set
        having nowhere to write."""
        bundle, data = settings.locations(
            frozen=True, bundle="/Apps/Gaze Items.app/Contents/Frameworks",
            platform="darwin", env={}, home="/Users/someone")
        self.assertEqual(bundle, "/Apps/Gaze Items.app/Contents/Frameworks")
        self.assertEqual(data, os.path.join(
            "/Users/someone", "Library", "Application Support", "Gaze Items"))
        _bundle, data = settings.locations(
            frozen=True, bundle="C:/x", platform="win32",
            env={"APPDATA": "C:/Users/someone/AppData/Roaming"},
            home="C:/Users/someone")
        self.assertEqual(data, os.path.join(
            "C:/Users/someone/AppData/Roaming", "Gaze Items"))
        _bundle, data = settings.locations(
            frozen=True, bundle="C:/x", platform="win32", env={},
            home="C:/Users/someone")
        self.assertEqual(data, os.path.join(
            "C:/Users/someone", "AppData", "Roaming", "Gaze Items"))

    def test_in_a_built_app_each_file_is_looked_for_in_the_right_place(self):
        """Starts Python made to look like a built app (no window) and
        asks where things are. Catches the model being looked for in the
        user's folder (not there: no automatic finding), and the settings
        or the log being written inside the app."""
        tmp = tempfile.mkdtemp(prefix="gaze_items_frozen_")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        inside = os.path.join(tmp, "inside the app")
        code = (
            "import sys; sys.frozen = True; sys._MEIPASS = sys.argv[1]\n"
            "from gaze_items import detect, launch, settings\n"
            "print(detect.MODEL_PATH); print(settings.PATH); "
            "print(launch.LOG_PATH)")
        out = subprocess.run(
            [sys.executable, "-B", "-c", code, inside], cwd=ROOT,
            capture_output=True, text=True, timeout=120,
            # a built app with no data folder chosen: the usual places
            env={k: v for k, v in os.environ.items()
                 if k != settings.DATA_ENV})
        self.assertEqual(out.returncode, 0, out.stderr)
        model, remembered, log = out.stdout.splitlines()
        self.assertEqual(model, os.path.join(inside, "models",
                                             detect.MODEL_NAME))
        for path in (remembered, log):
            self.assertNotIn(inside, path)
            self.assertIn("Gaze Items", os.path.dirname(path))

    def test_settings_are_saved_even_if_their_folder_is_not_there_yet(self):
        """The first launch of a built app: its data folder does not
        exist. Catches nothing ever being remembered."""
        tmp = tempfile.mkdtemp(prefix="gaze_items_data_")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        path = os.path.join(tmp, "Gaze Items", "settings.json")
        settings.save({"last_frame": 9}, path)
        self.assertEqual(settings.load(path)["last_frame"], 9)


class TestSelfTest(unittest.TestCase):
    def test_from_the_source_every_check_passes(self):
        """The same checks a built app must pass. Catches a check that
        cannot pass even here (it would block every release), and the
        report not saying what was checked."""
        lines, passed = selftest.run()
        self.assertTrue(passed, "\n".join(lines))
        self.assertEqual(lines[-1], "ALL CHECKS PASSED")
        self.assertEqual(len([l for l in lines if l.startswith("ok ")]),
                         len(selftest.CHECKS))
        self.assertIn(gaze_items.__version__, lines[0])

    def test_a_missing_piece_fails_it_and_the_rest_are_still_checked(self):
        """What a broken build looks like: one thing left out. Catches
        the self-test stopping at the first failure (hiding the others),
        passing anyway, or not naming what is missing."""
        saved = detect.MODEL_PATH
        detect.MODEL_PATH = os.path.join("nowhere", "model.onnx")
        try:
            lines, passed = selftest.run()
        finally:
            detect.MODEL_PATH = saved
        self.assertFalse(passed)
        self.assertEqual(lines[-1], "SELF-TEST FAILED")
        failed = [l for l in lines if l.startswith("FAILED")]
        self.assertEqual(len(failed), 1)
        self.assertIn("detector", failed[0])
        self.assertIn("model.onnx", failed[0])
        self.assertTrue(any(l.startswith("ok      video") for l in lines))

    def test_the_report_file_and_the_exit_code_say_the_same(self):
        """The build reads the report and the exit code. Catches a built
        app that fails a check still exiting 0."""
        tmp = tempfile.mkdtemp(prefix="gaze_items_report_")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        report = os.path.join(tmp, "report.txt")
        saved = selftest.CHECKS

        def broken():
            raise RuntimeError("left out of the build")

        selftest.CHECKS = (("something", broken),)
        try:
            real_run = selftest.run
            selftest.run = lambda: real_run(selftest.CHECKS)
            with contextlib.redirect_stdout(io.StringIO()):
                code = selftest.main(report)
        finally:
            selftest.CHECKS, selftest.run = saved, real_run
        self.assertEqual(code, 1)
        with open(report, encoding="utf-8") as f:
            text = f.read()
        self.assertIn("FAILED  something", text)
        self.assertIn("left out of the build", text)
        self.assertIn("SELF-TEST FAILED", text)


class TestCommands(unittest.TestCase):
    def setUp(self):
        """A command that falls through opens the app's window. Here that
        must fail the test, never appear on the screen."""
        from gaze_items import window

        def opened():
            raise AssertionError("the command opened the window")

        saved = window.main
        window.main = opened
        self.addCleanup(setattr, window, "main", saved)

    def test_the_command_the_build_runs_reaches_the_self_test(self):
        """build/check_app.py runs `self-test --report FILE` on the built
        app. Catches that command opening the window instead (the build
        would hang), dropping the report file, or losing the exit code."""
        from gaze_items import __main__ as cli
        tmp = tempfile.mkdtemp(prefix="gaze_items_cli_")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        report = os.path.join(tmp, "r.txt")
        saved, asked = selftest.main, []
        selftest.main = lambda report=None: asked.append(report) or 7
        try:
            self.assertEqual(cli.main(["self-test", "--report", report]), 7)
        finally:
            selftest.main = saved
        self.assertEqual(asked, [report])

    def test_version_is_printed_without_opening_anything(self):
        from gaze_items import __main__ as cli
        said = io.StringIO()
        with contextlib.redirect_stdout(said):
            self.assertEqual(cli.main(["--version"]), 0)
        self.assertEqual(said.getvalue().strip(), gaze_items.__version__)


class TestBuildRecipe(unittest.TestCase):
    def test_the_app_carries_the_detector_and_opens_without_a_terminal(self):
        """Catches an app shipped without the model (it would ask every
        user to download it, or fail), one that opens a console window
        beside itself, and a recipe that builds from some other entry."""
        spec = _read("build", "gaze_items.spec")
        self.assertIn(detect.MODEL_NAME, spec)
        self.assertIn('datas=[(MODEL, "models")]', spec)
        self.assertIn('raise SystemExit("The detector file is missing', spec)
        self.assertIn("console=False", spec)
        self.assertIn('"app_entry.py"', spec)
        self.assertIn('name="Gaze Items"', spec)
        self.assertIn("__version__", spec)             # the app's own version
        self.assertEqual(os.path.basename(detect.MODEL_PATH), detect.MODEL_NAME)

    def test_an_app_that_cannot_start_leaves_the_reason_in_its_log(self):
        """A built app has no Terminal. Catches it failing with nothing
        anywhere to say why."""
        entry = _load("app_entry", "build", "app_entry.py")
        from gaze_items import __main__ as cli
        tmp = tempfile.mkdtemp(prefix="gaze_items_log_")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        saved = (cli.main, settings.DATA)

        def broken():
            raise RuntimeError("a file is missing from the app")

        cli.main, settings.DATA = broken, os.path.join(tmp, "data")
        try:
            with self.assertRaises(RuntimeError):
                entry.main()
        finally:
            cli.main, settings.DATA = saved
        with open(os.path.join(tmp, "data", "gaze_items.log"),
                  encoding="utf-8") as f:
            self.assertIn("a file is missing from the app", f.read())

    def test_the_build_checks_before_it_ships(self):
        """The order of the build on GitHub. Catches the model being
        fetched after the app is built, the apps being attached to a
        release before the built app has been checked, a system being
        dropped, and a hand-started build attaching to no release."""
        text = _read(".github", "workflows", "build.yml")
        for system in ("macos-latest", "windows-latest"):
            self.assertIn(f"os: {system}", text)
        # No Intel Mac build (decided 2026-12-11): it would only cost time.
        self.assertNotIn("intel", text.lower().replace("no intel mac", ""))
        steps = ["download-model", "run: python build/test_times.py",
                 "PyInstaller --noconfirm build/gaze_items.spec",
                 "python build/check_app.py", "actions/upload-artifact",
                 "gh release upload"]
        places = [text.index(step) for step in steps]
        self.assertEqual(places, sorted(places))
        self.assertIn("tags: ['v*']", text)
        self.assertIn("if: env.TAG != ''", text)
        self.assertIn("${{ matrix.name }}.zip", text)

    def test_a_built_app_that_fails_or_says_nothing_is_not_passed(self):
        """build/check_app.py decides whether a build may ship. Catches a
        missing app, an app that exits 0 without a report (an old report
        left from the last build must not count), and a report with a
        failure in it being let through."""
        check = _load("check_app", "build", "check_app.py")
        tmp = tempfile.mkdtemp(prefix="gaze_items_check_")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        app = os.path.join(tmp, "app")
        report = os.path.join(tmp, "selftest.txt")
        saved = (check.MAC_APP, check.WINDOWS_APP, check.REPORT,
                 check.subprocess.call)
        check.MAC_APP = check.WINDOWS_APP = app
        check.REPORT = report
        said = io.StringIO()

        def runs(code, text):
            def call(command, timeout=None):
                self.assertEqual(command[1:], ["self-test", "--report",
                                               report])
                if text is not None:
                    with open(report, "w", encoding="utf-8") as f:
                        f.write(text)
                return code
            return call

        try:
            with contextlib.redirect_stdout(said):
                self.assertEqual(check.main(), 1)          # no app there
                open(app, "w").close()
                check.subprocess.call = runs(0, "ok\nALL CHECKS PASSED\n")
                self.assertEqual(check.main(), 0)
                # the last build's report is still lying there
                check.subprocess.call = runs(0, None)
                self.assertEqual(check.main(), 1)          # said nothing
                check.subprocess.call = runs(0, "FAILED  video\n")
                self.assertEqual(check.main(), 1)
                check.subprocess.call = runs(1, "ALL CHECKS PASSED\n")
                self.assertEqual(check.main(), 1)
        finally:
            (check.MAC_APP, check.WINDOWS_APP, check.REPORT,
             check.subprocess.call) = saved
        self.assertIn("not there", said.getvalue())

    def test_the_test_workflow_runs_the_whole_suite_only_on_the_test_branch(self):
        """.github/workflows/tests.yml is how window tests get run (they
        are skipped in the agent sandbox). Catches it running on main or
        on every branch (builds cost time), a missing model fetch (the
        detector tests would fail there), a lost system, and the tests
        being run in a way that skips the timing report."""
        text = _read(".github", "workflows", "tests.yml")
        self.assertIn("branches: [dev-tests]", text)
        self.assertNotIn("tags:", text)
        for system in ("windows-latest", "macos-latest"):
            self.assertIn(system, text)
        self.assertLess(text.index("download-model"),
                        text.index("build/test_times.py"))


if __name__ == "__main__":
    unittest.main()
