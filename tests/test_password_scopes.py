"""Global and folder password books: one view per input root."""

import os
from pathlib import Path

import pytest

import deepunzip.main as main
from deepunzip.classes.ArchiveTypes import ArchivePasswordError
from deepunzip.classes.PasswordBook import PasswordBooks
from deepunzip.modules import const, file_utils, program_folder


def _link(link, target):
    """Make a symbolic link, or skip where this account may not."""
    try:
        os.symlink(target, link)
    except (OSError, NotImplementedError):
        pytest.skip("symbolic links are not allowed here")


def _write(path: Path, text: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def books(program_dir):
    _write(program_dir / "passwords.txt", "g1\ng2\n")
    return PasswordBooks()


# ---------- the store and its views ----------


def test_view_lists_global_then_folder_passwords(books, tmp_path):
    root = tmp_path / "mods"
    _write(root / "passwords.txt", "f1\ng2\nf2\n")

    view = books.for_root(str(root))

    assert view.global_passwords() == ["g1", "g2"]
    assert view.folder_passwords() == ["f1", "g2", "f2"]
    # A password in both books is tried once, at its global position.
    assert view.get_passwords() == ["g1", "g2", "f1", "f2"]


def test_one_object_per_file(books, tmp_path):
    root = tmp_path / "mods"
    root.mkdir()

    first = books.for_root(str(root))
    second = books.for_root(str(root) + "/")

    assert first.folder_file is second.folder_file
    assert first.global_file is second.global_file is books.global_file


def test_root_without_a_book_has_an_empty_folder_book_and_no_file(books, tmp_path):
    root = tmp_path / "plain"
    root.mkdir()

    view = books.for_root(str(root))

    assert view.folder_passwords() == []
    assert view.get_passwords() == ["g1", "g2"]
    assert not (root / "passwords.txt").exists()


def test_program_folder_as_root_has_no_separate_folder_book(books, program_dir):
    view = books.for_root(str(program_dir))

    assert view.folder_file is None
    assert view.folder_passwords() == []
    assert view.get_passwords() == ["g1", "g2"]
    # A "folder" destination falls back to the global book there.
    view.add_folder_password("new")
    assert books.global_file.entries() == ["g1", "g2", "new"]


def test_add_to_a_folder_book_creates_the_file(books, tmp_path):
    root = tmp_path / "mods"
    root.mkdir()
    view = books.for_root(str(root))

    view.add_folder_password("mods-2024")
    view.save_passwords()

    assert (root / "passwords.txt").read_text(encoding="utf-8") == "mods-2024\n"
    assert (program_folder.program_folder() / "passwords.txt").read_text(
        encoding="utf-8"
    ) == "g1\ng2\n"


def test_remove_from_a_folder_book(books, tmp_path):
    root = tmp_path / "mods"
    _write(root / "passwords.txt", "# note\nf1\nf2\n")
    view = books.for_root(str(root))

    view.remove_folder_password("f1")
    view.save_passwords()

    assert (root / "passwords.txt").read_text(encoding="utf-8") == "# note\nf2\n"


def test_move_to_global(books, program_dir, tmp_path):
    root = tmp_path / "mods"
    _write(root / "passwords.txt", "f1\ng2\n")
    view = books.for_root(str(root))

    view.move_to_global("f1")
    view.move_to_global("g2")  # already global: not written twice

    assert (program_dir / "passwords.txt").read_text(encoding="utf-8") == (
        "g1\ng2\nf1\n"
    )
    assert (root / "passwords.txt").read_text(encoding="utf-8") == ""
    assert view.get_passwords() == ["g1", "g2", "f1"]


def test_move_to_global_never_leaves_the_password_in_neither_book(
    monkeypatch, books, program_dir, tmp_path
):
    root = tmp_path / "mods"
    folder_book = _write(root / "passwords.txt", "f1\n")
    view = books.for_root(str(root))
    real_replace = main.os.replace

    def fail_for_folder(src, dst):
        if Path(dst) == folder_book:
            raise PermissionError("Permission denied")
        return real_replace(src, dst)

    monkeypatch.setattr(main.os, "replace", fail_for_folder)
    with pytest.raises(OSError):
        view.move_to_global("f1")

    assert "f1" in (program_dir / "passwords.txt").read_text(encoding="utf-8")
    assert folder_book.read_text(encoding="utf-8") == "f1\n"


def test_backup_file_is_never_scanned_as_input(tmp_path):
    root = tmp_path / "mods"
    _write(root / "passwords.txt.bak", "old\n")
    _write(root / "passwords.txt", "new\n")
    _write(root / "data.bin", "x")

    assert "passwords.txt.bak" in const.IGNORED_FILES
    assert [Path(p).name for p in file_utils.read_dir([str(root)])] == ["data.bin"]


# ---------- extraction: each root uses its own view ----------


@pytest.fixture
def locked(monkeypatch):
    """Fake 7-Zip in which every `<name>.7z` needs the password in `needs`."""
    state = {"needs": {}, "tried": {}}
    monkeypatch.setattr(main.archive_utils, "resolve_seven_zip_path", lambda: "7z")
    monkeypatch.setattr(main.file_utils, "send2trash", lambda path: Path(path).unlink())
    monkeypatch.setattr(
        main.archive_utils,
        "is_valid_archive",
        lambda path, **kwargs: Path(path).name.endswith(".7z"),
    )

    def extract(archive_path, output_path, password="", **kwargs):
        name = Path(archive_path).name
        state["tried"].setdefault(name, []).append(password)
        if password != state["needs"][name]:
            raise ArchivePasswordError("Incorrect password")
        (Path(output_path) / f"{name}.txt").write_text("ok", encoding="utf-8")
        return True

    monkeypatch.setattr(main.archive_utils, "extractArchiveWith7z", extract)
    return state


def _archive(folder: Path, name: str) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_bytes(b"encrypted fixture")


def test_folder_book_is_not_tried_on_another_root(locked, program_dir, tmp_path):
    _write(program_dir / "passwords.txt", "shared\n")
    a, b = tmp_path / "a", tmp_path / "b"
    _archive(a, "a.7z")
    _archive(b, "b.7z")
    _write(a / "passwords.txt", "only-a\n")
    _write(b / "passwords.txt", "only-b\n")
    locked["needs"] = {"a.7z": "only-a", "b.7z": "only-b"}

    results = main.extract_files([str(a), str(b)], interactive=False)

    assert [bool(r.unresolved) for r in results] == [False, False]
    assert locked["tried"]["a.7z"] == ["", "shared", "only-a"]
    assert locked["tried"]["b.7z"] == ["", "shared", "only-b"]


def test_same_number_for_each_roots_own_folder_password(locked, program_dir, tmp_path):
    _write(program_dir / "passwords.txt", "g1\ng2\n")
    a, b = tmp_path / "a", tmp_path / "b"
    _archive(a, "a.7z")
    _archive(b, "b.7z")
    _write(a / "passwords.txt", "only-a\n")
    _write(b / "passwords.txt", "only-b\n")
    locked["needs"] = {"a.7z": "only-a", "b.7z": "only-b"}

    results = main.extract_files([str(a), str(b)], interactive=False)

    refs = [
        item.password_ref
        for result in results
        for item in result.items
        if item.name.endswith(".7z")
    ]
    assert refs == [3, 3]


def test_folder_book_of_a_merged_root_is_the_roots_file_only(
    locked, program_dir, tmp_path
):
    outer = tmp_path / "a"
    inner = outer / "sub"
    _archive(inner, "deep.7z")
    _write(inner / "passwords.txt", "inner\n")
    locked["needs"] = {"deep.7z": "inner"}

    results = main.extract_files([str(outer), str(inner)], interactive=False)

    assert len(results) == 1
    assert locked["tried"]["deep.7z"] == [""]
    assert [item.reason for item in results[0].unresolved] == ["password"]


def test_a_passed_file_uses_the_book_of_its_folder(locked, program_dir, tmp_path):
    folder = tmp_path / "mods"
    _archive(folder, "pack.7z")
    _write(folder / "passwords.txt", "mods\n")
    locked["needs"] = {"pack.7z": "mods"}

    results = main.extract_files([str(folder / "pack.7z")], interactive=False)

    assert not results[0].unresolved
    assert locked["tried"]["pack.7z"] == ["", "mods"]


def test_learned_password_reaches_the_next_root_even_if_it_cannot_be_saved(
    monkeypatch, locked, program_dir, tmp_path
):
    a, b = tmp_path / "a", tmp_path / "b"
    _archive(a, "a.7z")
    _archive(b, "b.7z")
    locked["needs"] = {"a.7z": "typed", "b.7z": "typed"}
    monkeypatch.setattr(main, "_prompt_for_password", lambda path: "typed")
    real_replace = main.os.replace

    def deny_global(src, dst):
        if Path(dst) == program_dir / "passwords.txt":
            raise PermissionError("Permission denied")
        return real_replace(src, dst)

    monkeypatch.setattr(main.os, "replace", deny_global)

    results = main.extract_files([str(a), str(b)], interactive=True)

    assert [bool(r.unresolved) for r in results] == [False, False]
    assert locked["tried"]["b.7z"] == ["", "typed"]
    assert not (program_dir / "passwords.txt").exists()


def test_caller_can_share_its_books_with_the_engine(locked, program_dir, tmp_path):
    root = tmp_path / "mods"
    _archive(root, "pack.7z")
    locked["needs"] = {"pack.7z": "from-caller"}
    books = PasswordBooks()
    books.for_root(str(root)).add_folder_password("from-caller")

    results = main.extract_files([str(root)], interactive=False, books=books)

    assert not results[0].unresolved
    # The run saved the caller's pending edit to the folder book.
    assert (root / "passwords.txt").read_text(encoding="utf-8") == "from-caller\n"


def test_password_added_by_the_caller_while_a_prompt_is_open_is_used(
    monkeypatch, locked, program_dir, tmp_path
):
    """The pool is told about the books' growth, so a skipped prompt retries."""
    root = tmp_path / "mods"
    _archive(root, "pack.7z")
    locked["needs"] = {"pack.7z": "added-meanwhile"}
    books = PasswordBooks()

    def prompt(path):
        books.for_root(str(root)).add_folder_password("added-meanwhile")
        return None  # the user skips the prompt

    monkeypatch.setattr(main, "_prompt_for_password", prompt)

    results = main.extract_files([str(root)], interactive=True, books=books)

    assert not results[0].unresolved
    assert (root / "passwords.txt").read_text(encoding="utf-8") == "added-meanwhile\n"


def test_typed_password_goes_to_the_folder_book_when_the_caller_chooses_it(
    monkeypatch, locked, program_dir, tmp_path
):
    a, b = tmp_path / "a", tmp_path / "b"
    _archive(a, "a.7z")
    _archive(b, "b.7z")
    locked["needs"] = {"a.7z": "typed", "b.7z": "typed"}
    answers = {"a.7z": "typed", "b.7z": None}
    monkeypatch.setattr(
        main, "_prompt_for_password", lambda path: answers[Path(path).name]
    )

    results = main.extract_files(
        [str(a), str(b)], interactive=True, save_destination=lambda: "folder"
    )

    assert (a / "passwords.txt").read_text(encoding="utf-8") == "typed\n"
    assert not (program_dir / "passwords.txt").exists()
    # Saved to a's folder book only: it is not tried on b.
    assert locked["tried"]["b.7z"] == [""]
    assert [bool(r.unresolved) for r in results] == [False, True]


def test_folder_numbers_shift_after_a_global_password_is_learned(
    monkeypatch, locked, program_dir, tmp_path
):
    _write(program_dir / "passwords.txt", "g1\n")
    root = tmp_path / "mods"
    _archive(root, "a.7z")
    _archive(root, "b.7z")
    _write(root / "passwords.txt", "folder-pw\n")
    locked["needs"] = {"a.7z": "typed", "b.7z": "folder-pw"}
    monkeypatch.setattr(main, "_prompt_for_password", lambda path: "typed")

    results = main.extract_files([str(root)], interactive=True)

    refs = {item.name: item.password_ref for item in results[0].items}
    assert refs["a.7z"] == "entered"
    # g1, typed (learned, global), folder-pw: the folder password is now #3.
    assert refs["b.7z"] == 3


def test_read_only_folder_book_is_a_warning_and_the_run_continues(
    monkeypatch, locked, program_dir, tmp_path
):
    root = tmp_path / "mods"
    _archive(root, "pack.7z")
    locked["needs"] = {"pack.7z": "pending"}
    books = PasswordBooks()
    books.for_root(str(root)).add_folder_password("pending")
    real_replace = main.os.replace

    def deny_folder_book(src, dst):
        if Path(dst) == root / "passwords.txt":
            raise PermissionError("Permission denied")
        return real_replace(src, dst)

    monkeypatch.setattr(main.os, "replace", deny_folder_book)
    notices = []
    main.events.set_sink(notices.append)
    try:
        results = main.extract_files([str(root)], interactive=False, books=books)
    finally:
        main.events.set_sink(None)

    assert not results[0].unresolved  # the pending password was still tried
    warnings = [
        event
        for event in notices
        if isinstance(event, main.events.Notice) and event.level == "warning"
    ]
    assert [event.key for event in warnings] == ["summary.passwords_failed"]
    assert Path(warnings[0].params["path"]) == root / "passwords.txt"
    assert not (root / "passwords.txt").exists()


def test_interrupted_save_leftover_is_never_scanned_as_input(tmp_path):
    root = tmp_path / "mods"
    _write(root / "passwords.txt.tmp", "half written\n")
    _write(root / "data.bin", "x")

    assert "passwords.txt.tmp" in const.IGNORED_FILES
    assert [Path(p).name for p in file_utils.read_dir([str(root)])] == ["data.bin"]


def test_run_says_when_it_backed_up_a_legacy_folder_book(locked, program_dir, tmp_path):
    root = tmp_path / "mods"
    _archive(root, "pack.7z")
    original = "密码\n".encode("gbk")
    (root / "passwords.txt").write_bytes(original)
    locked["needs"] = {"pack.7z": "密码"}
    books = PasswordBooks()
    books.for_root(str(root)).add_folder_password("pending")
    notices = []
    main.events.set_sink(notices.append)
    try:
        results = main.extract_files([str(root)], interactive=False, books=books)
    finally:
        main.events.set_sink(None)

    assert not results[0].unresolved
    backups = [
        event
        for event in notices
        if isinstance(event, main.events.Notice)
        and event.key == "notice.passwords_backup"
    ]
    assert len(backups) == 1
    assert Path(backups[0].params["path"]) == root / "passwords.txt.bak"
    assert (root / "passwords.txt.bak").read_bytes() == original
    assert (root / "passwords.txt").read_text(encoding="utf-8") == "密码\npending\n"


def test_move_to_global_rewrites_a_global_password_another_program_removed(
    books, program_dir, tmp_path
):
    root = tmp_path / "mods"
    folder_book = _write(root / "passwords.txt", "g2\n")
    view = books.for_root(str(root))
    # Another program removed g2 from the global book after it was loaded.
    _write(program_dir / "passwords.txt", "g1\n")

    view.move_to_global("g2")

    assert (program_dir / "passwords.txt").read_text(encoding="utf-8") == ("g1\ng2\n")
    assert folder_book.read_text(encoding="utf-8") == ""


def test_a_unique_staging_leftover_is_never_scanned_as_input(tmp_path):
    root = tmp_path / "mods"
    _write(root / "passwords.txt.k3x9q2.tmp", "half written\n")
    _write(root / "cloaked_file_rules.json.ab12cd.tmp", "{")
    _write(root / "deepunzip-gui-settings.json.zz99yy.tmp", "{")
    _write(root / "data.bin", "x")

    assert [Path(p).name for p in file_utils.read_dir([str(root)])] == ["data.bin"]


def test_a_folder_book_linked_to_the_global_book_is_not_a_separate_book(
    books, program_dir, tmp_path
):
    """Else "move to global" would remove the password from the global book."""
    global_book = _write(program_dir / "passwords.txt", "shared\n")
    root = tmp_path / "mods"
    root.mkdir()
    _link(root / "passwords.txt", global_book)

    view = books.for_root(root)

    assert view.folder_file is None
    assert view.global_file is books.global_file


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symbolic links")
def test_a_folder_book_linked_to_another_folders_book_is_not_its_own(books, tmp_path):
    """The book cache is keyed by the real file: once folder A's book is
    open, folder B's link to it would reuse A's object, and a folder-only
    password typed for B would land in A."""
    folder_a = tmp_path / "a"
    a_book = _write(folder_a / "passwords.txt", "only-for-a\n")
    folder_b = tmp_path / "b"
    folder_b.mkdir()
    try:
        _link(folder_b / "passwords.txt", a_book)
    except OSError:
        pytest.skip("symbolic links are not allowed here")
    assert books.for_root(folder_a).folder_file is not None

    view = books.for_root(folder_b)

    assert view.folder_file is None
    view.add_folder_password("typed-for-b")
    assert a_book.read_text(encoding="utf-8") == "only-for-a\n"


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symbolic links")
def test_a_folder_book_linked_to_a_file_in_its_own_folder_is_its_own(books, tmp_path):
    folder = tmp_path / "a"
    _write(folder / "shared-passwords.txt", "kept\n")
    _link(folder / "passwords.txt", folder / "shared-passwords.txt")

    view = books.for_root(folder)

    assert view.folder_file is not None
    assert view.folder_file.entries() == ["kept"]


def test_staging_files_have_one_reserved_name_whatever_the_target(
    monkeypatch, tmp_path
):
    """A same-folder link to `shared-passwords.txt` must not stage as
    `shared-passwords.txt.<random>.tmp`, which no ignore rule covers."""
    from deepunzip.modules import const, utils

    staged: list[str] = []
    real_replace = utils.os.replace

    def replace(src, dst):
        staged.append(os.path.basename(src))
        return real_replace(src, dst)

    monkeypatch.setattr(utils.os, "replace", replace)
    utils.write_text_atomic(str(tmp_path / "shared-passwords.txt"), "x\n")

    [name] = staged
    assert name.startswith(utils.STAGING_PREFIX) and name.endswith(".tmp")
    assert utils.STAGING_PREFIX == const.STAGING_PREFIX
    assert const.is_ignored_file(name)
    assert sorted(os.listdir(tmp_path)) == ["shared-passwords.txt"]


def test_a_reserved_staging_leftover_is_never_scanned_as_input(tmp_path):
    from deepunzip.modules import utils

    root = tmp_path / "mods"
    _write(root / (utils.STAGING_PREFIX + "k3x9q2.tmp"), "half written\n")
    _write(root / "data.bin", "x")

    assert [Path(p).name for p in file_utils.read_dir([str(root)])] == ["data.bin"]


# ---------- a folder book that links out of its folder ----------


def _outside_link(tmp_path):
    """A root whose `passwords.txt` links to a file in another folder."""
    outside = _write(tmp_path / "elsewhere" / "list.txt", "outside\n")
    root = tmp_path / "mods"
    root.mkdir()
    _link(root / "passwords.txt", outside)
    return root, outside


def test_a_linked_out_folder_book_is_unavailable_not_the_data_folder(
    books, program_dir, tmp_path
):
    root, _outside = _outside_link(tmp_path)

    view = books.for_root(root)

    assert view.folder_file is None
    assert view.folder_unavailable == root / "passwords.txt"
    assert books.for_root(program_dir).folder_unavailable is None


def test_a_folder_only_password_for_such_a_root_is_never_saved_globally(
    books, program_dir, tmp_path
):
    """It is kept for the run (still tried), saved nowhere, and said so."""
    root, outside = _outside_link(tmp_path)
    view = books.for_root(root)
    growth = view.growth

    view.add_folder_password("typed-for-mods")
    view.save_passwords()

    assert "typed-for-mods" not in books.global_file.entries()
    assert (program_dir / "passwords.txt").read_text(encoding="utf-8") == "g1\ng2\n"
    assert outside.read_text(encoding="utf-8") == "outside\n"
    assert "typed-for-mods" in view.get_passwords()
    assert view.growth > growth
    assert view.unsaved_folder_passwords() == 1
    assert view.unsaved_folder_passwords() == 0  # each one is reported once


def test_a_run_saving_to_a_linked_out_folder_book_warns_and_keeps_it_in_memory(
    monkeypatch, locked, program_dir, tmp_path
):
    root, outside = _outside_link(tmp_path)
    _archive(root, "a.7z")
    _archive(root, "b.7z")
    locked["needs"] = {"a.7z": "typed", "b.7z": "typed"}
    prompts = []

    def prompt(path):
        prompts.append(Path(path).name)
        return "typed"

    monkeypatch.setattr(main, "_prompt_for_password", prompt)
    notices = []
    main.events.set_sink(notices.append)
    try:
        results = main.extract_files(
            [str(root)], interactive=True, save_destination=lambda: "folder"
        )
    finally:
        main.events.set_sink(None)

    assert not results[0].unresolved
    assert len(prompts) == 1  # the typed password opened the second archive
    assert not (program_dir / "passwords.txt").exists()
    assert outside.read_text(encoding="utf-8") == "outside\n"
    warnings = [
        event.key
        for event in notices
        if isinstance(event, main.events.Notice) and event.level == "warning"
    ]
    assert warnings == ["summary.folder_book_linked_out"]


def test_a_password_used_for_this_run_only_is_saved_nowhere(
    monkeypatch, locked, program_dir, tmp_path
):
    """The "run" destination: tried for the rest of the run, written to no
    book, and no warning, for it was chosen."""
    root = tmp_path / "root"
    root.mkdir()
    _archive(root, "a.7z")
    _archive(root, "b.7z")
    locked["needs"] = {"a.7z": "typed", "b.7z": "typed"}
    prompts = []

    def prompt(path):
        prompts.append(Path(path).name)
        return "typed"

    monkeypatch.setattr(main, "_prompt_for_password", prompt)
    notices = []
    main.events.set_sink(notices.append)
    try:
        results = main.extract_files(
            [str(root)], interactive=True, save_destination=lambda: "run"
        )
    finally:
        main.events.set_sink(None)

    assert not results[0].unresolved
    assert len(prompts) == 1
    assert not (program_dir / "passwords.txt").exists()
    assert not (root / "passwords.txt").exists()
    assert not [
        event
        for event in notices
        if isinstance(event, main.events.Notice) and event.level == "warning"
    ]
