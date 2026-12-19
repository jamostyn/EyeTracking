"""Shipping: the version, where a built app keeps its files, the self-test
a built app is checked with, and the build and release recipes
(build/, .github/workflows/release.yml). Nothing here builds an app,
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
from tests import slow

ROOT = settings.PROJECT


def _read(*parts):
    with open(os.path.join(ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def _read_file(path):
    with open(path, encoding="utf-8") as f:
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
    @slow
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
        self.assertIn('datas=[(MODEL, "models"), (NOTICES, "notices")]', spec)
        self.assertIn("collect_notices.py", spec)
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

    def test_the_release_checks_before_it_ships(self):
        """The order of the build on GitHub (package.yml, which a test push and a release both run).
        Catches the model being fetched after the tests, the licence notices collected after the build,
        the zip attached before the built app and its checksum were checked, a system being dropped,
        a release path of its own beside the shared build, the release being published without every
        build having succeeded, and a second way to release (build.yml, release.sh) coming back."""
        text = _read(".github", "workflows", "package.yml")
        for system in ("macos-latest", "windows-latest"):
            self.assertIn(f"os: {system}", text)
        # No Intel Mac build (decided 2026-12-11): it would only cost time.
        self.assertNotIn("intel", text.lower().replace("no intel mac", ""))
        steps = ["download-model", "build/test_times.py", "tests.test_clipboard", "build/collect_notices.py",
                 "PyInstaller --noconfirm build/gaze_items.spec", "python build/check_app.py",
                 "hashlib.sha256", "build/check_sha256.py", "gh release upload"]
        places = [text.index(step) for step in steps]
        self.assertEqual(places, sorted(places))
        self.assertIn("requirements-build.txt", text)
        self.assertIn('ZIP="GazeItems-${TAG:-test}-${{ matrix.name }}.zip"', text)
        self.assertNotRegex(text, r"(?m)^permissions:")    # the caller's apply: read for tests, write for a release
        release = _read(".github", "workflows", "release.yml")
        self.assertIn("tags: ['v*']", release)
        self.assertIn("uses: ./.github/workflows/package.yml", release)
        self.assertIn("tag: ${{ github.ref_name }}", release)
        self.assertIn("needs: [draft, package]", release)
        self.assertNotRegex(release[release.index("  publish:"):], r"(?m)^\s*if:")   # runs only when all succeeded
        self.assertIn("--draft=false --latest", release)
        # a release builds only when dev-tests passed these exact files: the two files agree on the input
        self.assertIn("skip_tests:\n        type: boolean", text)
        # the Tk check, the suite and the real clipboard test
        self.assertEqual(text.count("if: ${{ !inputs.skip_tests }}"), 3)
        self.assertIn("WS_REAL_CLIPBOARD", text)
        self.assertIn("skip_tests: ${{ needs.tested.outputs.skip == 'true' }}", release)
        self.assertIn("workflows/tests.yml/runs?branch=dev-tests&status=success", release)
        # the comparison ignores exactly the version line (the release writes its version there)
        self.assertIn("gaze_items/__init__.py", release)
        self.assertIn("fetch-depth: 0", release)
        self.assertIn("fetch-depth: 0", release)   # the comparison reads the test branch's commits
        # every file the publish job demands is one the package job makes
        for name in ("GazeItems-$TAG-mac-apple-silicon.zip", "GazeItems-$TAG-windows.zip"):
            self.assertIn(f'"{name}"', release)
            self.assertIn(f'"{name}.sha256"', release)
        for system in ("mac-apple-silicon", "windows"):
            self.assertIn(f"name: {system}", text)
        self.assertFalse(os.path.exists(os.path.join(ROOT, ".github", "workflows", "build.yml")))
        self.assertFalse(os.path.exists(os.path.join(ROOT, "build", "release.sh")))

    @unittest.skipIf(os.name == "nt", "the release workflow runs its bash lines on Linux only")
    @unittest.skipUnless(shutil.which("bash") and shutil.which("git"), "needs bash and git")
    def test_a_release_skips_testing_only_for_files_dev_tests_passed_apart_from_the_version_line(self):
        """Catches: the skip never matching (the release writes its own version into gaze_items/__init__.py, so a
        plain tree hash always differed), or matching when any other file differs. Runs the workflow's own
        comparison on made-up commits."""
        workflow = _read(".github", "workflows", "release.yml")
        function = re.search(r"^ +(norm\(\) \{.*?^ +\})$", workflow, re.M | re.S).group(1)
        with tempfile.TemporaryDirectory() as folder:
            def git(*args, **options):
                return subprocess.run(["git", "--git-dir", folder, "-c", "user.name=t", "-c", "user.email=t@example.com", *args],
                                      check=True, capture_output=True, text=True, **options).stdout.strip()

            def commit(version, other):   # a bare repository: the commit is built from blobs and trees
                def blob(text):
                    return git("hash-object", "-w", "--stdin", input=text)
                init = blob('__version__ = "%s"\n' % version)
                package = git("mktree", input=f"100644 blob {init}\t__init__.py\n")
                top = git("mktree", input=f"100644 blob {blob(other)}\tother.py\n040000 tree {package}\tgaze_items\n")
                return git("commit-tree", top, "-m", "c")
            git("init", "-q", "--bare", "--template=")
            tested, released, changed = commit("0.1.15", "a"), commit("0.1.16", "a"), commit("0.1.16", "b")

            def norm(commit_id):
                return subprocess.run(["bash", "-c", function + f"\nnorm {commit_id}"], env={**os.environ, "GIT_DIR": folder},
                                      check=True, capture_output=True, text=True).stdout
            self.assertEqual(norm(tested), norm(released))
            self.assertNotEqual(norm(released), norm(changed))

    def test_the_versions_the_build_installs_are_pinned(self):
        """A release is built from pinned versions. Catches a library or the app
        builder left to whatever is newest on the day."""
        for name in ("requirements.txt", "requirements-build.txt"):
            lines = [l.strip() for l in _read(name).splitlines() if l.strip() and not l.startswith("#")]
            self.assertTrue(lines, name)
            for line in lines:
                self.assertRegex(line, r"^[A-Za-z0-9_.-]+==\d+(\.\d+)*$", f"{name}: {line}")

    def test_the_checksum_file_is_checked_against_its_zip(self):
        """build/check_sha256.py runs before a zip is attached. Catches a checksum that is not
        `<hash>  <name>`, one of another file, one that is not the zip's, and a missing zip."""
        check = _load("check_sha256", "build", "check_sha256.py")
        tmp = tempfile.mkdtemp(prefix="gaze_items_sha_")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        zip_path = os.path.join(tmp, "A.zip")
        with open(zip_path, "wb") as f:
            f.write(b"made-up zip")
        import hashlib
        digest = hashlib.sha256(b"made-up zip").hexdigest()
        sha = zip_path + ".sha256"

        def write(text):
            with open(sha, "w", encoding="utf-8") as f:
                f.write(text)
            return check.problem(sha)

        self.assertIsNone(write(f"{digest}  A.zip\n"))
        self.assertIn("not '<64", write(f"{digest} A.zip\n"))             # one space
        self.assertIn("not '<64", write(f"{digest[:-1]}  A.zip\n"))        # short
        self.assertIn("not the zip it belongs to", write(f"{digest}  B.zip\n"))
        self.assertIn("not the SHA-256", write(f"{'0' * 64}  A.zip\n"))
        os.remove(zip_path)
        self.assertIn("not next to", write(f"{digest}  A.zip\n"))

    def test_the_licence_notices_are_collected_and_carried(self):
        """The model's and libraries' licences must travel with the app. Catches the notices
        folder missing its two committed files, a library with no licence file being built anyway,
        a collection that leaves out files in nested licence folders, and old files left over."""
        for name in ("THIRD_PARTY_NOTICES.md", "APACHE-2.0.txt"):
            self.assertTrue(os.path.isfile(os.path.join(ROOT, "notices", name)), name)
        self.assertIn("Apache License", _read("notices", "APACHE-2.0.txt"))
        collect = _load("collect_notices", "build", "collect_notices.py")
        tmp = tempfile.mkdtemp(prefix="gaze_items_notices_")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        site, into = os.path.join(tmp, "site"), os.path.join(tmp, "libraries")
        os.makedirs(os.path.join(site, "lib-1.0.dist-info", "licenses", "sub"))
        for name, text in (("lib-1.0.dist-info/LICENSE.txt", "top"),
                           ("lib-1.0.dist-info/licenses/sub/part-licence.txt", "nested"),
                           ("lib-1.0.dist-info/METADATA", "not a licence")):
            with open(os.path.join(site, name), "w", encoding="utf-8") as f:
                f.write(text)
        from importlib.metadata import PackagePath

        class Fake:
            def __init__(self, names):
                self.files = [PackagePath(*n.split("/")) for n in names]

            def locate_file(self, entry):
                return os.path.join(site, *entry.parts)

        everything = ["lib-1.0.dist-info/LICENSE.txt", "lib-1.0.dist-info/licenses/sub/part-licence.txt",
                      "lib-1.0.dist-info/METADATA", "lib/code.py"]
        os.makedirs(into)
        with open(os.path.join(into, "old.txt"), "w") as f:
            f.write("left from the last build")
        counts = collect.collect(("lib",), into, lambda name: Fake(everything))
        self.assertEqual(counts, {"lib": 2})
        self.assertEqual(sorted(os.listdir(os.path.join(into, "lib"))), ["LICENSE.txt", "licenses"])
        self.assertTrue(os.path.isfile(os.path.join(into, "lib", "licenses", "sub", "part-licence.txt")))
        self.assertFalse(os.path.exists(os.path.join(into, "old.txt")))
        with self.assertRaisesRegex(SystemExit, "No licence file"):
            collect.collect(("lib",), into, lambda name: Fake(["lib-1.0.dist-info/METADATA"]))
        self.assertIn("notices", _read(".gitignore"))

    def test_python_and_tcl_tk_texts_are_collected_and_a_missing_one_stops_the_build(self):
        """Tcl/Tk asks for its copyright notice in every copy, Python for its licence. Catches either text
        not being copied into libraries/, a missing one letting the build go on, and the notices table
        losing its OpenSSL row."""
        collect = _load("collect_notices", "build", "collect_notices.py")
        tmp = tempfile.mkdtemp(prefix="gaze_items_runtime_")
        self.addCleanup(shutil.rmtree, tmp, ignore_errors=True)
        prefix = os.path.join(tmp, "py")
        stdlib = os.path.join(prefix, "lib", "python3.11")
        os.makedirs(stdlib)
        os.makedirs(os.path.join(prefix, "lib", "tk8.6", "demos"))
        for path, text in ((os.path.join(stdlib, "LICENSE.txt"), "python text"),
                           (os.path.join(prefix, "lib", "tk8.6", "demos", "license.terms"), "tcl text")):
            with open(path, "w") as f:
                f.write(text)
        found = collect.find_runtime_texts(prefix, stdlib)
        into = os.path.join(tmp, "libraries")
        self.assertEqual(collect.collect_runtime(into, found), {"python": "LICENSE.txt", "tcl-tk": "license.terms"})
        self.assertEqual(_read_file(os.path.join(into, "python", "LICENSE.txt")), "python text")
        self.assertEqual(_read_file(os.path.join(into, "tcl-tk", "license.terms")), "tcl text")
        os.remove(os.path.join(prefix, "lib", "tk8.6", "demos", "license.terms"))
        with self.assertRaisesRegex(SystemExit, "tcl-tk"):
            collect.collect_runtime(os.path.join(tmp, "again"), collect.find_runtime_texts(prefix, stdlib))
        self.assertIn("OpenSSL", _read("notices", "THIRD_PARTY_NOTICES.md"))
        self.assertIn('"python", "tcl-tk"', _read("gaze_items", "selftest.py"))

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

    def test_the_test_workflow_runs_the_whole_build_only_on_the_test_branch(self):
        """.github/workflows/tests.yml is how window tests get run (they are skipped in the agent
        sandbox) and how the build is proved before a release. Catches it running on main, a tag or
        every branch, a run that releases or attaches anything (no tag is passed), and a lost system
        or model fetch or timing report in the shared build it calls."""
        text = _read(".github", "workflows", "tests.yml")
        self.assertNotIn("tags:", text)
        self.assertIn("uses: ./.github/workflows/package.yml", text)
        self.assertNotIn("tag:", text)
        self.assertIn("contents: read", text)
        package = _read(".github", "workflows", "package.yml")
        for system in ("windows-latest", "macos-latest"):
            self.assertIn(system, package)
        self.assertLess(package.index("download-model"), package.index("build/test_times.py"))
        self.assertIn("inputs.tag == ''", package)   # kept with the run, not released
        self.assertIn("branches: [dev-tests, dev-probe]", text)
        # Windows checks the id file out with CRLF; read raw, no id is found (2026-12-18 probe).
        self.assertIn("-m unittest -v $(tr -d '\\r' < .probe-tests)", package)


