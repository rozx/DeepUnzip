"""Import rules of the graphical package: its Qt-free layer imports no
graphical toolkit, nothing in it calls `t()` at import time, and the command
line never imports it."""

import ast
import subprocess
import sys
from pathlib import Path

import deepunzip.gui

GUI = Path(deepunzip.gui.__file__).parent
# The folder that holds the package under test, whatever pytest's own is.
PACKAGE_HOME = GUI.parent.parent
QT_FREE = [
    "__init__.py",
    "view_model.py",
    "queue_model.py",
    "updates.py",
    "result_view.py",
    "threads.py",
    "controller.py",
    "password_books.py",
    "rule_editor.py",
    "settings_store.py",
    "settings.py",
    "file_associations.py",
    "links.py",
    "overview.py",
]


def _modules():
    return sorted(GUI.rglob("*.py"))


def _imports(tree):
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            yield from (alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom):
            yield node.module or ""


class _ImportTimeCalls(ast.NodeVisitor):
    """Names called while a module is imported: everything outside the body
    of a function (default values and decorators run at import)."""

    def __init__(self):
        self.called = []

    def _function(self, node):
        for part in (*node.decorator_list, *node.args.defaults, *node.args.kw_defaults):
            if part is not None:
                self.visit(part)

    visit_FunctionDef = _function
    visit_AsyncFunctionDef = _function

    def visit_Lambda(self, node):
        for part in (*node.args.defaults, *node.args.kw_defaults):
            if part is not None:
                self.visit(part)

    def visit_Call(self, node):
        target = node.func
        name = target.id if isinstance(target, ast.Name) else ""
        if isinstance(target, ast.Attribute):
            name = target.attr
        self.called.append(name)
        self.generic_visit(node)


def test_the_controller_layer_exists_and_imports_no_graphical_toolkit():
    for name in QT_FREE:
        tree = ast.parse((GUI / name).read_text(encoding="utf-8"))
        toolkits = [
            module
            for module in _imports(tree)
            if module.split(".")[0] in ("PySide6", "PyQt5", "PyQt6", "shiboken6")
        ]
        assert toolkits == [], name


def test_the_toolkit_layer_exists_next_to_the_controller_layer():
    names = {str(path.relative_to(GUI)) for path in _modules()}

    assert set(QT_FREE) <= names
    assert {"app.py", "bridge.py", "theme.py"} <= names
    assert any(name.startswith("views") for name in names)


def test_views_only_know_the_view_model_the_controller_and_the_catalog():
    """A view renders and forwards: it imports no engine module, and no
    threads (the bridge is the only module that knows both threads and Qt)."""
    allowed = ("deepunzip", "deepunzip.gui", "deepunzip.modules.i18n")
    for path in sorted((GUI / "views").glob("*.py")) + [GUI / "theme.py"]:
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for module in _imports(tree):
            if module.split(".")[0] == "deepunzip":
                assert module in allowed or module.startswith("deepunzip.gui."), (
                    path.name,
                    module,
                )
            assert module.split(".")[0] not in ("threading", "queue"), path.name


def test_no_module_of_the_package_translates_at_import_time():
    for path in _modules():
        visitor = _ImportTimeCalls()
        visitor.visit(ast.parse(path.read_text(encoding="utf-8")))
        assert "t" not in visitor.called, path.name


def test_the_import_time_check_sees_what_it_must():
    source = (
        "from x import t\n"
        "A = t('a')\n"
        "def later(value=t('default')):\n"
        "    return t('inside')\n"
        "class C:\n"
        "    label = other('b')\n"
    )
    visitor = _ImportTimeCalls()
    visitor.visit(ast.parse(source))

    assert visitor.called == ["t", "t", "other"]  # not the call inside `later`


def _python(code):
    return subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        timeout=60,
        cwd=PACKAGE_HOME,
    )


def test_importing_the_controller_loads_no_graphical_toolkit():
    done = _python(
        "import sys\n"
        "import deepunzip.gui.controller as controller\n"
        "loaded = [m for m in sys.modules if m.split('.')[0] == 'PySide6']\n"
        "assert not loaded, loaded\n"
        "print(controller.__file__)\n"
    )

    assert done.returncode == 0, done.stderr
    # The check ran on this package, not on another installed copy.
    assert Path(done.stdout.strip()) == GUI / "controller.py"


def test_the_command_line_does_not_import_the_graphical_package():
    done = _python(
        "import sys\n"
        "import deepunzip.main\n"
        "import deepunzip.__main__\n"
        "loaded = [m for m in sys.modules if m.startswith('deepunzip.gui')]\n"
        "assert not loaded, loaded\n"
    )

    assert done.returncode == 0, done.stderr
