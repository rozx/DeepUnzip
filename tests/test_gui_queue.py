"""The queue of the graphical program: one entry per input root (no Qt)."""

import os
import shutil

import pytest

from deepunzip.gui.queue_model import (
    QueueModel,
    default_output_name,
    missing_path,
    refused_outputs,
    root_in_use,
)
from deepunzip.gui.view_model import EntryState
from deepunzip.modules import output_location
from deepunzip.modules import work_dirs
from deepunzip.modules import work_pool as wp


def _folder(parent, name, files=("a.7z",)):
    folder = parent / name
    folder.mkdir(parents=True)
    for file in files:
        (folder / file).write_bytes(b"data")
    return folder


def _tree(root):
    return sorted(
        os.path.relpath(os.path.join(folder, name), root)
        for folder, dirs, names in os.walk(root)
        for name in names + dirs
    )


def _shape(queue):
    return [(entry.root, entry.paths, entry.state) for entry in queue.entries]


# ------------------------------
# One entry per input root
# ------------------------------


def test_two_folders_are_two_waiting_entries_and_nothing_is_touched(tmp_path):
    a, b = _folder(tmp_path, "a"), _folder(tmp_path, "b")
    before = _tree(tmp_path)
    queue = QueueModel()

    added = queue.add([str(a), str(b)])

    assert _shape(queue) == [
        (str(a), [str(a)], EntryState.WAITING),
        (str(b), [str(b)], EntryState.WAITING),
    ]
    assert added.entry_ids == tuple(entry.id for entry in queue.entries)
    assert added.missing == ()
    assert _tree(tmp_path) == before  # no scan result, work directory or rename


def test_two_files_of_one_folder_are_one_entry_that_lists_both(tmp_path):
    mods = _folder(tmp_path, "mods", files=("a.7z", "b.7z"))
    queue = QueueModel()

    queue.add([str(mods / "a.7z")])
    queue.add([str(mods / "b.7z")])

    assert _shape(queue) == [
        (str(mods), [str(mods / "a.7z"), str(mods / "b.7z")], EntryState.WAITING)
    ]


def test_nested_folder_merges_into_the_waiting_entry_of_the_outer_root(tmp_path):
    a = _folder(tmp_path, "a")
    sub = _folder(a, "sub")
    queue = QueueModel()
    (first,) = queue.add([str(a)]).entry_ids

    added = queue.add([str(sub)])

    # `sub` is extracted with `a`: it is not listed twice, and the user is told.
    assert _shape(queue) == [(str(a), [str(a)], EntryState.WAITING)]
    assert added.entry_ids == (first,)
    assert added.merged == ((str(sub), str(a)),)


def test_outer_folder_added_later_takes_over_the_entries_inside_it(tmp_path):
    a = _folder(tmp_path, "a")
    x, y = _folder(a, "x"), _folder(a, "y")
    other = _folder(tmp_path, "other")
    queue = QueueModel()
    (first,) = queue.add([str(x)]).entry_ids
    queue.add([str(other), str(y)])

    added = queue.add([str(a)])

    assert _shape(queue) == [
        (str(a), [str(a)], EntryState.WAITING),
        (str(other), [str(other)], EntryState.WAITING),
    ]
    assert queue.entries[0].id == first
    assert added.merged == ((str(x), str(a)), (str(y), str(a)))


def test_a_file_next_to_a_queued_folder_gets_an_entry_of_its_own(tmp_path):
    """The file's folder holds the queued folder, but nothing overlaps: the
    folder's entry stays as it is (it used to turn into its parent)."""
    downloads = _folder(tmp_path, "Downloads", files=("x.zip",))
    inner = _folder(downloads, "BDNetdown")
    queue = QueueModel()
    queue.add([str(inner)])

    added = queue.add([str(downloads / "x.zip")])

    assert _shape(queue) == [
        (str(inner), [str(inner)], EntryState.WAITING),
        (str(downloads), [str(downloads / "x.zip")], EntryState.WAITING),
    ]
    assert added.merged == ()


def test_files_of_different_folders_are_entries_of_their_own(tmp_path):
    downloads = _folder(tmp_path, "Downloads", files=("x.zip",))
    inner = _folder(downloads, "BDNetdown", files=("a.7z",))
    queue = QueueModel()

    queue.add([str(downloads / "x.zip"), str(inner / "a.7z")])

    assert [entry.root for entry in queue.entries] == [str(downloads), str(inner)]


