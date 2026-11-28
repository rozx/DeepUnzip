"""One passwords.txt as an object: merge save, backup, thread safety."""

import os
import threading

import pytest

from deepunzip.classes.PasswordBook import BookFile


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
    assert os.listdir(tmp_path) == ["passwords.txt"]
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
