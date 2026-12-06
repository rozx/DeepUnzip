import codecs
import os
import sys
from pathlib import Path

import pytest

from deepunzip.classes.PasswordBook import PasswordBooks
from deepunzip.modules import program_folder
from deepunzip.modules.password_util import open_books
from typer.testing import CliRunner

import deepunzip.main as main


@pytest.mark.parametrize("frozen", [False, True])
def test_password_book_uses_tool_directory_across_working_directories(
    monkeypatch, tmp_path, frozen
):
    tool = tmp_path / "tool"
    target = tmp_path / "archives"
    working = tmp_path / "working"
    bundle = tmp_path / "bundle"
    for directory in (tool, target, working, bundle):
        directory.mkdir()
    (bundle / "passwords.txt").write_text("embedded-decoy\n", encoding="utf-8")
    monkeypatch.setattr(sys, "_MEIPASS", str(bundle), raising=False)
    global_book = tool / "passwords.txt"
    global_book.write_text("全局密码\n", encoding="utf-8")
    target_book = target / "passwords.txt"
    target_book.write_text("目标密码\n", encoding="utf-8")
    cwd_book = working / "passwords.txt"
    cwd_book.write_text("unrelated\n", encoding="utf-8")
    # The real resolution, fed with a fake install: never _MEIPASS or CWD.
    monkeypatch.setattr(
        program_folder,
        "program_folder",
        lambda: program_folder.resolve_program_folder(
            frozen=frozen,
            executable=str(tool / "deepunzip.exe"),
            module_file=str(tool / "deepunzip/modules/program_folder.py"),
            platform=sys.platform,
        ),
    )
    monkeypatch.chdir(working)

    book = open_books().for_root(str(target))
    assert set(book.get_passwords()) == {"全局密码", "目标密码"}
    book.add_password("新密码")
    monkeypatch.chdir(target)
    book.save_passwords()

    assert set(global_book.read_text(encoding="utf-8").splitlines()) == {
        "全局密码",
        "新密码",
    }
    assert target_book.read_text(encoding="utf-8") == "目标密码\n"
    assert cwd_book.read_text(encoding="utf-8") == "unrelated\n"
    assert not book.has_unsaved_changes()


def test_cli_finishes_when_password_book_is_not_writable(
    monkeypatch, tmp_path, program_dir
):
    books = PasswordBooks()
    books.global_file.add("synthetic-secret")
    original_open = open

    def deny_writes_in_the_program_folder(file, mode="r", *args, **kwargs):
        in_program_folder = (
            isinstance(file, (str, os.PathLike)) and Path(file).parent == program_dir
        )
        if in_program_folder and any(flag in mode for flag in "wax"):
            raise PermissionError("Permission denied")
        return original_open(file, mode, *args, **kwargs)

    original_os_open = os.open

    def deny_creates_in_the_program_folder(file, flags, *args, **kwargs):
        if Path(file).parent == program_dir and flags & os.O_CREAT:
            raise PermissionError("Permission denied")
        return original_os_open(file, flags, *args, **kwargs)

    monkeypatch.setattr("builtins.open", deny_writes_in_the_program_folder)
    monkeypatch.setattr(os, "open", deny_creates_in_the_program_folder)
    monkeypatch.setattr(main.password_util, "open_books", lambda: books)
    monkeypatch.setattr(main.archive_utils, "resolve_seven_zip_path", lambda: "7z")
    result = CliRunner().invoke(main.app, [str(tmp_path)])

    assert result.exit_code == 0, result.output
    assert "Could not save passwords" in result.output
    assert "synthetic-secret" not in result.output
    assert books.global_file.has_unsaved_changes()
    assert os.listdir(program_dir) == []
    assert not (tmp_path / ".unzip-rename-history.tmp.json").exists()


@pytest.mark.parametrize(
    "encoding,bom",
    [
        ("utf-8-sig", b""),
        ("gbk", b""),
        ("gb2312", b""),
        ("utf-16-le", codecs.BOM_UTF16_LE),
        ("utf-16-be", codecs.BOM_UTF16_BE),
    ],
)
def test_password_book_reads_encoded_books_and_strips_bom(
    monkeypatch, tmp_path, encoding, bom
):
    monkeypatch.setattr(program_folder, "program_folder", lambda: tmp_path)
    data = bom + "密码\n\n123456\n密码\n".encode(encoding)
    path = tmp_path / "passwords.txt"
    path.write_bytes(data)
    book = PasswordBooks().for_root(str(tmp_path))
    assert set(book.get_passwords()) == {"密码", "123456"}
    assert not book.has_unsaved_changes()
    book.save_passwords()
    assert path.read_bytes() == data