def test_a_file_inside_a_queued_folder_is_part_of_it(tmp_path):
    a = _folder(tmp_path, "a", files=("in.7z",))
    queue = QueueModel()
    queue.add([str(a)])

    added = queue.add([str(a / "in.7z")])

    assert _shape(queue) == [(str(a), [str(a)], EntryState.WAITING)]
    assert added.merged == ((str(a / "in.7z"), str(a)),)


def test_a_folder_added_around_queued_files_takes_them_in(tmp_path):
    a = _folder(tmp_path, "a", files=("in.7z",))
    queue = QueueModel()
    queue.add([str(a / "in.7z")])

    added = queue.add([str(a)])

    assert _shape(queue) == [(str(a), [str(a)], EntryState.WAITING)]
    assert added.merged == ((str(a / "in.7z"), str(a)),)


def test_the_same_path_twice_is_listed_once(tmp_path):
    a = _folder(tmp_path, "a")
    queue = QueueModel()
    (first,) = queue.add([str(a)]).entry_ids

    added = queue.add([str(a) + os.sep, str(a)])

    assert _shape(queue) == [(str(a), [str(a)], EntryState.WAITING)]
    assert added.entry_ids == (first,)


def test_path_that_does_not_exist_is_not_queued(tmp_path):
    a = _folder(tmp_path, "a")
    queue = QueueModel()

    added = queue.add([str(tmp_path / "typo"), str(a)])

    assert _shape(queue) == [(str(a), [str(a)], EntryState.WAITING)]
    assert added.missing == (str(tmp_path / "typo"),)


def test_default_output_folder_is_unzipped_in_the_root(tmp_path):
    mods = _folder(tmp_path, "mods")
    queue = QueueModel()
    queue.add([str(mods / "a.7z")])

    (entry,) = queue.entries

    assert entry.output_dir == str(mods / "unzipped")
    assert entry.chosen_output is None


# ------------------------------
# Merging only into a waiting entry
# ------------------------------


@pytest.mark.parametrize(
    "state",
    [
        EntryState.RUNNING,
        EntryState.NEEDS_ANSWER,
        EntryState.DONE,
        EntryState.DONE_UNRESOLVED,
        EntryState.CANCELLED,
        EntryState.FAILED,
    ],
)
def test_path_for_a_root_that_is_not_waiting_becomes_a_new_entry(tmp_path, state):
    a = _folder(tmp_path, "a", files=("a.7z", "late.7z"))
    b = _folder(tmp_path, "b")
    queue = QueueModel()
    queue.add([str(a), str(b)])
    running = queue.entries[0]
    running.state = state

    queue.add([str(a / "late.7z")])

    # The new entry is shown after the entry of its root; that one is unchanged.
    assert _shape(queue) == [
        (str(a), [str(a)], state),
        (str(a), [str(a / "late.7z")], EntryState.WAITING),
        (str(b), [str(b)], EntryState.WAITING),
    ]
    assert queue.entries[0] is running


def test_merged_entry_keeps_its_own_chosen_output_folder(tmp_path):
    a = _folder(tmp_path, "a")
    x, y = _folder(a, "x"), _folder(a, "y")
    queue = QueueModel()
    queue.add([str(x), str(y)])
    first, second = queue.entries
    queue.choose_output(first.id, str(tmp_path / "out-x"))
    queue.choose_output(second.id, str(tmp_path / "out-y"))

    queue.add([str(a)])

    (entry,) = queue.entries
    assert entry is first
    assert entry.chosen_output == str(tmp_path / "out-x")
    assert entry.output_dir == str(tmp_path / "out-x")


def test_entry_that_waits_again_takes_over_a_later_entry_of_its_root(tmp_path):
    a = _folder(tmp_path, "a", files=("a.7z", "late.7z"))
    queue = QueueModel()
    queue.add([str(a)])
    first = queue.entries[0]
    first.state = EntryState.RUNNING
    queue.add([str(a / "late.7z")])

    queue.wait_again(first.id)

    # `late.7z` is in `a`: it is extracted with it and not listed again.
    assert _shape(queue) == [(str(a), [str(a)], EntryState.WAITING)]
    assert queue.entries[0] is first


