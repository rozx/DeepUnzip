"""The language of the graphical program: `DEEPUNZIP_LANG`, then the language
saved in its settings, then the system language, then English. The console
program never reads the settings file. Needs no graphical toolkit."""

import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

import deepunzip
import test_main
from deepunzip import main
from deepunzip.gui import app, settings_store
from deepunzip.gui.settings_store import Settings, SettingsStore
from deepunzip.modules import i18n

from gui_support import make_root

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py

PACKAGE = Path(deepunzip.__file__).resolve().parent
PACKAGE_HOME = PACKAGE.parent


def _never():
    raise AssertionError("the system language must not be asked")


# ------------------------------
# The order of precedence
# ------------------------------


@pytest.mark.parametrize(
    "env, saved, system, expected",
    [
        # The environment variable is first.
        ({"DEEPUNZIP_LANG": "en"}, "ko", "zh", "en"),
        ({"DEEPUNZIP_LANG": "zh-tw"}, "ja", "en", "zh-TW"),
        # Then the saved choice.
        ({}, "ko", "zh", "ko"),
        ({}, "zh-TW", "en", "zh-TW"),
        ({}, "en", "ja", "en"),
        # A value of the variable that names no language is ignored.
        ({"DEEPUNZIP_LANG": "fr"}, "ja", "zh", "ja"),
        ({"DEEPUNZIP_LANG": ""}, "ja", "zh", "ja"),
        # Then the system language, then English.
        ({}, None, "zh", "zh"),
        ({}, None, None, "en"),
        ({"DEEPUNZIP_LANG": "fr"}, None, "ko", "ko"),
    ],
)
def test_language_order_with_a_saved_choice(env, saved, system, expected):
    resolved = i18n.resolve_language(
        env=env, system_language=lambda: system, saved=saved
    )

    assert resolved == expected


@pytest.mark.parametrize("saved", ["system", None, "", "fr", "nonsense"])
@pytest.mark.parametrize("system, expected", [("ja", "ja"), (None, "en")])
def test_follow_the_system_is_like_no_saved_choice(saved, system, expected):
    with_choice = i18n.resolve_language(
        env={}, system_language=lambda: system, saved=saved
    )
    without = i18n.resolve_language(env={}, system_language=lambda: system)

    assert with_choice == without == expected


def test_a_saved_language_is_used_without_asking_the_system():
    assert i18n.resolve_language(env={}, system_language=_never, saved="ko") == "ko"


def test_callers_that_give_no_saved_choice_get_what_they_got_before():
    # The console program: it has no saved choice to give.
    assert i18n.resolve_language(env={}, system_language=lambda: "zh") == "zh"
    assert i18n.resolve_language({"DEEPUNZIP_LANG": "ja"}, lambda: "zh") == "ja"


# ------------------------------
# The graphical program reads its settings before its first text
# ------------------------------


def _no_toolkit(monkeypatch):
    # `import PySide6...` then fails as it does where it is not installed.
    monkeypatch.setitem(sys.modules, "PySide6", None)


def _missing_toolkit_line(language):
    return i18n.CATALOG["gui.missing_toolkit"][language] + "\n"


def test_the_graphical_program_starts_in_its_saved_language(
    program_dir, monkeypatch, capsys
):
    SettingsStore().save(Settings(language="ja"))
    monkeypatch.delenv("DEEPUNZIP_LANG")
    _no_toolkit(monkeypatch)

    assert app.main([]) == app.EXIT_NO_TOOLKIT

    assert i18n.get_language() == "ja"
    assert capsys.readouterr().err == _missing_toolkit_line("ja")


def test_the_environment_variable_beats_the_saved_language(
    program_dir, monkeypatch, capsys
):
    SettingsStore().save(Settings(language="ko"))
    monkeypatch.setenv("DEEPUNZIP_LANG", "zh-TW")
    _no_toolkit(monkeypatch)

    assert app.main([]) == app.EXIT_NO_TOOLKIT

    assert capsys.readouterr().err == _missing_toolkit_line("zh-TW")


