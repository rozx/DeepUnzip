"""The password book editors of the graphical program: what the folder tab
and the global page show, what an edit does, and that an edit made while an
entry runs is used by that run (no Qt, no threads, no real 7-Zip)."""

import ast
import os
from pathlib import Path

import pytest

import test_main
import test_password_scopes
from deepunzip.classes.ArchiveTypes import ArchivePasswordError
from deepunzip.gui import password_books as pb
from deepunzip.gui.controller import Controller
from deepunzip.gui.view_model import EntryState
from deepunzip.modules.const import LOCK_PREFIX
from deepunzip.modules import events as ev
from deepunzip.modules import multipart_assembly as ma

from gui_support import entry_of, make_root, states, when

main = test_main.main
fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py
locked = test_password_scopes.locked  # every <name>.7z needs a password


@pytest.fixture(autouse=True)
def _no_sink_left_behind():
    yield
    ev.set_sink(None)


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8")


class Opened:
    """A controller with its editors, and how often the editors said that
    something changed."""

    def __init__(self):
        self.controller = Controller()
        self.editors = pb.BookEditors(self.controller)
        self.changes = []
        self.editors.subscribe(lambda: self.changes.append(True))

    def add(self, root):
        self.controller.add_paths([str(root)])
        return entry_of(self.controller, root).id

    def folder(self, entry_id):
        return self.editors.folder_view(entry_id)

    def shown(self, entry_id):
        return [(row.number_text, row.password) for row in self.folder(entry_id).rows]

    def shown_global(self):
        view = self.editors.global_view()
        return [(row.number_text, row.password) for row in view.rows]


@pytest.fixture
def ui(program_dir):
    return Opened()


def _deny_writes_to(monkeypatch, *books):
    """Make replacing these files fail, as in a folder that is read-only."""
    real_replace = os.replace
    denied = [Path(book) for book in books]

    def replace(src, dst):
        if Path(dst) in denied:
            raise PermissionError(13, "Permission denied", str(dst))
        return real_replace(src, dst)

    monkeypatch.setattr(os, "replace", replace)


# ------------------------------
# The module itself
# ------------------------------


def test_the_editors_import_no_graphical_toolkit():
    tree = ast.parse(Path(pb.__file__).read_text(encoding="utf-8"))
    imported = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            imported += [alias.name for alias in node.names]
        elif isinstance(node, ast.ImportFrom):
            imported.append(node.module or "")

    toolkits = ("PySide6", "PyQt5", "PyQt6", "shiboken6")
    assert [name for name in imported if name.split(".")[0] in toolkits] == []


# ------------------------------
# The folder view (1.1, 1.2)
# ------------------------------


def test_folder_view_shows_the_book_and_current_numbers(ui, program_dir, tmp_path):
    _write(program_dir / "passwords.txt", "".join(f"g{n}\n" for n in range(1, 13)))
    mods = tmp_path / "mods"
    book = _write(mods / "passwords.txt", "mods-a\nmods-b\n")
    entry_id = ui.add(mods)

    view = ui.folder(entry_id)

    assert (view.entry_id, view.root, view.path) == (entry_id, str(mods), str(book))
    assert view.is_global is False and view.program_folder_text == ""
    # Passwords as text, numbered after the 12 global ones.
    assert ui.shown(entry_id) == [("#13", "mods-a"), ("#14", "mods-b")]
    assert [row.number for row in view.rows] == [13, 14]
    assert view.badge == "2"
    assert view.global_count == 12
    assert view.global_text == (
        "12 global passwords are also tried on this folder, before these."
    )
    assert (view.empty_text, view.error, view.notice, view.stale_text) == ("",) * 4


def test_one_global_password_is_counted_in_the_singular(ui, program_dir, tmp_path):
    _write(program_dir / "passwords.txt", "g1\n")
    entry_id = ui.add(_write(tmp_path / "mods" / "passwords.txt", "f1\n").parent)

    assert ui.folder(entry_id).global_text == (
        "1 global password is also tried on this folder, before these."
    )