# ------------------------------
# Remove
# ------------------------------


@pytest.mark.parametrize(
    "state, removable",
    [
        (EntryState.WAITING, True),
        (EntryState.DONE, True),
        (EntryState.DONE_UNRESOLVED, True),
        (EntryState.FAILED, True),
        (EntryState.CANCELLED, True),
        (EntryState.RUNNING, False),
        (EntryState.NEEDS_ANSWER, False),
    ],
)
def test_every_entry_that_is_not_running_can_be_removed(tmp_path, state, removable):
    a = _folder(tmp_path, "a")
    queue = QueueModel()
    queue.add([str(a)])
    (entry,) = queue.entries
    entry.state = state

    assert entry.removable is removable
    assert queue.remove(entry.id) is removable
    assert queue.remove(999) is False
    assert (queue.entries == []) is removable
    assert _tree(a) == ["a.7z"]  # removing touches no file


def test_clear_removes_every_entry_that_is_not_running(tmp_path):
    a, b, c, d = (_folder(tmp_path, name) for name in "abcd")
    queue = QueueModel()
    queue.add([str(a), str(b), str(c), str(d)])
    done, running, waiting, asking = queue.entries
    done.state = EntryState.DONE
    running.state = EntryState.RUNNING
    asking.state = EntryState.NEEDS_ANSWER

    assert queue.clear() == 2

    assert queue.entries == [running, asking]
    assert queue.clear() == 0


# ------------------------------
# The default output folder (Settings page)
# ------------------------------


def test_without_a_default_folder_outputs_stay_in_the_root(tmp_path):
    a = _folder(tmp_path, "a")
    queue = QueueModel()
    queue.add([str(a)])

    (entry,) = queue.entries
    assert entry.default_output is None
    assert entry.output_dir == str(a / "unzipped")


def test_a_default_folder_gives_each_root_a_folder_named_after_it(tmp_path):
    a, b = _folder(tmp_path / "in", "a"), _folder(tmp_path / "in", "b")
    out = tmp_path / "out"
    queue = QueueModel()
    queue.add([str(a), str(b)])

    queue.set_default_folder(str(out))

    assert [entry.output_dir for entry in queue.entries] == [
        str(out / "a"),
        str(out / "b"),
    ]
    assert not out.exists()  # nothing is created before Start
    queue.set_default_folder(None)
    assert queue.entries[0].output_dir == str(a / "unzipped")


def test_repeated_names_are_numbered_and_new_entries_follow_the_default(tmp_path):
    first = _folder(tmp_path / "x", "mods")
    second = _folder(tmp_path / "y", "mods")
    out = tmp_path / "out"
    queue = QueueModel()
    queue.set_default_folder(str(out))

    queue.add([str(first), str(second)])

    assert [entry.output_dir for entry in queue.entries] == [
        str(out / "mods"),
        str(out / "mods (2)"),
    ]


def test_a_chosen_folder_wins_over_the_default(tmp_path):
    a = _folder(tmp_path, "a")
    queue = QueueModel()
    queue.add([str(a)])
    (entry,) = queue.entries
    queue.set_default_folder(str(tmp_path / "out"))

    queue.choose_output(entry.id, str(tmp_path / "mine"))

    assert entry.output_dir == str(tmp_path / "mine")
    queue.choose_output(entry.id, None)
    assert entry.output_dir == str(tmp_path / "out" / "a")


def test_an_entry_that_is_not_waiting_keeps_its_folder_and_its_name(tmp_path):
    first = _folder(tmp_path / "x", "mods")
    second = _folder(tmp_path / "y", "mods")
    out = tmp_path / "out"
    queue = QueueModel()
    queue.set_default_folder(str(out))
    queue.add([str(first)])
    (running,) = queue.entries
    running.state = EntryState.RUNNING

    queue.set_default_folder(str(tmp_path / "elsewhere"))
    queue.set_default_folder(str(out))
    queue.add([str(second)])

    assert running.output_dir == str(out / "mods")
    assert queue.entries[1].output_dir == str(out / "mods (2)")