def test_a_damaged_settings_file_does_not_stop_the_start(
    program_dir, monkeypatch, capsys
):
    (program_dir / settings_store.FILE_NAME).write_bytes(b"{not json")
    monkeypatch.setenv("DEEPUNZIP_LANG", "ko")
    _no_toolkit(monkeypatch)

    assert app.main([]) == app.EXIT_NO_TOOLKIT

    assert capsys.readouterr().err == _missing_toolkit_line("ko")


def test_starting_does_not_write_the_settings_file(program_dir, monkeypatch, capsys):
    _no_toolkit(monkeypatch)

    app.main([])

    capsys.readouterr()
    assert list(program_dir.iterdir()) == []


# ------------------------------
# The console program never reads the file
# ------------------------------


def _settings_file(folder, **choices):
    path = Path(folder) / settings_store.FILE_NAME
    path.write_text(json.dumps({"version": 1, **choices}), encoding="utf-8")
    return path


def test_only_the_graphical_package_knows_the_settings_file():
    """The console program cannot read a file it has no name for: outside
    `deepunzip/gui` the name is only in the list of ignored input files."""
    named = [
        str(path.relative_to(PACKAGE))
        for path in sorted(PACKAGE.rglob("*.py"))
        if "deepunzip-gui-settings" in path.read_text(encoding="utf-8")
        and PACKAGE / "gui" not in path.parents
    ]

    assert named == [os.path.join("modules", "const.py")]


def test_the_console_program_does_not_take_permanent_deletion_from_the_file(
    program_dir, fake_7z, tmp_path
):
    from typer.testing import CliRunner

    _settings_file(program_dir, language="ko", permanent_delete=True)
    root = make_root(fake_7z, tmp_path, "a")

    result = CliRunner().invoke(main.app, [str(root)])

    assert result.exit_code == 0, result.output
    # To the recycle bin: only `--permanent-delete` deletes permanently.
    assert fake_7z["removed"]["a.7z"] is True


def test_the_console_program_opens_no_settings_file(
    program_dir, fake_7z, tmp_path, monkeypatch
):
    import builtins
    import io

    from typer.testing import CliRunner

    _settings_file(program_dir, language="ko", permanent_delete=True)
    root = make_root(fake_7z, tmp_path, "a")
    (program_dir / "passwords.txt").write_text("secret\n", encoding="utf-8")
    opened = []
    real_open = builtins.open

    def recording_open(file, *args, **kwargs):
        opened.append(str(file))
        return real_open(file, *args, **kwargs)

    with monkeypatch.context() as patched:
        # `pathlib` opens through `io.open`, which is the same function.
        patched.setattr(builtins, "open", recording_open)
        patched.setattr(io, "open", recording_open)
        result = CliRunner().invoke(main.app, [str(root)])

    assert result.exit_code == 0, result.output
    # The check sees the files of the program folder that are read.
    assert str(program_dir / "passwords.txt") in opened
    assert opened, "the run opened no file at all: the check saw nothing"
    assert not [path for path in opened if settings_store.FILE_NAME in path]


@pytest.mark.skipif(
    sys.platform == "win32",
    reason="on Windows the system language is not taken from the environment",
)
def test_console_help_ignores_the_saved_language(tmp_path):
    """The saved language is Korean and the system is Chinese: the help of
    the console program is Chinese."""
    _settings_file(tmp_path, language="ko", permanent_delete=True)
    code = (
        "import sys\n"
        "from pathlib import Path\n"
        "from deepunzip.modules import program_folder\n"
        "folder = Path(sys.argv.pop(1))\n"
        "program_folder.program_folder = lambda: folder\n"
        "from deepunzip.main import main\n"
        "main()\n"
    )
    environment = {
        name: value
        for name, value in os.environ.items()
        if name not in ("DEEPUNZIP_LANG", "LC_MESSAGES", "LANG")
    }
    environment.update(LC_ALL="zh_CN.UTF-8", PYTHONIOENCODING="utf-8")

    done = subprocess.run(
        [sys.executable, "-c", code, str(tmp_path), "--help"],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
        env=environment,
        cwd=PACKAGE_HOME,
    )

    assert done.returncode == 0, done.stderr
    assert i18n.CATALOG["cli.help"]["zh"] in done.stdout
    assert i18n.CATALOG["cli.permanent_delete"]["ko"] not in done.stdout
    assert i18n.CATALOG["cli.help"]["ko"] not in done.stdout
