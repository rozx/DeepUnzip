"""The graphical toolkit must not lose references to True, False or None.

PySide6's Linux packages, run on Python 3.11, give back a reference they do
not hold: one to `True` for every signal emitted from Python, one to `None`
for every slot Qt calls and for every `property()` of a name that is not
set. Nothing fails at once. After some thousand calls the count of `True`
or `None` reaches zero and the interpreter stops with a fatal error
(`bool_dealloc` / `none_dealloc`), in the middle of a run or when the
program exits. From Python 3.12 on these objects are immortal and the same
packages are harmless. The project uses Python 3.13 throughout
(`pyproject.toml`, `deepunzip.gui.app`).

These tests count the references around a few hundred calls, so a toolkit
and Python that do not go together fail here, by name, on every platform
the graphical tests run on. Skipped without PySide6.
"""

import gc
import sys

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QObject, Signal  # noqa: E402
from PySide6.QtWidgets import QPushButton, QWidget  # noqa: E402

from qt_support import application  # noqa: E402

CALLS = 200
SINGLETONS = (True, False, None)
WHY = (
    "PySide6 loses a reference on every call with this Python: "
    "the graphical program needs Python 3.12 or later (the project uses 3.13)"
)


class _Emitter(QObject):
    flag = Signal(bool)


def _lost(work):
    """How many references to True, False and None `CALLS` calls lost."""
    gc.collect()
    before = [sys.getrefcount(value) for value in SINGLETONS]
    for number in range(CALLS):
        work(number)
    gc.collect()
    after = [sys.getrefcount(value) for value in SINGLETONS]
    return [max(0, start - end) for start, end in zip(before, after)]


def _assert_none_lost(lost):
    # A broken pair loses one per call; anything else loses next to none.
    assert all(count < CALLS // 2 for count in lost), (lost, WHY)


@pytest.fixture(autouse=True)
def _application():
    return application()


def test_emitting_a_signal_loses_no_reference():
    emitter = _Emitter()
    emitter.flag.connect(lambda value: None)

    _assert_none_lost(_lost(lambda number: emitter.flag.emit(number % 2 == 0)))


def test_slot_called_by_qt_loses_no_reference():
    button = QPushButton()
    button.setCheckable(True)
    button.toggled.connect(lambda checked: None)

    _assert_none_lost(_lost(lambda number: button.setChecked(number % 2 == 0)))


def test_reading_a_property_that_is_not_set_loses_no_reference():
    widget = QWidget()

    _assert_none_lost(_lost(lambda number: widget.property("not-set")))
