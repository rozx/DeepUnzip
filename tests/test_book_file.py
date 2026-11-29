"""One passwords.txt as an object: merge save, backup, thread safety."""

import os
import stat
import threading

import pytest

from deepunzip.classes.PasswordBook import BookFile
from deepunzip.modules.const import LOCK_PREFIX


def _link(link, target):
    """Make a symbolic link, or skip where this account may not."""
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links are not allowed here")


def _book(tmp_path, text=None, encoding="utf-8"):
    path = tmp_path / "passwords.txt"
    if text is not None:
        path.write_bytes(text.encode(encoding))
    return BookFile(str(path)), path


def test_entries_keep_file_order_without_duplicates(tmp_path):
    book, _ = _book(tmp_path, "zz\naa\n# note\nzz\n\nmm\n")

    assert book.entries() == ["zz", "aa", "mm"]
    assert not book.has_unsaved_changes()


def test_missing_file_is_an_empty_book_and_is_not_created(tmp_path):
    book, path = _book(tmp_path)

    assert book.entries() == []
    assert book.save() is None
    assert not path.exists()


def test_first_add_creates_the_file(tmp_path):
    book, path = _book(tmp_path)

    assert book.add("first") is True
    book.save()

    assert path.read_text(encoding="utf-8") == "first\n"
    assert not book.has_unsaved_changes()


def test_add_ignores_empty_and_known_passwords(tmp_path):
    book, _ = _book(tmp_path, "alpha\n")

    assert book.add("") is False
    assert book.add("alpha") is False
    assert not book.has_unsaved_changes()


def test_remove_unknown_password_is_an_error(tmp_path):
    book, _ = _book(tmp_path, "alpha\n")

    with pytest.raises(ValueError):
        book.remove("missing")


def test_removing_a_pending_add_leaves_nothing_to_save(tmp_path):
    book, path = _book(tmp_path, "alpha\n")
    book.add("beta")

    book.remove("beta")

    assert book.entries() == ["alpha"]
    assert not book.has_unsaved_changes()
    assert book.save() is None
    assert path.read_text(encoding="utf-8") == "alpha\n"


def test_save_keeps_comments_blank_lines_and_order(tmp_path):
    original = "# common\nalpha\n\n# only this pack\nbeta\n"
    book, path = _book(tmp_path, original)

    book.remove("alpha")
    book.add("gamma")
    book.save()

    assert path.read_text(encoding="utf-8") == (
        "# common\n\n# only this pack\nbeta\ngamma\n"
    )
    assert book.entries() == ["beta", "gamma"]


def test_a_line_added_by_hand_survives_an_add_and_a_remove(tmp_path):
    book, path = _book(tmp_path, "alpha\nold\n")
    path.write_text("alpha\nold\nby-hand\n", encoding="utf-8")

    book.add("beta")
    book.remove("old")
    book.save()

    assert path.read_text(encoding="utf-8") == "alpha\nby-hand\nbeta\n"
    # After a save the list is the file's list.
    assert book.entries() == ["alpha", "by-hand", "beta"]


def test_a_password_added_by_hand_and_by_the_tool_is_written_once(tmp_path):
    book, path = _book(tmp_path, "alpha\n")
    path.write_text("alpha\nbeta\n", encoding="utf-8")

    book.add("beta")
    book.save()

    assert path.read_text(encoding="utf-8") == "alpha\nbeta\n"


def test_save_without_changes_does_not_touch_the_file(tmp_path):
    data = "﻿密码\n\n123456\n".encode("utf-16-le")
    path = tmp_path / "passwords.txt"
    path.write_bytes(data)
    book = BookFile(str(path))

    assert book.save() is None

    assert path.read_bytes() == data


