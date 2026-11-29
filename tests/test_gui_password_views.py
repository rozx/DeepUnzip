"""The password book views on the offscreen platform: the Folder passwords
tab of the detail pane and the Global passwords page. Skipped without PySide6.

The views hold no decision (tests/test_gui_password_books.py has those), so
these tests only check that the window shows the editors' view model and
passes on what is typed and pressed. Nothing here depends on timing.
"""

import os
from pathlib import Path

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QLineEdit  # noqa: E402

import test_main  # noqa: E402
import test_password_scopes  # noqa: E402
from deepunzip.gui.bridge import QtThreads  # noqa: E402
from deepunzip.gui.controller import Controller  # noqa: E402
from deepunzip.gui.view_model import BatchState  # noqa: E402
from deepunzip.gui.views.detail import DetailPane  # noqa: E402
from deepunzip.gui.views.main_window import MainWindow  # noqa: E402
from deepunzip.modules import events as ev  # noqa: E402
from deepunzip.modules import i18n  # noqa: E402

from gui_support import make_root, states  # noqa: E402
from qt_support import (  # noqa: E402
    TIMEOUT,
    Recorder,
    application,
    process_events,
    process_until,
)

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py
locked = test_password_scopes.locked  # every <name>.7z needs a password


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def _click(widget):
    QTest.mouseClick(widget, Qt.MouseButton.LeftButton)
    process_events()


def _shown(book):
    """The rows of a book panel as (number, password)."""
    return [(row.number.text(), row.password.full_text()) for row in book.rows()]


class Opened:
    """A window whose engine calls run inside `start()`, or with `threads`
    on a worker thread as in the real program."""

    def __init__(self, threads=None):
        self.threads = threads
        self.controller = Controller(threads=threads)
        self.window = MainWindow(self.controller, Recorder().services())
        self.window.show()
        process_events()

    @property
    def tabs(self):
        return self.window.tasks.entry_tabs

    @property
    def folder(self):
        return self.tabs.passwords

    @property
    def page(self):
        return self.window.passwords

    def add(self, root):
        self.window.add_paths([str(root)])
        process_events()

    def idle(self):
        return self.controller.batch_view().state is BatchState.IDLE

    def open_folder_tab(self):
        _click(self.tabs.passwords_tab)

    def open_global_page(self):
        _click(self.window.rail.page_buttons()[1])


@pytest.fixture
def opened(program_dir):
    application()
    windows = []

    def open_window(threads=None):
        windows.append(Opened(threads))
        return windows[-1]

    yield open_window
    for ui in windows:
        if ui.threads is not None:
            if ui.controller.batch_view().state is not BatchState.IDLE:
                ui.controller.cancel()
                process_until(ui.idle)
            ui.threads.join(TIMEOUT)
        ui.window.close()
        ui.window.deleteLater()
    process_events()
    ev.set_sink(None)


def _deny_writes_to(monkeypatch, book):
    real_replace = os.replace

    def replace(src, dst):
        if Path(dst) == Path(book):
            raise PermissionError(13, "Permission denied", str(dst))
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", replace)


# ------------------------------
# The tabs of the detail pane
# ------------------------------


