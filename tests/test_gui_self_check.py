"""`deepunzip-gui --self-check [--self-check-report PATH]`: the program loads
its toolkit on the offscreen platform, builds its window without showing it,
finds its engine, and says so with the exit code and the report file. No
message box is ever opened by it.

The tests here need no toolkit, except the ones marked `needs_toolkit`, which
start the real program in a process of their own.
"""

import importlib.util
import os
import subprocess
import sys
from pathlib import Path

import pytest

import deepunzip.gui
import test_main
from deepunzip.classes.ArchiveTypes import SevenZipNotFoundError
from deepunzip.gui import app
from deepunzip.gui import controller as controller_module
from deepunzip.gui.controller import Controller
from deepunzip.modules import archive_utils, i18n

from gui_support import make_root, states

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py

PACKAGE_HOME = Path(deepunzip.gui.__file__).parent.parent.parent
ENGINE_MISSING = "7-Zip executable not found at: /bundle/7z/macos/7zz"
needs_toolkit = pytest.mark.skipif(
    importlib.util.find_spec("PySide6") is None, reason="needs PySide6"
)


@pytest.fixture(autouse=True)
def _environment(monkeypatch, tmp_path):
    # The self-check sets the platform itself; the test run gets its own back.
    monkeypatch.setenv("QT_QPA_PLATFORM", "minimal")
    monkeypatch.chdir(tmp_path)


@pytest.fixture(autouse=True)
def boxes(monkeypatch):
    """Every message box the program would open. None is ever opened here."""
    shown = []
    monkeypatch.setattr(app, "message_box", shown.append)
    return shown


def _no_toolkit(monkeypatch):
    # `import PySide6...` then fails as it does where it is not installed.
    monkeypatch.setitem(sys.modules, "PySide6", None)


def _toolkit_loads(monkeypatch):
    monkeypatch.setattr(app, "_import_toolkit", lambda: None)


def _no_engine(monkeypatch):
    def missing(*args):
        raise SevenZipNotFoundError(ENGINE_MISSING)

    monkeypatch.setattr(archive_utils, "resolve_seven_zip_path", missing)


def _engine_found(monkeypatch):
    monkeypatch.setattr(archive_utils, "resolve_seven_zip_path", lambda *a: "7z")


def _window_builds(monkeypatch):
    monkeypatch.setattr(app, "_window_problem", lambda settings: None)


def _line(key, **params):
    return i18n.t(key, **params) + "\n"


# ------------------------------
# The arguments
# ------------------------------


def test_the_options_are_taken_out_and_the_rest_are_paths():
    options = app.parse_arguments(
        ["a", "--self-check-report", "r.txt", "b", "--self-check", "-x"]
    )

    assert options.self_check is True
    assert options.report == "r.txt"
    assert options.paths == ["a", "b", "-x"]
    assert options.report_missing is False


def test_the_report_file_may_be_joined_to_its_option():
    options = app.parse_arguments(["--self-check", "--self-check-report=out/r.txt"])

    assert (options.self_check, options.report) == (True, "out/r.txt")
    assert options.paths == []


def test_without_the_options_every_argument_is_a_path():
    options = app.parse_arguments(["/some/folder", "b.7z"])

    assert (options.self_check, options.report) == (False, None)
    assert options.paths == ["/some/folder", "b.7z"]


def test_a_report_option_without_a_file_fails_the_check(capsys):
    assert app.parse_arguments(["--self-check-report"]).report_missing is True

    assert app.main(["--self-check", "--self-check-report"]) == 2

    assert capsys.readouterr().err == _line("gui.self_check.report_missing")
    assert os.listdir() == []


# ------------------------------
# What fails it
# ------------------------------


def test_without_the_toolkit_the_report_says_why_and_the_code_is_2(
    monkeypatch, capsys, tmp_path, boxes
):
    _no_toolkit(monkeypatch)
    report = tmp_path / "report.txt"

    code = app.main(["--self-check", "--self-check-report", str(report)])

    printed = capsys.readouterr()
    assert code == 2
    assert report.read_bytes() == _line("gui.missing_toolkit").encode("utf-8")
    assert printed.err == _line("gui.missing_toolkit")
    assert printed.out == ""
    assert boxes == []


def test_a_toolkit_that_does_not_load_is_reported_with_its_reason(
    monkeypatch, capsys, tmp_path, boxes
):
    def broken():
        raise ImportError("libEGL.so.1: cannot open shared object file")

    monkeypatch.setattr(app, "_import_toolkit", broken)
    report = tmp_path / "report.txt"

    assert app.main(["--self-check", f"--self-check-report={report}"]) == 2

    reason = _line(
        "gui.start.toolkit_failed",
        detail="libEGL.so.1: cannot open shared object file",
    )
    assert report.read_text(encoding="utf-8") == reason
    assert capsys.readouterr().err == reason
    assert boxes == []