def test_failed_save_leaves_the_old_file_and_the_pending_changes(monkeypatch, tmp_path):
    book, path = _book(tmp_path, "alpha\n")
    book.add("beta")

    def fail(src, dst):
        raise PermissionError("Permission denied")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError):
        book.save()

    assert path.read_text(encoding="utf-8") == "alpha\n"
    # Only the book (and its lock, kept by design): no half-written file.
    assert sorted(os.listdir(tmp_path)) == [
        LOCK_PREFIX + "passwords.txt",
        "passwords.txt",
    ]
    assert book.has_unsaved_changes()
    # The password is still tried: it stays in the list until it is saved.
    assert book.entries() == ["alpha", "beta"]


def test_hash_passwords_round_trip(tmp_path):
    book, path = _book(tmp_path, "# my book\nplain\n")

    book.add("#abc")
    book.add("\\#def")
    book.save()

    assert path.read_text(encoding="utf-8").splitlines() == [
        "# my book",
        "plain",
        "\\#abc",
        "\\\\#def",
    ]
    assert BookFile(str(path)).entries() == ["plain", "#abc", "\\#def"]


def test_legacy_code_page_is_backed_up_before_the_first_rewrite(tmp_path):
    original = "密码\n123456\n".encode("gbk")
    path = tmp_path / "passwords.txt"
    path.write_bytes(original)
    book = BookFile(str(path))
    assert book.entries() == ["密码", "123456"]

    book.add("new")
    report = book.save()

    backup = tmp_path / "passwords.txt.bak"
    assert report is not None and report.backup == str(backup)
    assert backup.read_bytes() == original
    assert path.read_text(encoding="utf-8") == "密码\n123456\nnew\n"

    # The file is UTF-8 now: a later save makes no second backup.
    backup.write_bytes(b"keep me")
    book.add("newer")
    assert book.save().backup is None
    assert backup.read_bytes() == b"keep me"


def test_the_backup_is_created_owner_only(monkeypatch, tmp_path):
    """On Windows a plain os.open would give the backup the folder's
    inherited access; it goes through the private creator, owner-only (the
    book's list is not read by path after its bytes were, so a book replaced
    in between cannot lend the backup its access)."""
    from deepunzip.modules import utils

    path = tmp_path / "passwords.txt"
    path.write_bytes("密码\n".encode("gbk"))
    book = BookFile(str(path))
    calls = []
    real = utils.create_private

    def recording(target, source):
        calls.append((target, source))
        return real(target, source)

    monkeypatch.setattr(utils, "create_private", recording)
    book.add("new")
    book.save()

    assert calls[0] == (str(path) + ".bak", None)


@pytest.mark.skipif(os.name != "nt", reason="Windows access lists")
def test_a_windows_backup_is_owner_only(tmp_path):
    import subprocess

    from deepunzip.modules import utils

    path = tmp_path / "passwords.txt"
    path.write_bytes("密码\n".encode("gbk"))
    subprocess.run(
        ["icacls", str(path), "/inheritance:r", "/grant:r", "*S-1-3-4:(F)"],
        check=True,
        capture_output=True,
    )
    before = utils._path_sddl(str(path))
    book = BookFile(str(path))
    book.add("new")
    book.save()

    backup = str(path) + ".bak"
    assert _access(utils._path_sddl(backup)) == _access("D:P(A;;FA;;;OW)")
    assert before  # the book's own list is left as it was


def test_an_existing_backup_is_never_overwritten(tmp_path):
    path = tmp_path / "passwords.txt"
    path.write_bytes("密码\n".encode("gbk"))
    backup = tmp_path / "passwords.txt.bak"
    backup.write_bytes(b"older backup")
    book = BookFile(str(path))

    book.add("new")
    report = book.save()

    assert report.backup is None
    assert backup.read_bytes() == b"older backup"


def test_utf8_book_gets_no_backup(tmp_path):
    book, path = _book(tmp_path, "密码\n")

    book.add("new")
    report = book.save()

    assert report.backup is None
    assert not (tmp_path / "passwords.txt.bak").exists()


def test_big5_book_is_read_as_gbk_today_but_the_backup_keeps_it(tmp_path):
    """Known limitation: GBK is tried first and accepts Big5 bytes."""
    original = "密碼測試\n".encode("big5")
    path = tmp_path / "passwords.txt"
    path.write_bytes(original)
    book = BookFile(str(path))

    assert book.entries() != ["密碼測試"]

    book.add("new")
    book.save()

    assert (tmp_path / "passwords.txt.bak").read_bytes() == original


