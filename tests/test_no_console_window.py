"""On Windows 7-Zip is started without a console window of its own, so the
windowed graphical program shows none while it extracts; on other systems no
creation flag is passed at all.

The suite cannot run on every system at once, so each test chooses the
system through `seven_zip_runtime._is_windows`. A real process is started
only with the options the system of the test run accepts.
"""

import ast
import os
import subprocess
import sys
from pathlib import Path

import pytest

import deepunzip
from deepunzip.modules import archive_utils as au
from deepunzip.modules import seven_zip_progress as szp
from deepunzip.modules import seven_zip_runtime as runtime
from deepunzip.modules.run_control import RunControl

CREATE_NO_WINDOW = 0x08000000  # the value Windows documents
REALLY_WINDOWS = os.name == "nt"
PACKAGE = Path(deepunzip.__file__).parent
SCRIPT = "import sys; sys.stderr.write(' 40%\\r'); sys.stdout.write('ok')"


@pytest.fixture(params=[True, False], ids=["windows", "elsewhere"])
def windows(request, monkeypatch):
    monkeypatch.setattr(runtime, "_is_windows", lambda: request.param)
    return request.param


def _expected(windows):
    return {"creationflags": CREATE_NO_WINDOW} if windows else {}


def _creation_options(kwargs):
    return {
        name: kwargs[name]
        for name in ("creationflags", "startupinfo")
        if name in kwargs
    }


def test_the_options_are_the_flag_on_windows_and_nothing_elsewhere(windows):
    assert runtime.child_process_options() == _expected(windows)


def test_the_real_system_decides_without_a_test(monkeypatch):
    assert runtime._is_windows() is (sys.platform == "win32")
    if REALLY_WINDOWS:
        assert CREATE_NO_WINDOW == subprocess.CREATE_NO_WINDOW


def test_the_plain_runner_starts_7zip_with_the_options(windows, monkeypatch):
    seen = []

    def run(cmd, **kwargs):
        seen.append(kwargs)
        return subprocess.CompletedProcess(cmd, 0, b"out", b"")

    monkeypatch.setattr(au.subprocess, "run", run)

    assert au._run_7z_cmd(["7z", "l", "a.7z"]) == ("out", "", 0)

    assert [_creation_options(kwargs) for kwargs in seen] == [_expected(windows)]


@pytest.fixture
def started(monkeypatch):
    """The keyword arguments of every `Popen` of the progress module. The
    process is real; it gets the creation flag only where one is accepted."""
    seen = []
    real_popen = subprocess.Popen

    def popen(cmd, **kwargs):
        seen.append(dict(kwargs))
        if not REALLY_WINDOWS:
            kwargs.pop("creationflags", None)
        return real_popen(cmd, **kwargs)

    monkeypatch.setattr(szp.subprocess, "Popen", popen)
    return seen


def test_the_progress_runner_starts_7zip_with_the_options(windows, started):
    percents = []

    stdout, _stderr, code = szp.run_with_progress(
        [sys.executable, "-c", SCRIPT], percents.append
    )

    assert (stdout, percents, code) == (b"ok", [40], 0)
    assert [_creation_options(kwargs) for kwargs in started] == [_expected(windows)]


def test_the_cancellable_runner_starts_7zip_with_the_options(windows, started):
    stdout, _stderr, code = szp.run_cancellable(
        [sys.executable, "-c", SCRIPT], RunControl()
    )

    assert (stdout, code) == (b"ok", 0)
    assert [_creation_options(kwargs) for kwargs in started] == [_expected(windows)]


# ------------------------------
# No other way to start a process
# ------------------------------

_SUBPROCESS_STARTERS = {
    "run",
    "Popen",
    "call",
    "check_call",
    "check_output",
    "getoutput",
    "getstatusoutput",
}
_OS_STARTERS = ("system", "popen", "startfile", "spawn", "exec", "posix_spawn", "fork")


def _has_the_options(call):
    """True if the call ends with `**seven_zip_runtime.child_process_options()`
    (under whatever name the module was imported)."""
    for keyword in call.keywords:
        value = keyword.value
        if (
            keyword.arg is None
            and isinstance(value, ast.Call)
            and isinstance(value.func, (ast.Attribute, ast.Name))
            and (getattr(value.func, "attr", None) or getattr(value.func, "id", ""))
            == "child_process_options"
        ):
            return True
    return False


def _process_starts(source):
    """(line, what) of every process start in `source` that is not made with
    the options, and of every start by a route the options cannot reach."""
    problems = []
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.ImportFrom) and node.module == "subprocess":
            problems.append((node.lineno, "from subprocess import"))
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            continue
        owner = node.func.value
        if not isinstance(owner, ast.Name):
            continue
        name = node.func.attr
        if owner.id == "subprocess" and name in _SUBPROCESS_STARTERS:
            if not _has_the_options(node):
                problems.append((node.lineno, f"subprocess.{name}"))
        elif owner.id == "os" and name.startswith(_OS_STARTERS):
            problems.append((node.lineno, f"os.{name}"))
    return problems


def test_the_check_itself_sees_a_start_without_the_options():
    source = (
        "import os, subprocess\n"
        "from subprocess import run\n"
        "subprocess.run(cmd, **runtime.child_process_options())\n"
        "subprocess.Popen(cmd, stdin=subprocess.DEVNULL)\n"
        "subprocess.check_output(cmd, **other())\n"
        "os.system('ver')\n"
        "os.path.join('a', 'b')\n"
    )

    assert _process_starts(source) == [
        (2, "from subprocess import"),
        (4, "subprocess.Popen"),
        (5, "subprocess.check_output"),
        (6, "os.system"),
    ]


def test_every_process_the_package_starts_is_started_with_the_options():
    problems = {}
    starts = 0
    for path in sorted(PACKAGE.rglob("*.py")):
        source = path.read_text(encoding="utf-8")
        starts += source.count("child_process_options()")
        found = _process_starts(source)
        if found:
            problems[str(path.relative_to(PACKAGE))] = found

    assert problems == {}
    # The plain runner, the progress runner and the cancellable runner.
    assert starts >= 3