class TestReleasedMode(unittest.TestCase):
    def test_a_copy_without_dev_features_runs_and_refuses_dev(self):
        """A released copy is the app with gaze_items/dev_only left out,
        and the shared code it ships (workspace_shared/). Catches released
        code that needs a dev file (it would not start), the copy reaching
        for shared code outside itself (a development install has it; a
        GitHub machine and a user do not), and --dev doing anything there
        but saying it has none."""
        tmp = tempfile.mkdtemp(prefix="gaze-released-")
        self.addCleanup(shutil.rmtree, tmp, True)
        skip = shutil.ignore_patterns("dev_only", "__pycache__")
        for part in ("gaze_items", "workspace_shared"):
            shutil.copytree(os.path.join(ROOT, part), os.path.join(tmp, part),
                            ignore=skip)
        # Only the copy's own shared code may be found.
        start = ("import os, runpy, sys; sys.path[:] = [p for p in sys.path "
                 "if not os.path.isdir(os.path.join(p, 'workspace_shared'))]; "
                 "sys.path.insert(0, os.getcwd()); sys.argv[0] = 'gaze_items'; "
                 "runpy.run_module('gaze_items', run_name='__main__')")

        def run(*args):
            return subprocess.run(
                [sys.executable, "-B", "-c", start, *args], cwd=tmp,
                capture_output=True, text=True, timeout=60)
        done = run("--version")
        self.assertEqual((done.returncode, done.stdout.strip()),
                         (0, gaze_items.__version__), done.stderr)
        for args in (("--dev",), ("--dev", "download-body-models"),
                     ("body", "x")):
            done = run(*args)
            self.assertEqual(done.returncode, 1, args)
            self.assertIn("no dev features", done.stderr)


if __name__ == "__main__":
    unittest.main()