def test_a_root_without_a_name_gets_output():
    assert default_output_name(os.path.abspath(os.sep)) == "output"
    assert default_output_name(os.path.join(os.sep, "data", "mods", "")) == "mods"


def test_default_outputs_are_checked_with_the_engines_rules(tmp_path):
    a, b = _folder(tmp_path, "a"), _folder(tmp_path, "b")
    queue = QueueModel()
    queue.add([str(a), str(b)])
    # The default folder lies inside `a`: `a/out/b` is inside another root.
    queue.set_default_folder(str(a / "out"))
    first, second = queue.entries

    refused = refused_outputs(queue.entries)

    assert {entry_id: r.code for entry_id, r in refused.items()} == {
        second.id: output_location.IN_OTHER_ROOT
    }


# ------------------------------
# Output folders
# ------------------------------


def _refusal(queue, entry, folder):
    with pytest.raises(output_location.OutputRefused) as refused:
        queue.choose_output(entry.id, str(folder))
    return refused.value.code


def test_chosen_output_folder_is_checked_with_the_engines_rules(tmp_path):
    a, b = _folder(tmp_path, "a"), _folder(tmp_path, "b")
    queue = QueueModel()
    queue.add([str(a), str(b)])
    first, second = queue.entries

    assert _refusal(queue, first, a) == output_location.IS_ROOT
    assert _refusal(queue, first, b) == output_location.IN_OTHER_ROOT
    assert _refusal(queue, first, b / "unzipped") == output_location.IN_OTHER_ROOT
    assert first.chosen_output is None

    queue.choose_output(first.id, str(tmp_path / "out"))
    assert first.output_dir == str(tmp_path / "out")
    # Whichever of the two entries asks second: one folder, one root.
    assert _refusal(queue, second, tmp_path / "out") == output_location.SHARED
    queue.choose_output(second.id, str(tmp_path / "other"))
    assert _refusal(queue, first, tmp_path / "other") == output_location.SHARED

    queue.choose_output(first.id, None)
    assert first.chosen_output is None
    assert first.output_dir == str(a / "unzipped")


def test_another_entrys_bad_folder_does_not_refuse_this_one(tmp_path):
    a, b = _folder(tmp_path, "a"), _folder(tmp_path, "b")
    queue = QueueModel()
    queue.add([str(a), str(b)])
    first, second = queue.entries
    first.chosen_output = str(b)  # became wrong after it was chosen

    queue.choose_output(second.id, str(tmp_path / "out"))

    assert second.chosen_output == str(tmp_path / "out")


def test_output_folder_can_only_be_chosen_while_the_entry_waits(tmp_path):
    a = _folder(tmp_path, "a")
    queue = QueueModel()
    queue.add([str(a)])
    (entry,) = queue.entries
    entry.state = EntryState.DONE

    with pytest.raises(ValueError):
        queue.choose_output(entry.id, str(tmp_path / "out"))


def test_a_finished_entry_of_the_same_root_does_not_block_the_same_folder(tmp_path):
    a = _folder(tmp_path, "a", files=("a.7z", "late.7z"))
    queue = QueueModel()
    queue.add([str(a)])
    done = queue.entries[0]
    queue.choose_output(done.id, str(tmp_path / "out"))
    done.state = EntryState.DONE
    queue.add([str(a / "late.7z")])
    again = queue.entries[1]

    queue.choose_output(again.id, str(tmp_path / "out"))

    assert again.chosen_output == str(tmp_path / "out")


def test_outputs_of_a_batch_are_checked_together(tmp_path):
    a, b, c = (_folder(tmp_path, name) for name in "abc")
    queue = QueueModel()
    queue.add([str(a), str(b), str(c)])
    first, second, third = queue.entries
    first.chosen_output = str(tmp_path / "out")
    second.chosen_output = str(tmp_path / "out")
    third.chosen_output = str(a / "inside-a")

    refused = refused_outputs(queue.entries)

    assert {entry_id: r.code for entry_id, r in refused.items()} == {
        second.id: output_location.SHARED,
        third.id: output_location.IN_OTHER_ROOT,
    }
    assert not os.path.exists(tmp_path / "out")  # the check creates nothing


# ------------------------------
# Checks used at Start
# ------------------------------