def test_password_in_both_books_is_numbered_once_at_its_global_place(
    ui, program_dir, tmp_path
):
    _write(program_dir / "passwords.txt", "g1\ng2\n")
    entry_id = ui.add(
        _write(tmp_path / "mods" / "passwords.txt", "f1\ng2\nf2\n").parent
    )

    view = ui.folder(entry_id)

    # The root's list is g1, g2, f1, f2: no number is given twice.
    assert ui.shown(entry_id) == [("#3", "f1"), ("#2", "g2"), ("#4", "f2")]
    assert [row.also_global for row in view.rows] == [False, True, False]
    assert [row.note for row in view.rows] == ["", "also in the global book", ""]
    assert view.badge == "3"


def test_folder_without_a_book_is_empty_and_nothing_is_created(ui, tmp_path):
    mods = tmp_path / "mods"
    mods.mkdir()
    entry_id = ui.add(mods)

    view = ui.folder(entry_id)

    assert view.rows == () and view.badge == "0"
    assert view.path == str(mods / "passwords.txt")
    assert view.empty_text == (
        "This folder has no passwords.txt yet. "
        "It is created when you add the first password."
    )
    assert view.global_text == (
        "The global book is empty: only this folder's passwords are tried."
    )
    assert os.listdir(mods) == []


def test_empty_book_that_exists_says_so(ui, tmp_path):
    entry_id = ui.add(
        _write(tmp_path / "mods" / "passwords.txt", "# none yet\n").parent
    )

    assert ui.folder(entry_id).empty_text == "This folder's book holds no password."


def test_entry_that_is_gone_has_no_folder_view(ui, tmp_path):
    mods = tmp_path / "mods"
    mods.mkdir()
    entry_id = ui.add(mods)
    ui.controller.remove(entry_id)

    assert ui.folder(entry_id) is None
    assert ui.editors.add_folder_password(entry_id, "x") is False
    assert not (mods / "passwords.txt").exists()


def test_a_folder_book_that_links_out_of_its_folder_is_shown_as_unavailable(
    ui, program_dir, tmp_path
):
    """Not "the data folder": the link is named, and no edit goes anywhere."""
    outside = _write(tmp_path / "elsewhere" / "list.txt", "outside\n")
    mods = tmp_path / "mods"
    mods.mkdir()
    try:
        os.symlink(outside, mods / "passwords.txt")
    except OSError:
        pytest.skip("symbolic links are not allowed here")
    entry_id = ui.add(mods)

    view = ui.folder(entry_id)

    assert view.is_global is True  # no editor, a text instead
    assert view.program_folder_text == (
        f"{mods / 'passwords.txt'} is a link to a file that is not directly in "
        "this folder, so it is not used as this folder's book: nothing is "
        "saved through this folder's book."
    )
    assert ui.editors.add_folder_password(entry_id, "new") is False
    assert _read(outside) == "outside\n"
    assert not (program_dir / "passwords.txt").exists()


def test_program_folder_as_a_root_shows_that_its_book_is_the_global_one(
    ui, program_dir
):
    book = _write(program_dir / "passwords.txt", "g1\ng2\n")
    entry_id = ui.add(program_dir)

    view = ui.folder(entry_id)

    assert view.is_global is True
    assert view.rows == () and view.badge == ""
    assert view.path == str(book)
    assert view.program_folder_text == (
        "This folder is where the program keeps your files: its passwords.txt "
        "is the global book, which is edited on the Global passwords page."
    )
    # No second editor: an edit of "the folder book" is refused here.
    assert ui.editors.add_folder_password(entry_id, "new") is False
    assert ui.editors.remove_folder_password(entry_id, "g1") is False
    assert ui.editors.move_to_global(entry_id, "g1") is False
    assert _read(book) == "g1\ng2\n"


# ------------------------------
# Folder edits (1.3)
# ------------------------------


def test_adding_the_first_password_creates_the_book_at_once(ui, tmp_path):
    mods = tmp_path / "mods"
    mods.mkdir()
    entry_id = ui.add(mods)

    assert ui.editors.add_folder_password(entry_id, "mods-2024") is True

    assert _read(mods / "passwords.txt") == "mods-2024\n"
    assert ui.shown(entry_id) == [("#1", "mods-2024")]
    assert ui.folder(entry_id).badge == "1"
    assert ui.changes  # the views were told


