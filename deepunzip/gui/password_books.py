"""
The password book editors of the graphical program: every decision, no toolkit.
图形界面的密码本编辑器：所有决定都在这里，不依赖图形工具包。

Two editors on the one password store of the window (`Controller.books`,
the store every engine call gets): the folder book of a queue entry's root,
and the global book. `BookEditors` builds what the two views show
(`FolderBookView`, `GlobalBookView`) and does what the user asks for. Each
edit is saved at once; a save that fails is undone here, so the lists stay
what is on disk, and the view model carries the error.

Because the engine holds the same book objects, a password added here while
an entry runs is tried on what that run opens or retries afterwards.
Interface thread only. See
openspec/changes/archive/2026-11-29-add-gui-password-books/design.md.
"""

import os
from dataclasses import dataclass
from typing import Callable, Optional

from deepunzip.classes.PasswordBook import BookBusyError, BookFile, PasswordBook
from deepunzip.gui import view_model as vm
from deepunzip.gui.controller import Controller
from deepunzip.modules.i18n import t

# How long an edit waits for another program's save of the same book. The
# editors run on the interface thread: a busy book fails at once and says so.
EDIT_LOCK_TIMEOUT = 0.5


@dataclass(frozen=True)
class PasswordRow:
    """One password of a book, as text, with the number it has now."""

    password: str
    # Its place in the list of the root (folder view) or of the global book.
    number: int
    number_text: str
    # Folder rows: the password is in the global book too, and is tried at
    # its place there.
    also_global: bool = False
    note: str = ""
    # Global rows: removing it waits for the confirmation.
    confirming: bool = False


@dataclass(frozen=True)
class FolderBookView:
    """The folder book of one queue entry's root."""

    entry_id: int
    root: str
    # The root has no folder book to edit, and `rows` is empty: it is the
    # program folder (its book is the global book), or its `passwords.txt`
    # links out of the folder. `program_folder_text` says which.
    is_global: bool
    # The file of the book that is shown (the global one when `is_global`).
    path: str
    rows: tuple[PasswordRow, ...] = ()
    # The count on the tab; "" when there is no folder book.
    badge: str = ""
    global_count: int = 0
    # How many global passwords are tried on this root as well.
    global_text: str = ""
    # Said instead of an editor when `is_global`.
    program_folder_text: str = ""
    # Why no password is listed.
    empty_text: str = ""
    # The list changed after the entry finished: the numbers in its result
    # may no longer match.
    stale_text: str = ""
    # The last edit could not be saved.
    error: str = ""
    # What the last edit did otherwise, when that needs saying.
    notice: str = ""


@dataclass(frozen=True)
class GlobalBookView:
    """The global book."""

    path: str
    rows: tuple[PasswordRow, ...] = ()
    # What the book is for, and where a folder's passwords are edited.
    intro: str = ""
    empty_text: str = ""
    # The question of the row that is `confirming`.
    confirm_text: str = ""
    error: str = ""
    notice: str = ""


# How many rows of a book are shown before "show more": every row is a
# handful of widgets, and a book may hold a whole password dictionary.
ROW_PAGE = 200


def page_of(
    rows: tuple[PasswordRow, ...], limit: int
) -> tuple[tuple[PasswordRow, ...], str]:
    """The first `limit` rows, and the text of the button that shows the
    next page ("" when every row is shown)."""
    hidden = len(rows) - limit
    if hidden <= 0:
        return rows, ""
    return rows[:limit], t(
        "gui.books.show_more", count=min(hidden, ROW_PAGE), hidden=hidden
    )


def _number_text(number: int) -> str:
    return f"#{number}"


def _typed(text: str) -> str:
    """What was typed, as a password: one line without the blanks around
    it, as the file stores it. Empty when it is not a password."""
    password = text.strip()
    return "" if "\n" in password or "\r" in password else password


def _lists(book: PasswordBook) -> tuple[list[str], list[str], list[str]]:
    """The global passwords, the folder passwords, and the root's list
    (`PasswordBook.get_passwords`: global, then folder ones that are not
    global too), all three from one reading of each book: the engine may add
    a password on its thread between two readings."""
    global_passwords = book.global_passwords()
    folder_passwords = book.folder_passwords()
    return (
        global_passwords,
        folder_passwords,
        list(dict.fromkeys(global_passwords + folder_passwords)),
    )


