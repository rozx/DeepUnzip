"""
What the window asks of the system: choosers, the browser, the file manager.
窗口向系统请求的功能：选择对话框、浏览器、文件管理器。

The window gets these as plain callables, so a test (or a screenshot run)
gives its own and no system dialog ever opens there.
"""

import os
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional

from PySide6.QtCore import QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import QFileDialog, QWidget

import deepunzip

# The addresses are in `gui/links.py`, without the toolkit, for the view
# model of the Settings page; the views import them from here.
from deepunzip.gui.links import ISSUE_URL, PROJECT_URL  # noqa: F401


@dataclass
class Services:
    # (parent, title, folder to start in) -> the chosen folder, "" for none.
    choose_folder: Callable[[QWidget, str, str], str]
    # (parent, title) -> the chosen files, empty for none.
    choose_files: Callable[[QWidget, str], list[str]]
    # Open a web address in the system browser; False when it failed.
    open_url: Callable[[str], bool]
    # Open a folder in the file manager; False when it failed.
    open_folder: Callable[[str], bool]


def _choose_folder(parent: QWidget, title: str, start: str) -> str:
    return str(QFileDialog.getExistingDirectory(parent, title, start))


def _choose_files(parent: QWidget, title: str) -> list[str]:
    files, _filter = QFileDialog.getOpenFileNames(parent, title)
    return [str(path) for path in files]


def _open_url(url: str) -> bool:
    return bool(QDesktopServices.openUrl(QUrl(url)))


def _open_folder(path: str) -> bool:
    if not os.path.isdir(path):
        return False
    return bool(QDesktopServices.openUrl(QUrl.fromLocalFile(path)))


def system_services() -> Services:
    """The real ones."""
    return Services(_choose_folder, _choose_files, _open_url, _open_folder)


def app_icon_path() -> Optional[str]:
    """`icons/app_icon.png` next to the package, as in a source checkout;
    None when it is not there (the window then shows no icon)."""
    path = Path(deepunzip.__file__).resolve().parent.parent / "icons" / "app_icon.png"
    return str(path) if path.is_file() else None