def test_a_missing_engine_is_in_the_report_and_the_code_is_2(
    monkeypatch, capsys, tmp_path, boxes
):
    _toolkit_loads(monkeypatch)
    _no_engine(monkeypatch)
    report = tmp_path / "report.txt"

    code = app.main(["--self-check", "--self-check-report", str(report)])

    assert code == 2
    assert report.read_text(encoding="utf-8") == ENGINE_MISSING + "\n"
    assert capsys.readouterr().err == ENGINE_MISSING + "\n"
    assert boxes == []


def test_the_engine_check_is_the_one_the_controller_runs_before_each_entry(
    fake_7z, monkeypatch, tmp_path
):
    """One implementation: what replaces it changes both."""
    _toolkit_loads(monkeypatch)
    monkeypatch.setattr(controller_module, "engine_problem", lambda: "no engine here")
    root = make_root(fake_7z, tmp_path, "a")
    controller = Controller()
    controller.add_paths([str(root)])
    report = tmp_path / "report.txt"

    controller.start()
    code = app.main(["--self-check", "--self-check-report", str(report)])

    assert states(controller) == [("a", "failed")]
    assert controller.entries[0].failure == "no engine here"
    assert code == 2
    assert report.read_text(encoding="utf-8") == "no engine here\n"


def test_a_window_that_cannot_be_built_is_reported(monkeypatch, tmp_path, boxes):
    _toolkit_loads(monkeypatch)
    _engine_found(monkeypatch)

    def build(arguments, settings):
        raise RuntimeError("no such widget")

    monkeypatch.setattr(app, "_build_window", build)
    report = tmp_path / "report.txt"

    assert app.main(["--self-check", "--self-check-report", str(report)]) == 2

    assert report.read_text(encoding="utf-8") == _line(
        "gui.start.window_failed", detail="RuntimeError: no such widget"
    )
    assert boxes == []


def test_an_unexpected_error_is_a_failed_check_not_a_traceback(
    monkeypatch, tmp_path, boxes
):
    def broken():
        raise RuntimeError("boom")

    monkeypatch.setattr(app, "_import_toolkit", broken)
    report = tmp_path / "report.txt"

    assert app.main(["--self-check", "--self-check-report", str(report)]) == 2

    assert report.read_text(encoding="utf-8") == _line(
        "error.unexpected", detail="RuntimeError: boom"
    )
    assert boxes == []


# ------------------------------
# The report file
# ------------------------------


def test_a_healthy_check_writes_ok_and_the_code_is_0(monkeypatch, capsys, tmp_path):
    _toolkit_loads(monkeypatch)
    _engine_found(monkeypatch)
    _window_builds(monkeypatch)
    report = tmp_path / "report.txt"

    code = app.main(["--self-check", "--self-check-report", str(report)])

    printed = capsys.readouterr()
    assert code == 0
    assert report.read_bytes() == b"ok\n"  # one line, the same on every system
    assert (printed.out, printed.err) == ("", "")
    assert os.listdir() == ["report.txt"]


def test_ok_is_not_translated(monkeypatch, tmp_path):
    monkeypatch.setenv("DEEPUNZIP_LANG", "zh")
    _toolkit_loads(monkeypatch)
    _engine_found(monkeypatch)
    _window_builds(monkeypatch)
    report = tmp_path / "report.txt"

    assert app.main(["--self-check", "--self-check-report", str(report)]) == 0

    assert report.read_bytes() == b"ok\n"


def test_a_healthy_check_without_a_report_writes_no_file(monkeypatch, capsys):
    _toolkit_loads(monkeypatch)
    _engine_found(monkeypatch)
    _window_builds(monkeypatch)

    assert app.main(["--self-check"]) == 0

    assert os.listdir() == []


def test_the_report_says_unfinished_while_the_toolkit_loads(monkeypatch, tmp_path):
    """Qt ends the process without a word when its platform plug-in is
    missing: the report must already say that the check did not finish."""
    report = tmp_path / "report.txt"
    seen = []

    def loading():
        seen.append(report.read_text(encoding="utf-8"))

    monkeypatch.setattr(app, "_import_toolkit", loading)
    _engine_found(monkeypatch)
    _window_builds(monkeypatch)

    assert app.main(["--self-check", "--self-check-report", str(report)]) == 0

    assert seen == [_line("gui.self_check.unfinished")]
    assert report.read_bytes() == b"ok\n"


