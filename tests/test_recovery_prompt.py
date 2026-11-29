"""The interrupted-run question goes through a callable that gets its data.

The console's callable prints the list and reads stdin as before; a caller
(the graphical program) passes its own and nothing reads stdin.
"""

import os

import pytest

import deepunzip.main as main
import test_main
from deepunzip.classes.PasswordBook import PasswordBooks
from deepunzip.modules import events as ev
from deepunzip.modules.rename_history import HISTORY_FILENAME, RenameHistory
from deepunzip.modules.run_control import RunControl

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py


@pytest.fixture
def notices():
    seen = []

    def sink(event):
        if isinstance(event, ev.Notice):
            seen.append((event.level, event.key, dict(event.params)))

    ev.set_sink(sink)
    yield seen
    ev.set_sink(None)


def _pending_renames(root, count=1):
    """A history file of an interrupted run with `count` uncloak renames."""
    history = RenameHistory(str(root))
    pairs = []
    for index in range(count):
        renamed = root / f"left{index:02}.7z.001"
        original = root / f"left{index:02}.bin"
        renamed.write_bytes(b"data")
        history.record(str(original), str(renamed))
        pairs.append((renamed, original))
    return pairs


def _stranded_volume(root):
    """A source volume an interrupted run left in its work directory."""
    home = root / "src" / "X.7z.002"
    stranded = root / "temp.deepunzip-old" / ".assemble" / "1" / "X.7z.002"
    stranded.parent.mkdir(parents=True)
    stranded.write_bytes(b"volume")
    home.parent.mkdir()
    RenameHistory(str(root)).record(str(home), str(stranded), kind="relocation")
    return home, stranded


def _no_stdin(monkeypatch):
    def fail(*args, **kwargs):
        raise AssertionError("stdin must not be read")

    monkeypatch.setattr("builtins.input", fail)


# ------------------------------
# The console question, unchanged
# ------------------------------


def test_console_question_prints_the_list_and_reads_stdin(
    monkeypatch, notices, tmp_path
):
    _pending_renames(tmp_path, count=12)
    prompts = []
    monkeypatch.setattr("builtins.input", lambda text: prompts.append(text) or "n")

    main._maybe_recover_pending_renames(str(tmp_path), interactive=True)

    assert prompts == ["Revert these renames before starting? (y/N): "]
    assert [key for _level, key, _params in notices] == (
        ["recovery.pending"]
        + ["recovery.entry"] * 10
        + ["recovery.more", "recovery.skipped"]
    )
    assert notices[0] == ("warning", "recovery.pending", {"count": 12})
    assert notices[1][2] == {"renamed": "left00.7z.001", "original": "left00.bin"}
    assert notices[11] == ("info", "recovery.more", {"count": 2})


def test_console_question_without_a_terminal_prints_the_list_and_keeps(
    monkeypatch, notices, tmp_path
):
    ((renamed, _original),) = _pending_renames(tmp_path)
    _no_stdin(monkeypatch)

    main._maybe_recover_pending_renames(str(tmp_path), interactive=False)

    assert [key for _level, key, _params in notices] == [
        "recovery.pending",
        "recovery.entry",
        "recovery.skipped",
    ]
    assert renamed.exists()


