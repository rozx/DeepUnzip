import fnmatch
import hashlib
import os
import re
import shutil
import stat
import sys
import tarfile
import zipfile
from pathlib import Path

import pytest

from scripts import release


@pytest.fixture
def project(tmp_path):
    (tmp_path / "deepunzip").mkdir()
    (tmp_path / "deepunzip" / "__init__.py").write_text('__version__ = "1.3.0"\n')
    (tmp_path / "pyproject.toml").write_text('[tool.poetry]\nversion = "1.3.0"\n')
    (tmp_path / ".bumpversion.cfg").write_text(
        "[bumpversion]\ncurrent_version = 1.3.0\n"
    )
    return tmp_path


def test_release_version_matches_all_declarations(project):
    assert release.read_version(project) == "1.3.0"


def test_release_notes_are_read_from_matching_version_file(project):
    notes = "# v1.3.0 发布说明\n\n- Native builds\n"
    directory = project / "docs" / "releaseNotes"
    directory.mkdir(parents=True)
    (directory / "v1.3.0.md").write_text(notes, encoding="utf-8")
    assert release.read_release_notes(project) == notes


@pytest.mark.parametrize("contents", [None, " \n\t"])
def test_missing_or_empty_release_notes_fail_without_fallback(project, contents):
    directory = project / "docs" / "releaseNotes"
    directory.mkdir(parents=True)
    (directory / "v1.2.2.md").write_text("Previous version")
    if contents is not None:
        (directory / "v1.3.0.md").write_text(contents)
    with pytest.raises(ValueError, match=r"v1\.3\.0\.md"):
        release.read_release_notes(project)


@pytest.mark.parametrize(
    "ref", ["release/1.3.0", "release/v1.3.0", "release/rename", "release/v1.3"]
)
def test_release_branch_matching_or_non_version_suffix_passes(project, ref):
    release.verify_branch(ref, project)


@pytest.mark.parametrize("ref", ["release/1.3.1", "release/v2.0.0"])
def test_release_branch_version_must_match_project_version(project, ref):
    with pytest.raises(ValueError, match="1.3.0"):
        release.verify_branch(ref, project)


def test_release_branch_must_start_with_release(project):
    with pytest.raises(ValueError, match="release/"):
        release.verify_branch("feature/1.3.0", project)


@pytest.mark.parametrize("bad_version", ["1.2.2", "1.3.0rc1", "1.3"])
def test_release_version_rejects_inconsistent_or_nonstable_versions(
    project, bad_version
):
    (project / "pyproject.toml").write_text(
        f'[tool.poetry]\nversion = "{bad_version}"\n'
    )
    with pytest.raises(ValueError):
        release.read_version(project)


@pytest.mark.parametrize(
    "target,executable,license_path,suffix",
    [
        (
            "windows-x64",
            "deepunzip.exe",
            "7z/windows-x64/License.txt",
            ".zip",
        ),
        ("macos-arm64", "deepunzip", "7z/macos/License.txt", ".tar.gz"),
    ],
)
def test_package_contains_executable_notices_and_checksum(
    project, target, executable, license_path, suffix
):
    (project / "dist").mkdir()
    binary = project / "dist" / executable
    binary.write_bytes(b"standalone program")
    binary.chmod(0o755)
    # Windows chmod cannot set POSIX execute bits; preserve the host's file mode.
    expected_mode = stat.S_IMODE(binary.stat().st_mode)
    notice = project / license_path
    notice.parent.mkdir(parents=True)
    notice.write_text("upstream notice")
    for name in ("LICENSE", "README.md", "README.en.md", "7z/manifest.json"):
        (project / name).write_text("documentation")
    archive = release.package(project, target, project / "artifacts")
    assert archive.name == f"deepunzip-v1.3.0-{target}{suffix}"
    expected_names = {
        executable,
        "LICENSE",
        "README.md",
        "README.en.md",
        "7-Zip-License.txt",
        "7-Zip-manifest.json",
    }
    if suffix == ".zip":
        with zipfile.ZipFile(archive) as zipped:
            assert set(zipped.namelist()) == expected_names
            assert zipped.read(executable) == binary.read_bytes()
    else:
        with tarfile.open(archive) as tar:
            assert set(tar.getnames()) == expected_names
            assert tar.getmember(executable).mode == expected_mode
            assert tar.extractfile(executable).read() == binary.read_bytes()
    assert archive.with_name(archive.name + ".sha256").read_text() == (
        f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n"
    )