def test_an_earlier_report_is_replaced(monkeypatch, tmp_path):
    _no_toolkit(monkeypatch)
    report = tmp_path / "report.txt"
    report.write_text("ok\n" * 50, encoding="utf-8")

    assert app.main(["--self-check", "--self-check-report", str(report)]) == 2

    assert report.read_text(encoding="utf-8") == _line("gui.missing_toolkit")


def test_a_report_that_cannot_be_written_fails_a_healthy_check(
    monkeypatch, capsys, tmp_path
):
    _toolkit_loads(monkeypatch)
    _engine_found(monkeypatch)
    _window_builds(monkeypatch)
    report = tmp_path / "no such folder" / "report.txt"

    assert app.main(["--self-check", "--self-check-report", str(report)]) == 2

    printed = capsys.readouterr().err
    assert str(report) in printed and printed.count("\n") == 1
    assert not report.parent.exists()


# ------------------------------
# Where and how it runs
# ------------------------------


def test_the_platform_is_offscreen_whatever_the_environment_says(monkeypatch):
    seen = []
    monkeypatch.setenv("QT_QPA_PLATFORM", "xcb")
    monkeypatch.setattr(
        app, "_import_toolkit", lambda: seen.append(os.environ["QT_QPA_PLATFORM"])
    )
    _engine_found(monkeypatch)
    _window_builds(monkeypatch)

    assert app.main(["--self-check"]) == 0

    assert seen == ["offscreen"]


def test_no_message_box_even_when_one_is_handed_in(monkeypatch, tmp_path, boxes):
    _toolkit_loads(monkeypatch)
    _no_engine(monkeypatch)
    handed_in = []

    assert app.main(["--self-check"], show_error=handed_in.append) == 2

    assert handed_in == [] and boxes == []


def test_the_check_works_without_standard_streams(monkeypatch, tmp_path):
    """A windowed Windows program has no standard streams at all."""
    _toolkit_loads(monkeypatch)
    _no_engine(monkeypatch)
    report = tmp_path / "report.txt"
    for name in ("stdin", "stdout", "stderr", "__stdout__", "__stderr__"):
        monkeypatch.setattr(sys, name, None)

    code = app.main(["--self-check", "--self-check-report", str(report)])

    assert code == 2
    assert report.read_text(encoding="utf-8") == ENGINE_MISSING + "\n"


# ------------------------------
# The real program (needs the toolkit)
# ------------------------------

# Run in a process of its own: the program makes its own application object.
# Its event loop is replaced, so even a program that does not know the
# option cannot wait for a user, and `minimal` draws nothing on any screen.
_PROGRAM = (
    "import sys\n"
    "from pathlib import Path\n"
    "from deepunzip.modules import program_folder\n"
    "home = Path(sys.argv.pop(1))\n"
    "program_folder.program_folder = lambda: home\n"
    "from deepunzip.gui import app\n"
    "from deepunzip.gui.views import application\n"
    "def no_event_loop(self):\n"
    "    print('the event loop was started')\n"
    "    return 0\n"
    "application.Application.exec = no_event_loop\n"
    "build_window = app._build_window\n"
    "def look(arguments, settings):\n"
    "    built = build_window(arguments, settings)\n"
    "    qt, threads, window = built\n"
    "    shown = [w for w in qt.topLevelWidgets() if w.isVisible()]\n"
    "    kind = type(window).__name__\n"
    "    print(qt.platformName(), qt.arguments()[1:], kind, len(shown))\n"
    "    return built\n"
    "app._build_window = look\n"
    "sys.exit(app.main(sys.argv[1:]))\n"
)


def _program(tmp_path, *arguments):
    program = tmp_path / "program"
    program.mkdir()
    environment = dict(os.environ, QT_QPA_PLATFORM="minimal", DEEPUNZIP_LANG="en")
    done = subprocess.run(
        [sys.executable, "-c", _PROGRAM, str(program), *arguments],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        env=environment,
        cwd=PACKAGE_HOME,
    )
    return done, program


@needs_toolkit
def test_the_real_program_passes_its_self_check_and_shows_nothing(tmp_path):
    report = tmp_path / "out" / "report.txt"
    report.parent.mkdir()

    done, program = _program(
        tmp_path,
        "--self-check",
        "--self-check-report",
        str(report),
        # Qt's own option would beat the environment if Qt were given it.
        "-platform",
        "minimal",
    )

    assert done.returncode == 0, done.stderr
    assert report.read_bytes() == b"ok\n"
    # Offscreen, Qt got no argument, the window was built, nothing is shown,
    # and no event loop ran.
    assert done.stdout.splitlines() == ["offscreen [] MainWindow 0"]
    # Qt may warn about fonts there; the program itself says nothing.
    assert "Traceback" not in done.stderr and "self-check" not in done.stderr
    assert os.listdir(program) == []  # no file but the report
    assert os.listdir(report.parent) == ["report.txt"]


