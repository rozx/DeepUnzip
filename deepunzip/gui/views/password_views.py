"""
The password book views: the folder passwords of the selected entry, and
the Global passwords page.
密码本视图：所选条目的文件夹密码，以及「全局密码」页面。

Both render what `password_books.BookEditors` gives them and pass on what
is typed and pressed. Passwords are shown and typed as plain text, on
purpose (openspec/changes/archive/2026-11-29-add-gui-password-books/design.md,
D2). What these
views keep for themselves is what was typed and not yet added: the text
stays in the field when the editors did not take it, to try again, and the
folder tab drops it when another entry, or another book, is shown.
"""

from typing import Callable, Optional, Sequence

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from deepunzip.gui import theme
from deepunzip.gui.password_books import (
    ROW_PAGE,
    BookEditors,
    FolderBookView,
    GlobalBookView,
    PasswordRow,
    page_of,
)
from deepunzip.gui.views import widgets
from deepunzip.modules.i18n import t


class PasswordRowView(QFrame):
    """One password: its number, the password as text, and what can be done
    with it. A row whose removal waits for the confirmation asks below."""

    remove = Signal(str)
    move_to_global = Signal(str)
    confirm = Signal()
    keep = Signal()

    def __init__(self, row: PasswordRow, movable: bool, confirm_text: str) -> None:
        super().__init__()
        self.setProperty("role", "plain")
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(4)
        line = QHBoxLayout()
        line.setSpacing(theme.SPACING)
        self.number = widgets.label(row.number_text, "number")
        self.number.setMinimumWidth(theme.NUMBER_WIDTH)
        line.addWidget(self.number)
        self.password = widgets.ElidedLabel(row.password, role="path")
        line.addWidget(self.password, 1)
        self.note = widgets.label(row.note, "small")
        self.note.setVisible(bool(row.note))
        line.addWidget(self.note)
        self.move_button: Optional[QPushButton] = None
        if movable:
            self.move_button = widgets.button(
                t("gui.books.move"), tip=t("gui.books.move.tip")
            )
            self.move_button.clicked.connect(
                lambda: self.move_to_global.emit(row.password)
            )
            line.addWidget(self.move_button)
        self.remove_button = widgets.button(t("gui.books.remove"))
        self.remove_button.clicked.connect(lambda: self.remove.emit(row.password))
        self.remove_button.setEnabled(not row.confirming)
        line.addWidget(self.remove_button)
        column.addLayout(line)

        self.question: Optional[QLabel] = None
        self.confirm_button: Optional[QPushButton] = None
        self.keep_button: Optional[QPushButton] = None
        if row.confirming:
            asking = QHBoxLayout()
            asking.setSpacing(8)
            asking.setContentsMargins(theme.NUMBER_WIDTH + theme.SPACING, 0, 0, 4)
            self.question = widgets.label(confirm_text, tone="warning", wrap=True)
            asking.addWidget(self.question, 1)
            self.confirm_button = widgets.button(t("gui.books.remove"))
            self.confirm_button.clicked.connect(self.confirm)
            asking.addWidget(self.confirm_button)
            self.keep_button = widgets.button(t("gui.books.confirm.keep"), "primary")
            self.keep_button.clicked.connect(self.keep)
            asking.addWidget(self.keep_button)
            column.addLayout(asking)