def test_missing_path_names_the_path_that_is_gone(tmp_path):
    mods = _folder(tmp_path, "mods", files=("a.7z", "b.7z"))
    queue = QueueModel()
    queue.add([str(mods / "a.7z"), str(mods / "b.7z")])
    (entry,) = queue.entries

    assert missing_path(entry) is None
    os.remove(mods / "b.7z")
    assert missing_path(entry) == str(mods / "b.7z")


def test_folder_replaced_by_a_file_no_longer_matches_its_root(tmp_path):
    a = _folder(tmp_path, "a")
    sub = _folder(a, "sub", files=())
    queue = QueueModel()
    queue.add([str(sub)])
    (entry,) = queue.entries
    os.rmdir(sub)
    sub.write_bytes(b"now a file")

    # It exists, but as a file its root would be the parent folder.
    assert missing_path(entry) == str(sub)


def test_root_in_use_only_for_a_work_directory_of_another_running_process(
    monkeypatch, tmp_path
):
    a = _folder(tmp_path, "a")
    assert root_in_use(str(a)) is False

    leftover = a / "temp.deepunzip-old"
    leftover.mkdir()
    wp.mark_work_dir(str(leftover), pid=os.getpid())
    assert root_in_use(str(a)) is False  # this process: a leftover

    monkeypatch.setattr(work_dirs, "_process_running", lambda pid: True)
    wp.mark_work_dir(str(leftover), pid=os.getpid() + 1)
    assert root_in_use(str(a)) is True


def _live_run_in(monkeypatch, folder):
    work = folder / "temp.deepunzip-live"
    work.mkdir()
    monkeypatch.setattr(work_dirs, "_process_running", lambda pid: True)
    wp.mark_work_dir(str(work), pid=os.getpid() + 1)
    return work


def test_a_run_in_a_subfolder_makes_the_folder_busy(monkeypatch, tmp_path):
    """A scan of downloads takes in downloads/child, which another program
    is extracting."""
    downloads = _folder(tmp_path, "downloads")
    child = _folder(downloads, "child")
    _live_run_in(monkeypatch, child)

    assert root_in_use(str(downloads)) is True


def test_a_run_on_an_enclosing_folder_makes_the_folder_busy(monkeypatch, tmp_path):
    """Another program extracting downloads scans downloads/child too."""
    downloads = _folder(tmp_path, "downloads")
    child = _folder(downloads, "child")
    _live_run_in(monkeypatch, downloads)

    assert root_in_use(str(child)) is True


def test_runs_outside_the_scan_do_not_make_the_folder_busy(monkeypatch, tmp_path):
    downloads = _folder(tmp_path, "downloads")
    sibling = _folder(tmp_path, "sibling")
    output = _folder(downloads, "unzipped")
    _live_run_in(monkeypatch, sibling)
    _live_run_in(monkeypatch, output)  # the output folder is not scanned

    assert root_in_use(str(downloads)) is False


# ------------------------------
# Entries whose paths changed on disk while they waited
# ------------------------------


def test_vanished_folder_does_not_pull_its_sibling_into_the_parent(tmp_path):
    outer = _folder(tmp_path, "outer")
    sub, other = _folder(outer, "sub"), _folder(outer, "other")
    unrelated = _folder(tmp_path, "unrelated")
    queue = QueueModel()
    queue.add([str(sub), str(other)])
    first, second = queue.entries
    shutil.rmtree(sub)

    # A path that is gone would count as a file of its parent folder.
    queue.add([str(unrelated)])

    assert _shape(queue) == [
        (str(sub), [str(sub)], EntryState.WAITING),
        (str(other), [str(other)], EntryState.WAITING),
        (str(unrelated), [str(unrelated)], EntryState.WAITING),
    ]
    assert queue.entries[:2] == [first, second]
    assert missing_path(first) == str(sub)
    assert missing_path(second) is None


def test_folder_replaced_by_a_file_keeps_its_root_when_something_is_added(tmp_path):
    outer = _folder(tmp_path, "outer")
    sub = _folder(outer, "sub", files=())
    unrelated = _folder(tmp_path, "unrelated")
    queue = QueueModel()
    queue.add([str(sub)])
    (entry,) = queue.entries
    os.rmdir(sub)
    sub.write_bytes(b"now a file")

    added = queue.add([str(unrelated), str(outer / "a.7z")])

    # Its root is not recomputed from what is on disk now, so Start refuses it.
    assert (entry.root, entry.paths) == (str(sub), [str(sub)])
    assert missing_path(entry) == str(sub)
    assert entry.id not in added.entry_ids
    assert [e.root for e in queue.entries] == [str(sub), str(unrelated), str(outer)]