def test_growth_counts_additions_only(tmp_path):
    book, path = _book(tmp_path, "alpha\n")
    start = book.growth

    book.add("beta")
    after_add = book.growth
    book.remove("alpha")
    after_remove = book.growth
    book.add("beta")

    assert after_add == start + 1
    assert after_remove == after_add
    assert book.growth == after_add


def test_a_hand_added_line_found_at_save_counts_as_growth(tmp_path):
    book, path = _book(tmp_path, "alpha\n")
    path.write_text("alpha\nby-hand\n", encoding="utf-8")
    book.add("beta")
    before = book.growth

    book.save()

    assert book.growth > before


def test_reads_and_edits_from_two_threads(tmp_path):
    book, _ = _book(tmp_path, "seed\n")
    errors = []

    def writer():
        try:
            for index in range(300):
                book.add(f"w{index}")
        except Exception as exc:  # pragma: no cover - reported below
            errors.append(exc)

    def reader():
        try:
            for _ in range(300):
                entries = book.entries()
                assert entries[0] == "seed"
                assert len(entries) == len(set(entries))
        except Exception as exc:  # pragma: no cover - reported below
            errors.append(exc)

    threads = [threading.Thread(target=writer), threading.Thread(target=reader)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()

    assert errors == []
    assert len(book.entries()) == 301


# ---------- review findings: what a save must never lose or expose ----------

posix_only = pytest.mark.skipif(os.name == "nt", reason="POSIX permissions")


def test_save_refuses_when_the_book_cannot_be_read_again(monkeypatch, tmp_path):
    """An unreadable book is not an empty one: replacing it would erase it."""
    book, path = _book(tmp_path, "old-secret\n")
    book.add("new-secret")
    real_open = open

    def refuse(file, mode="r", *args, **kwargs):
        if str(file) == str(path) and "r" in mode:
            raise PermissionError("Permission denied")
        return real_open(file, mode, *args, **kwargs)

    monkeypatch.setattr("builtins.open", refuse)
    with pytest.raises(PermissionError):
        book.save()
    monkeypatch.undo()

    assert path.read_text(encoding="utf-8") == "old-secret\n"
    assert book.has_unsaved_changes()
    assert book.entries() == ["old-secret", "new-secret"]


@posix_only
def test_save_keeps_a_private_book_private(tmp_path):
    book, path = _book(tmp_path, "secret\n")
    path.chmod(0o600)
    old_umask = os.umask(0o022)
    try:
        book.add("another")
        book.save()
    finally:
        os.umask(old_umask)

    assert path.stat().st_mode & 0o777 == 0o600


@posix_only
def test_save_makes_a_shared_book_owner_only(tmp_path):
    """Group and other bits are not restored: they can stand for an access
    list (a named user through the group mask) the replacement would not
    carry. The owner's own access is kept; nobody gains any."""
    book, path = _book(tmp_path, "secret\n")
    path.chmod(0o640)

    book.add("another")
    book.save()

    assert path.stat().st_mode & 0o777 == 0o600


@posix_only
def test_a_new_book_is_readable_by_its_owner_only(tmp_path):
    book, path = _book(tmp_path)

    book.add("first")
    book.save()

    assert path.stat().st_mode & 0o777 == 0o600


@posix_only
def test_a_link_at_the_staging_name_is_not_followed(tmp_path):
    book, path = _book(tmp_path, "alpha\n")
    victim = tmp_path / "victim.txt"
    victim.write_text("do not touch\n", encoding="utf-8")
    _link(tmp_path / "passwords.txt.tmp", victim)

    book.add("beta")
    book.save()

    assert victim.read_text(encoding="utf-8") == "do not touch\n"
    assert path.read_text(encoding="utf-8") == "alpha\nbeta\n"
    assert (tmp_path / "passwords.txt.tmp").is_symlink()


def test_a_failed_save_removes_only_its_own_staging_file(monkeypatch, tmp_path):
    book, path = _book(tmp_path, "alpha\n")
    book.add("beta")
    staged: list[str] = []

    def fail(src, dst):
        # Someone else's file now has the staging name: it is not ours.
        staged.append(src)
        os.rename(src, str(tmp_path / "ours-moved-away"))
        with open(src, "w", encoding="utf-8") as handle:
            handle.write("someone else's\n")
        raise PermissionError("Permission denied")

    monkeypatch.setattr(os, "replace", fail)
    with pytest.raises(OSError):
        book.save()
    monkeypatch.undo()

    staging = tmp_path / os.path.basename(staged[0])
    assert staging.read_text(encoding="utf-8") == "someone else's\n"


@posix_only
def test_a_book_linked_to_a_file_in_its_own_folder_is_written_through(tmp_path):
    target = tmp_path / "shared-passwords.txt"
    target.write_text("shared\n", encoding="utf-8")
    link = tmp_path / "passwords.txt"
    _link(link, target)
    book = BookFile(str(link))

    book.add("added")
    book.save()

    assert link.is_symlink()
    assert target.read_text(encoding="utf-8") == "shared\nadded\n"


@posix_only
def test_a_book_linked_outside_its_folder_is_read_but_never_written(tmp_path):
    elsewhere = tmp_path / "elsewhere"
    elsewhere.mkdir()
    target = elsewhere / "notes.txt"
    target.write_text("shared\n", encoding="utf-8")
    folder = tmp_path / "input"
    folder.mkdir()
    link = folder / "passwords.txt"
    _link(link, target)
    book = BookFile(str(link))

    assert book.entries() == ["shared"]
    book.add("added")
    with pytest.raises(OSError):
        book.save()

    assert link.is_symlink()
    assert target.read_text(encoding="utf-8") == "shared\n"
    assert book.has_unsaved_changes()


@posix_only
def test_the_backup_of_a_private_book_is_private(tmp_path):
    path = tmp_path / "passwords.txt"
    path.write_bytes("密码\n".encode("gbk"))
    path.chmod(0o600)
    book = BookFile(str(path))
    old_umask = os.umask(0o022)
    try:
        book.add("new")
        report = book.save()
    finally:
        os.umask(old_umask)

    backup = tmp_path / "passwords.txt.bak"
    assert report.backup == str(backup)
    assert backup.stat().st_mode & 0o777 == 0o600


@posix_only
def test_a_link_at_the_backup_name_is_never_written_through(tmp_path):
    path = tmp_path / "passwords.txt"
    path.write_bytes("密码\n".encode("gbk"))
    victim = tmp_path / "victim.txt"
    victim.write_text("do not touch\n", encoding="utf-8")
    _link(tmp_path / "passwords.txt.bak", victim)
    book = BookFile(str(path))

    book.add("new")
    report = book.save()

    assert report.backup is None
    assert victim.read_text(encoding="utf-8") == "do not touch\n"


def test_save_with_keep_writes_a_password_the_file_lost(tmp_path):
    """The object believes a password is saved; the file says otherwise."""
    book, path = _book(tmp_path, "alpha\nbeta\n")
    path.write_text("alpha\n", encoding="utf-8")  # removed by another program

    assert book.save(keep=("beta",)) is not None
    assert path.read_text(encoding="utf-8") == "alpha\nbeta\n"


def test_save_with_keep_does_not_rewrite_a_file_that_has_it(tmp_path):
    book, path = _book(tmp_path, "alpha\n")
    before = path.stat().st_mtime_ns

    assert book.save(keep=("alpha",)) is None
    assert path.stat().st_mtime_ns == before


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="named pipes are POSIX")
def test_a_named_pipe_in_the_book_slot_loads_as_empty_without_blocking(tmp_path):
    pipe = tmp_path / "passwords.txt"
    os.mkfifo(pipe)
    loaded: list[list[str]] = []
    worker = threading.Thread(
        target=lambda: loaded.append(BookFile(pipe).entries()), daemon=True
    )
    worker.start()
    worker.join(timeout=5)
    if worker.is_alive():
        # Unblock the reader so the test process can exit.
        with open(pipe, "w"):
            pass
        pytest.fail("opening a named pipe as a password book blocked")
    assert loaded == [[]]


