"""The self-check step of the release build, with a fake graphical program.

No test starts a program: `subprocess.run` is replaced, and the fake writes
the report file the real program would write.
"""

import os
import subprocess
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

from scripts import release, smoke_test


class FakeProgram:
    """Stands in for `deepunzip-gui --self-check --self-check-report FILE`."""

    def __init__(self, monkeypatch, returncode=0, report="ok\n", stderr=b""):
        self.returncode = returncode
        self.report = report
        self.stderr = stderr
        self.calls = []
        monkeypatch.setattr(smoke_test.subprocess, "run", self)

    def __call__(self, command, **options):
        program = Path(command[0])
        self.calls.append((command, options))
        # What the program could see when it ran.
        self.program_existed = program.is_file()
        self.beside = sorted(p.name for p in program.parent.iterdir())
        if self.report is not None:
            assert command[1:3] == ["--self-check", "--self-check-report"]
            Path(command[3]).write_text(self.report, encoding="utf-8")
        return subprocess.CompletedProcess(command, self.returncode, b"", self.stderr)

    @property
    def program(self):
        return Path(self.calls[0][0][0])


def built_folder(tmp_path, name="deepunzip-gui"):
    """The one-file program in `dist`, beside what other builds left there."""
    dist = tmp_path / "dist"
    dist.mkdir(parents=True)
    (dist / "deepunzip").write_text("console program")
    executable = dist / name
    executable.write_text("graphical program")
    executable.chmod(0o755)
    return executable


def test_self_check_passes_on_exit_0_and_a_report_that_says_ok(tmp_path, monkeypatch):
    executable = built_folder(tmp_path)
    monkeypatch.setenv("QT_QPA_PLATFORM", "xcb")
    fake = FakeProgram(monkeypatch)
    smoke_test.gui_self_check(executable)
    ((command, options),) = fake.calls
    assert command[1:3] == ["--self-check", "--self-check-report"]
    assert len(command) == 4
    assert options["timeout"] == smoke_test.SELF_CHECK_TIMEOUT
    assert options["stdin"] == subprocess.DEVNULL
    # The program chooses its own platform; the caller's choice is not passed.
    assert "QT_QPA_PLATFORM" not in options["env"]
    assert options["env"]["PATH"] == os.environ["PATH"]


def test_self_check_runs_a_copy_and_leaves_the_built_program_alone(
    tmp_path, monkeypatch
):
    executable = built_folder(tmp_path)
    before = sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*"))
    fake = FakeProgram(monkeypatch)
    smoke_test.gui_self_check(executable)
    assert fake.program_existed
    assert fake.program.name == "deepunzip-gui"
    assert tmp_path not in fake.program.parents
    # The one file is the whole program: nothing else of `dist` came along.
    assert fake.beside == ["deepunzip-gui"]
    # The report is not written into the program's folder either.
    assert Path(fake.calls[0][0][3]).parent != fake.program.parent
    assert sorted(p.relative_to(tmp_path) for p in tmp_path.rglob("*")) == before
    assert not fake.program.exists()


def test_self_check_copies_the_whole_app_bundle(tmp_path, monkeypatch):
    bundle = tmp_path / "dist" / "DeepUnzip.app"
    executable = bundle / "Contents" / "MacOS" / "deepunzip-gui"
    executable.parent.mkdir(parents=True)
    executable.write_text("graphical program")
    (bundle / "Contents" / "Frameworks").mkdir()
    (bundle / "Contents" / "Frameworks" / "QtCore").write_text("library")
    # A bundle is full of links; they must still be links in the copy.
    linked = sys.platform != "win32"
    if linked:
        os.symlink("../Frameworks/QtCore", executable.parent / "QtCore")
    fake = FakeProgram(monkeypatch)

    def run(command, **options):
        result = FakeProgram.__call__(fake, command, **options)
        copy = Path(command[0]).parents[2]
        fake.copied = sorted(p.relative_to(copy).as_posix() for p in copy.rglob("*"))
        fake.link_kept = (Path(command[0]).parent / "QtCore").is_symlink()
        return result

    monkeypatch.setattr(smoke_test.subprocess, "run", run)
    smoke_test.gui_self_check(executable)
    assert fake.program.parts[-4:] == (
        "DeepUnzip.app",
        "Contents",
        "MacOS",
        "deepunzip-gui",
    )
    assert "Contents/Frameworks/QtCore" in fake.copied
    assert fake.link_kept == linked