def test_typed_text_is_trimmed_and_nothing_is_not_a_password(ui, tmp_path):
    mods = tmp_path / "mods"
    mods.mkdir()
    entry_id = ui.add(mods)

    assert ui.editors.add_folder_password(entry_id, "  spaced out  ") is True
    assert ui.editors.add_folder_password(entry_id, "   ") is False
    assert ui.editors.add_folder_password(entry_id, "") is False
    assert ui.editors.add_folder_password(entry_id, "two\nlines") is False

    # A line of the file is one password without the blanks around it.
    assert _read(mods / "passwords.txt") == "spaced out\n"
    assert ui.shown(entry_id) == [("#1", "spaced out")]


def test_password_that_is_already_in_the_book_is_not_added_twice(ui, tmp_path):
    book = _write(tmp_path / "mods" / "passwords.txt", "# mine\nf1\n")
    entry_id = ui.add(book.parent)

    assert ui.editors.add_folder_password(entry_id, "f1") is False

    assert _read(book) == "# mine\nf1\n"
    assert ui.folder(entry_id).notice == "This password is already in the book."
    assert ui.folder(entry_id).error == ""
    # The note goes with the next edit.
    assert ui.editors.add_folder_password(entry_id, "f2") is True
    assert ui.folder(entry_id).notice == ""


def test_global_password_can_also_be_put_in_a_folder_book(ui, program_dir, tmp_path):
    _write(program_dir / "passwords.txt", "g1\n")
    mods = tmp_path / "mods"
    mods.mkdir()
    entry_id = ui.add(mods)

    assert ui.editors.add_folder_password(entry_id, "g1") is True

    assert _read(mods / "passwords.txt") == "g1\n"
    assert ui.shown(entry_id) == [("#1", "g1")]
    assert ui.folder(entry_id).rows[0].also_global is True


def test_removing_a_folder_password_keeps_the_rest_of_the_file(ui, tmp_path):
    book = _write(tmp_path / "mods" / "passwords.txt", "# note\nf1\n\nf2\n")
    entry_id = ui.add(book.parent)

    assert ui.editors.remove_folder_password(entry_id, "f1") is True

    assert _read(book) == "# note\n\nf2\n"
    assert ui.shown(entry_id) == [("#1", "f2")]
    # Removing what is not there changes nothing.
    assert ui.editors.remove_folder_password(entry_id, "f1") is False
    assert _read(book) == "# note\n\nf2\n"


def test_moving_to_global_takes_it_out_of_the_folder_list(ui, program_dir, tmp_path):
    _write(program_dir / "passwords.txt", "g1\n")
    book = _write(tmp_path / "mods" / "passwords.txt", "mods-2024\nf2\n")
    entry_id = ui.add(book.parent)

    assert ui.editors.move_to_global(entry_id, "mods-2024") is True

    assert _read(program_dir / "passwords.txt") == "g1\nmods-2024\n"
    assert _read(book) == "f2\n"
    assert ui.shown(entry_id) == [("#3", "f2")]
    assert ui.shown_global() == [("#1", "g1"), ("#2", "mods-2024")]
    assert ui.folder(entry_id).global_count == 2


def test_view_is_the_book_on_disk_after_an_edit_also_lines_added_by_hand(ui, tmp_path):
    book = _write(tmp_path / "mods" / "passwords.txt", "f1\n")
    entry_id = ui.add(book.parent)
    assert ui.shown(entry_id) == [("#1", "f1")]
    with open(book, "a", encoding="utf-8") as handle:
        handle.write("by-hand\n")  # someone edits the file meanwhile

    ui.editors.add_folder_password(entry_id, "from-the-tab")

    assert _read(book) == "f1\nby-hand\nfrom-the-tab\n"
    assert ui.shown(entry_id) == [
        ("#1", "f1"),
        ("#2", "by-hand"),
        ("#3", "from-the-tab"),
    ]


