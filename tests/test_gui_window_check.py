"""The Linux display check of the release build, with everything stubbed.

The real run needs a container, a virtual display and a built package; none
of them exists in a unit test. Here `apt-get`, `Xvfb` and `xdotool` are small
stand-ins on PATH and the "program" in the archive is a shell script, so the
test covers what the check decides: which window counts, when it gives up,
and that it never waits without a limit.
"""

import os
import shutil
import stat
import subprocess
import sys
import tarfile
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "gui_window_check.sh"

pytestmark = pytest.mark.skipif(
    sys.platform == "win32" or shutil.which("bash") is None,
    reason="the check is a bash script that runs in a Linux container",
)

STUBS = {
    # Nothing is installed in a test.
    "apt-get": 'echo "apt-get $*" >>"$STUB_STATE/calls"\n',
    "timeout": 'shift\nexec "$@"\n',
    "Xvfb": 'echo "Xvfb $*" >>"$STUB_STATE/calls"\nexec sleep 30\n',
    # The display holds the windows the fake program has "opened": one file
    # per window in $STUB_STATE/windows, named by its id, holding its size.
    "xdotool": """
case "$1" in
  getdisplaygeometry) echo "1280 800" ;;
  search)
    echo "xdotool $*" >>"$STUB_STATE/calls"
    found=1
    for window in "$STUB_STATE"/windows/*; do
      [ -e "$window" ] || continue
      basename "$window"
      found=0
    done
    exit $found ;;
  getwindowgeometry)
    read -r width height <"$STUB_STATE/windows/$3"
    printf 'WINDOW=%s\\nX=0\\nY=0\\nWIDTH=%s\\nHEIGHT=%s\\nSCREEN=0\\n' \\
      "$3" "$width" "$height" ;;
  *) exit 2 ;;
esac
""",
}


def _checker(tmp_path):
    """Run the script on an archive whose program is the given shell text."""
    state = tmp_path / "state"
    (state / "windows").mkdir(parents=True)
    stubs = tmp_path / "stubs"
    stubs.mkdir()
    for name, body in STUBS.items():
        stub = stubs / name
        stub.write_text("#!/bin/sh\n" + body)
        stub.chmod(0o755)

    def run(program, mode=0o755, member="deepunzip-gui/deepunzip-gui", **settings):
        source = tmp_path / "program"
        source.write_text("#!/bin/sh\n" + program)
        source.chmod(mode)
        archive = tmp_path / "deepunzip-gui-v1.3.0-linux-x64.tar.gz"
        with tarfile.open(archive, "w:gz") as tar:
            tar.add(source, arcname=member)
        environment = {
            **os.environ,
            "PATH": f"{stubs}{os.pathsep}{os.environ['PATH']}",
            "STUB_STATE": str(state),
            # Generous: a run that should pass must not lose to a slow machine.
            "WINDOW_TIMEOUT": "30",
            "WINDOW_SETTLE": "0.2",
            **settings,
        }
        started = time.monotonic()
        result = subprocess.run(
            ["bash", str(SCRIPT), str(archive), str(tmp_path / "work")],
            env=environment,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=60,
        )
        result.seconds = time.monotonic() - started
        calls = state / "calls"
        result.calls = calls.read_text() if calls.exists() else ""
        return result

    return run


@pytest.fixture
def check(tmp_path):
    return _checker(tmp_path)


# The fake program: it "opens" a window by writing its size, then stays.
MAIN_WINDOW = 'echo "1080 700" >"$STUB_STATE/windows/41"\nexec sleep 30\n'


@pytest.fixture(scope="module")
def passed(tmp_path_factory):
    """One run that finds the main window, looked at by several tests."""
    return _checker(tmp_path_factory.mktemp("passed"))(MAIN_WINDOW)


def test_a_main_window_on_the_display_passes(passed):
    result = passed
    assert result.returncode == 0, result.stdout + result.stderr
    assert "main window is on the display" in result.stdout
    assert "1080x700" in result.stdout
    # The real plug-in on the virtual display, with a known title to look for.
    assert "--onlyvisible --name ^DeepUnzip$" in result.calls
    assert "Xvfb :99" in result.calls


def test_the_program_runs_on_the_real_display_plugin_in_english(check, tmp_path):
    program = (
        'echo "$QT_QPA_PLATFORM $DEEPUNZIP_LANG $DISPLAY" >"$STUB_STATE/seen"\n'
        + MAIN_WINDOW
    )
    assert check(program, QT_QPA_PLATFORM="offscreen").returncode == 0
    assert (tmp_path / "state" / "seen").read_text().split() == ["xcb", "en", ":99"]


def test_only_what_the_package_does_not_bring_is_installed(passed):
    installed = [
        line.split()
        for line in passed.calls.splitlines()
        if line.startswith("apt-get install")
    ]
    assert len(installed) == 1
    packages = {word for word in installed[0][2:] if not word.startswith("-")}
    assert {"xvfb", "xdotool", "libegl1", "libgl1", "libxcb1"} <= packages
    # The build puts these into the package; installing them here would hide
    # a package that lacks them.
    assert not {p for p in packages if p.startswith(("libxcb-", "libxkbcommon"))}


def test_no_window_is_a_failure_after_the_time_limit(check):
    result = check("exec sleep 30\n", WINDOW_TIMEOUT="1")
    assert result.returncode == 1
    assert "::error::No main window after 1 seconds" in result.stdout
    assert result.seconds < 20


def test_a_program_that_ends_first_fails_at_once_with_its_output(check):
    result = check('echo "could not load the plug-in" >&2\nexit 3\n')
    assert result.returncode == 1
    assert "ended (exit 3) before its main window appeared" in result.stdout
    assert "could not load the plug-in" in result.stdout
    assert result.seconds < 20


def test_a_small_window_with_the_title_is_not_the_main_window(check):
    # A message box about a start-up error has the product name as its title.
    program = 'echo "420 160" >"$STUB_STATE/windows/7"\nexec sleep 30\n'
    result = check(program, WINDOW_TIMEOUT="1")
    assert result.returncode == 1
    assert "No main window" in result.stdout


def test_a_window_that_does_not_stay_is_a_failure(check):
    program = 'echo "1080 700" >"$STUB_STATE/windows/41"\nsleep 0.3\nexit 1\n'
    result = check(program, WINDOW_SETTLE="1")
    assert result.returncode == 1
    assert "did not keep its main window open" in result.stdout


def test_a_program_without_its_execute_permission_fails(check):
    result = check(MAIN_WINDOW, mode=0o644)
    assert result.returncode == 1
    assert "lost its execute permission" in result.stdout


def test_an_archive_without_the_program_fails(check):
    result = check(MAIN_WINDOW, member="deepunzip-gui/LICENSE")
    assert result.returncode == 1
    assert "has no deepunzip-gui/deepunzip-gui" in result.stdout


def test_the_script_is_committed_without_the_execute_bit_being_needed():
    # ci.yml runs it with `bash FILE`, so a checkout that drops the mode
    # (Windows) changes nothing.
    assert SCRIPT.read_text().startswith("#!/usr/bin/env bash\n")
    assert stat.S_ISREG(SCRIPT.stat().st_mode)