def test_changed_entry_is_left_alone_when_another_entry_waits_again(tmp_path):
    outer = _folder(tmp_path, "outer")
    sub = _folder(outer, "sub")
    queue = QueueModel()
    queue.add([str(outer)])
    (merged,) = queue.entries
    merged.state = EntryState.RUNNING
    queue.add([str(sub)])
    waiting = queue.entries[1]
    shutil.rmtree(sub)

    queue.wait_again(merged.id)

    # The entry of the vanished folder is not merged: it fails on its own.
    assert _shape(queue) == [
        (str(outer), [str(outer)], EntryState.WAITING),
        (str(sub), [str(sub)], EntryState.WAITING),
    ]
    assert queue.entries[1] is waiting


def test_entry_that_waits_again_takes_over_a_later_entry_with_the_same_path(tmp_path):
    a = _folder(tmp_path, "a")
    queue = QueueModel()
    queue.add([str(a)])
    first = queue.entries[0]
    first.state = EntryState.RUNNING
    queue.add([str(a)])
    assert len(queue.entries) == 2

    queue.wait_again(first.id)

    assert _shape(queue) == [(str(a), [str(a)], EntryState.WAITING)]
    assert queue.entries[0] is first


def test_a_refused_entry_keeps_its_input_protected(tmp_path):
    """A later entry whose own folder is refused is still another root: an
    earlier entry's output must not land inside its input."""
    parent = tmp_path / "p"
    sub = _folder(parent, "sub")
    (parent / "x.7z").write_bytes(b"data")
    queue = QueueModel()
    queue.add([str(parent / "x.7z"), str(sub)])
    file_entry, sub_entry = queue.entries
    assert (file_entry.root, sub_entry.root) == (str(parent), str(sub))
    # As the folders stand after the Settings page changed during a batch.
    file_entry.chosen_output = str(sub / "out")
    sub_entry.chosen_output = str(sub)  # the root itself: refused

    refused = refused_outputs([sub_entry, file_entry])

    assert {entry_id: r.code for entry_id, r in refused.items()} == {
        sub_entry.id: output_location.IS_ROOT,
        file_entry.id: output_location.IN_OTHER_ROOT,
    }


def test_a_default_output_inside_another_entrys_input_is_refused(tmp_path):
    """With no folder chosen, `p/archive.zip` writes to `p/unzipped`, which
    is the input of the entry queued for that existing folder."""
    parent = tmp_path / "p"
    unzipped = _folder(parent, "unzipped", files=("old.7z",))
    (parent / "archive.zip").write_bytes(b"data")
    queue = QueueModel()
    queue.add([str(parent / "archive.zip"), str(unzipped)])
    file_entry, folder_entry = queue.entries
    assert (file_entry.root, folder_entry.root) == (str(parent), str(unzipped))
    assert file_entry.given_output is None and folder_entry.given_output is None

    refused = refused_outputs(queue.entries)

    assert {entry_id: r.code for entry_id, r in refused.items()} == {
        file_entry.id: output_location.IN_OTHER_ROOT,
    }


def test_a_default_output_reached_through_a_link_is_still_refused(tmp_path):
    """The same folder queued under another name (a link, a junction or
    another letter case) is the same place: the check is by place on disk."""
    parent = tmp_path / "p"
    unzipped = _folder(parent, "unzipped", files=("old.7z",))
    (parent / "archive.zip").write_bytes(b"data")
    alias = tmp_path / "alias"
    try:
        os.symlink(unzipped, alias, target_is_directory=True)
    except OSError:
        pytest.skip("symbolic links are not allowed here")
    queue = QueueModel()
    queue.add([str(parent / "archive.zip"), str(alias)])
    file_entry, folder_entry = queue.entries
    assert folder_entry.root == str(alias)

    refused = refused_outputs(queue.entries)

    assert {entry_id: r.code for entry_id, r in refused.items()} == {
        file_entry.id: output_location.IN_OTHER_ROOT,
    }