class BookPanel(QFrame):
    """What both editors have: the field that adds a password, what the last
    edit did, and the rows of the book."""

    # The text of the field, as typed.
    add = Signal(str)
    remove = Signal(str)
    move_to_global = Signal(str)
    confirm = Signal()
    keep = Signal()

    def __init__(self, movable: bool) -> None:
        super().__init__()
        self.setProperty("role", "plain")
        self._movable = movable
        self._shown: Optional[tuple[tuple[PasswordRow, ...], str, int]] = None
        self._rows: list[PasswordRowView] = []
        # How many rows are shown: a long book is shown a page at a time.
        self._limit = ROW_PAGE
        column = QVBoxLayout(self)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(theme.SPACING)

        add_card, adding = widgets.card()
        row = QHBoxLayout()
        row.setSpacing(8)
        # Shown as typed, never masked (design D2).
        self.field = QLineEdit()
        self.field.setEchoMode(QLineEdit.EchoMode.Normal)
        self.field.setPlaceholderText(t("gui.books.add.placeholder"))
        row.addWidget(self.field, 1)
        self.add_button = widgets.button(t("gui.books.add"), "primary")
        row.addWidget(self.add_button)
        adding.addLayout(row)
        self.error = widgets.label(tone="warning", wrap=True)
        adding.addWidget(self.error)
        self.notice = widgets.label(role="secondary", wrap=True)
        adding.addWidget(self.notice)
        adding.addWidget(widgets.label(t("gui.books.note"), "small", wrap=True))
        column.addWidget(add_card)

        column.addWidget(widgets.section(t("gui.books.section")))
        self.list_card, self._list = widgets.card(4)
        column.addWidget(self.list_card)
        self.more_button = widgets.button("")
        self.more_button.setVisible(False)
        self.more_button.clicked.connect(self._show_more)
        column.addWidget(self.more_button)
        self.empty = widgets.label(role="secondary", wrap=True)
        column.addWidget(self.empty)

        self.add_button.clicked.connect(self._add)
        self.field.returnPressed.connect(self._add)

    def _add(self) -> None:
        self.add.emit(str(self.field.text()))

    def _show_more(self) -> None:
        self._limit += ROW_PAGE
        if self._shown is not None:
            rows, confirm_text, _limit = self._shown
            self._show_rows(rows, confirm_text)

    def first_page(self) -> None:
        """Another book is shown: start again at its first page."""
        self._limit = ROW_PAGE

    def clear_field(self) -> None:
        """The editors took what was typed."""
        self.field.clear()

    def rows(self) -> list[PasswordRowView]:
        return list(self._rows)

    def show_book(
        self,
        rows: Sequence[PasswordRow],
        empty_text: str,
        error: str,
        notice: str,
        confirm_text: str = "",
    ) -> None:
        for label, text in ((self.error, error), (self.notice, notice)):
            label.setText(widgets.breakable(text))
            label.setVisible(bool(text))
        self.empty.setText(widgets.breakable(empty_text))
        self.empty.setVisible(bool(empty_text))
        self.list_card.setVisible(bool(rows))
        self._show_rows(tuple(rows), confirm_text)

    def _show_rows(self, rows: tuple[PasswordRow, ...], confirm_text: str) -> None:
        wanted = (rows, confirm_text, self._limit)
        if wanted == self._shown:
            return
        self._shown = wanted
        page, more = page_of(rows, self._limit)
        self.more_button.setText(more)
        self.more_button.setVisible(bool(more))
        widgets.clear(self._list)
        self._rows = []
        for row in page:
            view = PasswordRowView(row, self._movable, confirm_text)
            view.remove.connect(self.remove)
            view.move_to_global.connect(self.move_to_global)
            view.confirm.connect(self.confirm)
            view.keep.connect(self.keep)
            self._list.addWidget(view)
            self._rows.append(view)


def _column(page: QFrame) -> QVBoxLayout:
    """A scrolling column that fills `page`."""
    content = QWidget()
    column = QVBoxLayout(content)
    column.setContentsMargins(theme.MARGIN, 20, theme.MARGIN, theme.MARGIN)
    column.setSpacing(theme.SPACING)
    outer = QVBoxLayout(page)
    outer.setContentsMargins(0, 0, 0, 0)
    outer.addWidget(widgets.scroll(content))
    return column