@pytest.mark.skipif(not hasattr(os, "mkfifo"), reason="named pipes are POSIX")
def test_a_save_does_not_replace_a_named_pipe_in_the_book_slot(tmp_path):
    pipe = tmp_path / "passwords.txt"
    os.mkfifo(pipe)
    book = BookFile(pipe)
    book.add("new-secret")

    with pytest.raises(OSError):
        book.save()

    assert stat.S_ISFIFO(os.lstat(pipe).st_mode)
    assert book.has_unsaved_changes()


def test_a_live_staging_file_of_another_writer_is_left_alone(tmp_path):
    """Another save may be writing `<book>.tmp` right now: never remove it."""
    book, path = _book(tmp_path, "alpha\n")
    other = tmp_path / "passwords.txt.tmp"
    other.write_text("another writer's save\n", encoding="utf-8")

    book.add("beta")
    book.save()

    assert path.read_text(encoding="utf-8") == "alpha\nbeta\n"
    assert other.read_text(encoding="utf-8") == "another writer's save\n"
    leftovers = [p.name for p in tmp_path.iterdir() if p.name.endswith(".tmp")]
    assert leftovers == ["passwords.txt.tmp"]


def test_an_oversized_book_loads_empty_and_is_never_rewritten(monkeypatch, tmp_path):
    from deepunzip.classes import PasswordBook as module

    monkeypatch.setattr(module, "MAX_BOOK_BYTES", 16)
    book, path = _book(tmp_path, "a-long-password-line\nanother\n")

    assert book.entries() == []
    book.add("new")
    with pytest.raises(OSError):
        book.save()
    assert path.read_text(encoding="utf-8") == "a-long-password-line\nanother\n"
    assert book.has_unsaved_changes()