def test_console_question_names_the_other_folder(monkeypatch, notices, tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    _pending_renames(old)
    os.rename(old, new)
    monkeypatch.setattr("builtins.input", lambda text: "n")

    main._maybe_recover_pending_renames(str(new), interactive=True)

    assert notices[1] == ("warning", "recovery.other_root", {"root": str(old)})


# ------------------------------
# A caller's own question
# ------------------------------


def test_callable_receives_the_pending_renames_and_its_answer_reverts(
    monkeypatch, notices, tmp_path
):
    ((renamed, original),) = _pending_renames(tmp_path)
    _no_stdin(monkeypatch)
    asked = []

    def ask(question):
        asked.append(question)
        return True

    main._maybe_recover_pending_renames(str(tmp_path), interactive=False, ask=ask)

    (question,) = asked
    assert question.root == str(tmp_path)
    assert question.restored == 0
    assert question.renames == ((str(renamed), str(original)),)
    assert question.other_root is None
    assert original.exists() and not renamed.exists()
    assert not (tmp_path / HISTORY_FILENAME).exists()
    # The caller shows the list itself: only the outcome is a notice.
    assert notices == [("info", "recovery.reverted", {"count": 1})]


def test_callable_answering_no_keeps_the_names(monkeypatch, notices, tmp_path):
    ((renamed, original),) = _pending_renames(tmp_path)
    _no_stdin(monkeypatch)

    main._maybe_recover_pending_renames(
        str(tmp_path), interactive=True, ask=lambda question: False
    )

    assert renamed.exists() and not original.exists()
    assert notices == [("info", "recovery.skipped", {})]


def test_callable_is_told_how_many_volumes_were_restored(monkeypatch, tmp_path):
    home, _stranded = _stranded_volume(tmp_path)
    renamed = tmp_path / "left.7z.001"
    renamed.write_bytes(b"data")
    history = RenameHistory.load_pending(str(tmp_path))
    history.record(str(tmp_path / "left.bin"), str(renamed))
    asked = []

    main._maybe_recover_pending_renames(
        str(tmp_path), ask=lambda question: asked.append(question) or False
    )

    (question,) = asked
    assert question.restored == 1
    assert home.read_bytes() == b"volume"
    assert question.renames == ((str(renamed), str(tmp_path / "left.bin")),)


def test_callable_is_told_the_history_was_written_for_another_folder(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    _pending_renames(old)
    os.rename(old, new)
    asked = []

    main._maybe_recover_pending_renames(
        str(new), ask=lambda question: asked.append(question) or False
    )

    assert asked[0].other_root == str(old)


def test_callable_is_not_called_when_only_volumes_were_restored(notices, tmp_path):
    home, stranded = _stranded_volume(tmp_path)
    asked = []

    main._maybe_recover_pending_renames(
        str(tmp_path), ask=lambda question: asked.append(question) or True
    )

    assert asked == []
    assert home.read_bytes() == b"volume" and not stranded.exists()
    assert ("info", "recovery.restored", {"count": 1}) in notices


# ------------------------------
# extract_files hands everything on
# ------------------------------


def test_extract_files_asks_through_the_callers_callable(
    fake_7z, monkeypatch, tmp_path
):
    ((renamed, original),) = _pending_renames(tmp_path)
    _no_stdin(monkeypatch)
    asked = []

    main.extract_files(
        [str(tmp_path)],
        use_recycle_bin=False,
        interactive=False,
        recover=lambda question: asked.append(question.root) or True,
    )

    assert asked == [str(tmp_path)]
    assert original.exists() and not renamed.exists()


def test_extract_files_without_a_callable_reads_stdin_as_before(
    fake_7z, monkeypatch, tmp_path
):
    ((renamed, original),) = _pending_renames(tmp_path)
    prompts = []
    monkeypatch.setattr("builtins.input", lambda text: prompts.append(text) or "y")

    main.extract_files([str(tmp_path)], use_recycle_bin=False)

    assert prompts == ["Revert these renames before starting? (y/N): "]
    assert original.exists() and not renamed.exists()


def test_callers_arguments_reach_the_pool_the_engine_and_the_recovery_step(
    fake_7z, monkeypatch, tmp_path
):
    root, chosen = tmp_path / "in", tmp_path / "out"
    root.mkdir()
    (root / "a.7z").write_bytes(b"dummy")
    fake_7z["contents"]["a.7z"] = {"a.txt": "a"}
    seen = {}
    real_engine, real_pool = main.SevenZipEngine, main.work_pool.WorkPool
    real_recover = main._maybe_recover_pending_renames

    def engine(book, **kwargs):
        seen["engine"] = (book, kwargs)
        return real_engine(book, **kwargs)

    def pool(*args, **kwargs):
        seen["pool"] = kwargs
        return real_pool(*args, **kwargs)

    def recovery(input_root, interactive=True, ask=None):
        seen["recovery"] = (input_root, interactive, ask)
        return real_recover(input_root, interactive, ask)

    monkeypatch.setattr(main, "SevenZipEngine", engine)
    monkeypatch.setattr(main.work_pool, "WorkPool", pool)
    monkeypatch.setattr(main, "_maybe_recover_pending_renames", recovery)
    books, control = PasswordBooks(), RunControl()

    def destination():
        return "folder"

    def prompt(path):
        return None

    def recover(question):
        return False

    main.extract_files(
        [str(root)],
        use_recycle_bin=False,
        interactive=False,
        books=books,
        save_destination=destination,
        output_dirs={str(root): str(chosen)},
        control=control,
        prompt=prompt,
        recover=recover,
    )

    book, engine_kwargs = seen["engine"]
    assert book.global_file is books.global_file
    assert engine_kwargs["save_destination"] is destination
    assert engine_kwargs["control"] is control
    assert seen["pool"]["prompt"] is prompt
    assert seen["pool"]["control"] is control
    assert seen["pool"]["output_dir"] == str(chosen)
    assert seen["recovery"] == (str(root), False, recover)
    assert sorted(os.listdir(chosen)) == ["a.txt"]


# ------------------------------
# Recovery stays inside the input root
# ------------------------------


def test_renames_outside_the_input_root_are_neither_asked_nor_reverted(tmp_path):
    root, outside = tmp_path / "root", tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    ((renamed, original),) = _pending_renames(root)
    foreign = outside / "keep.txt"
    foreign.write_bytes(b"not ours")
    history = RenameHistory.load_pending(str(root))
    history.record(str(outside / "moved.txt"), str(foreign))
    asked = []

    main._maybe_recover_pending_renames(
        str(root), ask=lambda question: asked.append(question) or True
    )

    assert asked[0].renames == ((str(renamed), str(original)),)
    assert original.exists() and not renamed.exists()
    assert foreign.read_bytes() == b"not ours"
    assert os.listdir(outside) == ["keep.txt"]


def test_volume_moves_outside_the_input_root_are_not_restored(tmp_path):
    root, outside = tmp_path / "root", tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    foreign = outside / "keep.txt"
    foreign.write_bytes(b"not ours")
    RenameHistory(str(root)).record(
        str(root / "taken.txt"), str(foreign), kind="relocation"
    )

    stranded = main._maybe_recover_pending_renames(str(root), interactive=False)

    assert foreign.exists() and not (root / "taken.txt").exists()
    assert stranded == []


def test_renames_of_a_moved_folder_are_reverted_where_the_folder_is_now(tmp_path):
    old, new = tmp_path / "old", tmp_path / "new"
    old.mkdir()
    _pending_renames(old)
    os.rename(old, new)
    asked = []

    main._maybe_recover_pending_renames(
        str(new), ask=lambda question: asked.append(question) or True
    )

    assert asked[0].other_root == str(old)
    assert asked[0].renames == ((str(new / "left00.7z.001"), str(new / "left00.bin")),)
    assert (new / "left00.bin").exists() and not (new / "left00.7z.001").exists()
    assert not old.exists()


def test_console_list_names_renames_by_their_path_in_the_root(
    monkeypatch, notices, tmp_path
):
    (tmp_path / "sub").mkdir()
    renamed = tmp_path / "sub" / "x.7z.001"
    renamed.write_bytes(b"data")
    RenameHistory(str(tmp_path)).record(str(tmp_path / "sub" / "x.bin"), str(renamed))
    _no_stdin(monkeypatch)

    main._maybe_recover_pending_renames(str(tmp_path), interactive=False)

    entry = next(params for _l, key, params in notices if key == "recovery.entry")
    assert entry == {
        "renamed": os.path.join("sub", "x.7z.001"),
        "original": os.path.join("sub", "x.bin"),
    }


# ------------------------------
# Review round 2: moved contents, links, and what is written
# ------------------------------


def test_volumes_of_contents_moved_up_one_level_are_restored(tmp_path):
    """The folder's contents moved into its parent: the recorded paths are
    inside the new root already, and must still be taken along."""
    outer = tmp_path / "outer"
    old = outer / "old"
    old.mkdir(parents=True)
    _stranded_volume(old)
    for name in os.listdir(old):
        os.rename(old / name, outer / name)
    old.rmdir()

    stranded = main._maybe_recover_pending_renames(str(outer), interactive=False)

    assert (outer / "src" / "X.7z.002").read_bytes() == b"volume"
    assert stranded == []


def test_a_volume_that_cannot_be_found_keeps_its_record(tmp_path):
    """Neither where it was moved nor its home: the work directory it was
    moved into may still hold it, so its record (and that directory) stay."""
    root = tmp_path / "root"
    root.mkdir()
    home, stranded = _stranded_volume(root)
    stranded.rename(stranded.parent / "renamed-by-someone")

    left = main._maybe_recover_pending_renames(str(root), interactive=False)

    assert [entry["renamed"] for entry in left] == [str(stranded)]


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symbolic links")
def test_a_volume_is_not_moved_through_a_link_out_of_the_root(tmp_path):
    root, outside = tmp_path / "root", tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    foreign = outside / "keep.txt"
    foreign.write_bytes(b"not ours")
    try:
        os.symlink(outside, root / "link", target_is_directory=True)
    except OSError:
        pytest.skip("symbolic links are not allowed here")
    # Spelled inside the root, but the folder is outside it.
    RenameHistory(str(root)).record(
        str(root / "taken.txt"), str(root / "link" / "keep.txt"), kind="relocation"
    )

    main._maybe_recover_pending_renames(str(root), interactive=False)

    assert foreign.read_bytes() == b"not ours"
    assert not (root / "taken.txt").exists()


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symbolic links")
def test_a_volume_is_not_restored_through_a_link_out_of_the_root(tmp_path):
    root, outside = tmp_path / "root", tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    try:
        os.symlink(outside, root / "home", target_is_directory=True)
    except OSError:
        pytest.skip("symbolic links are not allowed here")
    stranded = root / "temp.deepunzip-old" / "X.7z.002"
    stranded.parent.mkdir()
    stranded.write_bytes(b"volume")
    RenameHistory(str(root)).record(
        str(root / "home" / "X.7z.002"), str(stranded), kind="relocation"
    )

    main._maybe_recover_pending_renames(str(root), interactive=False)

    assert os.listdir(outside) == []
    assert stranded.read_bytes() == b"volume"


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symbolic links")
def test_a_rename_is_not_reverted_through_a_link_out_of_the_root(tmp_path):
    root, outside = tmp_path / "root", tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    foreign = outside / "keep.7z.001"
    foreign.write_bytes(b"not ours")
    try:
        os.symlink(outside, root / "link", target_is_directory=True)
    except OSError:
        pytest.skip("symbolic links are not allowed here")
    RenameHistory(str(root)).record(
        str(root / "link" / "keep.bin"), str(root / "link" / "keep.7z.001")
    )

    main._maybe_recover_pending_renames(str(root), ask=lambda question: True)

    assert os.listdir(outside) == ["keep.7z.001"]


def test_rejecting_every_entry_writes_no_history(monkeypatch, tmp_path):
    root, outside = tmp_path / "root", tmp_path / "outside"
    root.mkdir()
    outside.mkdir()
    RenameHistory(str(root)).record(
        str(outside / "a.bin"), str(outside / "a.7z"), kind="uncloak"
    )
    writes = []
    monkeypatch.setattr(
        RenameHistory, "_persist", lambda self: writes.append(list(self.entries))
    )

    main._maybe_recover_pending_renames(str(root), interactive=False)

    assert writes == []
    assert not (root / HISTORY_FILENAME).exists()


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symbolic links")
def test_the_history_is_not_written_through_a_link_at_its_staging_name(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    victim = tmp_path / "victim.txt"
    victim.write_text("do not touch\n", encoding="utf-8")
    staging = root / (HISTORY_FILENAME + ".tmp")
    try:
        os.symlink(victim, staging)
    except OSError:
        pytest.skip("symbolic links are not allowed here")

    RenameHistory(str(root)).record(str(root / "a.bin"), str(root / "a.7z"))

    assert victim.read_text(encoding="utf-8") == "do not touch\n"
    assert (root / HISTORY_FILENAME).exists()


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symbolic links")
def test_the_history_is_not_written_through_a_link_at_its_own_name(tmp_path):
    root = tmp_path / "root"
    root.mkdir()
    victim = tmp_path / "victim.txt"
    victim.write_text("do not touch\n", encoding="utf-8")
    try:
        os.symlink(victim, root / HISTORY_FILENAME)
    except OSError:
        pytest.skip("symbolic links are not allowed here")

    RenameHistory(str(root)).record(str(root / "a.bin"), str(root / "a.7z"))

    assert victim.read_text(encoding="utf-8") == "do not touch\n"
    assert not os.path.islink(root / HISTORY_FILENAME)


def test_a_volume_that_cannot_be_found_keeps_its_folder_through_a_whole_run(
    fake_7z, tmp_path
):
    """The record kept at startup must also survive the end of the run:
    else the leftover work directory, which may hold the only copy of the
    volume under another name, is removed."""
    root = tmp_path / "root"
    root.mkdir()
    _home, stranded = _stranded_volume(root)
    moved = stranded.parent / "renamed-by-someone"
    stranded.rename(moved)

    main.extract_files([str(root)], use_recycle_bin=False, interactive=False)

    assert moved.read_bytes() == b"volume"
    assert "temp.deepunzip-old" not in fake_7z["removed"]
    left = RenameHistory.load_pending(str(root))
    assert left is not None
    assert [entry["renamed"] for entry in left.entries] == [str(stranded)]


def test_a_relocated_volume_this_run_deleted_lets_its_record_go(
    fake_7z, monkeypatch, tmp_path
):
    """The record of a stranded volume is kept while the volume may still
    exist somewhere. Once this run used it and deleted it, nothing is left
    to protect: the record goes, and so does the history file."""
    from deepunzip.modules import rename_history

    root = tmp_path / "root"
    home = root / "src" / "Y.7z"
    moved = root / "moved" / "Y.7z"
    home.parent.mkdir(parents=True)
    moved.parent.mkdir()
    moved.write_bytes(b"archive")
    RenameHistory(str(root)).record(str(home), str(moved), kind="relocation")
    fake_7z["contents"]["Y.7z"] = {"inside.txt": "x"}
    real_replace = rename_history.os.replace

    def cannot_go_home(src, dst):
        if os.path.abspath(src) == str(moved):
            raise PermissionError(13, "Permission denied")
        return real_replace(src, dst)

    # The volume cannot be moved home at startup, so its record stays; the
    # run then finds it where it is, uses it and deletes it.
    monkeypatch.setattr(rename_history.os, "replace", cannot_go_home)

    results = main.extract_files([str(root)], use_recycle_bin=False, interactive=False)

    assert str(moved) in results[0].deleted_sources and not moved.exists()
    left = RenameHistory.load_pending(str(root))
    assert left is None or all(entry["renamed"] != str(moved) for entry in left.entries)
