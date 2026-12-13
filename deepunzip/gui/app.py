"""
The entry point of the graphical program (`deepunzip-gui`).
图形界面程序的入口（`deepunzip-gui`）。

This module imports nothing from the graphical toolkit until `main` has
found that it loads. Without it a source run prints one line that names the
optional `gui` group and returns 2 (design D14).

An error before the window exists (the toolkit does not load, the engine is
not there, the window cannot be built) goes to the standard error stream and
into a message box, and the exit code is 2. A windowed Windows program has no
standard streams at all (`sys.stderr` is None), so nothing here relies on one.

`--self-check [--self-check-report PATH]` does all of the start except showing
the window, on the offscreen platform, and never opens a message box: it is
run by the release build, where a box would wait for nobody.
"""

import os
import subprocess
import sys
import time
from dataclasses import dataclass
from typing import Any, Callable, Optional, Sequence

from deepunzip.gui.settings import SettingsController
from deepunzip.modules import i18n, program_folder, seven_zip_runtime

# Exit code when the graphical toolkit is not installed.
EXIT_NO_TOOLKIT = 2
# Exit code of every other error before the window exists, and of a failed
# self-check.
EXIT_START_FAILED = 2

# The oldest Python the graphical program runs on: the project's own. The
# toolkit alone needs 3.12: on 3.11 its Linux packages give back references
# to True and None they do not hold, and the interpreter stops with a fatal
# error after some thousand signals; from 3.12 on those objects are immortal
# (tests/test_gui_refcounts.py).
MINIMUM_PYTHON = (3, 13)

SELF_CHECK = "--self-check"
SELF_CHECK_REPORT = "--self-check-report"
OPEN_FLAG = "--open"
# macOS Finder delivers QFileOpenEvent right after launching the app bundle.
# A file-open arriving on an untouched empty window within this window counts
# as a launched quick-open session (eligible for auto-close).
INITIAL_OPEN_WINDOW_SECONDS = 2.0
# The whole report of a self-check that passed. Not translated: it is read
# by the release build.
REPORT_OK = "ok"

# MB_OK | MB_ICONERROR | MB_SETFOREGROUND
_WINDOWS_ERROR_BOX = 0x00010010
# The texts are handed over as arguments, never written into the script.
_MACOS_ALERT = (
    "on run argv",
    "display alert (item 1 of argv) message (item 2 of argv) as critical",
    "end run",
)


# ------------------------------
# The arguments
# ------------------------------


@dataclass(frozen=True)
class Options:
    self_check: bool
    # The file of `--self-check-report`, or None.
    report: Optional[str]
    # `--self-check-report` was the last argument: no file was named.
    report_missing: bool
    # Everything else, in order: folders and files to put in the queue.
    paths: list[str]
    # Passed by OS file associations (`--open`).
    opened: bool = False


def parse_arguments(arguments: Sequence[str]) -> Options:
    """Take the self-check and `--open` options out; the rest are paths."""
    self_check = False
    opened = False
    report: Optional[str] = None
    report_missing = False
    paths: list[str] = []
    rest = iter(arguments)
    for argument in rest:
        if argument == SELF_CHECK:
            self_check = True
        elif argument == OPEN_FLAG:
            opened = True
        elif argument == SELF_CHECK_REPORT:
            report = next(rest, None)
            report_missing = report is None
        elif argument.startswith(SELF_CHECK_REPORT + "="):
            report = argument[len(SELF_CHECK_REPORT) + 1 :]
        else:
            paths.append(argument)
    return Options(self_check, report, report_missing, paths, opened=opened)


# ------------------------------
# What can be wrong before the window exists
# ------------------------------


@dataclass(frozen=True)
class _StartProblem:
    text: str
    # False in one case only: a source run without the optional group. It
    # was started from a terminal, and there is no toolkit to draw a box.
    box: bool = True


def _python_version() -> tuple[int, int]:
    return (sys.version_info[0], sys.version_info[1])


def _version_text(version: tuple[int, int]) -> str:
    return ".".join(str(part) for part in version)


def _import_toolkit() -> None:
    import PySide6.QtNetwork  # noqa: F401
    import PySide6.QtWidgets  # noqa: F401


def _not_installed(failed: ImportError) -> bool:
    """True when PySide6 itself is not there, not something it needs."""
    if not isinstance(failed, ModuleNotFoundError):
        return False
    return (failed.name or "").split(".")[0] in ("PySide6", "shiboken6")


def _detail(failed: BaseException) -> str:
    return f"{type(failed).__name__}: {failed}"