def test_staging_mode_is_owner_only():
    from types import SimpleNamespace

    from deepunzip.modules import utils

    assert utils._staging_mode(SimpleNamespace(st_mode=0o100640)) == 0o600
    assert utils._staging_mode(SimpleNamespace(st_mode=0o100400)) == 0o400
    assert utils._staging_mode(SimpleNamespace(st_mode=0o100777)) == 0o700
    assert utils._staging_mode(None) == 0o600


def test_a_save_works_where_fchmod_exists_but_fchown_does_not(monkeypatch, tmp_path):
    """Windows on Python 3.13 has os.fchmod but no os.fchown."""
    if not hasattr(os, "fchmod"):
        monkeypatch.setattr(os, "fchmod", lambda fd, mode: None, raising=False)
    monkeypatch.delattr(os, "fchown", raising=False)
    book, path = _book(tmp_path, "alpha\n")

    book.add("beta")
    book.save()

    assert path.read_text(encoding="utf-8") == "alpha\nbeta\n"


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symbolic links")
def test_a_link_made_after_the_save_target_was_approved_is_not_followed(
    monkeypatch, tmp_path
):
    """The approved file is replaced as an entry: a link put at its name
    while the save merges is replaced, never written through."""
    from deepunzip.classes import PasswordBook as module

    folder = tmp_path / "mods"
    folder.mkdir()
    book, path = _book(folder, "alpha\n")
    outside = tmp_path / "outside.txt"
    outside.write_text("unrelated\n", encoding="utf-8")
    _link(tmp_path / "probe", outside)  # skips where links are not allowed
    real_read = module._read_lines

    def read_then_swap(target, strict=False):
        result = real_read(target, strict=strict)
        os.remove(path)
        os.symlink(outside, path)
        return result

    monkeypatch.setattr(module, "_read_lines", read_then_swap)
    book.add("beta")
    book.save()

    assert outside.read_text(encoding="utf-8") == "unrelated\n"
    assert not os.path.islink(path)
    assert path.read_text(encoding="utf-8") == "alpha\nbeta\n"