def test_legacy_book_is_backed_up_and_the_view_says_where(ui, tmp_path):
    mods = tmp_path / "mods"
    mods.mkdir()
    (mods / "passwords.txt").write_bytes("密码\n".encode("gbk"))
    entry_id = ui.add(mods)

    ui.editors.add_folder_password(entry_id, "new")

    backup = mods / "passwords.txt.bak"
    assert backup.read_bytes() == "密码\n".encode("gbk")
    assert ui.folder(entry_id).notice == (
        f"The password book was not UTF-8; its original is kept as {backup}."
    )


# ------------------------------
# A save that fails (1.4)
# ------------------------------


def test_failed_add_shows_the_error_and_the_list_stays_as_on_disk(
    monkeypatch, ui, tmp_path
):
    book = _write(tmp_path / "mods" / "passwords.txt", "f1\n")
    entry_id = ui.add(book.parent)
    _deny_writes_to(monkeypatch, book)

    assert ui.editors.add_folder_password(entry_id, "new") is False

    view = ui.folder(entry_id)
    assert view.error == (
        f"Could not save passwords to {book} (Permission denied). "
        "Check write permissions."
    )
    assert ui.shown(entry_id) == [("#1", "f1")] and view.badge == "1"
    assert _read(book) == "f1\n"
    # No half-written file; the lock beside the book is kept by design.
    assert [
        name for name in os.listdir(book.parent) if not name.startswith(LOCK_PREFIX)
    ] == ["passwords.txt"]
    # Nothing is left pending: a running extraction does not try it, and no
    # later save writes it.
    file = ui.controller.books.for_root(str(book.parent)).folder_file
    assert file.entries() == ["f1"] and not file.has_unsaved_changes()


def test_a_busy_book_fails_at_once_and_says_so(monkeypatch, ui, tmp_path):
    """Another program holds the book's lock: the window does not wait for
    it (the editors run on the interface thread), and says why."""
    from deepunzip.classes import PasswordBook as password_book

    book = _write(tmp_path / "mods" / "passwords.txt", "f1\n")
    entry_id = ui.add(book.parent)
    timeouts: list[float] = []

    def busy(self, fd):
        timeouts.append(self.timeout)
        raise password_book.BookBusyError("another program is saving this book")

    monkeypatch.setattr(password_book._BookLock, "_acquire", busy)

    assert ui.editors.add_folder_password(entry_id, "new") is False

    assert timeouts and max(timeouts) <= pb.EDIT_LOCK_TIMEOUT < 1
    assert ui.folder(entry_id).error == (
        f"Another program is saving {book} right now. Try again in a moment."
    )
    assert ui.shown(entry_id) == [("#1", "f1")]
    assert _read(book) == "f1\n"


def test_failed_remove_keeps_the_password_in_its_place(monkeypatch, ui, tmp_path):
    book = _write(tmp_path / "mods" / "passwords.txt", "f1\nf2\nf3\n")
    entry_id = ui.add(book.parent)
    _deny_writes_to(monkeypatch, book)

    assert ui.editors.remove_folder_password(entry_id, "f2") is False

    assert ui.folder(entry_id).error
    assert ui.shown(entry_id) == [("#1", "f1"), ("#2", "f2"), ("#3", "f3")]
    assert _read(book) == "f1\nf2\nf3\n"


def test_error_goes_with_the_next_edit_that_is_saved(monkeypatch, ui, tmp_path):
    book = _write(tmp_path / "mods" / "passwords.txt", "f1\n")
    entry_id = ui.add(book.parent)
    with monkeypatch.context() as denied:
        _deny_writes_to(denied, book)
        ui.editors.add_folder_password(entry_id, "new")
    assert ui.folder(entry_id).error

    assert ui.editors.add_folder_password(entry_id, "new") is True

    assert ui.folder(entry_id).error == ""
    assert _read(book) == "f1\nnew\n"


def test_move_that_cannot_write_the_global_book_changes_nothing(
    monkeypatch, ui, program_dir, tmp_path
):
    global_book = _write(program_dir / "passwords.txt", "g1\n")
    book = _write(tmp_path / "mods" / "passwords.txt", "f1\n")
    entry_id = ui.add(book.parent)
    _deny_writes_to(monkeypatch, global_book)

    assert ui.editors.move_to_global(entry_id, "f1") is False

    view = ui.folder(entry_id)
    assert view.error.startswith(f"Could not save passwords to {global_book} (")
    assert ui.shown(entry_id) == [("#2", "f1")]
    assert ui.shown_global() == [("#1", "g1")]
    assert (_read(global_book), _read(book)) == ("g1\n", "f1\n")
    assert not ui.controller.books.global_file.has_unsaved_changes()


