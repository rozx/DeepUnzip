"""The entry point of the graphical program without its toolkit: one line
that names the optional group, exit code 2 (needs no PySide6), and how the
command and the optional dependency are declared. Also what it does with an
error before its window exists: a message box, exit code 2."""

import importlib.util
import subprocess
import sys
import tomllib
from pathlib import Path

import pytest

import deepunzip.gui
from deepunzip.classes.ArchiveTypes import SevenZipNotFoundError
from deepunzip.gui import app
from deepunzip.modules import archive_utils, i18n

PACKAGE_HOME = Path(deepunzip.gui.__file__).parent.parent.parent
# The real one: every test gets a replacement that draws nothing (conftest).
message_box = app.message_box
# The real one: every test runs the start as on a supported Python (conftest).
python_version = app._python_version
PYPROJECT = PACKAGE_HOME / "pyproject.toml"


def _python(code):
    return subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        cwd=PACKAGE_HOME,
    )


def _no_toolkit(monkeypatch):
    # `import PySide6...` then fails as it does where it is not installed.
    monkeypatch.setitem(sys.modules, "PySide6", None)


@pytest.fixture
def boxes(monkeypatch):
    """Every message box the program would open. None is ever opened here."""
    shown = []
    monkeypatch.setattr(app, "message_box", shown.append)
    return shown


def test_without_the_toolkit_one_line_names_the_group_and_the_code_is_2(
    monkeypatch, capsys, boxes
):
    _no_toolkit(monkeypatch)

    code = app.main([])

    printed = capsys.readouterr()
    assert code == 2
    # A source run: started from a terminal, and nothing to draw a box with.
    assert boxes == []
    assert printed.out == ""
    assert printed.err.count("\n") == 1 and printed.err.endswith("\n")
    assert "PySide6" in printed.err
    assert "poetry install --with gui" in printed.err


def test_the_missing_toolkit_line_is_in_the_language_of_the_run(monkeypatch, capsys):
    _no_toolkit(monkeypatch)
    monkeypatch.setenv("DEEPUNZIP_LANG", "zh")

    assert app.main(["/some/folder"]) == 2

    line = capsys.readouterr().err
    assert line == i18n.CATALOG["gui.missing_toolkit"]["zh"] + "\n"
    assert "poetry install --with gui" in line


def test_another_missing_module_is_not_reported_as_the_toolkit(
    monkeypatch, capsys, boxes
):
    import builtins

    real_import = builtins.__import__

    def failing_import(name, *args, **kwargs):
        if name.startswith("PySide6"):
            raise ModuleNotFoundError("No module named 'libfoo'", name="libfoo")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", failing_import)

    assert app.main([]) == 2

    # The real cause is not hidden behind "install the gui group".
    text = i18n.t("gui.start.toolkit_failed", detail="No module named 'libfoo'")
    assert capsys.readouterr().err == text + "\n"
    assert "poetry install" not in text
    assert boxes == [text]


# ------------------------------
# An error before the window exists
# ------------------------------

ENGINE_MISSING = "7-Zip executable not found at: /bundle/7z/macos/7zz"
STREAMS = ("stdin", "stdout", "stderr", "__stdout__", "__stderr__")


def _toolkit_loads(monkeypatch):
    monkeypatch.setattr(app, "_import_toolkit", lambda: None)


def _no_engine(monkeypatch):
    def missing(*args):
        raise SevenZipNotFoundError(ENGINE_MISSING)

    monkeypatch.setattr(archive_utils, "resolve_seven_zip_path", missing)


def _no_window(monkeypatch):
    """The window is never built: a test that gets that far fails."""

    def build(arguments, settings):
        raise AssertionError("the window was built")

    monkeypatch.setattr(app, "_build_window", build)


def test_a_missing_engine_is_shown_in_a_message_box_and_the_code_is_2(
    monkeypatch, capsys, boxes
):
    _toolkit_loads(monkeypatch)
    _no_engine(monkeypatch)
    _no_window(monkeypatch)

    code = app.main(["/some/folder"])

    assert code == 2
    assert boxes == [ENGINE_MISSING]
    assert capsys.readouterr().err == ENGINE_MISSING + "\n"


def test_the_message_box_can_be_handed_in(monkeypatch, boxes):
    _toolkit_loads(monkeypatch)
    _no_engine(monkeypatch)
    _no_window(monkeypatch)
    handed_in = []

    assert app.main([], show_error=handed_in.append) == 2

    assert handed_in == [ENGINE_MISSING] and boxes == []


def test_a_toolkit_that_does_not_load_is_shown_in_a_message_box(
    monkeypatch, capsys, boxes
):
    def broken():
        raise ImportError("DLL load failed while importing QtWidgets")

    monkeypatch.setattr(app, "_import_toolkit", broken)
    _no_window(monkeypatch)

    assert app.main([]) == 2

    text = i18n.t(
        "gui.start.toolkit_failed", detail="DLL load failed while importing QtWidgets"
    )
    assert boxes == [text]
    assert capsys.readouterr().err == text + "\n"


