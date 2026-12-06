"""The controller of the graphical program: Start, its checks, one engine
call per entry (no Qt, no threads)."""

import os
import shutil

import pytest

import deepunzip.main as main
import test_main
from deepunzip.gui.controller import Controller
from deepunzip.gui.view_model import BatchState, EntryState
from deepunzip.modules import events as ev
from deepunzip.modules import output_location
from deepunzip.modules import work_dirs
from deepunzip.modules import work_pool as wp

from gui_support import entry_of, make_root, pool_result, states, when

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py


@pytest.fixture(autouse=True)
def _no_sink_left_behind():
    yield
    ev.set_sink(None)


def _calls(monkeypatch):
    """Record every `extract_files` call; the real one still runs."""
    calls = []
    real = main.extract_files

    def extract_files(paths, **kwargs):
        calls.append((list(paths), kwargs))
        return real(paths, **kwargs)

    monkeypatch.setattr(main, "extract_files", extract_files)
    return calls


# ------------------------------
# Adding and Start
# ------------------------------


def test_adding_starts_nothing(fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    controller = Controller()

    added = controller.add_paths([str(a), str(tmp_path / "typo")])

    assert states(controller) == [("a", "waiting")]
    assert added.missing == (str(tmp_path / "typo"),)
    assert added.problems == (f"Not added, it does not exist: {tmp_path / 'typo'}",)
    assert fake_7z["extracted"] == []
    assert os.listdir(a) == ["a.7z"]  # no rename, no work directory
    view = controller.batch_view()
    assert view.state is BatchState.IDLE and view.can_start and view.safe_to_exit
    assert not (view.can_pause or view.can_resume or view.can_cancel)


def test_start_runs_the_waiting_entries_in_queue_order(fake_7z, tmp_path):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    controller = Controller()
    controller.add_paths([str(a), str(b)])

    assert controller.start() is True

    assert fake_7z["extracted"] == ["a.7z", "b.7z"]
    assert states(controller) == [("a", "done"), ("b", "done")]
    assert os.listdir(a / "unzipped") == ["a.txt"]
    view = controller.batch_view()
    assert view.state is BatchState.IDLE and not view.can_start  # nothing waits


def test_batch_view_counts_the_entries_that_start_would_take(fake_7z, tmp_path):
    a, b, c = (make_root(fake_7z, tmp_path, name) for name in "abc")
    controller = Controller()
    assert controller.batch_view().waiting == 0

    controller.add_paths([str(a), str(b)])
    assert controller.batch_view().waiting == 2

    during = []
    when(
        controller,
        lambda: entry_of(controller, a).state is EntryState.RUNNING,
        lambda: during.append(controller.batch_view().waiting),
    )
    controller.start()
    controller.add_paths([str(c)])

    assert during == [1]  # b; a is running
    assert controller.batch_view().waiting == 1  # c


def test_start_with_nothing_waiting_does_nothing(fake_7z, tmp_path):
    controller = Controller()

    assert controller.start() is False
    assert controller.batch_view().state is BatchState.IDLE


def test_entry_added_during_a_batch_waits_until_start_is_pressed_again(
    fake_7z, tmp_path
):
    a, b, c = (make_root(fake_7z, tmp_path, name) for name in "abc")
    controller = Controller()
    controller.add_paths([str(a), str(b)])
    during = {}

    def add_c():
        controller.add_paths([str(c)])
        view = controller.batch_view()
        during.update(state=view.state, can_start=view.can_start)
        assert controller.start() is False

    when(controller, lambda: entry_of(controller, a).state is EntryState.RUNNING, add_c)
    controller.start()

    assert during == {"state": BatchState.RUNNING, "can_start": False}
    assert states(controller) == [("a", "done"), ("b", "done"), ("c", "waiting")]
    assert fake_7z["extracted"] == ["a.7z", "b.7z"]
    assert controller.batch_view().can_start

    controller.start()
    assert states(controller)[-1] == ("c", "done")


def test_waiting_entry_of_the_batch_can_still_be_removed(fake_7z, tmp_path):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    controller = Controller()
    controller.add_paths([str(a), str(b)])
    first, second = controller.entries
    removed = []
    when(
        controller,
        lambda: first.state is EntryState.RUNNING,
        lambda: removed.extend(
            [controller.remove(first.id), controller.remove(second.id)]
        ),
    )

    controller.start()

    assert removed == [False, True]
    assert states(controller) == [("a", "done")]
    assert fake_7z["extracted"] == ["a.7z"]


# ------------------------------
# Checks at Start
# ------------------------------


def test_missing_folder_fails_its_entry_and_the_parent_is_untouched(fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    sub = make_root(fake_7z, a, "sub")
    b = make_root(fake_7z, tmp_path, "b")
    controller = Controller()
    controller.add_paths([str(sub), str(b)])
    shutil.rmtree(sub)

    controller.start()

    assert states(controller) == [("sub", "failed"), ("b", "done")]
    failed = controller.entries[0]
    assert str(sub) in failed.failure
    assert failed.result.status == "failed"
    assert failed.failure in failed.result.headline
    # The vanished folder did not make its parent the input root.
    assert os.listdir(a) == ["a.7z"]
    assert fake_7z["extracted"] == ["b.7z"]


def test_root_with_another_processs_work_directory_fails(
    fake_7z, monkeypatch, tmp_path
):
    a = make_root(fake_7z, tmp_path, "a")
    leftover = a / "temp.deepunzip-other"
    leftover.mkdir()
    wp.mark_work_dir(str(leftover), pid=os.getpid() + 1)
    monkeypatch.setattr(work_dirs, "_process_running", lambda pid: True)
    controller = Controller()
    controller.add_paths([str(a)])

    assert controller.start() is False

    (entry,) = controller.entries
    assert entry.state is EntryState.FAILED
    assert entry.failure == (
        f"Another running DeepUnzip is working on this folder: {a}"
    )
    assert fake_7z["extracted"] == []
    assert sorted(os.listdir(a)) == ["a.7z", "temp.deepunzip-other"]
    assert controller.batch_view().state is BatchState.IDLE


def test_output_folders_of_the_batch_are_checked_together(fake_7z, tmp_path):
    a, b, c = (make_root(fake_7z, tmp_path, name) for name in "abc")
    out = tmp_path / "out"
    controller = Controller()
    controller.add_paths([str(a), str(b), str(c)])
    first, second, third = controller.entries
    assert controller.set_output(first.id, str(out)) is None
    # Chosen before the folders clashed: the choice is checked again at Start.
    second.chosen_output = str(out)
    third.chosen_output = str(a / "in-a")

    controller.start()

    assert states(controller) == [("a", "done"), ("b", "failed"), ("c", "failed")]
    assert second.failure == (
        f"Two input folders have the same output folder {out}: {b} and {a}"
    )
    assert "is, or is inside, another input folder" in third.failure
    assert fake_7z["extracted"] == ["a.7z"]
    assert os.listdir(out) == ["a.txt"]


def test_an_entry_that_cannot_run_still_protects_its_input(
    fake_7z, tmp_path, monkeypatch
):
    """B is busy in another program, so it does not run; its folder is still
    an input, and A's chosen output inside it is refused."""
    import deepunzip.gui.controller as controller_module

    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    controller = Controller()
    controller.add_paths([str(a)])
    (first,) = controller.entries
    first.chosen_output = str(b / "results")  # chosen before B was queued
    controller.add_paths([str(b)])
    busy = str(b)
    monkeypatch.setattr(
        controller_module, "root_in_use", lambda root: os.path.samefile(root, busy)
    )

    controller.start()

    assert states(controller) == [("a", "failed"), ("b", "failed")]
    assert "is, or is inside, another input folder" in first.failure
    assert fake_7z["extracted"] == []
    assert not (b / "results").exists()


def test_choosing_an_output_folder_that_is_not_allowed_says_why(fake_7z, tmp_path):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    controller = Controller()
    controller.add_paths([str(a), str(b)])
    first, _second = controller.entries
    assert first.output_dir == str(a / "unzipped")

    assert controller.set_output(first.id, str(a)) == (
        f"The output folder is the input folder itself: {a}"
    )
    refusal = controller.set_output(first.id, str(b))
    assert "is, or is inside, another input folder" in refusal
    assert first.chosen_output is None

    assert controller.set_output(first.id, str(tmp_path / "out")) is None
    assert first.output_dir == str(tmp_path / "out")
    assert controller.set_output(first.id, None) is None
    assert first.output_dir == str(a / "unzipped")


# ------------------------------
# One engine call per entry
# ------------------------------


def test_each_entry_is_one_engine_call_with_the_batchs_objects(
    fake_7z, monkeypatch, tmp_path
):
    mods = make_root(
        fake_7z, tmp_path, "mods", {"x.7z": {"x.txt": "x"}, "y.7z": {"y.txt": "y"}}
    )
    b = make_root(fake_7z, tmp_path, "b")
    out = tmp_path / "out"
    calls = _calls(monkeypatch)
    controller = Controller()
    controller.add_paths([str(mods / "x.7z"), str(mods / "y.7z"), str(b)])
    controller.set_output(controller.entries[0].id, str(out))

    controller.start()

    (paths_a, first), (paths_b, second) = calls
    assert paths_a == [str(mods / "x.7z"), str(mods / "y.7z")]
    assert paths_b == [str(b)]
    assert first["output_dirs"] == {path: str(out) for path in paths_a}
    assert not second["output_dirs"]
    assert first["interactive"] is False and second["interactive"] is False
    assert first["books"] is second["books"] is controller.books
    assert first["control"] is second["control"]
    for name in ("prompt", "recover", "save_destination"):
        assert callable(first[name])
    assert sorted(os.listdir(out)) == ["x.txt", "y.txt"]

    c = make_root(fake_7z, tmp_path, "c")
    controller.add_paths([str(c)])
    controller.start()

    assert calls[2][1]["control"] is not first["control"]  # one per batch
    assert calls[2][1]["books"] is controller.books


def test_deletion_mode_and_rename_rules_are_read_when_each_entry_starts(
    fake_7z, monkeypatch, tmp_path
):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    modes = iter([True, False])
    rules_read = []
    real_load = main.cloak_rule_store.load_active

    def load_active(*args, **kwargs):
        rules_read.append(len(fake_7z["extracted"]))
        return real_load(*args, **kwargs)

    monkeypatch.setattr(main.cloak_rule_store, "load_active", load_active)
    controller = Controller(recycle_bin=lambda: next(modes))
    controller.add_paths([str(a), str(b)])

    controller.start()

    assert fake_7z["removed"]["a.7z"] is True
    assert fake_7z["removed"]["b.7z"] is False
    assert [entry.recycle_bin for entry in controller.entries] == [True, False]
    # Once per entry: before a.7z, and again after it, before b.7z.
    assert rules_read == [0, 1]


def test_missing_engine_fails_every_entry_before_anything_is_renamed(
    fake_7z, monkeypatch, tmp_path
):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    calls = _calls(monkeypatch)

    def missing(*args):
        raise main.archive_utils.SevenZipNotFoundError("7-Zip executable not found")

    monkeypatch.setattr(main.archive_utils, "resolve_seven_zip_path", missing)
    controller = Controller()
    controller.add_paths([str(a), str(b)])

    controller.start()

    assert states(controller) == [("a", "failed"), ("b", "failed")]
    assert controller.entries[0].failure == "7-Zip executable not found"
    assert calls == []
    assert os.listdir(a) == ["a.7z"] and os.listdir(b) == ["b.7z"]
    assert controller.batch_view().state is BatchState.IDLE


def test_exception_during_the_call_fails_the_entry_and_the_next_one_runs(
    fake_7z, monkeypatch, tmp_path
):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    real = main.extract_files

    def extract_files(paths, **kwargs):
        if paths == [str(a)]:
            raise RuntimeError("disk on fire")
        return real(paths, **kwargs)

    monkeypatch.setattr(main, "extract_files", extract_files)
    controller = Controller()
    controller.add_paths([str(a), str(b)])

    controller.start()

    assert states(controller) == [("a", "failed"), ("b", "done")]
    assert controller.entries[0].failure == "Unexpected error: disk on fire"
    assert fake_7z["extracted"] == ["b.7z"]


def test_output_folder_refused_by_the_engine_fails_the_entry_with_the_reason(
    fake_7z, monkeypatch, tmp_path
):
    a = make_root(fake_7z, tmp_path, "a")

    def extract_files(paths, **kwargs):
        raise output_location.OutputRefused(
            output_location.NOT_WRITABLE, str(tmp_path / "out"), str(a)
        )

    monkeypatch.setattr(main, "extract_files", extract_files)
    controller = Controller()
    controller.add_paths([str(a)])

    controller.start()

    assert controller.entries[0].failure == (
        f"The output folder cannot be created or written to: {tmp_path / 'out'}"
    )


def test_entry_whose_path_vanishes_while_an_earlier_entry_runs_fails(fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    outer = make_root(fake_7z, tmp_path, "outer")
    sub = make_root(fake_7z, outer, "sub")
    controller = Controller()
    controller.add_paths([str(a), str(sub)])
    when(
        controller,
        lambda: entry_of(controller, a).state is EntryState.RUNNING,
        lambda: shutil.rmtree(sub),
    )

    controller.start()

    assert states(controller) == [("a", "done"), ("sub", "failed")]
    assert os.listdir(outer) == ["outer.7z"]


def test_call_that_returns_no_result_puts_the_entry_back(
    fake_7z, monkeypatch, tmp_path
):
    """The engine starts no root once a cancel is requested."""
    a = make_root(fake_7z, tmp_path, "a")
    monkeypatch.setattr(main, "extract_files", lambda paths, **kwargs: [])
    controller = Controller()
    controller.add_paths([str(a)])

    controller.start()

    assert states(controller) == [("a", "waiting")]
    assert controller.batch_view().can_start


def test_status_comes_from_the_result_of_the_call(fake_7z, monkeypatch, tmp_path):
    a, b, c = (make_root(fake_7z, tmp_path, name) for name in "abc")
    results = {
        str(a): pool_result(a),
        str(b): pool_result(b, cancelled=True),
        str(c): pool_result(c),
    }
    monkeypatch.setattr(
        main, "extract_files", lambda paths, **kwargs: [results[paths[0]]]
    )
    controller = Controller()
    controller.add_paths([str(a), str(b), str(c)])

    controller.start()

    assert states(controller) == [("a", "done"), ("b", "cancelled"), ("c", "done")]


def test_vanished_folder_fails_alone_also_when_something_was_added_meanwhile(
    fake_7z, tmp_path
):
    outer = make_root(fake_7z, tmp_path, "outer")
    sub = make_root(fake_7z, outer, "sub")
    other = make_root(fake_7z, outer, "other")
    late = make_root(fake_7z, tmp_path, "late")
    controller = Controller()
    controller.add_paths([str(sub), str(other)])
    shutil.rmtree(sub)
    controller.add_paths([str(late)])

    controller.start()

    assert states(controller) == [
        ("sub", "failed"),
        ("other", "done"),
        ("late", "done"),
    ]
    assert fake_7z["extracted"] == ["other.7z", "late.7z"]
    assert sorted(os.listdir(outer)) == ["other", "outer.7z"]  # not made the root


def test_folder_replaced_by_a_file_fails_and_its_parent_is_not_extracted(
    fake_7z, tmp_path
):
    outer = make_root(fake_7z, tmp_path, "outer")
    sub = make_root(fake_7z, outer, "sub")
    late = make_root(fake_7z, tmp_path, "late")
    controller = Controller()
    controller.add_paths([str(sub)])
    shutil.rmtree(sub)
    sub.write_bytes(b"now a file")
    controller.add_paths([str(late)])

    controller.start()

    assert states(controller) == [("sub", "failed"), ("late", "done")]
    assert str(sub) in controller.entries[0].failure
    assert fake_7z["extracted"] == ["late.7z"]
    assert sorted(os.listdir(outer)) == ["outer.7z", "sub"]


def test_entries_that_overlap_again_are_one_entry_at_start(fake_7z, tmp_path):
    outer = make_root(fake_7z, tmp_path, "outer")
    sub = make_root(fake_7z, outer, "sub")
    controller = Controller()
    controller.add_paths([str(sub)])
    shutil.rmtree(sub)
    controller.add_paths([str(outer)])  # the vanished entry takes nothing in
    assert states(controller) == [("sub", "waiting"), ("outer", "waiting")]
    make_root(fake_7z, outer, "sub")  # and then the folder is back

    controller.start()

    # One root, extracted once: the inner folder belongs to the outer one.
    assert states(controller) == [("outer", "done")]
    assert sorted(fake_7z["extracted"]) == ["outer.7z", "sub.7z"]


# ------------------------------
# Clear, and the default output folder
# ------------------------------


def test_clear_removes_the_entries_that_are_not_running(fake_7z, tmp_path):
    a, b = make_root(fake_7z, tmp_path, "a"), make_root(fake_7z, tmp_path, "b")
    controller = Controller()
    controller.add_paths([str(a)])
    controller.start()
    controller.add_paths([str(b)])
    changes = []
    controller.subscribe(changes.append)

    assert controller.clear() == 2

    assert controller.entries == []
    assert [change.kind for change in changes] == ["queue"]
    assert controller.batch_view().can_clear is False


def test_batch_view_says_when_there_is_something_to_clear(fake_7z, tmp_path):
    controller = Controller()
    assert controller.batch_view().can_clear is False

    controller.add_paths([str(make_root(fake_7z, tmp_path, "a"))])

    assert controller.batch_view().can_clear is True


def test_start_uses_the_default_folder_of_the_settings(fake_7z, monkeypatch, tmp_path):
    a = make_root(fake_7z, tmp_path / "in", "a")
    out = tmp_path / "out"
    folder = {"now": None}
    calls = _calls(monkeypatch)
    controller = Controller(default_output_folder=lambda: folder["now"])
    controller.add_paths([str(a)])
    assert controller.entries[0].output_dir == str(a / "unzipped")

    folder["now"] = str(out)
    controller.refresh_outputs()

    assert controller.entries[0].output_dir == str(out / "a")
    controller.start()
    ((paths, kwargs),) = calls
    assert kwargs["output_dirs"] == {str(a): str(out / "a")}
    assert os.listdir(out / "a") == ["a.txt"]


def test_a_path_inside_a_queued_folder_is_reported_not_listed(fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    controller = Controller()
    controller.add_paths([str(a)])

    added = controller.add_paths([str(a / "a.7z")])

    assert [entry.paths for entry in controller.entries] == [[str(a)]]
    assert added.problems == (
        f"{a / 'a.7z'} is inside {a}, which is already queued: it is extracted "
        "with it.",
    )


# ------------------------------
# A batch runs only what Start took
# ------------------------------


def test_folder_added_around_a_pending_file_does_not_widen_the_batch(fake_7z, tmp_path):
    """Dropping the parent folder of a pending file merges it into that
    entry; the wider entry waits for the next Start."""
    a = make_root(fake_7z, tmp_path, "a")
    outer = make_root(
        fake_7z, tmp_path, "outer", {"one.7z": {"one.txt": "1"}, "two.7z": {"2": "2"}}
    )
    controller = Controller()
    controller.add_paths([str(a), str(outer / "one.7z")])
    when(
        controller,
        lambda: entry_of(controller, a).state is EntryState.RUNNING,
        lambda: controller.add_paths([str(outer)]),
    )

    controller.start()

    assert states(controller) == [("a", "done"), ("outer", "waiting")]
    assert fake_7z["extracted"] == ["a.7z"]
    assert sorted(os.listdir(outer)) == ["one.7z", "two.7z"]


def test_queued_file_replaced_by_a_folder_fails_and_is_not_regrouped(fake_7z, tmp_path):
    """A file that became a folder is not taken in as a folder and extracted
    recursively."""
    root = make_root(
        fake_7z, tmp_path, "root", {"one.7z": {"one.txt": "1"}, "two.7z": {"2": "2"}}
    )
    controller = Controller()
    controller.add_paths([str(root / "one.7z"), str(root / "two.7z")])
    (root / "two.7z").unlink()
    (root / "two.7z").mkdir()
    (root / "two.7z" / "inner.7z").write_bytes(b"dummy")
    fake_7z["contents"]["inner.7z"] = {"inner.txt": "i"}
    controller.add_paths([str(make_root(fake_7z, tmp_path, "late"))])

    controller.start()

    assert states(controller) == [("root", "failed"), ("late", "done")]
    assert str(root / "two.7z") in controller.entries[0].failure
    assert fake_7z["extracted"] == ["late.7z"]
    assert os.listdir(root / "two.7z") == ["inner.7z"]


def test_output_folders_changed_during_a_batch_are_checked_again(fake_7z, tmp_path):
    """A default folder set while the batch runs must not send a pending
    entry's files into a later entry's input."""
    a, b, c = (make_root(fake_7z, tmp_path, name) for name in "abc")
    folder = {"value": None}
    controller = Controller(default_output_folder=lambda: folder["value"])
    controller.add_paths([str(a), str(b), str(c)])

    def into_c():
        folder["value"] = str(c)  # b's output would be c/b, inside c
        controller.refresh_outputs()

    when(
        controller, lambda: entry_of(controller, a).state is EntryState.RUNNING, into_c
    )

    controller.start()

    assert states(controller)[0] == ("a", "done")
    assert entry_of(controller, b).state is EntryState.FAILED
    assert not (c / "b").exists()
    assert "b.7z" not in fake_7z["extracted"]


def test_pending_entries_keep_their_output_folders_in_the_check(fake_7z, tmp_path):
    """x chose out/b; while a runs the default becomes out, so b's would be
    out/b too. The two pending entries must not share it."""
    a, b, x = (make_root(fake_7z, tmp_path, name) for name in "abx")
    out = tmp_path / "out"
    folder = {"value": None}
    controller = Controller(default_output_folder=lambda: folder["value"])
    controller.add_paths([str(a), str(b), str(x)])
    entry_of(controller, x).chosen_output = str(out / "b")

    def default_to_out():
        folder["value"] = str(out)
        controller.refresh_outputs()

    when(
        controller,
        lambda: entry_of(controller, a).state is EntryState.RUNNING,
        default_to_out,
    )

    controller.start()

    done = [
        e
        for e in (entry_of(controller, b), entry_of(controller, x))
        if e.state is EntryState.DONE
    ]
    assert entry_of(controller, b).given_output == str(out / "b")
    assert len(done) == 1
    assert sorted(os.listdir(out / "b")) in (["b.txt"], ["x.txt"])


def test_a_file_entry_with_one_archive_gone_still_protects_its_folder(
    fake_7z, tmp_path, monkeypatch
):
    """P's entry lists two archives; one vanished, so P does not run. Its
    folder is still where the other archive (and its volumes) live, so A's
    chosen output inside it is refused."""
    import deepunzip.gui.controller as controller_module

    a = make_root(fake_7z, tmp_path, "a")
    p = make_root(fake_7z, tmp_path, "p", {"one.7z": {"1": "1"}, "two.7z": {"2": "2"}})
    controller = Controller()
    controller.add_paths([str(a)])
    (first,) = controller.entries
    first.chosen_output = str(p / "results")
    controller.add_paths([str(p / "one.7z"), str(p / "two.7z")])
    (p / "two.7z").unlink()
    busy = str(p)
    monkeypatch.setattr(
        controller_module, "root_in_use", lambda root: os.path.samefile(root, busy)
    )

    controller.start()

    assert first.state is EntryState.FAILED
    assert "is, or is inside, another input folder" in first.failure
    assert not (p / "results").exists()