def test_a_queued_file_link_inside_another_entrys_output_is_refused(tmp_path):
    """A queued archive that is a link placed in `p/unzipped` resolves
    elsewhere, but its job scans `p/unzipped` itself for sibling volumes:
    the first entry's output is still another entry's input."""
    parent = tmp_path / "p"
    unzipped = _folder(parent, "unzipped", files=())
    (parent / "archive.zip").write_bytes(b"data")
    elsewhere = _folder(tmp_path, "elsewhere", files=("real.7z",))
    link = unzipped / "link.7z"
    try:
        os.symlink(elsewhere / "real.7z", link)
    except OSError:
        pytest.skip("symbolic links are not allowed here")
    queue = QueueModel()
    queue.add([str(parent / "archive.zip"), str(link)])
    file_entry, link_entry = queue.entries
    assert link_entry.root == str(unzipped)

    refused = refused_outputs(queue.entries)

    assert refused[file_entry.id].code == output_location.IN_OTHER_ROOT


def test_a_file_and_a_sibling_folder_keep_their_default_outputs(tmp_path):
    parent = tmp_path / "p"
    sub = _folder(parent, "sub")
    (parent / "x.7z").write_bytes(b"data")
    queue = QueueModel()
    queue.add([str(parent / "x.7z"), str(sub)])

    assert refused_outputs(queue.entries) == {}


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symbolic links")
def test_a_queued_folder_replaced_by_a_link_is_not_what_was_added(tmp_path):
    """A link to another folder passes `isdir`; it is still not the folder
    the user chose, and its target must not be scanned."""
    chosen = _folder(tmp_path, "chosen")
    other = _folder(tmp_path, "other")
    queue = QueueModel()
    queue.add([str(chosen)])
    (entry,) = queue.entries
    assert missing_path(entry) is None

    shutil.rmtree(chosen)
    try:
        os.symlink(other, chosen, target_is_directory=True)
    except OSError:
        pytest.skip("symbolic links are not allowed here")

    assert missing_path(entry) == str(chosen)


def test_a_folder_made_again_at_the_chosen_place_is_still_the_chosen_folder(
    tmp_path,
):
    """A plain folder at the same place, reached without a link, is where
    the user pointed. Its file id may differ (always on Windows), so the
    identity is the place on disk, not the inode."""
    chosen = _folder(tmp_path, "chosen")
    queue = QueueModel()
    queue.add([str(chosen)])
    (entry,) = queue.entries

    os.rename(chosen, tmp_path / "moved")  # the old inode stays in use
    _folder(tmp_path, "chosen", files=("b.7z",))

    assert missing_path(entry) is None


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symbolic links")
def test_a_queued_folder_reached_through_a_swapped_parent_is_not_what_was_added(
    tmp_path,
):
    parent = _folder(tmp_path, "parent")
    chosen = _folder(parent, "chosen")
    elsewhere = _folder(tmp_path, "elsewhere")
    _folder(elsewhere, "chosen")
    queue = QueueModel()
    queue.add([str(chosen)])
    (entry,) = queue.entries

    shutil.rmtree(parent)
    try:
        os.symlink(elsewhere, parent, target_is_directory=True)
    except OSError:
        pytest.skip("symbolic links are not allowed here")

    assert missing_path(entry) == str(chosen)


@pytest.mark.skipif(not hasattr(os, "symlink"), reason="needs symbolic links")
def test_a_queued_files_folder_replaced_by_a_link_is_not_what_was_added(tmp_path):
    """A file-only entry runs in its folder: if that folder becomes a link to
    another one holding a file of the same name, the engine must not run
    there."""
    chosen = _folder(tmp_path, "chosen", files=("a.7z",))
    elsewhere = _folder(tmp_path, "elsewhere", files=("a.7z",))
    queue = QueueModel()
    queue.add([str(chosen / "a.7z")])
    (entry,) = queue.entries
    assert missing_path(entry) is None

    shutil.rmtree(chosen)
    try:
        os.symlink(elsewhere, chosen, target_is_directory=True)
    except OSError:
        pytest.skip("symbolic links are not allowed here")

    assert missing_path(entry) is not None