def _start_problem() -> Optional[_StartProblem]:
    """Why the window cannot be opened, or None: the Python is too old, the
    toolkit does not load, or the engine is not there."""
    # The check the controller runs before each entry; no toolkit needed.
    from deepunzip.gui.controller import engine_problem

    frozen = bool(getattr(sys, "frozen", False))
    version = _python_version()
    if version < MINIMUM_PYTHON:
        # Before the toolkit is tried: "install the gui group" would install
        # nothing on this Python. A package is built on a newer one, so one
        # that gets here is broken and says so in a box.
        text = i18n.t(
            "gui.start.python_too_old",
            version=_version_text(version),
            minimum=_version_text(MINIMUM_PYTHON),
        )
        return _StartProblem(text, box=frozen)
    try:
        _import_toolkit()
    except ImportError as failed:
        if _not_installed(failed) and not frozen:
            return _StartProblem(i18n.t("gui.missing_toolkit"), box=False)
        # A package without its toolkit is broken; Poetry cannot mend it.
        return _StartProblem(i18n.t("gui.start.toolkit_failed", detail=failed))
    problem = engine_problem()
    return None if problem is None else _StartProblem(problem)


def _say(text: str) -> None:
    """One line on the standard error stream, when there is one."""
    stream = sys.stderr
    if stream is None:
        return
    try:
        print(text, file=stream)
    except (OSError, ValueError):
        pass  # a closed stream is like none


# ------------------------------
# The message box
# ------------------------------


def _windows_box(title: str, text: str) -> None:
    import ctypes

    user32 = getattr(ctypes, "windll").user32
    user32.MessageBoxW(None, text, title, _WINDOWS_ERROR_BOX)


def _macos_box(title: str, text: str) -> None:
    command = ["/usr/bin/osascript"]
    for line in _MACOS_ALERT:
        command += ["-e", line]
    subprocess.run(
        [*command, title, text],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        check=False,
        **seven_zip_runtime.child_process_options(),
    )


def _display_available(platform: str) -> bool:
    """False where Qt would end the process for want of a display."""
    if platform in ("win32", "darwin"):
        return True
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def _toolkit_box(title: str, text: str) -> None:
    """The toolkit's own box: for the systems that have no other, and only
    when the toolkit loads."""
    from PySide6.QtWidgets import QApplication, QMessageBox

    app = QApplication.instance()
    if app is None:
        if not _display_available(sys.platform):
            return
        app = QApplication([sys.argv[0]])
    QMessageBox.critical(None, title, text)


def message_box(text: str) -> None:
    """Show a start-up error in a message box and wait until it is closed.

    Windows and macOS draw it themselves, so it is there when the toolkit is
    what failed. Other systems have no box of their own: there the toolkit
    draws it when it loads, and otherwise the standard error stream is all.
    A box that cannot be drawn is not an error.
    """
    title = i18n.t("product")
    try:
        if sys.platform == "win32":
            _windows_box(title, text)
        elif sys.platform == "darwin":
            _macos_box(title, text)
        else:
            _toolkit_box(title, text)
    except Exception:
        pass


def _start_failed(text: str, show_error: Optional[Callable[[str], None]]) -> int:
    _say(text)
    try:
        # Looked up now, so a test's replacement of `message_box` is used.
        (show_error or message_box)(text)
    except Exception:
        pass  # the box is a courtesy; the exit code is the result
    return EXIT_START_FAILED


# ------------------------------
# The self-check
# ------------------------------


def _write_report(path: Optional[str], text: str) -> Optional[str]:
    """Replace the report file with the one line `text`. Returns why it
    could not be written, or None."""
    if path is None:
        return None
    try:
        with open(path, "wb") as report:
            report.write((text + "\n").encode("utf-8"))
    except OSError as failed:
        return i18n.t("gui.self_check.report_failed", path=path, detail=failed)
    return None


def _installation_problem() -> Optional[str]:
    """A package must find its own installation: the scan skips it there, so
    the program never extracts, renames or recycles its own files. Both the
    executable and the folder its libraries were unpacked from must be in
    one of the places the scan skips (`program_folder.installation_paths`)."""
    if not getattr(sys, "frozen", False):
        return None
    from pathlib import Path

    executable = Path(sys.executable).absolute()
    own = [path.absolute() for path in program_folder.installation_paths()]
    unpacked = getattr(sys, "_MEIPASS", None)
    needed = [executable] + ([Path(unpacked).absolute()] if unpacked else [])
    if all(any(path.is_relative_to(place) for place in own) for path in needed):
        return None
    return i18n.t("gui.self_check.installation_unknown", executable=executable)


def _window_problem(settings: SettingsController) -> Optional[str]:
    """Build the window as a start does, without showing it."""
    try:
        _app, threads, _window = _build_window([], settings)
        threads.join()
    except Exception as failed:
        return i18n.t("gui.start.window_failed", detail=_detail(failed))
    return None


def _self_check_problem(options: Options) -> Optional[str]:
    settings = _settings_in_the_language_of_the_run()
    if options.report_missing:
        return i18n.t("gui.self_check.report_missing")
    # Qt ends the process without a word when its platform plug-in cannot be
    # loaded: the report then still says that the check did not finish.
    unwritable = _write_report(options.report, i18n.t("gui.self_check.unfinished"))
    if unwritable is not None:
        return unwritable
    # Whatever the environment says: nothing is shown and no display is
    # needed. Qt is given no argument either (`-platform` would win).
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    problem = _start_problem()
    if problem is not None:
        return problem.text
    return _installation_problem() or _window_problem(settings)


