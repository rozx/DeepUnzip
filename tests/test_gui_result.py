"""The result view of the graphical program: built after the engine call has
returned, from the pool result and the names on disk (no Qt, no threads)."""

import os

import pytest

import deepunzip.main as main
import test_main
import test_password_scopes
from deepunzip.classes.ArchiveTypes import ArchiveCorruptedError, ArchivePasswordError
from deepunzip.gui.controller import Controller
from deepunzip.gui.result_view import Extracted, build_result
from deepunzip.gui.view_model import (
    EntryState,
    LineageNode,
    LineageVolume,
    UnresolvedRow,
)
from deepunzip.modules import events as ev
from deepunzip.modules import work_pool as wp
from deepunzip.modules.run_control import ExtractionCancelled

from gui_support import make_root, pool_result, source_item, states, when

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py
locked = test_password_scopes.locked  # every <name>.7z needs a password
FakeDetector = test_main.FakeDetector


@pytest.fixture(autouse=True)
def _no_sink_left_behind():
    yield
    ev.set_sink(None)


def _run(controller, root):
    """Add `root`, skip every password question, run, return the entry."""
    controller.add_paths([str(root)])
    controller.subscribe(
        lambda change: controller.prompt and controller.skip_password()
    )
    controller.start()
    return controller.entries[-1]


def _detector(monkeypatch, renames):
    detector = FakeDetector(renames)
    monkeypatch.setattr(
        main.file_utils, "create_cloaked_detector", lambda active=None: detector
    )


# ------------------------------
# Status, unresolved items, counts
# ------------------------------


