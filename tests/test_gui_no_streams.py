"""A windowed Windows program has no standard streams: `sys.stdin`,
`sys.stdout` and `sys.stderr` are None. Nothing on the way of the graphical
program may need one: importing it, its start, its self-check, and one entry
run through the controller (no toolkit needed)."""

import importlib.util
import os
import platform
import subprocess
import sys
from pathlib import Path

import deepunzip.gui
from deepunzip.gui import app
import test_main
from deepunzip.gui.controller import Controller
from deepunzip.modules import const, render

from gui_support import make_root, states

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py

PACKAGE_HOME = Path(deepunzip.gui.__file__).parent.parent.parent
STREAMS = ("stdin", "stdout", "stderr", "__stdin__", "__stdout__", "__stderr__")


def _no_streams(monkeypatch):
    for name in STREAMS:
        monkeypatch.setattr(sys, name, None)


def test_one_entry_runs_through_the_controller_without_streams(
    fake_7z, monkeypatch, tmp_path
):
    root = make_root(fake_7z, tmp_path, "a")
    (root / "notes.txt").write_text("kept", encoding="utf-8")
    controller = Controller()
    controller.add_paths([str(root)])
    _no_streams(monkeypatch)

    controller.start()

    assert states(controller) == [("a", "done")]
    assert os.listdir(root / const.OUTPUT_FOLDER) == ["a.txt"]
    assert sorted(os.listdir(root)) == ["notes.txt", const.OUTPUT_FOLDER]


def test_an_entry_that_fails_says_so_without_streams(fake_7z, monkeypatch, tmp_path):
    root = make_root(fake_7z, tmp_path, "a")
    fake_7z["failures"]["a.7z"] = RuntimeError("boom")
    controller = Controller()
    controller.add_paths([str(root)])
    _no_streams(monkeypatch)

    controller.start()

    (entry,) = controller.entries
    assert entry.state.value in ("failed", "done_unresolved")
    assert os.listdir(root) and (root / "a.7z").exists()


def test_the_output_setup_of_windows_accepts_missing_streams(monkeypatch):
    """`render` prepares redirected Windows streams when it is imported."""
    monkeypatch.setattr(platform, "system", lambda: "Windows")
    _no_streams(monkeypatch)

    render.configure_redirected_output()


# The streams are gone before the package is first imported, as in the real
# program, so code that runs at import time is covered too. The process can
# say nothing: it writes what happened into a file.
_PROGRAM = (
    "import sys\n"
    f"for name in {STREAMS!r}:\n"
    "    setattr(sys, name, None)\n"
    "import os\n"
    "from pathlib import Path\n"
    "results, home, root, report = sys.argv[1:5]\n"
    "lines = []\n"
    "try:\n"
    "    from deepunzip.modules import program_folder\n"
    "    program_folder.program_folder = lambda: Path(home)\n"
    "    from deepunzip.gui import app\n"
    "    from deepunzip.gui.controller import Controller\n"
    "    from deepunzip.modules import archive_utils\n"
    "    code = app.main(['--self-check', '--self-check-report', report])\n"
    "    lines.append('self-check %d' % code)\n"
    "    def extract(archive_path, output_path, password='', **kwargs):\n"
    "        os.makedirs(output_path, exist_ok=True)\n"
    "        Path(output_path, 'a.txt').write_text('a', encoding='utf-8')\n"
    "        return True\n"
    "    archive_utils.resolve_seven_zip_path = lambda *a: '7z'\n"
    "    archive_utils.is_valid_archive = (\n"
    "        lambda path, *a, **k: os.path.basename(path) == 'a.7z')\n"
    "    archive_utils.detect_archive_extension = lambda path: None\n"
    "    archive_utils.extractArchiveWith7z = extract\n"
    "    archive_utils._list_archive_with7z = (\n"
    "        lambda path, password='', **k: ('7z', [{'name': 'entry'}], None))\n"
    "    controller = Controller(recycle_bin=lambda: False)\n"
    "    controller.add_paths([root])\n"
    "    controller.start()\n"
    "    for entry in controller.entries:\n"
    "        lines.append('entry %s %s' % (entry.state.value, entry.failure))\n"
    "except BaseException as failed:\n"
    "    lines.append('failed %r' % (failed,))\n"
    "Path(results).write_text('\\n'.join(lines), encoding='utf-8')\n"
)


def test_the_program_runs_in_a_process_without_streams(tmp_path):
    program = tmp_path / "program"
    root = tmp_path / "a"
    for folder in (program, root):
        folder.mkdir()
    (root / "a.7z").write_bytes(b"dummy")
    results = tmp_path / "results.txt"
    report = tmp_path / "report.txt"
    environment = dict(os.environ, QT_QPA_PLATFORM="minimal", DEEPUNZIP_LANG="en")

    done = subprocess.run(
        [sys.executable, "-c", _PROGRAM, *map(str, (results, program, root, report))],
        stdin=subprocess.DEVNULL,
        capture_output=True,
        timeout=120,
        env=environment,
        cwd=PACKAGE_HOME,
    )

    assert done.returncode == 0, done.stderr
    # With the toolkit on a Python it supports the check passes; otherwise it
    # says what is wrong: the Python first, then the missing toolkit.
    if sys.version_info < app.MINIMUM_PYTHON:
        assert "Python 3.13" in report.read_text(encoding="utf-8")
        check = "self-check 2"
    elif importlib.util.find_spec("PySide6") is None:
        assert report.read_text(encoding="utf-8").count("PySide6") == 1
        check = "self-check 2"
    else:
        assert report.read_bytes() == b"ok\n"
        check = "self-check 0"
    assert results.read_text(encoding="utf-8").splitlines() == [check, "entry done "]
    assert sorted(os.listdir(root)) == [const.OUTPUT_FOLDER]
    assert os.listdir(root / const.OUTPUT_FOLDER) == ["a.txt"]
    assert done.stdout == b""