def test_a_package_without_its_toolkit_is_broken_not_missing_a_group(
    monkeypatch, capsys, boxes
):
    """A packaged program cannot be told to run Poetry."""
    _no_toolkit(monkeypatch)
    monkeypatch.setattr(sys, "frozen", True, raising=False)

    assert app.main([]) == 2

    (text,) = boxes
    assert "PySide6" in text and "poetry install" not in text
    assert capsys.readouterr().err == text + "\n"


def test_a_window_that_cannot_be_built_is_shown_in_a_message_box(
    monkeypatch, capsys, boxes
):
    _toolkit_loads(monkeypatch)
    monkeypatch.setattr(archive_utils, "resolve_seven_zip_path", lambda *a: "7z")

    def build(arguments, settings):
        raise RuntimeError("no such widget")

    monkeypatch.setattr(app, "_build_window", build)

    assert app.main([]) == 2

    text = i18n.t("gui.start.window_failed", detail="RuntimeError: no such widget")
    assert boxes == [text]
    assert capsys.readouterr().err == text + "\n"


def test_a_message_box_that_fails_does_not_change_the_exit_code(monkeypatch):
    _toolkit_loads(monkeypatch)
    _no_engine(monkeypatch)
    _no_window(monkeypatch)

    def broken_box(text):
        raise RuntimeError("no display")

    assert app.main([], show_error=broken_box) == 2


def test_a_start_error_without_standard_streams_still_gets_its_box(monkeypatch, boxes):
    """A windowed Windows program has no standard streams at all."""
    _toolkit_loads(monkeypatch)
    _no_engine(monkeypatch)
    _no_window(monkeypatch)
    for name in STREAMS:
        monkeypatch.setattr(sys, name, None)

    assert app.main([]) == 2

    assert boxes == [ENGINE_MISSING]


def test_a_missing_toolkit_without_standard_streams_is_still_code_2(monkeypatch):
    _no_toolkit(monkeypatch)
    for name in STREAMS:
        monkeypatch.setattr(sys, name, None)

    assert app.main([]) == 2


# ------------------------------
# The message box itself
# ------------------------------


@pytest.fixture
def drawn(monkeypatch):
    """What each way of drawing a box was asked to draw."""
    calls = []
    for name in ("_windows_box", "_macos_box", "_toolkit_box"):
        monkeypatch.setattr(
            app, name, lambda title, text, name=name: calls.append((name, title, text))
        )
    return calls


@pytest.mark.parametrize(
    "platform, way",
    [
        ("win32", "_windows_box"),
        ("darwin", "_macos_box"),
        ("linux", "_toolkit_box"),
        ("freebsd14", "_toolkit_box"),
    ],
)
def test_each_system_has_one_way_to_draw_the_box(monkeypatch, drawn, platform, way):
    monkeypatch.setattr(sys, "platform", platform)

    message_box("7-Zip is not there")

    assert drawn == [(way, "DeepUnzip", "7-Zip is not there")]


def test_a_box_that_cannot_be_drawn_is_not_an_error(monkeypatch):
    def broken(title, text):
        raise OSError("no window station")

    for name in ("_windows_box", "_macos_box", "_toolkit_box"):
        monkeypatch.setattr(app, name, broken)

    message_box("7-Zip is not there")


def test_the_windows_box_is_the_systems_own(monkeypatch):
    import ctypes

    calls = []

    class User32:
        @staticmethod
        def MessageBoxW(owner, text, title, kind):
            calls.append((owner, text, title, kind))
            return 1

    class Windll:
        user32 = User32

    monkeypatch.setattr(ctypes, "windll", Windll, raising=False)

    app._windows_box("DeepUnzip", "7-Zip is not there")

    # MB_OK | MB_ICONERROR | MB_SETFOREGROUND
    assert calls == [(None, "7-Zip is not there", "DeepUnzip", 0x10010)]