def test_everything_resolved(fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")

    entry = _run(Controller(recycle_bin=lambda: True), a)

    result = entry.result
    assert (result.status, result.headline) == ("resolved", "Everything was extracted.")
    assert result.unresolved == ()
    assert result.output_dir == str(a / "unzipped")
    assert (result.files_written, result.sources_removed, result.sources_kept) == (
        1,
        1,
        0,
    )
    assert result.recycle_bin is True
    assert result.summary == (
        f"output: 1 file → {a / 'unzipped'}",
        "sources: 1 moved to the recycle bin",
    )


def test_one_archive_needs_a_password(fake_7z, tmp_path):
    a = make_root(
        fake_7z, tmp_path, "a", {"ok.7z": {"ok.txt": "x"}, "locked.7z": {"x.txt": "x"}}
    )
    fake_7z["failures"]["locked.7z"] = ArchivePasswordError("Wrong password")
    controller = Controller(recycle_bin=lambda: False)

    entry = _run(controller, a)

    result = entry.result
    assert entry.state is EntryState.DONE_UNRESOLVED
    assert result.status == "unresolved"
    assert result.headline == "1 item could not be extracted."
    assert result.unresolved == (
        UnresolvedRow(
            name="locked.7z",
            reason="password",
            reason_text="wrong or missing password",
            place="input",
            location="still in the input folder",
            path=str(a / "locked.7z"),
            text="locked.7z: wrong or missing password → still in the input folder",
        ),
    )
    # Counted by the entry's deletion mode.
    assert result.recycle_bin is False
    assert result.summary == (
        f"output: 1 file → {a / 'unzipped'}",
        "sources: 1 deleted",
        "sources kept: 1",
    )
    assert (result.files_written, result.sources_removed, result.sources_kept) == (
        1,
        1,
        1,
    )

    # The root can be queued again; the finished entry stays as it is.
    added = controller.requeue(entry.id)

    assert states(controller) == [("a", "done_unresolved"), ("a", "waiting")]
    again = controller.entries[1]
    assert added.entry_ids == (again.id,)
    assert again.paths == [str(a)]


def test_kept_source_is_listed_under_the_name_it_has_on_disk(
    fake_7z, monkeypatch, tmp_path
):
    a = tmp_path / "a"
    a.mkdir()
    cloaked = a / "movie.7z.001删除"
    cloaked.write_bytes(b"dummy")
    _detector(monkeypatch, {"movie.7z.001删除": "movie.7z.001"})
    fake_7z["failures"]["movie.7z.001"] = ArchiveCorruptedError("CRC failed")

    entry = _run(Controller(), a)

    # The engine put the disguised name back after its RootFinished event.
    assert cloaked.exists() and not (a / "movie.7z.001").exists()
    (row,) = entry.result.unresolved
    assert row.name == "movie.7z.001删除"
    assert row.path == str(cloaked)
    assert row.place == "input"
    assert row.text.startswith("movie.7z.001删除: ")


def test_cancelled_with_an_unfinished_inner_archive(fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a", {"outer.7z": {"inner.7z": "nested"}})
    fake_7z["contents"]["inner.7z"] = {"file.txt": "x"}
    fake_7z["failures"]["inner.7z"] = ExtractionCancelled()
    controller = Controller()
    controller.add_paths([str(a)])
    (entry,) = controller.entries
    when(
        controller,
        lambda: entry.live is not None
        and entry.live.current is not None
        and entry.live.current.name == "inner.7z",
        controller.cancel,
    )

    controller.start()

    result = entry.result
    assert entry.state is EntryState.CANCELLED and result.status == "cancelled"
    (row,) = result.unresolved
    assert (row.name, row.reason, row.place, row.path) == (
        "inner.7z",
        "cancelled",
        "discarded",
        "",
    )
    assert row.location == (
        "not kept; outer.7z is still in the input folder and produces it again"
    )
    assert "unzipped" not in row.text
    assert (a / "outer.7z").exists()
    assert result.sources_kept == 1 and result.sources_removed == 0


def test_cancelled_inner_archive_names_its_source_as_it_is_on_disk(
    fake_7z, monkeypatch, tmp_path
):
    a = tmp_path / "a"
    a.mkdir()
    (a / "outer.7z隐藏").write_bytes(b"dummy")
    _detector(monkeypatch, {"outer.7z隐藏": "outer.7z"})
    fake_7z["contents"]["outer.7z"] = {"inner.7z": "nested"}
    fake_7z["contents"]["inner.7z"] = {"file.txt": "x"}
    fake_7z["failures"]["inner.7z"] = ExtractionCancelled()
    controller = Controller()
    controller.add_paths([str(a)])
    (entry,) = controller.entries
    when(
        controller,
        lambda: entry.live is not None
        and entry.live.current is not None
        and entry.live.current.name == "inner.7z",
        controller.cancel,
    )

    controller.start()

    (row,) = entry.result.unresolved
    assert os.listdir(a) == ["outer.7z隐藏"]
    assert row.location == (
        "not kept; outer.7z隐藏 is still in the input folder and produces it again"
    )


def test_unresolved_item_from_inside_an_archive_is_in_the_output_folder(
    fake_7z, tmp_path
):
    a = make_root(
        fake_7z,
        tmp_path,
        "a",
        {"outer.7z": {"A/MySet.7z.001": "p1", "B/MySet.7z.002": "p2"}},
    )
    fake_7z["failures"]["MySet.7z.001"] = ArchiveCorruptedError("CRC failed")

    entry = _run(Controller(), a)

    rows = {row.name: row for row in entry.result.unresolved}
    assert sorted(rows) == ["MySet.7z.001", "MySet.7z.002"]
    row = rows["MySet.7z.001"]
    assert row.place == "output"
    assert row.location == "kept in the output folder: unzipped/A/MySet.7z.001"
    assert row.path == str(a / "unzipped" / "A" / "MySet.7z.001")
    assert os.path.exists(row.path)


def test_item_left_in_a_kept_work_directory(tmp_path):
    outer = source_item(1, tmp_path / "outer.7z", state=wp.State.CONSUMED)
    inner = wp.WorkItem(
        id=2,
        path=str(tmp_path / "temp.deepunzip-test" / "outer" / "inner.bin"),
        origin=wp.Origin.DERIVED,
        lineage=frozenset({1}),
        depth=1,
        rel_base=str(tmp_path / "temp.deepunzip-test" / "outer"),
        state=wp.State.UNRESOLVED,
        reason="move failed",
        parents=(1,),
    )
    pool = pool_result(tmp_path, [outer, inner], kept_sources=[outer.path])
    pool.work_dir_kept = True

    result = build_result(pool, True, [Extracted(1, 1)])

    (row,) = result.unresolved
    assert (row.place, row.path) == ("work_dir", inner.path)
    assert row.location == f"left in the work directory: {pool.work_dir}"
    assert result.work_dir_kept == pool.work_dir
    assert result.summary[-1] == f"work directory kept: {pool.work_dir}"


# ------------------------------
# Lineage
# ------------------------------


def test_lineage_of_nested_archives(fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a", {"outer.7z": {"inner.7z": "nested"}})
    fake_7z["contents"]["inner.7z"] = {"file.txt": "x", "more.txt": "y"}

    entry = _run(Controller(), a)

    assert entry.result.lineage == (
        LineageNode(
            kind="archive",
            name="outer.7z",
            files=1,
            password="",
            original_name="",
            text="outer.7z  opened → 1 file",
            note="",
            children=(
                LineageNode(
                    kind="archive",
                    name="inner.7z",
                    files=2,
                    password="",
                    original_name="",
                    text="inner.7z  opened → 2 files",
                    note="",
                ),
            ),
        ),
    )


def test_lineage_of_a_set_with_the_original_name_of_an_uncloaked_volume(
    fake_7z, monkeypatch, tmp_path
):
    a = tmp_path / "a"
    a.mkdir()
    (a / "show.7z.001隐藏").write_bytes(b"one")
    (a / "show.7z.002").write_bytes(b"two")
    _detector(monkeypatch, {"show.7z.001隐藏": "show.7z.001"})
    fake_7z["contents"]["show.7z.001"] = {"ep1.mkv": "x"}

    entry = _run(Controller(), a)

    assert entry.state is EntryState.DONE
    assert entry.result.lineage == (
        LineageNode(
            kind="set",
            name="show.7z",
            files=1,
            password="",
            original_name="",
            text="show.7z  2 volumes assembled → 1 file",
            note="",
            volumes=(
                LineageVolume(
                    label=".7z.001",
                    source="input folder",
                    original_name="show.7z.001隐藏",
                    text=".7z.001 ← input folder",
                    note="uncloaked from show.7z.001隐藏",
                ),
                LineageVolume(
                    label=".7z.002",
                    source="input folder",
                    original_name="",
                    text=".7z.002 ← input folder",
                    note="",
                ),
            ),
        ),
    )


def test_lineage_of_an_uncloaked_archive_and_a_set_from_inside_it(
    fake_7z, monkeypatch, tmp_path
):
    a = tmp_path / "a"
    a.mkdir()
    (a / "outer.7z隐藏").write_bytes(b"dummy")
    _detector(monkeypatch, {"outer.7z隐藏": "outer.7z"})
    fake_7z["contents"]["outer.7z"] = {"Set.7z.001": "p1", "Set.7z.002": "p2"}
    fake_7z["contents"]["Set.7z.001"] = {"inner.txt": "x"}

    entry = _run(Controller(), a)

    (outer,) = entry.result.lineage
    assert (outer.name, outer.original_name) == ("outer.7z", "outer.7z隐藏")
    assert outer.note == "uncloaked from outer.7z隐藏"
    (inner,) = outer.children
    assert (inner.kind, inner.name) == ("set", "Set.7z")
    assert [volume.text for volume in inner.volumes] == [
        ".7z.001 ← outer.7z",
        ".7z.002 ← outer.7z",
    ]


# ------------------------------
# Passwords
# ------------------------------


def test_book_password_is_referred_to_by_its_number(locked, program_dir, tmp_path):
    (program_dir / "passwords.txt").write_text("g1\nsecret\n", encoding="utf-8")
    mods = tmp_path / "mods"
    mods.mkdir()
    (mods / "pack.7z").write_bytes(b"encrypted fixture")
    locked["needs"]["pack.7z"] = "secret"

    entry = _run(Controller(), mods)

    (node,) = entry.result.lineage
    assert node.password == "password #2"
    assert node.text == "pack.7z  opened → 1 file · password #2"
    assert "secret" not in repr(entry)


def test_typed_password_is_referred_to_as_typed(locked, tmp_path):
    mods = tmp_path / "mods"
    mods.mkdir()
    (mods / "pack.7z").write_bytes(b"encrypted fixture")
    locked["needs"]["pack.7z"] = "s3cret-typed"
    controller = Controller()
    controller.add_paths([str(mods)])
    controller.subscribe(
        lambda change: controller.prompt and controller.answer_password("s3cret-typed")
    )

    controller.start()

    (entry,) = controller.entries
    (node,) = entry.result.lineage
    assert node.password == "entered password"
    assert "s3cret-typed" not in repr(entry)


# ------------------------------
# Queue the root again
# ------------------------------


def test_requeue_keeps_the_chosen_output_folder_and_skips_paths_that_are_gone(
    fake_7z, tmp_path
):
    mods = make_root(
        fake_7z, tmp_path, "mods", {"x.7z": {"x.txt": "x"}, "y.7z": {"y.txt": "y"}}
    )
    fake_7z["failures"]["y.7z"] = ArchivePasswordError("Wrong password")
    out = tmp_path / "out"
    controller = Controller()
    controller.add_paths([str(mods / "x.7z"), str(mods / "y.7z")])
    (entry,) = controller.entries
    controller.set_output(entry.id, str(out))
    controller.subscribe(
        lambda change: controller.prompt and controller.skip_password()
    )
    controller.start()
    assert not (mods / "x.7z").exists()  # extracted and removed

    added = controller.requeue(entry.id)

    again = controller.entries[1]
    assert again.state is EntryState.WAITING
    assert again.paths == [str(mods / "y.7z")]
    assert again.chosen_output == str(out)
    assert added.entry_ids == (again.id,)
    assert added.missing == (str(mods / "x.7z"),)


def test_only_a_finished_entry_can_be_queued_again(fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    controller = Controller()
    controller.add_paths([str(a)])
    (entry,) = controller.entries

    assert controller.requeue(entry.id).entry_ids == ()
    assert controller.requeue(999).entry_ids == ()
    assert states(controller) == [("a", "waiting")]