def test_selected_entry_has_the_state_page_and_a_folder_passwords_tab(
    opened, program_dir, tmp_path
):
    _write(program_dir / "passwords.txt", "".join(f"g{n}\n" for n in range(1, 13)))
    book = _write(tmp_path / "mods" / "passwords.txt", "mods-a\nmods-b\n")
    ui = opened()
    assert not ui.tabs.bar.isVisible()  # nothing is selected

    ui.add(book.parent)

    assert ui.tabs.bar.isVisible()
    assert ui.tabs.state_tab.title.text() == "Overview"
    assert ui.tabs.passwords_tab.title.text() == "Folder passwords"
    assert ui.tabs.passwords_tab.badge.text() == "2"
    assert ui.tabs.passwords_tab.badge.isVisible()
    # The page that was there before the tabs is the first one, unchanged.
    assert ui.tabs.state_tab.isChecked()
    assert ui.tabs.pages.currentWidget() is ui.tabs.state
    assert isinstance(ui.window.tasks.detail, DetailPane)
    assert ui.window.tasks.detail is ui.tabs.state
    assert ui.window.tasks.detail.currentWidget() is ui.window.tasks.detail.waiting

    ui.open_folder_tab()

    assert ui.tabs.pages.currentWidget() is ui.folder
    assert ui.tabs.passwords_tab.isChecked() and not ui.tabs.state_tab.isChecked()
    assert ui.folder.path.full_text() == str(book)
    assert _shown(ui.folder.book) == [("#13", "mods-a"), ("#14", "mods-b")]
    assert ui.folder.global_text.text() == (
        "12 global passwords are also tried on this folder, before these."
    )
    assert ui.folder.global_link.isVisible()
    assert not ui.folder.stale.isVisible() and not ui.folder.program_folder.isVisible()
    assert not ui.folder.book.error.isVisible()

    _click(ui.tabs.state_tab)
    assert ui.tabs.pages.currentWidget() is ui.tabs.state


def test_passwords_are_shown_and_typed_as_plain_text(opened, tmp_path):
    book = _write(tmp_path / "mods" / "passwords.txt", "<b>bold</b> & co\n")
    ui = opened()
    ui.add(book.parent)
    ui.open_folder_tab()
    (row,) = ui.folder.book.rows()

    assert row.password.full_text() == "<b>bold</b> & co"
    assert row.password.textFormat() == Qt.TextFormat.PlainText
    assert ui.folder.book.field.echoMode() == QLineEdit.EchoMode.Normal
    assert ui.page.book.field.echoMode() == QLineEdit.EchoMode.Normal


def test_folder_tab_stays_open_when_another_entry_is_selected(opened, tmp_path):
    a = _write(tmp_path / "a" / "passwords.txt", "only-a\n").parent
    b = _write(tmp_path / "b" / "passwords.txt", "b1\nb2\nb3\n").parent
    ui = opened()
    ui.add(a)
    ui.add(b)
    ui.window.tasks.select(ui.controller.entries[0].id)
    ui.open_folder_tab()
    assert _shown(ui.folder.book) == [("#1", "only-a")]

    _click(ui.window.tasks.queue.cards()[1])

    assert ui.tabs.pages.currentWidget() is ui.folder
    assert ui.folder.path.full_text() == str(b / "passwords.txt")
    assert [password for _number, password in _shown(ui.folder.book)] == [
        "b1",
        "b2",
        "b3",
    ]
    assert ui.tabs.passwords_tab.badge.text() == "3"


def test_empty_queue_shows_the_state_page_again(opened, tmp_path):
    mods = tmp_path / "mods"
    mods.mkdir()
    ui = opened()
    ui.add(mods)
    ui.open_folder_tab()

    ui.controller.remove(ui.controller.entries[0].id)
    process_events()

    assert not ui.tabs.bar.isVisible()
    assert ui.tabs.pages.currentWidget() is ui.tabs.state


# ------------------------------
# Editing the folder book
# ------------------------------


def test_typing_and_add_saves_at_once_and_shows_the_row(opened, tmp_path):
    mods = tmp_path / "mods"
    mods.mkdir()
    ui = opened()
    ui.add(mods)
    ui.open_folder_tab()
    book = ui.folder.book
    assert _shown(book) == [] and ui.tabs.passwords_tab.badge.text() == "0"
    assert book.empty.isVisible() and "passwords.txt" in book.empty.text()

    book.field.setText("mods-2024")
    _click(book.add_button)

    assert _read(mods / "passwords.txt") == "mods-2024\n"
    assert _shown(book) == [("#1", "mods-2024")]
    assert book.field.text() == ""
    assert not book.empty.isVisible()
    assert ui.tabs.passwords_tab.badge.text() == "1"

    book.field.setText("second")
    QTest.keyClick(book.field, Qt.Key.Key_Return)  # Enter adds as well
    process_events()

    assert _read(mods / "passwords.txt") == "mods-2024\nsecond\n"
    assert _shown(book) == [("#1", "mods-2024"), ("#2", "second")]


