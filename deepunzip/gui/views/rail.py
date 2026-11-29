"""
The navigation rail on the left.
左侧的导航栏。
"""

from typing import Callable

from PySide6.QtWidgets import QButtonGroup, QFrame, QPushButton, QVBoxLayout

import deepunzip
from deepunzip.gui import theme
from deepunzip.gui.views import widgets
from deepunzip.gui.views.services import ISSUE_URL, PROJECT_URL
from deepunzip.modules.i18n import t


class Rail(QFrame):
    """The pages of the window (Tasks, for now), the two links, and the
    product name with the version."""

    def __init__(self, open_url: Callable[[str], bool]) -> None:
        super().__init__()
        self.setObjectName("rail")
        self.setFixedWidth(theme.RAIL_WIDTH)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, theme.MARGIN, 12, 16)
        layout.setSpacing(4)

        # Later changes add their pages here.
        self._pages = QButtonGroup(self)
        self.tasks = widgets.button(t("gui.nav.tasks"), "nav")
        self.tasks.setCheckable(True)
        self.tasks.setChecked(True)
        self._pages.addButton(self.tasks)
        layout.addWidget(self.tasks)
        layout.addStretch(1)

        self.project_link = self._link("gui.link.project", PROJECT_URL, open_url)
        self.issue_link = self._link("gui.link.issue", ISSUE_URL, open_url)
        layout.addWidget(self.project_link)
        layout.addWidget(self.issue_link)

        layout.addSpacing(8)
        version = t("version", product=t("product"), version=deepunzip.__version__)
        self.version = widgets.label(version, "small")
        self.version.setContentsMargins(12, 0, 0, 0)
        layout.addWidget(self.version)

    @staticmethod
    def _link(key: str, url: str, open_url: Callable[[str], bool]) -> QPushButton:
        link = widgets.button(t(key), "link", t("gui.link.tip", url=url))
        link.clicked.connect(lambda: open_url(url))
        return link