# The graphical package: a folder tree, built here by hand. No test runs the
# real build.
NOTICES = {
    "LICENSE": "project licence",
    "README.md": "readme",
    "README.en.md": "readme (English)",
    "7-Zip-License.txt": "upstream notice",
    "7-Zip-manifest.json": "{}",
    "licenses/pyside6/NOTICE.txt": "toolkit notice",
    "licenses/pyside6/LGPL-3.0.txt": "toolkit licence",
}
ENGINE_DIRS = {
    "windows-x64": "7z/windows-x64",
    "macos-arm64": "7z/macos",
    "linux-x64": "7z/linux-x64",
}
GUI_TARGETS = sorted(ENGINE_DIRS)


def _write(path, content, mode=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content)
    if mode is not None:
        path.chmod(mode)
    return path


def _mode(path):
    """The mode this host really gave the file (Windows has no execute bit)."""
    return stat.S_IMODE(os.lstat(path).st_mode)


def _link(link, target, is_folder=False):
    # Windows creates links only with a privilege, and writes them its own
    # way; the trees that hold links are built on macOS and Linux.
    if sys.platform == "win32":
        pytest.skip("symbolic links are tested where the bundles have them")
    try:
        os.symlink(target, link, target_is_directory=is_folder)
    except (OSError, NotImplementedError):
        pytest.skip("this host cannot create symbolic links")


MACOS_TARGETS = [target for target in GUI_TARGETS if target.startswith("macos")]
ONE_FILE_TARGETS = [target for target in GUI_TARGETS if target not in MACOS_TARGETS]


def gui_project(project, target):
    """A built graphical program and every notice. Returns what the build
    made (the app bundle on macOS, the one-file program elsewhere), the path
    of the executable in it ("" for the one file), and where the archive puts
    the program and the notices."""
    if target.startswith("macos"):
        tree = project / "dist" / "DeepUnzip.app"
        executable = "Contents/MacOS/deepunzip-gui"
        _write(tree / "Contents/Frameworks/PySide6/Qt/lib/QtCore", "library", 0o644)
        _write(tree / "Contents/Resources/base_library.zip", "modules")
        _write(tree / executable, "graphical program", 0o755)
        prefix, beside = "DeepUnzip.app/", ""
    else:
        suffix = ".exe" if target.startswith("windows") else ""
        tree = project / "dist" / f"deepunzip-gui{suffix}"
        executable = ""
        _write(tree, "graphical program", 0o755)
        prefix, beside = tree.name, ""
    _write(project / ENGINE_DIRS[target] / "License.txt", NOTICES["7-Zip-License.txt"])
    _write(project / "7z/manifest.json", NOTICES["7-Zip-manifest.json"])
    for name in ("LICENSE", "README.md", "README.en.md"):
        _write(project / name, NOTICES[name])
    for name in ("NOTICE.txt", "LGPL-3.0.txt"):
        _write(project / "licenses/pyside6" / name, NOTICES[f"licenses/pyside6/{name}"])
    return tree, executable, prefix, beside