def test_remove_and_move_to_global_are_on_each_folder_row(
    opened, program_dir, tmp_path
):
    book = _write(tmp_path / "mods" / "passwords.txt", "f1\nf2\nf3\n")
    ui = opened()
    ui.add(book.parent)
    ui.open_folder_tab()

    _click(ui.folder.book.rows()[0].remove_button)

    assert _read(book) == "f2\nf3\n"
    assert _shown(ui.folder.book) == [("#1", "f2"), ("#2", "f3")]

    _click(ui.folder.book.rows()[0].move_button)

    assert _read(book) == "f3\n"
    assert _read(program_dir / "passwords.txt") == "f2\n"
    assert _shown(ui.folder.book) == [("#2", "f3")]
    assert _shown(ui.page.book) == [("#1", "f2")]
    assert ui.folder.global_text.text().startswith("1 global password is")


def test_failed_save_shows_the_error_and_keeps_what_was_typed(
    monkeypatch, opened, tmp_path
):
    book = _write(tmp_path / "mods" / "passwords.txt", "f1\n")
    ui = opened()
    ui.add(book.parent)
    ui.open_folder_tab()
    _deny_writes_to(monkeypatch, book)
    panel = ui.folder.book

    panel.field.setText("new")
    _click(panel.add_button)

    assert panel.error.isVisible()
    assert str(book) in panel.error.text().replace(chr(0x200B), "")
    assert _shown(panel) == [("#1", "f1")]
    assert panel.field.text() == "new"  # to try again
    assert _read(book) == "f1\n"