def test_move_that_cannot_write_the_folder_book_leaves_it_in_both(
    monkeypatch, ui, program_dir, tmp_path
):
    global_book = _write(program_dir / "passwords.txt", "g1\n")
    book = _write(tmp_path / "mods" / "passwords.txt", "f1\nf2\n")
    entry_id = ui.add(book.parent)
    _deny_writes_to(monkeypatch, book)

    assert ui.editors.move_to_global(entry_id, "f1") is False

    # Never in neither: the global book has it, the folder book still does.
    view = ui.folder(entry_id)
    assert view.error.startswith(f"Could not save passwords to {book} (")
    assert (_read(global_book), _read(book)) == ("g1\nf1\n", "f1\nf2\n")
    assert ui.shown(entry_id) == [("#2", "f1"), ("#3", "f2")]
    assert view.rows[0].also_global is True
    assert ui.shown_global() == [("#1", "g1"), ("#2", "f1")]
    file = ui.controller.books.for_root(str(book.parent)).folder_file
    assert not file.has_unsaved_changes()


# ------------------------------
# The global page (1.5)
# ------------------------------


def test_global_view_shows_the_book_and_says_what_it_is_for(ui, program_dir):
    book = _write(program_dir / "passwords.txt", "# shared\ng1\ng2\n")

    view = ui.editors.global_view()

    assert view.path == str(book)
    assert ui.shown_global() == [("#1", "g1"), ("#2", "g2")]
    assert view.intro == (
        "These passwords are tried on every folder, before the folder's own "
        "passwords. A folder's own passwords are edited on the Folder "
        "passwords tab of its entry on the Tasks page."
    )
    assert (view.empty_text, view.confirm_text, view.error, view.notice) == ("",) * 4


def test_empty_global_book_says_so_and_creates_nothing(ui, program_dir):
    view = ui.editors.global_view()

    assert view.rows == ()
    assert view.empty_text == "The global book holds no password."
    assert not (program_dir / "passwords.txt").exists()


def test_adding_a_global_password_appends_it_with_the_next_number(ui, program_dir):
    book = _write(program_dir / "passwords.txt", "# shared\ng1\n")

    assert ui.editors.add_global_password(" shared-2024 ") is True

    assert _read(book) == "# shared\ng1\nshared-2024\n"
    assert ui.shown_global() == [("#1", "g1"), ("#2", "shared-2024")]
    assert ui.changes
    assert ui.editors.add_global_password("g1") is False
    assert ui.editors.global_view().notice == "This password is already in the book."


def test_removing_a_global_password_asks_first(ui, program_dir):
    book = _write(program_dir / "passwords.txt", "# shared\ng1\n\ng2\ng3\n")

    assert ui.editors.ask_remove_global("g2") is True

    view = ui.editors.global_view()
    assert [row.confirming for row in view.rows] == [False, True, False]
    assert view.confirm_text == (
        "Remove this password from the global book? Other folders may rely on it."
    )
    assert _read(book) == "# shared\ng1\n\ng2\ng3\n"  # nothing yet

    assert ui.editors.confirm_remove_global() is True

    # Comments, blank lines and the order of the others are kept.
    assert _read(book) == "# shared\ng1\n\ng3\n"
    view = ui.editors.global_view()
    assert ui.shown_global() == [("#1", "g1"), ("#2", "g3")]
    assert view.confirm_text == ""
    assert not any(row.confirming for row in view.rows)
    assert ui.editors.confirm_remove_global() is False  # nothing is asked now


def test_keeping_a_global_password_changes_nothing(ui, program_dir):
    book = _write(program_dir / "passwords.txt", "g1\ng2\n")
    ui.editors.ask_remove_global("g1")

    ui.editors.cancel_remove_global()

    view = ui.editors.global_view()
    assert view.confirm_text == "" and not any(row.confirming for row in view.rows)
    assert _read(book) == "g1\ng2\n"
    assert ui.editors.confirm_remove_global() is False
    # A password that is not in the book cannot be asked about.
    assert ui.editors.ask_remove_global("nope") is False
    assert ui.editors.global_view().confirm_text == ""


