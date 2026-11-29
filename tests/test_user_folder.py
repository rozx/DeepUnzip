"""The graphical program keeps the user's files in a folder of the user
(openspec/changes/archive/2026-11-29-gui-user-folder): never beside the
app, which is often not
the user's to write (/Applications, Program Files, a quarantined app). The
console program keeps its folder. Starting creates nothing; the first save
creates the folder."""

import sys
from pathlib import Path

import pytest

from deepunzip.classes.PasswordBook import BookFile
from deepunzip.gui import app
from deepunzip.gui import settings_store as settings_store_module
from deepunzip.gui.settings_store import Settings, SettingsStore
from deepunzip.modules import cloak_rule_store
from deepunzip.modules import program_folder as pf

# The real one: every test gets a temporary folder instead (conftest).
real_program_folder = pf.program_folder
HOME = Path("/home/ann")


# ------------------------------
# Which folder
# ------------------------------


def test_macos_uses_application_support():
    folder = pf.resolve_user_folder("darwin", {}, Path("/Users/ann"))

    assert folder == Path("/Users/ann/Library/Application Support/DeepUnzip")


def test_windows_uses_the_roaming_application_data():
    roaming = r"C:\Users\ann\AppData\Roaming"

    folder = pf.resolve_user_folder("win32", {"APPDATA": roaming}, Path("C:/x"))

    assert folder == Path(roaming) / "DeepUnzip"


def test_windows_without_the_variable_uses_the_usual_place():
    folder = pf.resolve_user_folder("win32", {}, Path(r"C:\Users\ann"))

    assert folder == Path(r"C:\Users\ann") / "AppData" / "Roaming" / "DeepUnzip"


@pytest.mark.parametrize(
    "environment, expected",
    [
        ({"XDG_CONFIG_HOME": "/srv/config"}, Path("/srv/config/deepunzip")),
        # The variable must be an absolute path to count.
        ({"XDG_CONFIG_HOME": "config"}, HOME / ".config" / "deepunzip"),
        ({"XDG_CONFIG_HOME": ""}, HOME / ".config" / "deepunzip"),
        ({}, HOME / ".config" / "deepunzip"),
    ],
)
def test_linux_uses_the_configuration_folder(environment, expected):
    assert pf.resolve_user_folder("linux", environment, HOME) == expected


# ------------------------------
# The switch
# ------------------------------


def test_the_console_program_keeps_its_folder(monkeypatch):
    monkeypatch.setattr(pf, "_per_user", False)

    assert real_program_folder() == pf.resolve_program_folder(
        frozen=bool(getattr(sys, "frozen", False)),
        executable=sys.executable,
        module_file=pf.__file__,
        platform=sys.platform,
    )


def test_after_the_switch_the_folder_is_the_users_and_nothing_is_created(
    monkeypatch, tmp_path
):
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    monkeypatch.setenv("APPDATA", str(tmp_path / "Roaming"))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / "config"))
    monkeypatch.setattr(pf, "_per_user", False)

    pf.use_user_folder()

    import os

    expected = pf.resolve_user_folder(sys.platform, os.environ, Path.home())
    assert real_program_folder() == expected
    assert str(expected).startswith(str(tmp_path))
    assert not expected.exists()


@pytest.mark.parametrize("arguments", [[], ["--self-check"]])
def test_the_graphical_program_switches_before_it_reads_its_settings(
    monkeypatch, arguments
):
    steps = []
    monkeypatch.setattr(pf, "use_user_folder", lambda: steps.append("switch"))
    real_settings = app.SettingsController

    def settings():
        steps.append("settings")
        return real_settings()

    monkeypatch.setattr(app, "SettingsController", settings)
    # Stop right after the settings: the toolkit is "missing".
    monkeypatch.setitem(sys.modules, "PySide6", None)

    app.main(arguments)

    assert steps[:2] == ["switch", "settings"]


# ------------------------------
# The first save creates the folder
# ------------------------------


def test_the_first_password_creates_the_folder(tmp_path):
    book = BookFile(tmp_path / "new" / "passwords.txt")
    book.add("secret")

    book.save()

    assert (tmp_path / "new" / "passwords.txt").read_text(encoding="utf-8") == (
        "secret\n"
    )


def test_the_first_settings_create_the_folder(tmp_path):
    path = tmp_path / "new" / settings_store_module.FILE_NAME

    SettingsStore(str(path)).save(Settings(language="ja"))

    assert path.is_file()


def test_the_first_rules_create_the_folder(monkeypatch, tmp_path):
    folder = tmp_path / "new"
    monkeypatch.setattr(pf, "program_folder", lambda: folder)

    result = cloak_rule_store.save(cloak_rule_store.builtin_rules())

    assert result.saved, result.message()
    assert (folder / cloak_rule_store.USER_RULES_FILENAME).is_file()


def test_the_linux_rule_reads_paths_as_posix_whatever_system_runs_it(monkeypatch):
    """On Windows, Python 3.13 does not count `/srv/config` as absolute; the
    rule is about a Linux variable, so it reads it as a POSIX path."""
    import ntpath

    monkeypatch.setattr(pf.os, "path", ntpath)

    folder = pf.resolve_user_folder("linux", {"XDG_CONFIG_HOME": "/srv/config"}, HOME)

    assert folder == Path("/srv/config/deepunzip")
