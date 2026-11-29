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


# Where a page stands in the rail. A page is added with its order, so the
# rail looks the same whatever the order in which the pages are added.
ORDER_TASKS = 0
ORDER_PASSWORDS = 10
ORDER_RULES = 20
ORDER_SETTINGS = 30


class Rail(QFrame):
    """The pages of the window, the two links, and the product name with the
    version."""

    def __init__(self, open_url: Callable[[str], bool]) -> None:
        super().__init__()
        self.setObjectName("rail")
        self.setFixedWidth(theme.RAIL_WIDTH)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, theme.MARGIN, 12, 16)
        layout.setSpacing(4)

        # The page buttons come first in the layout, sorted by their order.
        self._pages = QButtonGroup(self)
        self._page_buttons: list[tuple[int, QPushButton]] = []
        layout.addStretch(1)
        self.tasks = self.add_page(t("gui.nav.tasks"), ORDER_TASKS)
        self.tasks.setChecked(True)

        self.project_link = self._link("gui.link.project", PROJECT_URL, open_url)
        self.issue_link = self._link("gui.link.issue", ISSUE_URL, open_url)
        layout.addWidget(self.project_link)
        layout.addWidget(self.issue_link)

        layout.addSpacing(8)
        version = t("version", product=t("product"), version=deepunzip.__version__)
        self.version = widgets.label(version, "small")
        self.version.setContentsMargins(12, 0, 0, 0)
        layout.addWidget(self.version)

    def add_page(self, title: str, order: int) -> QPushButton:
        """Add the button of a page at the place its `order` gives it; pages
        of equal order stand in the order they were added."""
        button = widgets.button(title, "nav")
        button.setCheckable(True)
        self._pages.addButton(button)
        index = sum(1 for existing, _button in self._page_buttons if existing <= order)
        self._page_buttons.insert(index, (order, button))
        layout = self.layout()
        assert isinstance(layout, QVBoxLayout)
        layout.insertWidget(index, button)
        return button

    def page_buttons(self) -> list[QPushButton]:
        """The page buttons, from top to bottom."""
        return [button for _order, button in self._page_buttons]

    @staticmethod
    def _link(key: str, url: str, open_url: Callable[[str], bool]) -> QPushButton:
        link = widgets.button(t(key), "link", t("gui.link.tip", url=url))
        link.clicked.connect(lambda: open_url(url))
        return link
