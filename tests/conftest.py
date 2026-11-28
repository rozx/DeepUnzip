"""Shared test setup.

Output follows the system language, so tests pin English before the package
is imported; tests that need Chinese call i18n.set_language("zh").
"""

import os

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
    return folder