def _read_archive(archive):
    """name -> (kind, mode, content or link target) for every entry."""
    entries = {}
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive) as zipped:
            for info in zipped.infolist():
                mode = info.external_attr >> 16
                if stat.S_ISLNK(mode):
                    kind, content = "link", zipped.read(info).decode()
                elif info.is_dir():
                    kind, content = "folder", None
                else:
                    kind, content = "file", zipped.read(info).decode()
                entries[info.filename.rstrip("/")] = (kind, stat.S_IMODE(mode), content)
    else:
        with tarfile.open(archive) as tar:
            for member in tar.getmembers():
                if member.issym():
                    kind, content = "link", member.linkname
                elif member.isdir():
                    kind, content = "folder", None
                else:
                    assert member.isfile(), member.name
                    kind, content = "file", tar.extractfile(member).read().decode()
                entries[member.name] = (kind, member.mode, content)
    return entries


@pytest.mark.parametrize("target", ONE_FILE_TARGETS)
def test_graphical_package_holds_the_one_file_program_and_every_notice(project, target):
    """Windows and Linux: the one file and the notices, side by side at the
    top, as in the console archive."""
    program, _, name, _ = gui_project(project, target)
    archive = release.package(project, target, project / "artifacts", gui=True)
    extension = ".zip" if target == "windows-x64" else ".tar.gz"
    assert (
        archive == project / "artifacts" / f"deepunzip-gui-v1.3.0-{target}{extension}"
    )
    entries = _read_archive(archive)
    assert set(entries) == {name} | set(NOTICES)
    assert entries[name] == ("file", _mode(program), "graphical program")
    for notice, content in NOTICES.items():
        assert entries[notice][::2] == ("file", content), notice
    assert archive.with_name(archive.name + ".sha256").read_text() == (
        f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n"
    )


@pytest.mark.parametrize("target", MACOS_TARGETS)
def test_graphical_package_holds_the_app_bundle_and_every_notice(project, target):
    tree, executable, prefix, beside = gui_project(project, target)
    (tree / "empty folder").mkdir()
    archive = release.package(project, target, project / "artifacts", gui=True)
    assert archive == project / "artifacts" / f"deepunzip-gui-v1.3.0-{target}.tar.gz"
    entries = _read_archive(archive)
    built = {path.relative_to(tree).as_posix(): path for path in tree.rglob("*")}
    expected = {prefix.rstrip("/")}
    expected |= {prefix + name for name in built}
    expected |= {beside + name for name in NOTICES}
    assert set(entries) == expected
    assert entries[prefix + executable] == (
        "file",
        _mode(tree / executable),
        "graphical program",
    )
    assert entries[prefix + "empty folder"][0] == "folder"
    for name, path in built.items():
        kind, mode, _ = entries[prefix + name]
        assert kind == ("folder" if path.is_dir() else "file"), name
        assert mode == _mode(path), name
    for name, content in NOTICES.items():
        assert entries[beside + name][::2] == ("file", content), name
    assert archive.with_name(archive.name + ".sha256").read_text() == (
        f"{hashlib.sha256(archive.read_bytes()).hexdigest()}  {archive.name}\n"
    )


@pytest.mark.parametrize("target", MACOS_TARGETS)
def test_graphical_package_keeps_links_as_links(project, target):
    tree, executable, prefix, _ = gui_project(project, target)
    libraries, library = "Contents/Frameworks", "PySide6/Qt/lib/QtCore"
    _link(tree / libraries / "library-link", library)
    _link(tree / "folder-link", f"{libraries}/PySide6", is_folder=True)
    # Up and down again, but never out of the program: an app bundle links
    # its Resources and Frameworks folders to each other this way.
    _link(tree / libraries / "PySide6/Qt/up-link", "../../PySide6", is_folder=True)
    restricted = _write(tree / libraries / "restricted.dat", "data", 0o640)
    archive = release.package(project, target, project / "artifacts", gui=True)
    entries = _read_archive(archive)
    inside = prefix + libraries
    assert entries[f"{inside}/library-link"][::2] == ("link", library)
    assert entries[f"{inside}/PySide6/Qt/up-link"][::2] == ("link", "../../PySide6")
    assert entries[prefix + "folder-link"][::2] == ("link", f"{libraries}/PySide6")
    # A link to a folder is one entry: nothing behind it is packed twice.
    assert not [name for name in entries if "-link/" in name]
    assert entries[f"{prefix}{libraries}/restricted.dat"][1] == _mode(restricted)
    assert entries[prefix + executable][1] == _mode(tree / executable)
    assert entries[f"{prefix}{libraries}/PySide6"][0] == "folder"