def test_failed_global_edits_show_the_error_and_the_book_on_disk(
    monkeypatch, ui, program_dir
):
    book = _write(program_dir / "passwords.txt", "g1\ng2\n")
    _deny_writes_to(monkeypatch, book)

    assert ui.editors.add_global_password("new") is False
    added = ui.editors.global_view()
    ui.editors.ask_remove_global("g1")
    assert ui.editors.confirm_remove_global() is False
    removed = ui.editors.global_view()

    for view in (added, removed):
        assert view.error.startswith(f"Could not save passwords to {book} (")
        assert [row.password for row in view.rows] == ["g1", "g2"]
    assert removed.confirm_text == ""
    assert _read(book) == "g1\ng2\n"
    assert not ui.controller.books.global_file.has_unsaved_changes()


# ------------------------------
# One store for the editors and the engine (1.6)
# ------------------------------


def test_editors_edit_the_store_the_worker_passes_to_the_engine(
    monkeypatch, ui, fake_7z, tmp_path
):
    mods = make_root(fake_7z, tmp_path, "mods")
    entry_id = ui.add(mods)
    ui.editors.add_folder_password(entry_id, "from-the-tab")
    passed = []
    real = main.extract_files

    def extract_files(paths, **kwargs):
        passed.append(kwargs["books"])
        return real(paths, **kwargs)

    monkeypatch.setattr(main, "extract_files", extract_files)

    ui.controller.start()

    (books,) = passed
    assert books is ui.controller.books
    view = books.for_root(str(mods))
    # One object per file: what the engine reads is what the editors change.
    assert view.folder_passwords() == ["from-the-tab"]
    ui.editors.add_global_password("shared")
    ui.editors.remove_folder_password(entry_id, "from-the-tab")
    assert view.get_passwords() == ["shared"]


# ------------------------------
# An edit made while the entry runs (1.7)
# ------------------------------


@pytest.fixture
def sets(locked, monkeypatch):
    """`locked`, plus multipart sets: headers can be listed without a
    password, extraction needs the one in `needs`."""

    def listing(archive_path, password="", **kwargs):
        parsed = ma.parse_volume_name(archive_path)
        folder = os.path.dirname(archive_path)
        count = sum(
            1
            for other in os.listdir(folder)
            if parsed is not None
            and (sibling := ma.parse_volume_name(other)) is not None
            and sibling.key == parsed.key
        )
        return "7z", [{"name": "entry"}], count if count > 1 else None

    def extract(archive_path, output_path, password="", **kwargs):
        name = Path(archive_path).name
        locked["tried"].setdefault(name, []).append(password)
        if password != locked["needs"][name]:
            raise ArchivePasswordError("Incorrect password")
        # Not `<name>.txt`: `X.7z.001.txt` would be uncloaked into a volume.
        (Path(output_path) / "inside.txt").write_text("ok", encoding="utf-8")
        return True

    monkeypatch.setattr(main.archive_utils, "_list_archive_with7z", listing)
    monkeypatch.setattr(main.archive_utils, "extractArchiveWith7z", extract)
    return locked


def _locked_root(state, parent, name, archives):
    root = parent / name
    root.mkdir(parents=True)
    for archive, password in archives.items():
        (root / archive).write_bytes(b"encrypted fixture")
        state["needs"][archive] = password
    return root


def _on_prompt(controller, *actions):
    """One action per prompt that opens; returns the archives asked about."""
    asked = []
    pending = list(actions)

    def listener(change):
        if change.kind == "prompt" and controller.prompt is not None:
            asked.append(controller.prompt.archive)
            pending.pop(0)()

    controller.subscribe(listener)
    return asked