class FolderPasswordsTab(QFrame):
    """The folder book of the selected entry's root."""

    # The count for the tab; "" when the root has no book of its own.
    badge_changed = Signal(str)

    def __init__(self) -> None:
        super().__init__()
        self.setProperty("role", "plain")
        self._editors: Optional[BookEditors] = None
        self._open_global: Callable[[], None] = lambda: None
        self._entry_id: Optional[int] = None
        self._shown: Optional[FolderBookView] = None
        column = _column(self)

        # The entry finished before the list changed.
        self.stale = widgets.frame("", "notice")
        stale = QVBoxLayout(self.stale)
        stale.setContentsMargins(14, 10, 14, 10)
        self.stale_text = widgets.label(wrap=True)
        stale.addWidget(self.stale_text)
        column.addWidget(self.stale)

        file_card, file = widgets.card()
        file.addWidget(widgets.section(t("gui.books.folder.file")))
        self.path = widgets.ElidedLabel(role="path")
        file.addWidget(self.path)
        self.program_folder = widgets.label(wrap=True)
        file.addWidget(self.program_folder)
        about = QHBoxLayout()
        about.setSpacing(theme.SPACING)
        self.global_text = widgets.label(role="secondary", wrap=True)
        about.addWidget(self.global_text, 1)
        self.global_link = widgets.button(t("gui.books.open_global"))
        self.global_link.clicked.connect(lambda: self._open_global())
        about.addWidget(self.global_link)
        file.addLayout(about)
        column.addWidget(file_card)

        self.book = BookPanel(movable=True)
        column.addWidget(self.book)
        column.addStretch(1)

        self.book.add.connect(self._add)
        self.book.remove.connect(self._remove)
        self.book.move_to_global.connect(self._move)
        self._render()

    def bind(self, editors: BookEditors, open_global: Callable[[], None]) -> None:
        """Give the tab its editors, and what its link to the global
        passwords page does."""
        self._editors = editors
        self._open_global = open_global
        editors.subscribe(self._render)
        self._render()

    def is_bound(self) -> bool:
        return self._editors is not None

    def show_entry(self, entry_id: Optional[int]) -> None:
        if entry_id != self._entry_id:
            # What was typed was meant for the entry shown until now.
            self.book.clear_field()
        self._entry_id = entry_id
        self._render()

    # ---------- what the user does ----------

    def _add(self, text: str) -> None:
        if self._editors is None or self._entry_id is None:
            return
        if self._editors.add_folder_password(self._entry_id, text):
            self.book.clear_field()

    def _remove(self, password: str) -> None:
        if self._editors is not None and self._entry_id is not None:
            self._editors.remove_folder_password(self._entry_id, password)

    def _move(self, password: str) -> None:
        if self._editors is not None and self._entry_id is not None:
            self._editors.move_to_global(self._entry_id, password)

    # ---------- rendering ----------

    def _render(self) -> None:
        view: Optional[FolderBookView] = None
        if self._editors is not None and self._entry_id is not None:
            view = self._editors.folder_view(self._entry_id)
        if view == self._shown:
            return
        if view is None or self._shown is None or view.path != self._shown.path:
            # What was typed was meant for the book shown until now: the same
            # entry may stand for an enclosing folder after a regrouping.
            self.book.clear_field()
            self.book.first_page()
        self._shown = view
        self.badge_changed.emit(view.badge if view is not None else "")
        if view is None:
            return
        self.stale_text.setText(widgets.breakable(view.stale_text))
        self.stale.setVisible(bool(view.stale_text))
        self.path.set_full_text(view.path)
        self.program_folder.setText(widgets.breakable(view.program_folder_text))
        self.program_folder.setVisible(view.is_global)
        self.global_text.setText(view.global_text)
        self.book.setVisible(not view.is_global)
        self.book.show_book(view.rows, view.empty_text, view.error, view.notice)


class GlobalPasswordsPage(QFrame):
    """The page of the global book."""

    def __init__(self, editors: BookEditors) -> None:
        super().__init__()
        self.setObjectName("page")
        self._editors = editors
        self._shown: Optional[GlobalBookView] = None
        column = _column(self)

        self.title = widgets.label(t("gui.nav.passwords"), "title")
        column.addWidget(self.title)
        self.intro = widgets.label(role="secondary", wrap=True)
        column.addWidget(self.intro)

        file_card, file = widgets.card()
        file.addWidget(widgets.section(t("gui.books.global.file")))
        self.path = widgets.ElidedLabel(role="path")
        file.addWidget(self.path)
        column.addWidget(file_card)

        self.book = BookPanel(movable=False)
        column.addWidget(self.book)
        column.addStretch(1)

        self.book.add.connect(self._add)
        self.book.remove.connect(lambda password: editors.ask_remove_global(password))
        self.book.confirm.connect(lambda: editors.confirm_remove_global())
        self.book.keep.connect(lambda: editors.cancel_remove_global())
        editors.subscribe(self._render)
        self._render()

    def _add(self, text: str) -> None:
        if self._editors.add_global_password(text):
            self.book.clear_field()

    def _render(self) -> None:
        view = self._editors.global_view()
        if view == self._shown:
            return
        self._shown = view
        self.intro.setText(widgets.breakable(view.intro))
        self.path.set_full_text(view.path)
        self.book.show_book(
            view.rows, view.empty_text, view.error, view.notice, view.confirm_text
        )
