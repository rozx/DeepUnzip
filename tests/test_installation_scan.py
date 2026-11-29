"""The program never scans its own installation: the folder of a one-folder
package, or the macOS app bundle, is skipped by path wherever it lies under
an input root. The other files of the root are scanned as usual."""

import os
import sys
from pathlib import Path

import pytest

import deepunzip.main as main
import test_main
from deepunzip.modules import const, file_utils
from deepunzip.modules import program_folder as pf

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py

# ------------------------------
# Which folder it is
# ------------------------------


def _package(parent, name="deepunzip-gui", executable="deepunzip-gui.exe"):
    """A one-folder package as the build makes it; returns the executable."""
    folder = parent / name
    (folder / "_internal" / "PySide6").mkdir(parents=True)
    (folder / "_internal" / "base_library.zip").write_bytes(b"PK")
    (folder / "_internal" / "PySide6" / "Qt6Core.dll").write_bytes(b"MZ")
    (folder / executable).write_bytes(b"MZ")
    return folder / executable


def _bundle(parent):
    """A macOS app bundle as the build makes it; returns the executable."""
    contents = parent / "DeepUnzip.app" / "Contents"
    for part in ("MacOS", "Frameworks", "Resources"):
        (contents / part).mkdir(parents=True)
    (contents / "Frameworks" / "base_library.zip").write_bytes(b"PK")
    (contents / "Resources" / "app_icon.icns").write_bytes(b"icns")
    (contents / "MacOS" / "deepunzip-gui").write_bytes(b"\xcf\xfa")
    return contents / "MacOS" / "deepunzip-gui"


def _resolve(executable, platform, frozen=True):
    return pf.resolve_installation_folder(
        frozen=frozen, executable=str(executable), platform=platform
    )


@pytest.mark.parametrize("platform", ["win32", "linux", "darwin"])
def test_one_folder_package_is_the_folder_of_the_executable(tmp_path, platform):
    executable = _package(tmp_path / "Downloads")

    assert _resolve(executable, platform) == tmp_path / "Downloads" / "deepunzip-gui"


def test_app_bundle_is_the_bundle_itself(tmp_path):
    executable = _bundle(tmp_path / "Downloads")

    assert _resolve(executable, "darwin") == tmp_path / "Downloads" / "DeepUnzip.app"


def test_app_like_path_on_another_system_is_no_bundle(tmp_path):
    executable = _bundle(tmp_path / "Downloads")

    assert _resolve(executable, "linux") is None


@pytest.mark.parametrize("platform", ["win32", "linux", "darwin"])
def test_one_file_console_program_has_no_installation_folder(tmp_path, platform):
    tools = tmp_path / "tools"
    tools.mkdir()
    (tools / "deepunzip.exe").write_bytes(b"MZ")
    # A file of that name beside it does not make a package of the folder.
    (tools / "_internal").write_bytes(b"not a folder")

    assert _resolve(tools / "deepunzip.exe", platform) is None


def test_source_run_has_no_installation_folder(tmp_path):
    executable = _package(tmp_path, name="venv", executable="python")

    assert _resolve(executable, sys.platform, frozen=False) is None
    assert pf.installation_folder() is None  # this test run


def test_the_running_program_is_asked(tmp_path, monkeypatch):
    executable = _package(tmp_path)
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setattr(sys, "executable", str(executable))

    assert pf.installation_folder() == tmp_path / "deepunzip-gui"


# ------------------------------
# The scan
# ------------------------------


def _names(paths):
    return sorted(Path(path).name for path in paths)


def _installed(monkeypatch, folder):
    monkeypatch.setattr(pf, "installation_folder", lambda: Path(folder))