def test_the_macos_box_gets_its_texts_as_arguments_not_as_script(monkeypatch):
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        return subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(app.subprocess, "run", run)

    app._macos_box("DeepUnzip", 'a "quoted" text\nwith two lines')

    ((command, kwargs),) = calls
    assert command[0] == "/usr/bin/osascript"
    assert command[-2:] == ["DeepUnzip", 'a "quoted" text\nwith two lines']
    script = command[1:-2]
    assert script[0::2] == ["-e"] * (len(script) // 2)
    assert not any("quoted" in line or "DeepUnzip" in line for line in script)
    assert kwargs["check"] is False
    assert kwargs["stdin"] == subprocess.DEVNULL


@pytest.mark.skipif(importlib.util.find_spec("PySide6") is None, reason="PySide6")
def test_the_toolkit_box_is_a_critical_message_box(monkeypatch):
    import qt_support
    from PySide6.QtWidgets import QMessageBox

    qt_support.application()
    calls = []
    monkeypatch.setattr(
        QMessageBox, "critical", lambda *arguments: calls.append(arguments)
    )

    app._toolkit_box("DeepUnzip", "7-Zip is not there")

    assert calls == [(None, "DeepUnzip", "7-Zip is not there")]


def test_the_toolkit_box_needs_a_display(monkeypatch):
    """Without one Qt would end the process instead of returning 2."""
    for name in ("DISPLAY", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(name, raising=False)

    assert app._display_available("linux") is False
    assert app._display_available("win32") is True
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    assert app._display_available("linux") is True


def test_the_command_exits_with_code_2_without_the_toolkit():
    done = _python(
        "import sys\n"
        "sys.modules['PySide6'] = None\n"
        "from deepunzip.gui.app import main\n"
        "sys.exit(main([]))\n"
    )

    assert done.returncode == 2, done.stderr
    assert len(done.stderr.splitlines()) == 1 and "gui" in done.stderr


def test_importing_the_entry_point_loads_no_graphical_toolkit():
    done = _python(
        "import sys\n"
        "import deepunzip.gui.app\n"
        "loaded = [m for m in sys.modules if m.split('.')[0] == 'PySide6']\n"
        "assert not loaded, loaded\n"
    )

    assert done.returncode == 0, done.stderr


def test_the_command_and_the_optional_group_are_declared():
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    poetry = project["tool"]["poetry"]

    assert poetry["scripts"]["deepunzip-gui"] == "deepunzip.gui.app:main"
    group = poetry["group"]["gui"]
    assert group["optional"] is True
    assert list(group["dependencies"]) == ["pyside6-essentials"]
    # Not a dependency of the console program.
    assert "pyside6-essentials" not in poetry["dependencies"]
    assert not any(name.lower().startswith("pyside") for name in poetry["dependencies"])


def test_only_the_toolkit_may_be_missing_for_the_type_check():
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    overrides = project["tool"]["mypy"]["overrides"]

    assert overrides == [
        {"module": ["PySide6", "PySide6.*"], "ignore_missing_imports": True}
    ]


# ------------------------------
# The Python the graphical program runs on
# ------------------------------


def _on_python(monkeypatch, version):
    monkeypatch.setattr(app, "_python_version", lambda: version)


def test_the_graphical_program_needs_python_3_13_or_later():
    assert app.MINIMUM_PYTHON == (3, 13)


def test_an_older_python_is_one_line_and_code_2_before_the_toolkit_is_tried(
    monkeypatch, capsys, boxes
):
    _on_python(monkeypatch, (3, 12))
    _no_toolkit(monkeypatch)

    assert app.main(["/some/folder"]) == 2

    printed = capsys.readouterr()
    text = i18n.t("gui.start.python_too_old", version="3.12", minimum="3.13")
    # Started from a terminal: one line, no box, and not "install the group",
    # which would install nothing on this Python.
    assert printed.err == text + "\n"
    assert "3.12" in text and "3.13" in text
    assert boxes == []


def test_an_older_python_fails_the_self_check_with_its_reason(
    monkeypatch, tmp_path, boxes
):
    _on_python(monkeypatch, (3, 12))
    _toolkit_loads(monkeypatch)
    _no_window(monkeypatch)
    report = tmp_path / "report.txt"

    assert app.main(["--self-check", "--self-check-report", str(report)]) == 2

    text = i18n.t("gui.start.python_too_old", version="3.12", minimum="3.13")
    assert report.read_text(encoding="utf-8") == text + "\n"
    assert boxes == []


def test_a_package_on_an_older_python_is_broken_and_gets_a_box(
    monkeypatch, capsys, boxes
):
    _on_python(monkeypatch, (3, 12))
    monkeypatch.setattr(sys, "frozen", True, raising=False)

    assert app.main([]) == 2

    text = i18n.t("gui.start.python_too_old", version="3.12", minimum="3.13")
    assert boxes == [text]


@pytest.mark.parametrize("version", [(3, 13), (3, 14)])
def test_python_3_13_and_later_start_as_before(monkeypatch, boxes, version):
    _on_python(monkeypatch, version)
    _toolkit_loads(monkeypatch)
    _no_engine(monkeypatch)
    _no_window(monkeypatch)

    # The start goes on to the next check: the engine.
    assert app.main([]) == 2
    assert boxes == [ENGINE_MISSING]


def test_the_version_seam_reads_the_running_python():
    assert python_version() == tuple(sys.version_info[:2])


def test_open_flag_is_stripped_from_paths_and_recorded():
    options = app.parse_arguments(["--open", "/tmp/a.zip", "/tmp/b.7z"])

    assert options.opened is True
    assert options.self_check is False
    assert options.paths == ["/tmp/a.zip", "/tmp/b.7z"]
    assert app.parse_arguments(["/tmp/a.zip"]).opened is False
