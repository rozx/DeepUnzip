"""
The navigation rail on the left: the logo and the product, the pages, and
the two links.
左侧的导航栏：标志和产品名、各个页面、两个链接。
"""

from typing import Callable, Optional

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

import deepunzip
from deepunzip.gui import theme
from deepunzip.gui.views import pixel_icons, widgets
from deepunzip.gui.views.services import ISSUE_URL, PROJECT_URL, app_icon_path
from deepunzip.modules.i18n import t

# Where a page stands in the rail. A page is added with its order, so the
# rail looks the same whatever the order in which the pages are added.
ORDER_TASKS = 0
ORDER_PASSWORDS = 10
ORDER_RULES = 20
ORDER_SETTINGS = 30

# The logo is 16 x 16 pixel art: three screen pixels for each of its pixels.
LOGO_SIZE = 48
# Pixmaps of the logo are made for high-density screens; on others Qt halves
# them exactly, which keeps the pixels sharp.
_LOGO_RATIO = 2
ICON_SIZE = 20


class Rail(QFrame):
    """The logo with the product and its version, the pages of the window,
    and the two links."""

    def __init__(self, open_url: Callable[[str], bool]) -> None:
        super().__init__()
        self.setObjectName("rail")
        self.setFixedWidth(theme.RAIL_WIDTH)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 18, 12, 16)
        layout.setSpacing(4)

        brand = QHBoxLayout()
        brand.setContentsMargins(6, 0, 0, 0)
        brand.setSpacing(10)
        self.logo = QLabel()
        self.logo.setFixedSize(LOGO_SIZE, LOGO_SIZE)
        logo = _logo()
        if logo is None:
            self.logo.hide()
        else:
            self.logo.setPixmap(logo)
        brand.addWidget(self.logo, 0, Qt.AlignmentFlag.AlignVCenter)
        names = QVBoxLayout()
        names.setContentsMargins(0, 0, 0, 0)
        names.setSpacing(0)
        self.product = widgets.label(t("product"), "brand")
        self.version = widgets.label(
            t("gui.rail.version", version=deepunzip.__version__), "railVersion"
        )
        names.addWidget(self.product)
        names.addWidget(self.version)
        brand.addLayout(names, 1)
        layout.addLayout(brand)
        layout.addSpacing(16)
        rule = QFrame()
        rule.setObjectName("railRule")
        rule.setFixedHeight(1)
        layout.addWidget(rule)
        layout.addSpacing(12)

        # The page buttons come here, sorted by their order.
        self._first_page = layout.count()
        self._pages = QButtonGroup(self)
        self._page_buttons: list[tuple[int, QPushButton]] = []
        layout.addStretch(1)
        self.tasks = self.add_page(t("gui.nav.tasks"), ORDER_TASKS, "tasks")
        self.tasks.setChecked(True)

        self.project_link = self._link(
            "gui.link.project", PROJECT_URL, "home", open_url
        )
        self.issue_link = self._link("gui.link.issue", ISSUE_URL, "report", open_url)
        layout.addWidget(self.project_link)
        layout.addWidget(self.issue_link)
        layout.addSpacing(6)
        self.author = widgets.label(
            t("gui.rail.author", author=deepunzip.__author__), "railAuthor"
        )
        layout.addWidget(self.author)

    def add_page(
        self, title: str, order: int, icon: Optional[str] = None
    ) -> QPushButton:
        """Add the button of a page at the place its `order` gives it; pages
        of equal order stand in the order they were added. `icon` names one
        of `pixel_icons.GRIDS`."""
        button = widgets.button(title, "nav")
        button.setCheckable(True)
        if icon is not None:
            button.setIcon(
                pixel_icons.icon(icon, theme.ACCENT_SECOND, theme.ON_ACCENT, ICON_SIZE)
            )
            button.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
        self._pages.addButton(button)
        index = sum(1 for existing, _button in self._page_buttons if existing <= order)
        self._page_buttons.insert(index, (order, button))
        layout = self.layout()
        assert isinstance(layout, QVBoxLayout)
        layout.insertWidget(self._first_page + index, button)
        return button

    def page_buttons(self) -> list[QPushButton]:
        """The page buttons, from top to bottom."""
        return [button for _order, button in self._page_buttons]

    @staticmethod
    def _link(
        key: str, url: str, icon: str, open_url: Callable[[str], bool]
    ) -> QPushButton:
        link = widgets.button(t(key), "link", t("gui.link.tip", url=url))
        link.setIcon(pixel_icons.icon(icon, theme.ACCENT, None, ICON_SIZE))
        link.setIconSize(QSize(ICON_SIZE, ICON_SIZE))
        link.clicked.connect(lambda: open_url(url))
        return link


def _logo() -> Optional[QPixmap]:
    """The program's logo at `LOGO_SIZE`, sharp; None without the file."""
    path = app_icon_path()
    if path is None:
        return None
    source = QPixmap(path)
    if source.isNull():
        return None
    return pixel_icons.sharp_scaled(source, LOGO_SIZE, _LOGO_RATIO)