def _symlink(link, target):
    try:
        link.symlink_to(target, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("cannot create symbolic links here")


@pytest.fixture
def downloads(tmp_path):
    root = tmp_path / "Downloads"
    root.mkdir()
    (root / "movie.7z").write_bytes(b"7z")
    (root / "notes").mkdir()
    (root / "notes" / "old.zip").write_bytes(b"PK")
    return root


def test_scan_skips_a_one_folder_package_under_the_root(downloads, monkeypatch):
    _package(downloads)
    _installed(monkeypatch, downloads / "deepunzip-gui")

    assert _names(file_utils.read_dir([str(downloads)])) == ["movie.7z", "old.zip"]


def test_scan_skips_the_package_at_any_depth(downloads, monkeypatch):
    _package(downloads / "notes" / "tools")
    _installed(monkeypatch, downloads / "notes" / "tools" / "deepunzip-gui")

    assert _names(file_utils.read_dir([str(downloads)])) == ["movie.7z", "old.zip"]


def test_scan_skips_an_app_bundle_under_the_root(downloads, monkeypatch):
    _bundle(downloads)
    _installed(monkeypatch, downloads / "DeepUnzip.app")

    assert _names(file_utils.read_dir([str(downloads)])) == ["movie.7z", "old.zip"]


def test_scan_knows_the_installation_under_another_spelling(
    downloads, monkeypatch, tmp_path
):
    _package(downloads)
    _symlink(tmp_path / "link", downloads)
    _installed(monkeypatch, tmp_path / "link" / "deepunzip-gui")

    assert _names(file_utils.read_dir([str(downloads)])) == ["movie.7z", "old.zip"]


def test_another_folder_that_looks_like_a_package_is_scanned(downloads, monkeypatch):
    _package(downloads)
    _package(downloads, name="older copy")
    _installed(monkeypatch, downloads / "deepunzip-gui")

    assert _names(file_utils.read_dir([str(downloads)])) == [
        "Qt6Core.dll",
        "base_library.zip",
        "deepunzip-gui.exe",
        "movie.7z",
        "old.zip",
    ]


def test_without_an_installation_folder_nothing_is_skipped(downloads):
    _package(downloads)

    assert pf.installation_folder() is None
    assert "base_library.zip" in _names(file_utils.read_dir([str(downloads)]))


def test_an_installation_folder_that_is_gone_skips_nothing(downloads, monkeypatch):
    _installed(monkeypatch, downloads / "deepunzip-gui")

    assert _names(file_utils.read_dir([str(downloads)])) == ["movie.7z", "old.zip"]


def test_scan_of_the_installation_folder_itself_takes_nothing(downloads, monkeypatch):
    # The requirement speaks of an installation under an input root only.
    # Until it says more, the folder itself is treated like the chosen
    # output folder: skipped as a whole, so the program's files stay.
    _package(downloads)
    package = downloads / "deepunzip-gui"
    (package / "beside the program.7z").write_bytes(b"7z")
    _installed(monkeypatch, package)

    assert file_utils.read_dir([str(package)]) == []
    assert _names(file_utils.read_dir([str(package), str(downloads)])) == [
        "movie.7z",
        "old.zip",
    ]


def test_a_file_in_the_installation_folder_passed_by_itself_is_taken(
    downloads, monkeypatch
):
    _package(downloads)
    archive = downloads / "deepunzip-gui" / "beside the program.7z"
    archive.write_bytes(b"7z")
    _installed(monkeypatch, downloads / "deepunzip-gui")

    assert file_utils.read_dir([str(archive)]) == [str(archive)]


# ------------------------------
# A whole run
# ------------------------------


def _tree(folder):
    return sorted(
        os.path.relpath(os.path.join(where, name), folder).replace(os.sep, "/")
        for where, _dirs, names in os.walk(folder)
        for name in names
    )


def test_extracting_the_folder_that_holds_the_package_leaves_it_alone(
    fake_7z, downloads, monkeypatch
):
    _package(downloads)
    package = downloads / "deepunzip-gui"
    before = _tree(package)
    _installed(monkeypatch, package)
    fake_7z["contents"]["movie.7z"] = {"movie.mkv": "film"}
    fake_7z["contents"]["old.zip"] = {"old.txt": "old"}
    # 7-Zip opens the package's library archive like any other.
    fake_7z["contents"]["base_library.zip"] = {"encodings.pyc": "code"}

    (result,) = main.extract_files([str(downloads)], use_recycle_bin=False)

    assert sorted(fake_7z["extracted"]) == ["movie.7z", "old.zip"]
    assert _tree(package) == before
    assert not (downloads / "movie.7z").exists()
    extracted = _tree(downloads / const.OUTPUT_FOLDER)
    assert sorted(os.path.basename(path) for path in extracted) == [
        "movie.mkv",
        "old.txt",
    ]
    assert result.unresolved == []
    assert not any(package.name in item.path for item in result.items)


def test_without_the_exclusion_the_package_would_be_extracted(fake_7z, downloads):
    """What the exclusion prevents (the same run, not as that program)."""
    _package(downloads)
    fake_7z["contents"]["movie.7z"] = {"movie.mkv": "film"}
    fake_7z["contents"]["old.zip"] = {"old.txt": "old"}
    fake_7z["contents"]["base_library.zip"] = {"encodings.pyc": "code"}

    main.extract_files([str(downloads)], use_recycle_bin=False)

    assert "base_library.zip" in fake_7z["extracted"]
    assert not (downloads / "deepunzip-gui" / "_internal" / "base_library.zip").exists()