def _track_staging(monkeypatch):
    """Record each `_create_staging` call: (source, staging path, fd)."""
    from deepunzip.modules import utils

    calls: list[tuple] = []
    real = utils._create_staging

    def tracking(directory, source):
        fd, name = real(directory, source)
        calls.append((source, name, fd, os.path.getsize(name)))
        return fd, name

    monkeypatch.setattr(utils, "_create_staging", tracking)
    return calls


def test_the_staging_file_is_created_with_the_books_security(monkeypatch, tmp_path):
    """The replaced book is the security source of the staging file from its
    creation, before any password is written (Windows: its access list)."""
    from deepunzip.modules import utils

    book, path = _book(tmp_path, "alpha\n")
    calls = _track_staging(monkeypatch)
    book.add("beta")
    book.save()

    [(source, name, _fd, size)] = calls
    assert os.path.samefile(source, path)
    assert os.path.basename(name).startswith(utils.STAGING_PREFIX)
    assert size == 0
    assert path.read_text(encoding="utf-8") == "alpha\nbeta\n"


def test_a_new_book_is_staged_owner_only(monkeypatch, tmp_path):
    calls = _track_staging(monkeypatch)
    book, path = _book(tmp_path)
    book.add("first")
    book.save()

    [(source, _name, _fd, _size)] = calls
    assert source is None  # no book to copy: owner-only on every platform
    assert path.read_text(encoding="utf-8") == "first\n"


def test_a_save_whose_staging_file_cannot_be_secured_is_refused(monkeypatch, tmp_path):
    from deepunzip.modules import utils

    book, path = _book(tmp_path, "alpha\n")

    def refuse(directory, source):
        raise OSError("access list not copied")

    monkeypatch.setattr(utils, "_create_staging", refuse)
    book.add("beta")
    with pytest.raises(OSError):
        book.save()

    assert path.read_text(encoding="utf-8") == "alpha\n"
    assert book.has_unsaved_changes()
    # No staging file is left; the lock file stays beside the book by design.
    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(
        [LOCK_PREFIX + "passwords.txt", "passwords.txt"]
    )


def test_a_failed_save_closes_its_staging_file_before_removing_it(
    monkeypatch, tmp_path
):
    """Windows cannot remove a file that is still open."""
    from deepunzip.modules import utils

    book, path = _book(tmp_path, "alpha\n")
    calls = _track_staging(monkeypatch)

    def fail(*args):
        raise OSError("mode not set")

    monkeypatch.setattr(utils, "_set_staging_mode", fail)
    book.add("beta")
    with pytest.raises(OSError):
        book.save()

    [(_source, name, fd, _size)] = calls
    with pytest.raises(OSError):
        os.fstat(fd)  # closed
    assert not os.path.exists(name)
    assert path.read_text(encoding="utf-8") == "alpha\n"


def _sharing_violation() -> PermissionError:
    error = PermissionError(13, "being used by another process")
    error.winerror = 32  # ERROR_SHARING_VIOLATION, as Windows reports it
    return error


def test_a_replace_blocked_by_a_reader_is_tried_again(monkeypatch, tmp_path):
    """Windows refuses to replace a file another program has open for
    reading (a sharing violation); the save waits briefly and tries again."""
    from deepunzip.modules import utils

    source = tmp_path / "staged"
    source.write_text("new\n", encoding="utf-8")
    target = tmp_path / "book"
    target.write_text("old\n", encoding="utf-8")
    attempts: list[int] = []
    real_replace = os.replace

    def busy_twice(src, dst):
        attempts.append(1)
        if len(attempts) <= 2:
            raise _sharing_violation()
        real_replace(src, dst)

    monkeypatch.setattr(utils.os, "replace", busy_twice)
    monkeypatch.setattr(utils.time, "sleep", lambda seconds: None)

    utils._replace(str(source), str(target), retry_sharing=True)

    assert len(attempts) == 3
    assert target.read_text(encoding="utf-8") == "new\n"