@pytest.mark.parametrize("target", MACOS_TARGETS)
@pytest.mark.parametrize("link_target", ["absolute", "../../outside.txt", ".."])
def test_graphical_package_refuses_a_link_that_leaves_the_program(
    project, target, link_target
):
    tree, _, _, _ = gui_project(project, target)
    outside = _write(project / "outside.txt", "not part of the program")
    _link(tree / "escape", str(outside) if link_target == "absolute" else link_target)
    with pytest.raises(ValueError, match="escape"):
        release.package(project, target, project / "artifacts", gui=True)
    assert not list((project / "artifacts").glob("*"))


@pytest.mark.parametrize("target", GUI_TARGETS)
@pytest.mark.parametrize(
    "missing",
    [
        "dist",
        "executable",
        "licenses/pyside6",
        "licenses/pyside6/NOTICE.txt",
        "licenses/pyside6/LGPL-3.0.txt",
        "engine licence",
        "LICENSE",
    ],
)
def test_graphical_package_fails_clearly_when_a_part_is_missing(
    project, target, missing
):
    tree, executable, _, _ = gui_project(project, target)
    if missing == "dist":
        gone = tree
    elif missing == "executable":
        gone = tree / executable if executable else tree
    elif missing == "engine licence":
        gone = project / ENGINE_DIRS[target] / "License.txt"
    else:
        gone = project / missing
    if gone.is_dir():
        shutil.rmtree(gone)
    else:
        gone.unlink()
    with pytest.raises(FileNotFoundError) as error:
        release.package(project, target, project / "artifacts", gui=True)
    # A missing licence text is reported by the folder that should hold it.
    named = gone.parent if missing.endswith("LGPL-3.0.txt") else gone
    if missing == "dist":
        assert str(tree) in str(error.value)
    else:
        assert str(named) in str(error.value)
    assert not list((project / "artifacts").glob("*"))


@pytest.mark.parametrize("target", ONE_FILE_TARGETS)
def test_graphical_package_refuses_a_folder_where_the_one_file_belongs(project, target):
    """A folder an older build left under the program's name is no program."""
    tree, _, _, _ = gui_project(project, target)
    tree.unlink()
    _write(tree / "deepunzip-gui", "an older one-folder build")
    with pytest.raises(FileNotFoundError, match="deepunzip-gui"):
        release.package(project, target, project / "artifacts", gui=True)
    assert not list((project / "artifacts").glob("*"))


def test_console_package_is_the_same_beside_a_graphical_build(project):
    gui_project(project, "linux-x64")
    binary = _write(project / "dist" / "deepunzip", "standalone program", 0o755)
    archive = release.package(project, "linux-x64", project / "artifacts")
    assert archive.name == "deepunzip-v1.3.0-linux-x64.tar.gz"
    entries = _read_archive(archive)
    assert set(entries) == {
        "deepunzip",
        "LICENSE",
        "README.md",
        "README.en.md",
        "7-Zip-License.txt",
        "7-Zip-manifest.json",
    }
    assert entries["deepunzip"] == ("file", _mode(binary), "standalone program")


def test_package_command_takes_the_graphical_option(project, monkeypatch, capsys):
    gui_project(project, "linux-x64")
    monkeypatch.setattr(release, "ROOT", project)
    monkeypatch.setattr(sys, "argv", ["release", "package", "linux-x64", "--gui"])
    release.main()
    archive = project / "artifacts" / "deepunzip-gui-v1.3.0-linux-x64.tar.gz"
    assert archive.is_file()
    assert capsys.readouterr().out.strip() == str(archive)


