"""Shared test setup.

Output follows the system language, so tests pin English before the package
is imported; tests that need Chinese call i18n.set_language("zh").
"""

import os
import sys

import pytest

os.environ["DEEPUNZIP_LANG"] = "en"

from deepunzip.modules import i18n  # noqa: E402
from deepunzip.modules import program_folder as program_folder_module  # noqa: E402


@pytest.fixture(autouse=True)
def _english_output():
    i18n.set_language("en")
    yield
    i18n.set_language("en")


@pytest.fixture(autouse=True)
def program_dir(monkeypatch, tmp_path_factory):
    """A temporary program folder, so no test touches the developer's own
    passwords.txt. Tests that need a specific folder patch the helper again."""
    folder = tmp_path_factory.mktemp("program")
    monkeypatch.setattr(program_folder_module, "program_folder", lambda: folder)
    # The graphical program's switch to the user's folder never outlives a test.
    monkeypatch.setattr(program_folder_module, "_per_user", False)
    return folder


@pytest.fixture(autouse=True)
def _no_message_box(monkeypatch):
    """No test opens the start-up message box of the graphical program: on
    Windows the real one would wait for a click that never comes. Tests that
    look at the box replace it again with their own."""
    entry_point = sys.modules.get("deepunzip.gui.app")
    if entry_point is not None:
        monkeypatch.setattr(entry_point, "message_box", lambda text: None)


@pytest.fixture(autouse=True)
def _supported_python(monkeypatch):
    """The start of the graphical program, tested in this process, runs as on
    a Python it supports, whatever Python runs the tests: each test is about
    a later step of the start. The tests of the version check set the version
    themselves. Tests that start the program as a process of its own get the
    real check; they run on the project's Python, 3.13."""
    entry_point = sys.modules.get("deepunzip.gui.app")
    if entry_point is not None and hasattr(entry_point, "MINIMUM_PYTHON"):
        minimum = entry_point.MINIMUM_PYTHON
        monkeypatch.setattr(entry_point, "_python_version", lambda: minimum)