@pytest.mark.parametrize(
    "returncode,report,expected",
    [
        (2, "The bundled 7-Zip engine was not found\n", "engine was not found"),
        (2, None, "no report"),
        (0, None, "no report"),
        (0, "", "ok"),
        (0, "ok, but not only ok\n", "ok, but not only ok"),
        (1, "ok\n", "exit 1"),
    ],
)
def test_self_check_fails_with_the_reason_from_the_report(
    tmp_path, monkeypatch, returncode, report, expected
):
    executable = built_folder(tmp_path)
    FakeProgram(monkeypatch, returncode=returncode, report=report)
    with pytest.raises(RuntimeError) as error:
        smoke_test.gui_self_check(executable)
    assert expected in str(error.value)
    assert f"exit {returncode}" in str(error.value)


def test_self_check_adds_the_error_stream_when_there_is_one(tmp_path, monkeypatch):
    executable = built_folder(tmp_path)
    FakeProgram(monkeypatch, returncode=127, report=None, stderr=b"libEGL.so.1: no")
    with pytest.raises(RuntimeError, match="libEGL.so.1: no"):
        smoke_test.gui_self_check(executable)


def test_self_check_that_hangs_is_a_failure(tmp_path, monkeypatch):
    executable = built_folder(tmp_path)

    def hang(command, **options):
        raise subprocess.TimeoutExpired(command, options["timeout"])

    monkeypatch.setattr(smoke_test.subprocess, "run", hang)
    with pytest.raises(RuntimeError, match="did not finish"):
        smoke_test.gui_self_check(executable)


def test_self_check_needs_the_built_program(tmp_path, monkeypatch):
    fake = FakeProgram(monkeypatch)
    with pytest.raises(FileNotFoundError, match="deepunzip-gui"):
        smoke_test.gui_self_check(tmp_path / "dist" / "deepunzip-gui")
    assert fake.calls == []


# Where each system's window plug-in lies in a real package: in the app
# bundle on macOS, inside the one-file program elsewhere.
PLUGINS = {
    "windows": "PySide6/plugins/platforms/qwindows.dll",
    "macos": (
        "DeepUnzip.app/Contents/Frameworks/PySide6/Qt/plugins/platforms/"
        "libqcocoa.dylib"
    ),
    "linux": "PySide6/Qt/plugins/platforms/libqxcb.so",
}


@pytest.fixture(autouse=True)
def embedded(monkeypatch):
    """What the fake one-file programs hold: the plug-in, unless a test
    empties this list. A fake program is no real executable to read."""
    held = list(PLUGINS.values())
    monkeypatch.setattr(smoke_test, "embedded_files", lambda program: held)
    return held


def _archive(directory, target, members, plugin=True):
    """A graphical release archive with these members (name -> mode); on
    macOS also the window plug-in, unless `plugin` is False."""
    if plugin and target.startswith("macos"):
        members = {**members, PLUGINS["macos"]: 0o644}
    directory.mkdir(parents=True, exist_ok=True)
    archive = directory / release.archive_name(release.read_version(), target, True)
    source = directory / "member"
    source.write_text("content")
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive, "w") as zipped:
            for name in members:
                zipped.write(source, name)
    else:
        with tarfile.open(archive, "w:gz") as tar:
            for name, mode in members.items():
                source.chmod(mode)
                tar.add(source, arcname=name)
    source.unlink()
    return archive


@pytest.mark.parametrize(
    "target,program",
    [
        ("windows-x64", "deepunzip-gui.exe"),
        ("linux-arm64", "deepunzip-gui"),
        ("macos-x64", "DeepUnzip.app/Contents/MacOS/deepunzip-gui"),
    ],
)
def test_package_check_unpacks_the_archive_and_checks_what_came_out(
    tmp_path, monkeypatch, target, program
):
    beside = str(Path(program).parent / "LICENSE")
    _archive(tmp_path / "artifacts", target, {program: 0o755, beside: 0o644})
    fake = FakeProgram(monkeypatch)
    smoke_test.gui_package_self_check(target, tmp_path / "artifacts")
    assert fake.program_existed
    assert fake.program.as_posix().endswith("/" + program)
    assert tmp_path not in fake.program.parents
    assert "LICENSE" in fake.beside
    assert not fake.program.exists()


