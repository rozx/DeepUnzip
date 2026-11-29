"""Pages of the main window: Tasks, and the pages later changes register.

Each page is added with `MainWindow.add_page`; its place in the rail comes
from its order, not from when it was added. Skipped without PySide6.
"""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtWidgets import QLabel  # noqa: E402

from deepunzip.gui.controller import Controller  # noqa: E402
from deepunzip.gui.views import rail as rail_module  # noqa: E402
from deepunzip.gui.views.main_window import MainWindow  # noqa: E402
from qt_support import Recorder, application, process_events  # noqa: E402


@pytest.fixture
def window():
    application()
    opened = MainWindow(Controller(), Recorder().services())
    opened.show()
    process_events()
    yield opened
    opened.close()
    opened.deleteLater()
    process_events()


def _titles(window):
    return [button.text() for button in window.rail.page_buttons()]


def test_window_starts_on_the_tasks_page(window):
    assert window.pages.currentWidget() is window.tasks
    assert window.rail.tasks.isChecked()
    assert _titles(window)[0] == "Tasks"


def test_pages_are_shown_in_their_order_whatever_the_order_of_adding(window):
    window.add_page("Test settings", QLabel("s"), rail_module.ORDER_SETTINGS)
    window.add_page("Test passwords", QLabel("p"), rail_module.ORDER_PASSWORDS)
    window.add_page("Test rules", QLabel("r"), rail_module.ORDER_RULES)

    # Whatever pages the window has of its own, these three stand in order.
    added = [title for title in _titles(window) if title.startswith("Test ")]
    assert added == ["Test passwords", "Test rules", "Test settings"]
    assert window.rail.tasks is window.rail.page_buttons()[0]


def test_pressing_a_page_button_shows_its_page_and_tasks_brings_tasks_back(window):
    page = QLabel("rules")
    button = window.add_page("Rules", page, rail_module.ORDER_RULES)

    button.click()
    process_events()
    assert window.pages.currentWidget() is page
    assert button.isChecked() and not window.rail.tasks.isChecked()

    window.rail.tasks.click()
    process_events()
    assert window.pages.currentWidget() is window.tasks
    assert window.rail.tasks.isChecked() and not button.isChecked()


def test_show_page_switches_from_code_and_checks_its_button(window):
    page = QLabel("passwords")
    button = window.add_page("Passwords", page, rail_module.ORDER_PASSWORDS)

    window.show_page(page)
    process_events()

    assert window.pages.currentWidget() is page
    assert button.isChecked()


def test_pages_stand_between_the_brand_and_the_links(window):
    window.add_page("Settings", QLabel("s"), rail_module.ORDER_SETTINGS)
    layout = window.rail.layout()
    order = [layout.itemAt(index).widget() for index in range(layout.count())]
    pages = window.rail.page_buttons()

    # The brand (logo, product, version) is a row above the pages.
    assert layout.itemAt(0).layout() is not None
    assert order.index(pages[0]) > 0
    assert order.index(pages[-1]) < order.index(window.rail.project_link)
    assert order.index(window.rail.project_link) < order.index(window.rail.issue_link)
