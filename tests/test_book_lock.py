"""Two separate programs saving the same password book lose nothing.

Within one process a book has one `BookFile` and one thread lock; across
processes every save takes an exclusive lock on a file beside the book for
its whole read, merge and replace.
"""

import multiprocessing
import os

import pytest

from deepunzip.classes import PasswordBook as password_book
from deepunzip.classes.PasswordBook import BookFile
from deepunzip.modules import const
from deepunzip.modules.file_utils import read_dir


def _add_many(path: str, prefix: str, count: int) -> None:
    for index in range(count):
        book = BookFile(path)
        book.add(f"{prefix}-{index}")
        book.save()


def test_two_processes_saving_one_book_keep_every_password(tmp_path):
    path = str(tmp_path / "passwords.txt")
    context = multiprocessing.get_context("spawn")
    workers = [
        context.Process(target=_add_many, args=(path, name, 40))
        for name in ("first", "second")
    ]
    for worker in workers:
        worker.start()
    for worker in workers:
        worker.join(timeout=120)
        assert worker.exitcode == 0

    entries = set(BookFile(path).entries())
    expected = {f"{name}-{i}" for name in ("first", "second") for i in range(40)}
    assert expected <= entries


def _hold_lock(path: str):
    """Take the book's lock the way another program would."""
    return password_book._BookLock(path, timeout=0)


def test_a_save_waits_for_the_lock_and_then_fails_keeping_the_changes(
    monkeypatch, tmp_path
):
    path = tmp_path / "passwords.txt"
    path.write_text("alpha\n", encoding="utf-8")
    book = BookFile(path)
    book.add("beta")
    monkeypatch.setattr(password_book, "LOCK_TIMEOUT", 0.3)

    context = multiprocessing.get_context("spawn")
    ready = context.Event()
    release = context.Event()
    holder = context.Process(target=_hold_in_child, args=(str(path), ready, release))
    holder.start()
    try:
        assert ready.wait(30)
        with pytest.raises(OSError):
            book.save()
    finally:
        release.set()
        holder.join(timeout=30)

    assert path.read_text(encoding="utf-8") == "alpha\n"
    assert book.has_unsaved_changes()
    book.save()  # the lock is free again
    assert path.read_text(encoding="utf-8") == "alpha\nbeta\n"


def _hold_in_child(path: str, ready, release) -> None:
    with _hold_lock(path):
        ready.set()
        release.wait(60)


def test_the_lock_file_is_beside_the_book_and_is_kept(tmp_path):
    path = tmp_path / "passwords.txt"
    book = BookFile(path)
    book.add("alpha")
    book.save()

    lock = tmp_path / (const.LOCK_PREFIX + "passwords.txt")
    assert lock.exists()
    book.add("beta")
    book.save()
    assert lock.exists()


def test_a_scan_skips_the_lock_file(tmp_path):
    (tmp_path / (const.LOCK_PREFIX + "passwords.txt")).write_bytes(b"")
    (tmp_path / "a.7z").write_bytes(b"7z")

    found = [os.path.basename(p) for p in read_dir([str(tmp_path)])]

    assert found == ["a.7z"]


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symbolic links")
def test_a_link_at_the_lock_name_refuses_the_save(tmp_path):
    path = tmp_path / "passwords.txt"
    victim = tmp_path / "victim.txt"
    victim.write_text("do not touch\n", encoding="utf-8")
    try:
        os.symlink(victim, tmp_path / (const.LOCK_PREFIX + "passwords.txt"))
    except OSError:
        pytest.skip("symbolic links are not allowed here")
    book = BookFile(path)
    book.add("alpha")

    with pytest.raises(OSError):
        book.save()

    assert victim.read_text(encoding="utf-8") == "do not touch\n"
    assert book.has_unsaved_changes()


def test_move_to_global_takes_each_lock_in_turn(monkeypatch, program_dir, tmp_path):
    """The global book's lock is released before the folder book's is taken."""
    from deepunzip.classes.PasswordBook import PasswordBooks

    held: list[str] = []
    most = [0]
    real = password_book._BookLock

    class Recording(real):  # type: ignore[misc, valid-type]
        def __enter__(self):
            result = super().__enter__()
            held.append(self.lock_path)
            most[0] = max(most[0], len(held))
            return result

        def __exit__(self, *exc):
            held.remove(self.lock_path)
            return super().__exit__(*exc)

    monkeypatch.setattr(password_book, "_BookLock", Recording)
    root = tmp_path / "root"
    root.mkdir()
    (root / "passwords.txt").write_text("secret\n", encoding="utf-8")
    view = PasswordBooks().for_root(str(root))

    view.move_to_global("secret")

    assert most[0] == 1 and held == []
    assert "secret" in BookFile(program_dir / "passwords.txt").entries()
    assert "secret" not in BookFile(root / "passwords.txt").entries()