def test_a_replace_that_stays_blocked_gives_up(monkeypatch, tmp_path):
    from deepunzip.modules import utils

    def always_busy(src, dst):
        raise _sharing_violation()

    monkeypatch.setattr(utils.os, "replace", always_busy)
    monkeypatch.setattr(utils.time, "sleep", lambda seconds: None)

    with pytest.raises(PermissionError):
        utils._replace(str(tmp_path / "a"), str(tmp_path / "b"), retry_sharing=True)


def test_a_replace_is_tried_once_off_windows(monkeypatch, tmp_path):
    from deepunzip.modules import utils

    attempts: list[int] = []

    def busy(src, dst):
        attempts.append(1)
        raise PermissionError(13, "Permission denied")

    monkeypatch.setattr(utils.os, "replace", busy)
    with pytest.raises(PermissionError):
        utils._replace(str(tmp_path / "a"), str(tmp_path / "b"), retry_sharing=False)
    assert attempts == [1]


def _access(sddl: str) -> str:
    """A DACL string without the auto-inherited bookkeeping flag (AI); every
    other flag and entry counts. The staging code compares the same way."""
    from deepunzip.modules import utils

    return utils._without_auto_inherited(sddl)


def test_the_access_comparison_ignores_only_the_auto_inherited_flag():
    assert _access("D:PAI(A;;FA;;;SY)") == _access("D:P(A;;FA;;;SY)")
    assert _access("D:AI(A;;FA;;;SY)") != _access("D:P(A;;FA;;;SY)")
    assert _access("D:P(A;;FA;;;SY)") != _access("D:P(A;;FA;;;BA)")
    assert _access("D:PAR(A;;FA;;;SY)") != _access("D:P(A;;FA;;;SY)")  # AR kept
    assert _access("D:NO_ACCESS_CONTROL") != _access("D:")  # null vs empty


@pytest.mark.skipif(os.name != "nt", reason="Windows access lists")
def test_a_save_keeps_the_windows_access_list_of_the_book(tmp_path):
    from deepunzip.modules import utils

    book, path = _book(tmp_path, "alpha\n")
    subprocess_run = __import__("subprocess").run
    # A protected list that differs from the folder's inherited one.
    subprocess_run(
        ["icacls", str(path), "/inheritance:r", "/grant:r", "*S-1-3-4:(F)"],
        check=True,
        capture_output=True,
    )
    before = utils._dacl_string(str(path))

    book.add("beta")
    book.save()

    # Same entries, still protected. The "AI" (auto-inherited) flag is only
    # bookkeeping for propagation and has no effect on a protected list.
    assert _access(utils._dacl_string(str(path))) == _access(before)
    assert path.read_text(encoding="utf-8") == "alpha\nbeta\n"


@pytest.mark.skipif(os.name != "nt", reason="Windows access lists")
def test_a_new_windows_book_is_owner_only(tmp_path):
    from deepunzip.modules import utils

    book, path = _book(tmp_path)
    book.add("first")
    book.save()

    acl = utils._dacl_string(str(path))
    assert acl.startswith("D:P")  # protected: the folder's entries are not added
    assert "OW" in acl


@pytest.mark.skipif(os.name != "nt", reason="Windows access lists")
def test_a_windows_book_that_inherits_keeps_a_protected_copy_of_its_list(
    tmp_path,
):
    """The accepted trade-off: the saved book gets every entry it had, now
    protected, so later changes on its folder no longer reach it, but
    nothing its folder grants is ever added to it."""
    from deepunzip.modules import utils

    book, path = _book(tmp_path, "alpha\n")
    before = utils._dacl_string(str(path))
    assert not before.startswith("D:P")

    book.add("beta")
    book.save()

    after = utils._dacl_string(str(path))
    assert after.startswith("D:P")
    assert utils._plain_entries(after) == utils._plain_entries(before)
    assert path.read_text(encoding="utf-8") == "alpha\nbeta\n"
