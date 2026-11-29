"""The entry point of the graphical program without its toolkit: one line
that names the optional group, exit code 2 (needs no PySide6), and how the
command and the optional dependency are declared."""

import subprocess
import sys
import tomllib
from pathlib import Path

import deepunzip.gui
from deepunzip.gui import app
from deepunzip.modules import i18n

PACKAGE_HOME = Path(deepunzip.gui.__file__).parent.parent.parent
PYPROJECT = PACKAGE_HOME / "pyproject.toml"


def _python(code):
    return subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=60,
        cwd=PACKAGE_HOME,
    )


def _no_toolkit(monkeypatch):
    # `import PySide6...` then fails as it does where it is not installed.
    monkeypatch.setitem(sys.modules, "PySide6", None)


def test_without_the_toolkit_one_line_names_the_group_and_the_code_is_2(
    monkeypatch, capsys
):
    _no_toolkit(monkeypatch)

    code = app.main([])

    printed = capsys.readouterr()
    assert code == 2
    assert printed.out == ""
    assert printed.err.count("\n") == 1 and printed.err.endswith("\n")
    assert "PySide6" in printed.err
    assert "poetry install --with gui" in printed.err


def test_the_missing_toolkit_line_is_in_the_language_of_the_run(monkeypatch, capsys):
    _no_toolkit(monkeypatch)
    monkeypatch.setenv("DEEPUNZIP_LANG", "zh")

    assert app.main(["/some/folder"]) == 2

    line = capsys.readouterr().err
    assert line == i18n.CATALOG["gui.missing_toolkit"]["zh"] + "\n"
    assert "poetry install --with gui" in line


def test_another_missing_module_is_not_reported_as_the_toolkit(monkeypatch):
    import builtins

    real_import = builtins.__import__

    def failing_import(name, *args, **kwargs):
        if name.startswith("PySide6"):
            raise ModuleNotFoundError("No module named 'libfoo'", name="libfoo")
        return real_import(name, *args, **kwargs)

    monkeypatch.setattr(builtins, "__import__", failing_import)

    try:
        app.toolkit_missing()
    except ModuleNotFoundError as error:
        assert error.name == "libfoo"
    else:
        raise AssertionError("the real cause was hidden")


def test_the_command_exits_with_code_2_without_the_toolkit():
    done = _python(
        "import sys\n"
        "sys.modules['PySide6'] = None\n"
        "from deepunzip.gui.app import main\n"
        "sys.exit(main([]))\n"
    )

    assert done.returncode == 2, done.stderr
    assert len(done.stderr.splitlines()) == 1 and "gui" in done.stderr


def test_importing_the_entry_point_loads_no_graphical_toolkit():
    done = _python(
        "import sys\n"
        "import deepunzip.gui.app\n"
        "loaded = [m for m in sys.modules if m.split('.')[0] == 'PySide6']\n"
        "assert not loaded, loaded\n"
    )

    assert done.returncode == 0, done.stderr


def test_the_command_and_the_optional_group_are_declared():
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    poetry = project["tool"]["poetry"]

    assert poetry["scripts"]["deepunzip-gui"] == "deepunzip.gui.app:main"
    group = poetry["group"]["gui"]
    assert group["optional"] is True
    assert list(group["dependencies"]) == ["pyside6-essentials"]
    # Not a dependency of the console program.
    assert "pyside6-essentials" not in poetry["dependencies"]
    assert not any(name.lower().startswith("pyside") for name in poetry["dependencies"])


def test_only_the_toolkit_may_be_missing_for_the_type_check():
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))
    overrides = project["tool"]["mypy"]["overrides"]

    assert overrides == [
        {"module": ["PySide6", "PySide6.*"], "ignore_missing_imports": True}
    ]