class BookEditors:
    """The folder editor and the global editor of one window."""

    def __init__(self, controller: Controller) -> None:
        self._controller = controller
        self._listeners: list[Callable[[], None]] = []
        # Per book file: why its last edit could not be saved, or what it did.
        self._errors: dict[str, str] = {}
        self._notices: dict[str, str] = {}
        # The root's list when each finished entry finished.
        self._finished_lists: dict[int, tuple[str, ...]] = {}
        # The global password whose removal waits for the confirmation.
        self._confirming: Optional[str] = None
        controller.subscribe(self._on_change)

    def subscribe(self, listener: Callable[[], None]) -> None:
        """Call `listener` after anything the views show may have changed."""
        self._listeners.append(listener)

    def _notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    def _on_change(self, change: vm.Change) -> None:
        if change.kind not in ("queue", "entry"):
            return
        for entry in self._controller.entries:
            self._note_finished(entry)
        # A run may have saved a typed password to either book.
        self._notify()

    def _note_finished(self, entry: vm.QueueEntry) -> None:
        """Keep the list a finished entry ended with, once."""
        if entry.is_finished and entry.id not in self._finished_lists:
            _global, _folder, current = _lists(self._book_of(entry))
            self._finished_lists[entry.id] = tuple(current)

    def _book_of(self, entry: vm.QueueEntry) -> PasswordBook:
        return self._controller.books.for_root(entry.root)

    @property
    def _global(self) -> BookFile:
        return self._controller.books.global_file

    # ------------------------------
    # The view model
    # ------------------------------

    def folder_view(self, entry_id: int) -> Optional[FolderBookView]:
        """The folder book of an entry's root; None when the entry is gone."""
        entry = self._controller.entry(entry_id)
        if entry is None:
            return None
        self._note_finished(entry)
        book = self._book_of(entry)
        in_global, in_folder, current = _lists(book)
        finished = self._finished_lists.get(entry.id)
        stale = finished is not None and finished != tuple(current)
        stale_text = t("gui.books.stale") if stale else ""
        folder = book.folder_file
        if folder is None:
            return FolderBookView(
                entry_id=entry.id,
                root=entry.root,
                is_global=True,
                path=str(book.global_file.path),
                global_count=len(in_global),
                program_folder_text=(
                    t("gui.books.folder.linked_out", path=book.folder_unavailable)
                    if book.folder_unavailable is not None
                    else t("gui.books.folder.is_global")
                ),
                stale_text=stale_text,
            )
        global_passwords = set(in_global)
        numbers = {password: place for place, password in enumerate(current, 1)}
        rows = tuple(
            PasswordRow(
                password=password,
                number=numbers[password],
                number_text=_number_text(numbers[password]),
                also_global=password in global_passwords,
                note=(
                    t("gui.books.also_global") if password in global_passwords else ""
                ),
            )
            for password in in_folder
        )
        count = len(global_passwords)
        if count:
            global_text = t("gui.books.folder.global_count", count=count)
        else:
            global_text = t("gui.books.folder.global_none")
        empty_text = ""
        if not rows:
            exists = os.path.exists(folder.path)
            empty_text = t(f"gui.books.folder.{'empty' if exists else 'no_file'}")
        key = str(folder.path)
        return FolderBookView(
            entry_id=entry.id,
            root=entry.root,
            is_global=False,
            path=key,
            rows=rows,
            badge=str(len(rows)),
            global_count=count,
            global_text=global_text,
            empty_text=empty_text,
            stale_text=stale_text,
            error=self._errors.get(key, ""),
            notice=self._notices.get(key, ""),
        )

    def global_view(self) -> GlobalBookView:
        file = self._global
        passwords = file.entries()
        confirming = self._confirming if self._confirming in passwords else None
        rows = tuple(
            PasswordRow(
                password=password,
                number=place,
                number_text=_number_text(place),
                confirming=password == confirming,
            )
            for place, password in enumerate(passwords, 1)
        )
        key = str(file.path)
        return GlobalBookView(
            path=key,
            rows=rows,
            intro=t("gui.books.global.intro"),
            empty_text="" if rows else t("gui.books.global.empty"),
            confirm_text=t("gui.books.confirm.text") if confirming else "",
            error=self._errors.get(key, ""),
            notice=self._notices.get(key, ""),
        )

    # ------------------------------
    # Edits of a folder book
    # ------------------------------

    def add_folder_password(self, entry_id: int, text: str) -> bool:
        """Add what was typed to the folder book of an entry's root and
        save it; the book's file is created by the first password."""
        folder = self._folder_file(entry_id)
        return folder is not None and self._add(folder, text)

    def remove_folder_password(self, entry_id: int, password: str) -> bool:
        folder = self._folder_file(entry_id)
        return folder is not None and self._remove(folder, password)

    def move_to_global(self, entry_id: int, password: str) -> bool:
        """Move a folder password to the global book and save both books.

        The store saves the global book first. When that fails nothing has
        changed; when the folder book then cannot be saved, the password
        stays in both. Either way the error is shown with the folder book.
        """
        entry = self._controller.entry(entry_id)
        book = self._book_of(entry) if entry is not None else None
        folder = book.folder_file if book is not None else None
        if book is None or folder is None or password not in folder.entries():
            return False
        self._forget_notes(folder)
        was_global = password in book.global_file.entries()
        try:
            reports = book.move_to_global(password, timeout=EDIT_LOCK_TIMEOUT)
        except ValueError:
            self._notify()  # no longer in the book: show the book as it is
            return False
        except OSError as error:
            if password in folder.entries():
                # The global book was not saved: take the password out again.
                failed = book.global_file
                if not was_global:
                    _undo(failed.remove, password)
            else:
                # The global book has it; the folder book keeps it as well.
                failed = folder
                _undo(failed.add, password)
            self._errors[str(folder.path)] = _save_error(failed, error)
            self._notify()
            return False
        backups = [report.backup for report in reports if report.backup]
        if backups:
            self._notices[str(folder.path)] = t(
                "notice.passwords_backup", path=backups[-1]
            )
        self._notify()
        return True

    def _folder_file(self, entry_id: int) -> Optional[BookFile]:
        """The folder book of an entry; None when the entry is gone or its
        root is the program folder, which has no book of its own."""
        entry = self._controller.entry(entry_id)
        return self._book_of(entry).folder_file if entry is not None else None

    # ------------------------------
    # Edits of the global book
    # ------------------------------

    def add_global_password(self, text: str) -> bool:
        """Add what was typed to the end of the global book and save it."""
        return self._add(self._global, text)

    def ask_remove_global(self, password: str) -> bool:
        """The user wants a global password removed: other roots may rely
        on it, so nothing is removed until `confirm_remove_global`."""
        if password not in self._global.entries():
            return False
        self._confirming = password
        self._notify()
        return True

    def confirm_remove_global(self) -> bool:
        """Remove the password that was asked about, and save."""
        password, self._confirming = self._confirming, None
        if password is None:
            return False
        return self._remove(self._global, password)

    def cancel_remove_global(self) -> None:
        """Keep the password that was asked about."""
        if self._confirming is not None:
            self._confirming = None
            self._notify()

    # ------------------------------
    # One edit of one book
    # ------------------------------

    def _add(self, file: BookFile, text: str) -> bool:
        password = _typed(text)
        if not password:
            return False
        self._forget_notes(file)
        if not file.add(password):
            self._notices[str(file.path)] = t("gui.books.duplicate")
            self._notify()
            return False
        return self._save(file, lambda: _undo(file.remove, password))

    def _remove(self, file: BookFile, password: str) -> bool:
        self._forget_notes(file)
        try:
            file.remove(password)
        except ValueError:
            self._notify()  # no longer in the book: show the book as it is
            return False
        return self._save(file, lambda: _undo(file.add, password))

    def _save(self, file: BookFile, undo: Callable[[], None]) -> bool:
        """Write the book now. When that fails the edit is taken back, so
        the list is the one on disk and nothing waits to be saved later."""
        try:
            report = file.save(timeout=EDIT_LOCK_TIMEOUT)
        except OSError as error:
            undo()
            self._errors[str(file.path)] = _save_error(file, error)
            self._notify()
            return False
        if report is not None and report.backup is not None:
            self._notices[str(file.path)] = t(
                "notice.passwords_backup", path=report.backup
            )
        self._notify()
        return True

    def _forget_notes(self, file: BookFile) -> None:
        self._errors.pop(str(file.path), None)
        self._notices.pop(str(file.path), None)


def _undo(change: Callable[[str], object], password: str) -> None:
    """Take one pending edit back; nothing when the book has moved on."""
    try:
        change(password)
    except ValueError:
        pass


def _save_error(file: BookFile, error: OSError) -> str:
    if isinstance(error, BookBusyError):
        return t("gui.books.busy", path=file.path)
    # The reason alone: the text names the file already.
    reason = error.strerror or str(error)
    return t("summary.passwords_failed", path=file.path, error=reason)