def test_password_added_while_a_set_is_deferred_is_tried_before_any_dialog(
    ui, sets, tmp_path
):
    mods = _locked_root(sets, tmp_path, "mods", {"X.7z.001": "s", "X.7z.002": "s"})
    entry_id = ui.add(mods)
    entry = ui.controller.entry(entry_id)
    asked = _on_prompt(ui.controller)
    # Round 1 tried the set and deferred it for its password; the user adds
    # the password in the folder tab before the engine would ask for it.
    when(
        ui.controller,
        lambda: entry.live is not None and entry.live.round == 2,
        lambda: ui.editors.add_folder_password(entry_id, "s"),
    )

    ui.controller.start()

    assert asked == []
    assert entry.state is EntryState.DONE
    assert sets["tried"]["X.7z.001"] == ["", "", "s"]
    assert _read(mods / "passwords.txt") == "s\n"
    assert (mods / "unzipped" / "inside.txt").exists()


def test_password_added_while_the_dialog_is_open_is_tried_after_a_skip(
    ui, sets, tmp_path
):
    mods = _locked_root(sets, tmp_path, "mods", {"X.7z.001": "s", "X.7z.002": "s"})
    entry_id = ui.add(mods)

    def add_then_skip():
        ui.editors.add_folder_password(entry_id, "s")
        ui.controller.skip_password()

    asked = _on_prompt(ui.controller, add_then_skip)

    ui.controller.start()

    assert asked == ["X.7z.001"]  # once, and not again after the skip
    assert states(ui.controller) == [("mods", "done")]
    assert sets["tried"]["X.7z.001"] == ["", "", "s"]


def test_global_password_added_while_the_dialog_is_open_is_used_too(
    ui, locked, program_dir, tmp_path
):
    mods = _locked_root(locked, tmp_path, "mods", {"pack.7z": "shared"})
    ui.add(mods)

    def add_then_skip():
        ui.editors.add_global_password("shared")
        ui.controller.skip_password()

    _on_prompt(ui.controller, add_then_skip)

    ui.controller.start()

    assert states(ui.controller) == [("mods", "done")]
    assert locked["tried"]["pack.7z"] == ["", "", "shared"]
    assert _read(program_dir / "passwords.txt") == "shared\n"


def test_archive_already_given_up_stays_unresolved_and_opens_when_queued_again(
    ui, locked, tmp_path
):
    mods = _locked_root(locked, tmp_path, "mods", {"a-locked.7z": "late", "b.7z": ""})
    entry_id = ui.add(mods)
    entry = ui.controller.entry(entry_id)
    asked = _on_prompt(ui.controller, ui.controller.skip_password)
    # The password arrives after a-locked.7z was reported as unresolved.
    when(
        ui.controller,
        lambda: entry.live is not None
        and any(line.unresolved for line in entry.live.lines),
        lambda: ui.editors.add_folder_password(entry_id, "late"),
    )

    ui.controller.start()

    assert asked == ["a-locked.7z"]
    assert states(ui.controller) == [("mods", "done_unresolved")]
    assert [row.name for row in entry.result.unresolved] == ["a-locked.7z"]
    assert locked["tried"]["a-locked.7z"] == [""]
    assert _read(mods / "passwords.txt") == "late\n"

    ui.controller.requeue(entry_id)
    ui.controller.start()

    assert states(ui.controller)[-1] == ("mods", "done")
    assert locked["tried"]["a-locked.7z"] == ["", "", "late"]


def test_password_removed_during_a_run_is_not_tried_afterwards(ui, locked, tmp_path):
    mods = _locked_root(locked, tmp_path, "mods", {"a.7z": "", "b.7z": "gone"})
    _write(mods / "passwords.txt", "gone\n")
    entry_id = ui.add(mods)
    entry = ui.controller.entry(entry_id)
    _on_prompt(ui.controller, ui.controller.skip_password)
    when(
        ui.controller,
        lambda: entry.live is not None and entry.live.round == 1,
        lambda: ui.editors.remove_folder_password(entry_id, "gone"),
    )

    ui.controller.start()

    assert locked["tried"]["b.7z"] == [""]
    assert states(ui.controller) == [("mods", "done_unresolved")]
    assert _read(mods / "passwords.txt") == ""


# ------------------------------
# Numbers in a result and numbers in the editor (1.8)
# ------------------------------

STALE = (
    "The password list has changed since this entry finished: the numbers "
    "in its result may no longer match the numbers here."
)