def test_a_save_with_a_short_timeout_fails_fast_as_busy(tmp_path):
    """The window's editors must not wait: a busy book fails at once."""
    import time

    path = tmp_path / "passwords.txt"
    path.write_text("alpha\n", encoding="utf-8")
    book = BookFile(path)
    book.add("beta")
    context = multiprocessing.get_context("spawn")
    ready = context.Event()
    release = context.Event()
    holder = context.Process(target=_hold_in_child, args=(str(path), ready, release))
    holder.start()
    try:
        assert ready.wait(30)
        started = time.monotonic()
        with pytest.raises(password_book.BookBusyError):
            book.save(timeout=0.05)
        assert time.monotonic() - started < 2
    finally:
        release.set()
        holder.join(timeout=30)

    assert book.has_unsaved_changes()


def test_a_save_waiting_for_another_program_does_not_hold_up_this_one(tmp_path):
    """The engine's save may wait up to LOCK_TIMEOUT for another program; the
    window's reads and short editor saves on the same book must not wait
    behind it on the book's in-process lock."""
    import threading
    import time

    path = tmp_path / "passwords.txt"
    path.write_text("alpha\n", encoding="utf-8")
    book = BookFile(path)
    book.add("beta")
    context = multiprocessing.get_context("spawn")
    ready = context.Event()
    release = context.Event()
    holder = context.Process(target=_hold_in_child, args=(str(path), ready, release))
    holder.start()
    worker = threading.Thread(target=book.save, daemon=True)  # waits ~10 s
    try:
        assert ready.wait(30)
        worker.start()
        time.sleep(0.2)  # the worker is now waiting for the other program

        started = time.monotonic()
        assert book.entries() == ["alpha", "beta"]
        assert time.monotonic() - started < 1
        with pytest.raises(password_book.BookBusyError):
            book.edit(add="gamma", timeout=0.5)
        assert time.monotonic() - started < 2
    finally:
        release.set()
        holder.join(timeout=30)
        worker.join(timeout=30)

    assert not worker.is_alive()
    saved = BookFile(path).entries()
    assert saved[:2] == ["alpha", "beta"]


def test_an_edit_that_could_not_take_the_lock_is_never_saved(tmp_path):
    """An editor's edit that timed out is not staged in the shared book, so
    the engine's save that then gets the lock does not write it."""
    import threading
    import time

    path = tmp_path / "passwords.txt"
    path.write_text("alpha\n", encoding="utf-8")
    book = BookFile(path)
    book.add("learned")  # the engine's pending password
    context = multiprocessing.get_context("spawn")
    ready = context.Event()
    release = context.Event()
    holder = context.Process(target=_hold_in_child, args=(str(path), ready, release))
    holder.start()
    worker = threading.Thread(target=book.save, daemon=True)
    try:
        assert ready.wait(30)
        worker.start()
        time.sleep(0.2)
        with pytest.raises(password_book.BookBusyError):
            book.edit(add="typed", timeout=0.2)
        with pytest.raises(password_book.BookBusyError):
            book.edit(remove="alpha", timeout=0.2)
        assert book.entries() == ["alpha", "learned"]
    finally:
        release.set()
        holder.join(timeout=30)
        worker.join(timeout=30)

    assert BookFile(path).entries() == ["alpha", "learned"]
    assert book.entries() == ["alpha", "learned"]


def test_an_edit_adds_or_removes_and_saves_under_the_lock(tmp_path):
    path = tmp_path / "passwords.txt"
    path.write_text("alpha\n", encoding="utf-8")
    book = BookFile(path)

    assert book.edit(add="beta")[0] is True
    assert book.edit(add="beta")[0] is False  # already there: nothing saved
    assert book.edit(remove="alpha")[0] is True
    with pytest.raises(ValueError):
        book.edit(remove="missing")

    assert path.read_text(encoding="utf-8") == "beta\n"
    assert not book.has_unsaved_changes()


def test_an_edit_whose_save_fails_is_taken_back(monkeypatch, tmp_path):
    path = tmp_path / "passwords.txt"
    path.write_text("alpha\n", encoding="utf-8")
    book = BookFile(path)

    def refuse(*args, **kwargs):
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(password_book, "write_text_atomic", refuse)
    with pytest.raises(PermissionError):
        book.edit(add="beta")
    with pytest.raises(PermissionError):
        book.edit(remove="alpha")

    assert book.entries() == ["alpha"]
    assert not book.has_unsaved_changes()