def _book_in(monkeypatch, tmp_path):
    """The global book alone: the view of the program folder itself."""
    monkeypatch.setattr(program_folder, "program_folder", lambda: tmp_path)
    return PasswordBooks().for_root(str(tmp_path))


def _view_in(monkeypatch, tmp_path, root):
    """The books of input root `root`, with `tmp_path` as the program folder."""
    monkeypatch.setattr(program_folder, "program_folder", lambda: tmp_path)
    return PasswordBooks().for_root(str(root))


def test_password_book_skips_comment_lines(monkeypatch, tmp_path):
    """Issue #22: lines starting with # are comments, not passwords."""
    (tmp_path / "passwords.txt").write_text(
        "# 常用弱口令\n123456\n  # indented comment\n# 这个包专用\nmypassword\n",
        encoding="utf-8",
    )
    target = tmp_path / "archives"
    target.mkdir()
    (target / "passwords.txt").write_text("# only a note\nlocal\n", encoding="utf-8")

    book = _view_in(monkeypatch, tmp_path, target)

    assert set(book.get_passwords()) == {"123456", "mypassword", "local"}


def test_password_book_keeps_file_order_without_duplicates(monkeypatch, tmp_path):
    """Password indexes shown to the user (password #N) must be stable."""
    (tmp_path / "passwords.txt").write_text("zz\naa\nzz\nmm\n", encoding="utf-8")
    target = tmp_path / "archives"
    target.mkdir()
    (target / "passwords.txt").write_text("bb\naa\n", encoding="utf-8")

    book = _view_in(monkeypatch, tmp_path, target)
    book.add_password("cc")

    assert book.get_passwords() == ["zz", "aa", "mm", "cc", "bb"]


def test_password_book_save_keeps_comments_and_order(monkeypatch, tmp_path):
    """Issue #22: saving learned passwords must not erase the user's comments."""
    path = tmp_path / "passwords.txt"
    original = "# 常用弱口令\n123456\n\n# 这个包专用\nmypassword\n"
    path.write_text(original, encoding="utf-8")

    book = _book_in(monkeypatch, tmp_path)
    book.add_passwords(["新密码", "123456"])
    book.save_passwords()

    assert path.read_text(encoding="utf-8") == original + "新密码\n"
    assert not book.has_unsaved_changes()


def test_password_book_save_drops_removed_password_but_keeps_comments(
    monkeypatch, tmp_path
):
    path = tmp_path / "passwords.txt"
    path.write_text("# note\nold\nkeep\n", encoding="utf-8")

    book = _book_in(monkeypatch, tmp_path)
    book.remove_password("old")
    book.save_passwords()

    assert path.read_text(encoding="utf-8") == "# note\nkeep\n"


def test_password_book_escaped_hash_is_a_password(monkeypatch, tmp_path):
    """A literal leading # is written as \\# so it is not read as a comment."""
    (tmp_path / "passwords.txt").write_text(
        "# comment\n\\#abc\n\\\\#def\n", encoding="utf-8"
    )

    book = _book_in(monkeypatch, tmp_path)

    assert set(book.get_passwords()) == {"#abc", "\\#def"}


def test_password_book_learned_hash_passwords_round_trip(monkeypatch, tmp_path):
    """Auto-learned passwords starting with # must survive save + reload."""
    path = tmp_path / "passwords.txt"
    path.write_text("# my book\nplain\n", encoding="utf-8")

    book = _book_in(monkeypatch, tmp_path)
    book.add_passwords(["#abc", "\\#def"])
    book.save_passwords()

    lines = path.read_text(encoding="utf-8").splitlines()
    assert lines[:2] == ["# my book", "plain"]
    assert sorted(lines[2:]) == ["\\#abc", "\\\\#def"]
    reloaded = _book_in(monkeypatch, tmp_path)
    assert set(reloaded.get_passwords()) == {"plain", "#abc", "\\#def"}
