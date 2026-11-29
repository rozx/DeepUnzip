"""Where the files a user owns (passwords.txt, ...) are kept."""

from pathlib import Path

import pytest

from deepunzip.modules import program_folder as pf


def test_release_package_uses_the_executable_folder(tmp_path):
    tool = tmp_path / "tool"

    folder = pf.resolve_program_folder(
        frozen=True,
        executable=str(tool / "deepunzip.exe"),
        module_file=str(tmp_path / "bundle" / "deepunzip" / "modules" / "x.py"),
        platform="win32",
    )

    assert folder == tool


@pytest.mark.parametrize("platform", ["linux", "darwin"])
def test_plain_executable_on_posix_uses_its_folder(tmp_path, platform):
    tool = tmp_path / "tool"

    folder = pf.resolve_program_folder(
        frozen=True,
        executable=str(tool / "deepunzip"),
        module_file=str(tmp_path / "bundle" / "deepunzip" / "modules" / "x.py"),
        platform=platform,
    )

    assert folder == tool


def test_macos_app_bundle_uses_the_folder_that_holds_the_bundle(tmp_path):
    apps = tmp_path / "Apps"
    executable = apps / "DeepUnzip.app" / "Contents" / "MacOS" / "deepunzip-gui"

    folder = pf.resolve_program_folder(
        frozen=True,
        executable=str(executable),
        module_file=str(apps / "DeepUnzip.app" / "Contents" / "Frameworks" / "x.py"),
        platform="darwin",
    )

    assert folder == apps


def test_app_like_path_on_other_platforms_is_not_a_bundle(tmp_path):
    executable = tmp_path / "Odd.app" / "Contents" / "MacOS" / "deepunzip"

    folder = pf.resolve_program_folder(
        frozen=True,
        executable=str(executable),
        module_file=str(tmp_path / "x.py"),
        platform="linux",
    )

    assert folder == executable.parent


def test_source_run_uses_the_repository_root(tmp_path):
    repo = tmp_path / "repo"

    folder = pf.resolve_program_folder(
        frozen=False,
        executable=str(tmp_path / "venv" / "bin" / "python"),
        module_file=str(repo / "deepunzip" / "modules" / "program_folder.py"),
        platform="linux",
    )

    assert folder == repo


def test_real_source_run_is_this_repository():
    here = Path(__file__).resolve().parents[1]

    folder = pf.resolve_program_folder(
        frozen=False,
        executable="python",
        module_file=pf.__file__,
        platform="linux",
    )

    assert folder == here


def test_tests_never_use_the_real_program_folder(program_dir):
    """The autouse fixture points the helper at a temporary folder."""
    here = Path(__file__).resolve().parents[1]

    assert pf.program_folder() == program_dir
    assert pf.program_folder() != here