def _self_check(options: Options) -> int:
    try:
        problem = _self_check_problem(options)
    except Exception as failed:
        problem = i18n.t("error.unexpected", detail=_detail(failed))
    unwritable = _write_report(
        options.report, REPORT_OK if problem is None else problem
    )
    problem = problem or unwritable
    if problem is None:
        return 0
    _say(problem)
    return EXIT_START_FAILED


# ------------------------------
# The start
# ------------------------------


def _settings_in_the_language_of_the_run() -> SettingsController:
    # Before any file is read: the graphical program keeps the user's files
    # in a folder of the user, never beside the program.
    program_folder.use_user_folder()
    # The saved choices of the Settings page, read once.
    settings = SettingsController()
    # Once, before the first view is built: views translate when they are
    # built. The saved language comes after DEEPUNZIP_LANG.
    i18n.set_language(i18n.resolve_language(saved=settings.language))
    return settings


def main(
    argv: Optional[Sequence[str]] = None,
    show_error: Optional[Callable[[str], None]] = None,
) -> int:
    """Start the window. `argv` are the program's arguments without its
    name: folders and files to put in the queue. Nothing starts by itself.

    `show_error` shows an error that came before the window exists; the
    default is `message_box`. It is never called with `--self-check`.
    """
    options = parse_arguments(sys.argv[1:] if argv is None else argv)
    if options.self_check:
        return _self_check(options)
    settings = _settings_in_the_language_of_the_run()
    problem = _start_problem()
    if problem is not None and not problem.box:
        _say(problem.text)
        return EXIT_NO_TOOLKIT
    if problem is not None:
        return _start_failed(problem.text, show_error)
    return _run(options.paths, settings, show_error)


def _build_window(
    arguments: Sequence[str], settings: SettingsController
) -> tuple[Any, Any, Any]:
    """The application, its worker threads and the main window, not shown."""
    from deepunzip.gui.bridge import QtThreads
    from deepunzip.gui.views.application import create_application
    from deepunzip.gui.views.main_window import MainWindow
    from deepunzip.gui.views.rules_page import add_rules_page
    from deepunzip.gui.views.services import system_services
    from deepunzip.gui.views.settings_page import add_settings_page

    app = create_application([sys.argv[0], *arguments])
    threads = QtThreads()
    services = system_services()
    controller = _controller_for(settings, threads)
    # The window brings Tasks and Global passwords; the rail orders the pages.
    window = MainWindow(controller, services)
    add_rules_page(window, services)
    add_settings_page(window, settings, services)
    return app, threads, window


def _controller_for(settings: SettingsController, threads: Any) -> Any:
    """The queue's controller, wired to the Settings page: the deletion mode
    is asked when each entry starts, the default output folder whenever the
    queue shows or starts its entries, and quick-open choices when paths
    arrive from the OS."""
    from deepunzip.gui.controller import Controller

    controller = Controller(
        threads=threads,
        recycle_bin=settings.recycle_bin,
        default_output_folder=lambda: settings.output_folder,
        auto_extract_on_open=settings.auto_extract_on_open,
        auto_close_after_extract=settings.auto_close_after_extract,
    )
    settings.subscribe(controller.refresh_outputs)
    return controller


def _run(
    arguments: Sequence[str],
    settings: SettingsController,
    show_error: Optional[Callable[[str], None]] = None,
) -> int:
    try:
        app, threads, window = _build_window(arguments, settings)
    except Exception as failed:
        text = i18n.t("gui.start.window_failed", detail=_detail(failed))
        return _start_failed(text, show_error)

    from deepunzip.gui import instance

    # Qt has taken its own options out of the arguments; the rest are paths.
    paths = [str(argument) for argument in app.arguments()[1:]]
    early = app.take_early_files() if hasattr(app, "take_early_files") else []
    initial_paths = [*paths, *early]

    def on_forwarded(forwarded_paths: list[str]) -> bool:
        if window.is_exiting():
            return False
        window.bring_to_front()
        if forwarded_paths:
            window.open_external_paths(forwarded_paths, launched=False)
        return True

    primary = instance.SingleInstance.acquire(
        instance.server_name(program_folder.program_folder()),
        initial_paths,
        on_forwarded,
        parent=app,
    )
    if primary is None:
        threads.join()
        return 0

    try:
        started_at = time.monotonic()
        if initial_paths:
            window.open_external_paths(initial_paths, launched=True)

        def on_file_open(opened_paths: Sequence[str]) -> None:
            launched = (
                not window.has_activity()
                and (time.monotonic() - started_at) <= INITIAL_OPEN_WINDOW_SECONDS
            )
            window.open_external_paths(opened_paths, launched=launched)

        # macOS: a double-click in Finder or drop on the app icon.
        app.on_file_open(on_file_open)
        if window.is_exiting():
            code = 0
        else:
            window.show()
            code = int(app.exec())
    finally:
        primary.close()
        # The window closes only when no batch runs, so this does not wait long.
        threads.join()
    return code


if __name__ == "__main__":
    sys.exit(main())