@pytest.mark.skipif(sys.platform == "win32", reason="Windows has no execute bit")
def test_package_check_keeps_the_execute_bit_of_the_archive(tmp_path, monkeypatch):
    program = "deepunzip-gui"
    _archive(tmp_path / "artifacts", "linux-x64", {program: 0o755})
    fake = FakeProgram(monkeypatch)

    def run(command, **options):
        fake.executable = os.access(command[0], os.X_OK)
        return FakeProgram.__call__(fake, command, **options)

    monkeypatch.setattr(smoke_test.subprocess, "run", run)
    smoke_test.gui_package_self_check("linux-x64", tmp_path / "artifacts")
    assert fake.executable


def test_package_check_fails_when_the_archive_is_missing(tmp_path, monkeypatch):
    fake = FakeProgram(monkeypatch)
    (tmp_path / "artifacts").mkdir()
    with pytest.raises(FileNotFoundError, match="deepunzip-gui-v"):
        smoke_test.gui_package_self_check("linux-x64", tmp_path / "artifacts")
    assert fake.calls == []


def test_package_check_fails_when_the_archive_holds_no_program(tmp_path, monkeypatch):
    _archive(tmp_path / "artifacts", "linux-x64", {"LICENSE": 0o644})
    fake = FakeProgram(monkeypatch)
    with pytest.raises(RuntimeError, match="deepunzip-gui"):
        smoke_test.gui_package_self_check("linux-x64", tmp_path / "artifacts")
    assert fake.calls == []


@pytest.mark.parametrize("target", ["windows-x64", "macos-arm64", "linux-x64"])
def test_package_check_fails_without_the_native_window_plugin(
    tmp_path, monkeypatch, embedded, target
):
    """The self-check runs on the offscreen platform, so it passes without
    the plug-in a desktop needs: the package itself must hold it."""
    program = {
        "windows": "deepunzip-gui.exe",
        "macos": "DeepUnzip.app/Contents/MacOS/deepunzip-gui",
        "linux": "deepunzip-gui",
    }[target.split("-")[0]]
    _archive(tmp_path / "artifacts", target, {program: 0o755}, plugin=False)
    # Elsewhere the plug-in in the program is what counts.
    embedded[:] = [PLUGINS["macos"]] if not target.startswith("macos") else []
    fake = FakeProgram(monkeypatch)
    name = PLUGINS[target.split("-")[0]].rsplit("/", 1)[1]
    with pytest.raises(RuntimeError, match=name):
        smoke_test.gui_package_self_check(target, tmp_path / "artifacts")
    assert fake.calls == []


def test_package_check_reports_a_failed_self_check(tmp_path, monkeypatch):
    _archive(tmp_path / "artifacts", "linux-x64", {"deepunzip-gui": 0o755})
    FakeProgram(monkeypatch, returncode=2, report="no engine\n")
    with pytest.raises(RuntimeError, match="no engine"):
        smoke_test.gui_package_self_check("linux-x64", tmp_path / "artifacts")


@pytest.mark.parametrize(
    "arguments,called",
    [
        (["--gui-executable", "dist/deepunzip-gui"], "gui_self_check"),
        (["--gui-package", "linux-x64"], "gui_package_self_check"),
        (["--executable", "dist/deepunzip"], "smoke"),
        ([], "smoke"),
    ],
)
def test_command_line_chooses_one_check(monkeypatch, arguments, called):
    calls = []
    for name in ("smoke", "gui_self_check", "gui_package_self_check"):
        monkeypatch.setattr(
            smoke_test, name, lambda *a, _name=name, **k: calls.append((_name, a))
        )
    monkeypatch.setattr(sys, "argv", ["smoke_test", *arguments])
    smoke_test.main()
    ((name, given),) = calls
    assert name == called
    if called == "gui_self_check":
        assert given == (Path("dist/deepunzip-gui"),)
    elif called == "gui_package_self_check":
        assert given == ("linux-x64", release.ROOT / "artifacts")
    elif arguments:
        assert given == (Path("dist/deepunzip"),)
    else:
        assert given == (None,)


def test_command_line_refuses_two_checks_at_once(monkeypatch):
    monkeypatch.setattr(
        sys,
        "argv",
        ["smoke_test", "--executable", "a", "--gui-executable", "b"],
    )
    with pytest.raises(SystemExit) as stopped:
        smoke_test.main()
    assert stopped.value.code == 2


def test_embedded_files_of_a_file_that_is_no_one_file_program(tmp_path, monkeypatch):
    monkeypatch.undo()  # the real reader, not the fixture's list
    program = tmp_path / "deepunzip-gui"
    program.write_bytes(b"not a program")
    with pytest.raises(RuntimeError, match="deepunzip-gui"):
        smoke_test.embedded_files(program)