def test_finished_entry_says_when_its_list_has_changed_since(
    ui, fake_7z, program_dir, tmp_path
):
    _write(program_dir / "passwords.txt", "g1\n")
    mods = make_root(fake_7z, tmp_path, "mods")
    _write(mods / "passwords.txt", "f1\n")
    entry_id = ui.add(mods)
    assert ui.folder(entry_id).stale_text == ""  # waiting

    ui.controller.start()

    assert states(ui.controller) == [("mods", "done")]
    assert ui.folder(entry_id).stale_text == ""

    ui.editors.add_global_password("g2")  # f1 was #2 in the result, is #3 now

    assert ui.shown(entry_id) == [("#3", "f1")]
    assert ui.folder(entry_id).stale_text == STALE


def test_list_that_is_the_same_again_matches_again(ui, fake_7z, tmp_path):
    mods = make_root(fake_7z, tmp_path, "mods")
    entry_id = ui.add(mods)
    ui.controller.start()

    ui.editors.add_folder_password(entry_id, "later")
    assert ui.folder(entry_id).stale_text == STALE
    ui.editors.remove_folder_password(entry_id, "later")

    assert ui.folder(entry_id).stale_text == ""


def test_edits_before_the_entry_finished_do_not_count(ui, fake_7z, tmp_path):
    mods = make_root(fake_7z, tmp_path, "mods")
    other = make_root(fake_7z, tmp_path, "other")
    entry_id = ui.add(mods)
    other_id = ui.add(other)
    entry = ui.controller.entry(entry_id)
    when(
        ui.controller,
        lambda: entry.live is not None,
        lambda: ui.editors.add_folder_password(entry_id, "during-the-run"),
    )

    ui.controller.start()

    assert states(ui.controller) == [("mods", "done"), ("other", "done")]
    assert ui.folder(entry_id).stale_text == ""
    # Another folder's book is not this entry's list.
    ui.editors.add_folder_password(other_id, "elsewhere")
    assert ui.folder(entry_id).stale_text == ""
    assert ui.folder(other_id).stale_text == STALE


def test_program_folder_entry_says_it_too(ui, fake_7z, program_dir):
    (program_dir / "a.7z").write_bytes(b"dummy")
    fake_7z["contents"]["a.7z"] = {"a.txt": "a"}
    entry_id = ui.add(program_dir)
    ui.controller.start()
    assert ui.folder(entry_id).stale_text == ""

    ui.editors.add_global_password("g1")

    assert ui.folder(entry_id).is_global and ui.folder(entry_id).stale_text == STALE


# ------------------------------
# Telling the views
# ------------------------------


def test_views_are_told_after_each_edit_and_when_an_entry_changes(
    ui, fake_7z, tmp_path
):
    mods = make_root(fake_7z, tmp_path, "mods")
    entry_id = ui.add(mods)
    ui.changes.clear()

    ui.editors.add_folder_password(entry_id, "x")
    assert len(ui.changes) == 1
    ui.editors.add_folder_password(entry_id, "x")  # the note is news as well
    assert len(ui.changes) == 2

    ui.changes.clear()
    ui.controller.start()  # a typed password may have been saved by the run
    assert ui.changes


# ------------------------------
# A long book is shown a page at a time
# ------------------------------


def _rows(count):
    return tuple(
        pb.PasswordRow(password=f"p{n}", number=n, number_text=f"#{n}")
        for n in range(1, count + 1)
    )


def test_a_short_book_is_shown_whole():
    rows = _rows(3)

    assert pb.page_of(rows, pb.ROW_PAGE) == (rows, "")


def test_a_long_book_shows_one_page_and_offers_the_next():
    rows = _rows(pb.ROW_PAGE * 2 + 5)

    shown, more = pb.page_of(rows, pb.ROW_PAGE)

    assert shown == rows[: pb.ROW_PAGE]
    assert more == f"Show {pb.ROW_PAGE} more ({pb.ROW_PAGE + 5} not shown)"
    shown, more = pb.page_of(rows, pb.ROW_PAGE * 2)
    assert len(shown) == pb.ROW_PAGE * 2
    assert more == "Show 5 more (5 not shown)"