def test_what_is_typed_survives_a_redraw(opened, fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    b = make_root(fake_7z, tmp_path, "b")
    ui = opened()
    ui.add(a)
    ui.open_folder_tab()
    ui.folder.book.field.setText("half-typ")
    ui.page.book.field.setText("also half")

    ui.controller.add_paths([str(b)])  # the queue changes: everything redraws
    ui.window.book_editors.add_global_password("from elsewhere")
    process_events()

    assert ui.folder.book.field.text() == "half-typ"
    assert ui.page.book.field.text() == "also half"


def test_what_was_typed_for_one_entry_is_not_carried_to_another(opened, tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    ui = opened()
    ui.add(a)
    ui.add(b)
    ui.open_folder_tab()
    ui.folder.book.field.setText("meant for b")

    _click(ui.window.tasks.queue.cards()[0])

    # Add would now put it in a's book.
    assert ui.folder.path.full_text() == str(a / "passwords.txt")
    assert ui.folder.book.field.text() == ""


def test_what_was_typed_is_dropped_when_the_entry_takes_an_enclosing_folder(
    opened, tmp_path
):
    parent = tmp_path / "parent"
    child = parent / "child"
    child.mkdir(parents=True)
    ui = opened()
    ui.add(child)
    ui.open_folder_tab()
    entry_id = ui.controller.entries[0].id
    ui.folder.book.field.setText("meant for child")

    ui.add(parent)  # the same entry now stands for the enclosing folder

    assert [entry.id for entry in ui.controller.entries] == [entry_id]
    # Add would now put it in the parent's book.
    assert ui.folder.path.full_text() == str(parent / "passwords.txt")
    assert ui.folder.book.field.text() == ""


def test_password_that_is_also_global_says_so_on_its_row(opened, program_dir, tmp_path):
    _write(program_dir / "passwords.txt", "g1\n")
    book = _write(tmp_path / "mods" / "passwords.txt", "g1\nf1\n")
    ui = opened()
    ui.add(book.parent)
    ui.open_folder_tab()
    both, own = ui.folder.book.rows()

    assert (both.number.text(), both.note.text()) == ("#1", "also in the global book")
    assert both.note.isVisible() and not own.note.isVisible()


def test_program_folder_as_a_root_leads_to_the_global_page(opened, program_dir):
    _write(program_dir / "passwords.txt", "g1\n")
    ui = opened()
    ui.add(program_dir)
    ui.open_folder_tab()

    assert ui.folder.program_folder.isVisible()
    assert "global book" in ui.folder.program_folder.text()
    assert not ui.folder.book.isVisible()  # no second editor
    assert not ui.tabs.passwords_tab.badge.isVisible()
    assert ui.folder.path.full_text() == str(program_dir / "passwords.txt")

    _click(ui.folder.global_link)

    assert ui.window.pages.currentWidget() is ui.page
    assert ui.window.rail.page_buttons()[1].isChecked()


def test_link_of_the_folder_tab_opens_the_global_page(opened, tmp_path):
    mods = tmp_path / "mods"
    mods.mkdir()
    ui = opened()
    ui.add(mods)
    ui.open_folder_tab()

    _click(ui.folder.global_link)

    assert ui.window.pages.currentWidget() is ui.page
    assert not ui.window.rail.tasks.isChecked()


def test_finished_entry_says_when_the_numbers_may_no_longer_match(
    opened, fake_7z, tmp_path
):
    mods = make_root(fake_7z, tmp_path, "mods")
    _write(mods / "passwords.txt", "f1\n")
    ui = opened()
    ui.add(mods)
    ui.controller.start()
    process_events()
    ui.open_folder_tab()
    assert ui.window.tasks.detail.currentWidget() is ui.window.tasks.detail.finished
    assert not ui.folder.stale.isVisible()

    ui.open_global_page()
    ui.page.book.field.setText("g1")
    _click(ui.page.book.add_button)
    _click(ui.window.rail.tasks)

    assert ui.folder.stale.isVisible()
    assert "may no longer match" in ui.folder.stale_text.text()
    assert _shown(ui.folder.book) == [("#2", "f1")]


def test_password_added_in_the_tab_while_the_dialog_is_open_is_used_after_a_skip(
    opened, locked, tmp_path
):
    mods = tmp_path / "mods"
    mods.mkdir()
    (mods / "pack.7z").write_bytes(b"encrypted fixture")
    locked["needs"]["pack.7z"] = "late"
    ui = opened(QtThreads())  # the engine runs on its worker thread
    ui.add(mods)
    _click(ui.window.tasks.top.start_button)
    process_until(lambda: ui.window.question() is not None)
    dialog = ui.window.question()

    # The dialog does not block the window: the tab is used behind it.
    ui.open_folder_tab()
    ui.folder.book.field.setText("late")
    _click(ui.folder.book.add_button)
    assert _read(mods / "passwords.txt") == "late\n"
    assert _shown(ui.folder.book) == [("#1", "late")]
    _click(dialog.skip_button)
    process_until(ui.idle)
    assert ui.threads.join(TIMEOUT) is True

    assert states(ui.controller) == [("mods", "done")]
    assert locked["tried"]["pack.7z"] == ["", "", "late"]
    assert ui.window.question() is None


# ------------------------------
# The global passwords page
# ------------------------------


def test_window_has_the_global_passwords_page_right_after_tasks(opened):
    ui = opened()
    first, second = ui.window.rail.page_buttons()[:2]

    assert (first.text(), second.text()) == ("Tasks", "Global passwords")
    assert ui.window.pages.currentWidget() is ui.window.tasks

    _click(second)

    assert ui.window.pages.currentWidget() is ui.page
    assert second.isChecked() and not first.isChecked()


def test_global_page_shows_the_book_and_what_it_is_for(opened, program_dir):
    book = _write(program_dir / "passwords.txt", "# shared\ng1\ng2\n")
    ui = opened()
    ui.open_global_page()

    assert ui.page.title.text() == "Global passwords"
    assert ui.page.path.full_text() == str(book)
    intro = ui.page.intro.text().replace(chr(0x200B), "")
    assert "tried on every folder, before the folder's own passwords" in intro
    assert "Folder passwords tab" in intro
    assert _shown(ui.page.book) == [("#1", "g1"), ("#2", "g2")]
    assert not ui.page.book.empty.isVisible()
    # A global row has nothing to move.
    assert all(row.move_button is None for row in ui.page.book.rows())


def test_adding_on_the_global_page_appends_to_the_book(opened, program_dir):
    book = _write(program_dir / "passwords.txt", "g1\n")
    ui = opened()
    ui.open_global_page()

    ui.page.book.field.setText("shared-2024")
    _click(ui.page.book.add_button)

    assert _read(book) == "g1\nshared-2024\n"
    assert _shown(ui.page.book) == [("#1", "g1"), ("#2", "shared-2024")]
    assert ui.page.book.field.text() == ""

    ui.page.book.field.setText("g1")
    _click(ui.page.book.add_button)

    assert ui.page.book.notice.isVisible()
    assert ui.page.book.notice.text() == "This password is already in the book."
    assert _read(book) == "g1\nshared-2024\n"


def test_removing_on_the_global_page_asks_on_the_row_first(opened, program_dir):
    book = _write(program_dir / "passwords.txt", "# shared\ng1\ng2\n")
    ui = opened()
    ui.open_global_page()
    first, second = ui.page.book.rows()
    assert first.question is None and second.question is None

    _click(second.remove_button)

    first, second = ui.page.book.rows()
    assert first.question is None
    assert second.question.isVisible() and "Other folders" in second.question.text()
    assert _read(book) == "# shared\ng1\ng2\n"  # nothing is removed yet

    _click(second.keep_button)

    assert all(row.question is None for row in ui.page.book.rows())
    assert _read(book) == "# shared\ng1\ng2\n"

    _click(ui.page.book.rows()[1].remove_button)
    _click(ui.page.book.rows()[1].confirm_button)

    assert _read(book) == "# shared\ng1\n"
    assert _shown(ui.page.book) == [("#1", "g1")]


def test_a_long_global_book_is_shown_a_page_at_a_time(opened, program_dir):
    from deepunzip.gui.password_books import ROW_PAGE

    count = ROW_PAGE + 3
    _write(program_dir / "passwords.txt", "".join(f"g{n}\n" for n in range(count)))
    ui = opened()
    ui.open_global_page()

    assert len(ui.page.book.rows()) == ROW_PAGE
    assert ui.page.book.more_button.isVisible()

    _click(ui.page.book.more_button)

    assert len(ui.page.book.rows()) == count
    assert not ui.page.book.more_button.isVisible()


def test_empty_global_book_says_so(opened, program_dir):
    ui = opened()
    ui.open_global_page()

    assert ui.page.book.empty.isVisible()
    assert ui.page.book.empty.text() == "The global book holds no password."
    assert ui.page.path.full_text() == str(program_dir / "passwords.txt")


def test_failed_save_on_the_global_page_shows_the_error(
    monkeypatch, opened, program_dir
):
    book = _write(program_dir / "passwords.txt", "g1\n")
    ui = opened()
    ui.open_global_page()
    _deny_writes_to(monkeypatch, book)

    ui.page.book.field.setText("new")
    _click(ui.page.book.add_button)

    assert ui.page.book.error.isVisible()
    assert "Could not save passwords" in ui.page.book.error.text()
    assert _shown(ui.page.book) == [("#1", "g1")]


# ------------------------------
# Language
# ------------------------------


def test_every_label_of_the_editors_is_in_the_language_of_the_run(
    opened, program_dir, tmp_path
):
    i18n.set_language("zh")
    _write(program_dir / "passwords.txt", "g1\n")
    book = _write(tmp_path / "mods" / "passwords.txt", "f1\n")
    ui = opened()
    ui.add(book.parent)
    ui.open_folder_tab()

    assert ui.window.rail.page_buttons()[1].text() == "全局密码"
    assert ui.tabs.state_tab.title.text() == "概览"
    assert ui.tabs.passwords_tab.title.text() == "文件夹密码"
    assert ui.folder.book.add_button.text() == "添加"
    (row,) = ui.folder.book.rows()
    assert (row.move_button.text(), row.remove_button.text()) == ("移到全局", "移除")
    assert ui.folder.global_link.text() == "打开全局密码"
    assert ui.page.title.text() == "全局密码"