RELEASE_TARGETS = (
    "windows-x64",
    "macos-x64",
    "macos-arm64",
    "linux-x64",
    "linux-arm64",
)


def release_assets(directory):
    expected = {}
    for target in RELEASE_TARGETS:
        extension = "zip" if target == "windows-x64" else "tar.gz"
        for program in ("deepunzip", "deepunzip-gui"):
            archive = directory / f"{program}-v1.3.0-{target}.{extension}"
            archive.write_bytes(f"{program} {target}".encode())
            digest = hashlib.sha256(archive.read_bytes()).hexdigest()
            expected[archive.name] = f"{digest}  {archive.name}\n"
            archive.with_name(archive.name + ".sha256").write_text(
                f"{digest}  {archive.name}\n"
            )
    return expected


def test_verify_complete_release_writes_checksum_index(tmp_path):
    expected = release_assets(tmp_path)
    assert len(expected) == 10
    index = release.verify_assets(tmp_path, "1.3.0")
    assert index.name == "SHA256SUMS"
    assert index.read_text() == "".join(expected[name] for name in sorted(expected))
    assert len(index.read_text().splitlines()) == 10


@pytest.mark.parametrize(
    "archive_name",
    ["deepunzip-v1.3.0-linux-x64.tar.gz", "deepunzip-gui-v1.3.0-windows-x64.zip"],
)
@pytest.mark.parametrize(
    "problem", ["missing", "missing hash", "tampered", "unexpected"]
)
def test_incomplete_or_tampered_release_is_rejected(tmp_path, problem, archive_name):
    release_assets(tmp_path)
    archive = tmp_path / archive_name
    if problem == "missing":
        archive.unlink()
    elif problem == "missing hash":
        archive.with_name(archive.name + ".sha256").unlink()
    elif problem == "tampered":
        archive.write_bytes(b"different build")
    else:
        (tmp_path / "unexpected.zip").touch()
    with pytest.raises(ValueError):
        release.verify_assets(tmp_path, "1.3.0")
    assert not (tmp_path / "SHA256SUMS").exists()


def test_five_console_archives_alone_are_not_a_release(tmp_path):
    for name in release_assets(tmp_path):
        if name.startswith("deepunzip-gui-"):
            (tmp_path / name).unlink()
            (tmp_path / (name + ".sha256")).unlink()
    with pytest.raises(ValueError, match="ten"):
        release.verify_assets(tmp_path, "1.3.0")
    assert not (tmp_path / "SHA256SUMS").exists()


# The workflows cannot run in a test. What can be checked is that they and
# the release script agree on names: a mismatch would only show in a release.
WORKFLOWS = Path(__file__).resolve().parents[1] / ".github" / "workflows"


def _build_job():
    return (WORKFLOWS / "ci.yml").read_text(encoding="utf-8").split("\n  build:\n")[1]


def test_build_job_names_both_programs_of_every_target():
    job = _build_job()
    matrix = re.findall(
        r"- target: (\S+)\n\s+runner: \S+\n\s+architecture: \S+\n"
        r"\s+executable: (\S+)\n\s+gui_executable: (\S+)\n",
        job,
    )
    assert [entry[0] for entry in matrix] == list(release.TARGETS)
    for target, executable, gui_executable in matrix:
        suffix = release.TARGETS[target][0]
        assert executable == f"dist/deepunzip{suffix}"
        if target.startswith("macos"):
            expected = "dist/DeepUnzip.app/Contents/MacOS/deepunzip-gui"
        else:
            expected = f"dist/deepunzip-gui{suffix}"
        assert gui_executable == expected


