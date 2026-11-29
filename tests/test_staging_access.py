"""The Windows access-list decisions of atomic saves, tested without Windows."""

import os

import pytest

from deepunzip.modules import utils


# ---------- the comparison the tests and the staging code share ----------


def test_only_the_auto_inherited_flag_is_dropped():
    strip = utils._without_auto_inherited
    assert strip("D:PAI(A;;FA;;;SY)") == "D:P(A;;FA;;;SY)"
    assert strip("D:AI(A;;FA;;;SY)") == "D:(A;;FA;;;SY)"
    assert strip("D:PARAI(A;;FA;;;SY)") == "D:PAR(A;;FA;;;SY)"  # AR is kept
    assert strip("D:NO_ACCESS_CONTROL") != strip("D:")  # null vs empty list
    assert strip("D:P(A;;FA;;;SY)") != strip("D:P(A;;FA;;;BA)")


# ---------- a replacement is created with a frozen, protected copy ----------


BOOK = "D:AI(A;;FA;;;OW)(A;ID;FA;;;SY)(A;ID;FA;;;BA)"


def test_a_replacement_is_created_with_every_entry_of_the_book_protected(
    monkeypatch,
):
    """Explicit and currently inherited entries alike, as one protected list,
    so nothing the staging file's folder grants is ever added to it."""
    monkeypatch.setattr(utils, "_path_sddl", lambda path: BOOK)
    sddl = utils._creation_sddl("book.txt")
    assert sddl == "D:P(A;;FA;;;OW)(A;;FA;;;SY)(A;;FA;;;BA)"
    assert sddl.startswith("D:P")


def test_a_new_file_is_created_owner_only():
    assert utils._creation_sddl(None) == "D:P(A;;FA;;;OW)"


def test_an_access_list_that_cannot_be_copied_refuses_the_save(monkeypatch):
    for book in ("D:AI(XA;;FA;;;WD;(@User.x == 1))", "D:NO_ACCESS_CONTROL"):
        monkeypatch.setattr(utils, "_path_sddl", lambda path, book=book: book)
        with pytest.raises(OSError):
            utils._creation_sddl("book.txt")


# ---------- OWNER RIGHTS entries depend on who owns the file ----------


def test_owner_rights_entries_refuse_a_replacement_with_another_owner():
    at_risk = utils._owner_rights_at_risk
    assert at_risk(BOOK, "O:S-1-5-21-1", "O:S-1-5-21-2") is True
    assert at_risk(BOOK, "O:S-1-5-21-1", "O:S-1-5-21-1") is False
    no_ow = "D:(A;;FA;;;SY)(A;;FR;;;BA)"
    assert at_risk(no_ow, "O:S-1-5-21-1", "O:S-1-5-21-2") is False


# ---------- item: retry only sharing violations ----------


def _denied(winerror):
    error = PermissionError(13, "Permission denied")
    error.winerror = winerror
    return error


def test_a_sharing_violation_is_tried_again(monkeypatch):
    attempts = []

    def replace(source, target):
        attempts.append(1)
        if len(attempts) < 3:
            raise _denied(32)

    monkeypatch.setattr(utils.os, "replace", replace)
    monkeypatch.setattr(utils.time, "sleep", lambda seconds: None)
    utils._replace("a", "b", retry_sharing=True)
    assert len(attempts) == 3


def test_a_lasting_access_denial_is_raised_at_once(monkeypatch):
    attempts = []

    def replace(source, target):
        attempts.append(1)
        raise _denied(5)  # ERROR_ACCESS_DENIED

    monkeypatch.setattr(utils.os, "replace", replace)
    monkeypatch.setattr(utils.time, "sleep", lambda seconds: pytest.fail("waited"))
    with pytest.raises(PermissionError):
        utils._replace("a", "b", retry_sharing=True)
    assert len(attempts) == 1


@pytest.mark.skipif(os.name != "nt", reason="Windows access lists")
def test_a_moved_inheriting_book_does_not_take_its_new_folders_grants(tmp_path):
    import subprocess

    from deepunzip.classes.PasswordBook import BookFile

    first, shared = tmp_path / "first", tmp_path / "shared"
    first.mkdir()
    shared.mkdir()
    # The shared folder grants Everyone read access to new children.
    subprocess.run(
        ["icacls", str(shared), "/grant", "*S-1-1-0:(OI)(CI)(R)"],
        check=True,
        capture_output=True,
    )
    (first / "passwords.txt").write_text("alpha\n", encoding="utf-8")
    path = shared / "passwords.txt"
    os.replace(first / "passwords.txt", path)  # a move keeps the book's list
    assert ";;;WD)" not in utils._path_sddl(str(path))

    book = BookFile(path)
    book.add("beta")
    book.save()

    assert ";;;WD)" not in utils._path_sddl(str(path))
    assert path.read_text(encoding="utf-8") == "alpha\nbeta\n"