@needs_toolkit
def test_the_real_program_fails_its_self_check_without_the_engine(tmp_path):
    report = tmp_path / "report.txt"
    code = (
        "from deepunzip.classes.ArchiveTypes import SevenZipNotFoundError\n"
        "from deepunzip.modules import archive_utils\n"
        "def missing(*args):\n"
        f"    raise SevenZipNotFoundError({ENGINE_MISSING!r})\n"
        "archive_utils.resolve_seven_zip_path = missing\n"
    )
    environment = dict(os.environ, QT_QPA_PLATFORM="minimal", DEEPUNZIP_LANG="en")

    done = subprocess.run(
        [
            sys.executable,
            "-c",
            code + _PROGRAM,
            str(tmp_path),
            "--self-check",
            "--self-check-report",
            str(report),
        ],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        env=environment,
        cwd=PACKAGE_HOME,
    )

    assert done.returncode == 2, done.stderr
    assert report.read_text(encoding="utf-8") == ENGINE_MISSING + "\n"
    assert ENGINE_MISSING in done.stderr.splitlines()
    assert "the event loop was started" not in done.stdout


# ------------------------------
# A package knows where it is installed
# ------------------------------
# The scan skips the program's own installation (`read_dir`); in a package
# that depends on `installation_folder()` finding it. The self-check is what
# runs inside every package the release builds, so it checks that too.


def _frozen(monkeypatch, executable):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))


def _installed_at(monkeypatch, folder):
    from deepunzip.modules import program_folder

    monkeypatch.setattr(program_folder, "installation_folder", lambda: folder)


def _passing(monkeypatch):
    _toolkit_loads(monkeypatch)
    _engine_found(monkeypatch)
    _window_builds(monkeypatch)


def test_a_package_that_finds_its_installation_passes(monkeypatch, tmp_path):
    _passing(monkeypatch)
    installation = tmp_path / "deepunzip-gui"
    _frozen(monkeypatch, installation / "deepunzip-gui")
    _installed_at(monkeypatch, installation)
    report = tmp_path / "report.txt"

    assert app.main(["--self-check", "--self-check-report", str(report)]) == 0
    assert report.read_text(encoding="utf-8") == "ok\n"


def test_a_package_that_cannot_find_its_installation_fails(monkeypatch, tmp_path):
    """Without it the program could extract, and recycle, its own files."""
    _passing(monkeypatch)
    executable = tmp_path / "deepunzip-gui" / "deepunzip-gui"
    _frozen(monkeypatch, executable)
    _installed_at(monkeypatch, tmp_path / "elsewhere")
    report = tmp_path / "report.txt"

    assert app.main(["--self-check", "--self-check-report", str(report)]) == 2
    text = i18n.t("gui.self_check.installation_unknown", executable=executable)
    assert report.read_text(encoding="utf-8") == text + "\n"


def test_a_one_file_program_passes(monkeypatch, tmp_path):
    """Its own places are its executable and the folder it unpacked into."""
    _passing(monkeypatch)
    _frozen(monkeypatch, tmp_path / "Downloads" / "deepunzip-gui.exe")
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "Temp" / "_MEI1"), False)
    report = tmp_path / "report.txt"

    assert app.main(["--self-check", "--self-check-report", str(report)]) == 0
    assert report.read_text(encoding="utf-8") == "ok\n"


def test_a_program_whose_unpacked_folder_is_not_skipped_fails(monkeypatch, tmp_path):
    """The folder the libraries came from must be one of the skipped places."""
    from deepunzip.modules import program_folder

    _passing(monkeypatch)
    executable = tmp_path / "Downloads" / "deepunzip-gui.exe"
    _frozen(monkeypatch, executable)
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path / "Temp" / "_MEI1"), False)
    monkeypatch.setattr(program_folder, "installation_paths", lambda: (executable,))
    report = tmp_path / "report.txt"

    assert app.main(["--self-check", "--self-check-report", str(report)]) == 2
    text = i18n.t("gui.self_check.installation_unknown", executable=executable)
    assert report.read_text(encoding="utf-8") == text + "\n"


def test_a_source_run_has_no_installation_to_find(monkeypatch, tmp_path):
    _passing(monkeypatch)
    _installed_at(monkeypatch, None)
    report = tmp_path / "report.txt"

    assert app.main(["--self-check", "--self-check-report", str(report)]) == 0