def test_build_job_handles_the_console_program_before_the_graphical_one():
    job = _build_job()
    steps = [
        "poetry install --with dev,gui",
        "poetry run pytest -q\n",
        "run: poetry run build\n",
        'smoke_test --executable "$EXECUTABLE"',
        'release package "$TARGET"\n',
        "run: poetry run build --gui\n",
        'smoke_test --gui-executable "$GUI_EXECUTABLE"',
        'release package "$TARGET" --gui\n',
        'smoke_test --gui-package "$TARGET"',
        "bash /gui_window_check.sh",
        "name: package-${{ matrix.target }}",
        "name: package-gui-${{ matrix.target }}",
    ]
    places = [job.find(step) for step in steps]
    assert -1 not in places, steps[places.index(-1)]
    assert places == sorted(places)


def test_every_archive_goes_into_one_artifact_the_release_downloads():
    uploads = re.findall(r"name: (package-[^\n]+)\n\s+path: ([^\n]+)\n", _build_job())
    assert [name for name, _ in uploads] == [
        "package-${{ matrix.target }}",
        "package-gui-${{ matrix.target }}",
    ]
    publish = (WORKFLOWS / "release.yml").read_text(encoding="utf-8")
    (pattern,) = re.findall(r"pattern: (\S+)\n", publish)
    assert "merge-multiple: true" in publish
    artifacts = set()
    for target in release.TARGETS:
        for name, _ in uploads:
            artifact = name.replace("${{ matrix.target }}", target)
            assert fnmatch.fnmatchcase(artifact, pattern), artifact
            artifacts.add(artifact)
        for gui in (False, True):
            archive = release.archive_name("1.3.0", target, gui)
            for file in (archive, archive + ".sha256"):
                # The console upload takes it, or the graphical one: never
                # both, never neither.
                taken = [
                    fnmatch.fnmatchcase(f"artifacts/{file}", path)
                    for _, path in uploads
                ]
                assert taken == [not gui, gui], file
    assert len(artifacts) == 10


def _jobs_with_the_toolkit():
    """(job name, its text) for every job of ci.yml that installs the toolkit."""
    text = (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")
    jobs = re.split(r"\n  (?=[a-z_-]+:\n)", text.split("\njobs:\n", 1)[1])
    return [
        (job.split(":", 1)[0].strip(), job)
        for job in jobs
        if "poetry install --with dev,gui" in job
    ]


def _version(text):
    return tuple(int(part) for part in text.split("."))


PYTHON = "3.13"


def test_one_python_everywhere():
    """The project, its type check, the graphical program's start check and
    every job of every workflow name the same Python: 3.13. (The toolkit
    itself needs 3.12 or later: on 3.11 its Linux packages lose references
    and the interpreter dies, tests/test_gui_refcounts.py.)"""
    import tomllib

    from deepunzip.gui.app import MINIMUM_PYTHON

    pyproject = WORKFLOWS.parents[1] / "pyproject.toml"
    project = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    assert project["tool"]["poetry"]["dependencies"]["python"] == ">=3.13,<3.15"
    assert project["tool"]["mypy"]["python_version"] == PYTHON
    assert MINIMUM_PYTHON == _version(PYTHON)
    for workflow in sorted(WORKFLOWS.glob("*.yml")):
        text = workflow.read_text(encoding="utf-8")
        named = re.findall(r"python(?:-version)?: (\S+)", text)
        literal = [value.strip("'\"") for value in named if "${{" not in value]
        assert literal and set(literal) == {PYTHON}, (workflow.name, named)


def test_every_job_with_the_toolkit_runs_the_projects_python():
    jobs = _jobs_with_the_toolkit()
    assert sorted(name for name, _ in jobs) == ["build", "checks"]
    for name, job in jobs:
        assert f"python-version: '{PYTHON}'" in job, name


def test_every_job_with_the_toolkit_fails_when_it_does_not_load():
    """Without the toolkit the graphical tests skip themselves, and a run is
    green that tested nothing of the graphical program: so each job that
    installs it imports it right away."""
    for name, job in _jobs_with_the_toolkit():
        install = job.index("poetry install --with dev,gui")
        proof = job.find("poetry run python -c 'import PySide6.QtWidgets'", install)
        tests = job.index("poetry run pytest -q")
        assert install < proof < tests, name
