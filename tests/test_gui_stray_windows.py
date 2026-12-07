"""A view that is rebuilt never opens a window of its own, and a list of
lines changes row by row.

A widget added to the layout of a parent that is on screen is not shown at
once: Qt queues the show. A view that was rebuilt again before the event
loop ran (a burst of updates from the worker: a cancel, the end of a run)
took such widgets from their parent, and the queued show then opened each of
them as a window: dozens of small windows, and a window that stopped
answering while the system made and removed them.
"""

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QCoreApplication  # noqa: E402
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget  # noqa: E402

from deepunzip.gui import view_model as vm  # noqa: E402
from deepunzip.gui.views import widgets  # noqa: E402
from deepunzip.gui.views.queue_list import QueueList  # noqa: E402
from deepunzip.gui.views.rules_page import RuleList  # noqa: E402

from qt_support import application, process_events  # noqa: E402


@pytest.fixture
def holder():
    """A window that is shown (offscreen), with an empty column."""
    application()
    window = QWidget()
    QVBoxLayout(window)
    window.show()
    process_events()
    yield window
    window.close()
    window.deleteLater()
    process_events()


def _windows():
    return [w for w in QApplication.topLevelWidgets() if w.isVisible()]


def _opened_since(before):
    """The windows that the queued events open. Deferred deletions are not
    delivered first: a widget that is thrown away must not flash up before
    it is deleted either."""
    QCoreApplication.processEvents()
    opened = [window for window in _windows() if window not in before]
    process_events()
    return opened


def test_widgets_cleared_before_their_show_ran_open_no_window(holder):
    column = holder.layout()
    before = _windows()

    column.addWidget(widgets.label("one"))
    column.addWidget(widgets.ElidedLabel("two"))
    widgets.clear(column)  # in the same turn: their show is still queued

    assert _opened_since(before) == []
    assert column.count() == 0


def test_lines_changed_twice_in_one_turn_open_no_window(holder):
    lines = widgets.Lines()
    holder.layout().addWidget(lines)
    process_events()
    before = _windows()

    lines.set_lines([("a.7z", ""), ("b.7z", ""), ("c.7z", "")])
    lines.set_lines([("only", "")])

    assert _opened_since(before) == []
    assert lines.texts() == ["only"]


def test_a_card_removed_in_the_turn_it_was_added_opens_no_window(holder, tmp_path):
    queue = QueueList()
    holder.layout().addWidget(queue)
    process_events()
    before = _windows()
    entry = vm.QueueEntry(id=1, root=str(tmp_path), paths=[str(tmp_path)])

    queue.refresh([entry], 1)
    queue.refresh([], None)

    assert _opened_since(before) == []
    assert queue.cards() == []


def test_a_rule_card_removed_in_the_turn_it_was_added_opens_no_window(holder):
    rules = RuleList()
    holder.layout().addWidget(rules)
    process_events()
    before = _windows()

    rules._rebuild([1, 2])
    rules._rebuild([])

    assert _opened_since(before) == []
    assert rules.cards() == []


def _rows(lines):
    column = lines.layout()
    return [column.itemAt(index).widget() for index in range(column.count())]


@pytest.mark.parametrize("mono", [True, False])
def test_lines_keep_their_rows_when_a_line_is_added(holder, mono):
    lines = widgets.Lines(mono=mono)
    holder.layout().addWidget(lines)

    lines.set_lines([("first", ""), ("second", "warning")])
    first, second = _rows(lines)
    lines.set_lines([("first", ""), ("second", "warning"), ("third", "")])

    rows = _rows(lines)
    assert rows[:2] == [first, second]  # not built again
    assert len(rows) == 3
    assert lines.texts() == ["first", "second", "third"]


@pytest.mark.parametrize("mono", [True, False])
def test_lines_show_a_changed_line_in_its_row(holder, mono):
    lines = widgets.Lines(mono=mono)
    holder.layout().addWidget(lines)
    lines.set_lines([("a\\old", ""), ("gone", "")])
    row, _gone = _rows(lines)

    lines.set_lines([("b\\new", "warning")])

    assert _rows(lines) == [row]
    shown = row.full_text() if mono else row.text()
    assert shown == ("b\\new" if mono else widgets.breakable("b\\new"))
    assert row.property("tone") == "warning"
    process_events()
    assert lines.texts() == ["b\\new"]


def test_lines_cleared_and_filled_again(holder):
    lines = widgets.Lines()
    holder.layout().addWidget(lines)
    lines.set_lines([("a", ""), ("b", "")])

    lines.set_lines([])
    assert _rows(lines) == [] and lines.texts() == []

    lines.set_lines([("c", "secondary")])
    (row,) = _rows(lines)
    assert row.full_text() == "c" and row.property("tone") == "secondary"
