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


# ---------- item: a replacement must not inherit more than the book had ----


BOOK = "D:AI(A;;FA;;;OW)(A;ID;FA;;;SY)(A;ID;FA;;;BA)"


def test_a_staging_file_with_the_same_entries_is_kept_as_it_is():
    staging = "D:AI(A;;FA;;;OW)(A;ID;FA;;;SY)(A;ID;FA;;;BA)"
    assert utils._narrowing_sddl(BOOK, staging) is None


def test_a_staging_file_that_inherited_more_gets_the_books_entries_protected():
    # The book was moved into a folder that grants Everyone read access.
    staging = "D:AI(A;;FA;;;OW)(A;ID;FA;;;SY)(A;ID;FA;;;BA)(A;ID;FR;;;WD)"
    assert (
        utils._narrowing_sddl(BOOK, staging)
        == "D:P(A;;FA;;;OW)(A;;FA;;;SY)(A;;FA;;;BA)"
    )


def test_an_access_list_that_cannot_be_compared_refuses_the_save():
    conditional = "D:AI(XA;;FA;;;WD;(@User.x == 1))"
    with pytest.raises(OSError):
        utils._narrowing_sddl(conditional, conditional)


def test_a_staging_file_whose_access_cannot_be_narrowed_is_refused(monkeypatch):
    """The decision and the Windows calls behind it: a failure to re-apply
    the book's entries refuses the save and leaves no staging file."""
    calls = []
    monkeypatch.setattr(utils, "_handle_sddl", lambda handle: BOOK + "(A;ID;FR;;;WD)")
    monkeypatch.setattr(utils, "_path_sddl", lambda path: BOOK)

    def refuse(handle, sddl):
        calls.append(sddl)
        raise OSError("access list not set")

    monkeypatch.setattr(utils, "_apply_protected_sddl", refuse)
    with pytest.raises(OSError):
        utils._keep_access_no_broader(object(), "book.txt")
    assert calls == ["D:P(A;;FA;;;OW)(A;;FA;;;SY)(A;;FA;;;BA)"]


def test_a_staging_file_that_matches_is_not_touched(monkeypatch):
    monkeypatch.setattr(utils, "_handle_sddl", lambda handle: BOOK)
    monkeypatch.setattr(utils, "_path_sddl", lambda path: BOOK)
    monkeypatch.setattr(
        utils, "_apply_protected_sddl", lambda handle, sddl: pytest.fail("touched")
    )
    utils._keep_access_no_broader(object(), "book.txt")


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
