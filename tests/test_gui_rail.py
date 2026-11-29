"""The navigation rail: the logo and the product at the top, a pixel icon on
every page and link, and the icon of the open page drawn for the gold pill.
Skipped without PySide6."""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QSize  # noqa: E402
from PySide6.QtGui import QIcon  # noqa: E402
from PySide6.QtWidgets import QLabel  # noqa: E402

import deepunzip  # noqa: E402
from deepunzip.gui import theme  # noqa: E402
from deepunzip.gui.controller import Controller  # noqa: E402
from deepunzip.gui.views import pixel_icons  # noqa: E402
from deepunzip.gui.views import rail as rail_module  # noqa: E402
from deepunzip.gui.views import services as services_module  # noqa: E402
from deepunzip.gui.views.main_window import MainWindow  # noqa: E402
from deepunzip.gui.views.rules_page import add_rules_page  # noqa: E402
from deepunzip.gui.views.settings_page import add_settings_page  # noqa: E402
from deepunzip.gui.settings import SettingsController  # noqa: E402
from deepunzip.modules.i18n import t  # noqa: E402
from qt_support import Recorder, application, process_events  # noqa: E402


@pytest.fixture
def window():
    """The window as the program builds it: all four pages."""
    application()
    services = Recorder().services()
    opened = MainWindow(Controller(), services)
    add_rules_page(opened, services)
    add_settings_page(opened, SettingsController(env={}), services)
    opened.show()
    process_events()
    yield opened
    opened.close()
    opened.deleteLater()
    process_events()


def _layout_order(rail):
    """The widgets of the rail from top to bottom, nested layouts included."""

    def walk(layout):
        for index in range(layout.count()):
            item = layout.itemAt(index)
            if item.widget() is not None:
                yield item.widget()
            elif item.layout() is not None:
                yield from walk(item.layout())

    return list(walk(rail.layout()))


def _image(icon, state):
    return icon.pixmap(QSize(20, 20), QIcon.Mode.Normal, state).toImage()


def test_the_logo_and_the_product_stand_above_the_pages(window):
    rail = window.rail

    assert not rail.logo.pixmap().isNull()
    assert rail.product.text() == t("product")
    assert rail.version.text() == t("gui.rail.version", version=deepunzip.__version__)
    order = _layout_order(rail)
    first_page = rail.page_buttons()[0]
    assert order.index(rail.logo) < order.index(first_page)
    assert order.index(rail.product) < order.index(first_page)


def test_the_logo_is_drawn_at_its_size_without_blurring(window):
    pixmap = window.rail.logo.pixmap()
    ratio = pixmap.devicePixelRatio()

    assert pixmap.width() / ratio == rail_module.LOGO_SIZE
    # Pixel art: scaled by repeating pixels, so it has the logo's few colours
    # and none of the in-between ones smoothing would make.
    image = pixmap.toImage()
    colours = {
        image.pixel(x, y) for x in range(image.width()) for y in range(image.height())
    }
    assert len(colours) <= 12


def test_without_the_logo_file_the_rail_shows_no_logo(monkeypatch):
    application()
    monkeypatch.setattr(rail_module, "app_icon_path", lambda: None)

    rail = rail_module.Rail(lambda url: True)

    assert rail.logo.isHidden()
    assert rail.product.text() == t("product")


def test_every_page_and_link_has_an_icon(window):
    rail = window.rail
    buttons = [*rail.page_buttons(), rail.project_link, rail.issue_link]

    assert [button.text() for button in rail.page_buttons()] == [
        t("gui.nav.tasks"),
        t("gui.nav.passwords"),
        t("gui.nav.rules"),
        t("gui.nav.settings"),
    ]
    for button in buttons:
        assert not button.icon().isNull(), button.text()
    # Each page has an icon of its own.
    images = [_image(button.icon(), QIcon.State.Off) for button in rail.page_buttons()]
    assert len({image.bits().tobytes() for image in images}) == 4


def test_the_icon_of_the_open_page_is_drawn_for_the_gold_pill(window):
    button = window.rail.page_buttons()[0]
    icon = button.icon()

    assert _image(icon, QIcon.State.On) != _image(icon, QIcon.State.Off)


def test_a_page_added_without_an_icon_still_gets_its_button(window):
    button = window.add_page("Extra", QLabel("extra"), rail_module.ORDER_SETTINGS + 1)

    assert button.text() == "Extra"
    assert button.icon().isNull()


def test_the_pixel_icons_are_square_grids_of_one_size():
    sizes = set()
    for name, grid in pixel_icons.GRIDS.items():
        assert all(len(row) == len(grid) for row in grid), name
        assert set("".join(grid)) <= {".", "#"}, name
        assert "#" in "".join(grid), name
        sizes.add(len(grid))
    assert len(sizes) == 1
    assert {"tasks", "passwords", "rules", "settings", "github", "report"} <= set(
        pixel_icons.GRIDS
    )


def test_the_logo_path_is_the_one_the_package_carries():
    # The rail and the empty Tasks page draw the same picture.
    assert rail_module.app_icon_path is services_module.app_icon_path


def test_the_author_and_the_project_page_are_one_link_with_the_github_mark(window):
    """The footer: "Rozx" with the GitHub mark opens the repository; then
    the issue form. No separate author line."""
    rail = window.rail
    github = pixel_icons.icon("github", theme.ACCENT, None, rail_module.ICON_SIZE)

    assert rail.project_link.text() == deepunzip.__author__ == "Rozx"
    assert _image(rail.project_link.icon(), QIcon.State.Off) == _image(
        github, QIcon.State.Off
    )
    assert rail.project_link.accessibleName() == t("gui.link.project")
    assert services_module.PROJECT_URL in rail.project_link.toolTip()
    assert not hasattr(rail, "author")
    order = _layout_order(rail)
    footer = order[order.index(rail.page_buttons()[-1]) + 1 :]
    assert footer == [rail.project_link, rail.issue_link]
