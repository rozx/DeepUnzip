"""Pause, resume and cancel of a batch in the graphical program's controller
(no Qt, no threads): one RunControl per batch, on the mocked 7-Zip."""

import os
from shutil import rmtree

import pytest

import deepunzip.main as main
import test_main
from deepunzip.gui import updates as up
from deepunzip.gui.controller import Controller
from deepunzip.gui.view_model import BatchState, EntryState
from deepunzip.modules import events as ev
from deepunzip.modules.run_control import ExtractionCancelled

from gui_support import entry_of, make_root, pool_result, states, when

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py


@pytest.fixture(autouse=True)
def _no_sink_left_behind():
    yield
    ev.set_sink(None)


def _extracting(controller, name):
    """True while `name` is the archive in progress."""

    def check():
        return any(
            entry.live is not None
            and entry.live.current is not None
            and entry.live.current.name == name
            for entry in controller.entries
        )

    return check


def _batch_states(controller):
    seen = []

    def listener(change):
        state = controller.batch_view().state
        if change.kind == "batch" and (not seen or seen[-1] is not state):
            seen.append(state)

    controller.subscribe(listener)
    return seen


def _flags(view):
    return (view.can_start, view.can_pause, view.can_resume, view.can_cancel)


def _cancel_at(fake_7z, controller, name):
    """Press Cancel when `name` starts; 7-Zip is stopped in that call."""
    fake_7z["failures"][name] = ExtractionCancelled()
    when(controller, _extracting(controller, name), controller.cancel)


# ------------------------------
# Pause and resume
# ------------------------------


def test_pause_mid_archive_is_pausing_then_paused_then_resumed(fake_7z, tmp_path):
    a = make_root(
        fake_7z, tmp_path, "a", {"a1.7z": {"1.txt": "1"}, "a2.7z": {"2.txt": "2"}}
    )
    controller = Controller()
    controller.add_paths([str(a)])
    batch_states = _batch_states(controller)
    seen = {}

    def pause():
        assert controller.pause() is True
        view = controller.batch_view()
        seen["pausing"] = (view.state, view.text, _flags(view))

    def resume():
        view = controller.batch_view()
        seen["paused"] = (view.text, _flags(view), list(fake_7z["extracted"]))
        assert controller.resume() is True

    when(controller, _extracting(controller, "a1.7z"), pause)
    when(
        controller,
        lambda: controller.batch_view().state is BatchState.PAUSED,
        resume,
    )
    controller.start()

    # Start is never offered during a batch; Cancel stays available.
    assert seen["pausing"] == (
        BatchState.PAUSING,
        "Pausing after the current archive…",
        (False, False, True, True),
    )
    # The archive in progress finished first; the next one had not started.
    assert seen["paused"] == ("Paused", (False, False, True, True), ["a1.7z"])
    assert batch_states == [
        BatchState.RUNNING,
        BatchState.PAUSING,
        BatchState.PAUSED,
        BatchState.RUNNING,
        BatchState.IDLE,
    ]
    assert fake_7z["extracted"] == ["a1.7z", "a2.7z"]
    assert states(controller) == [("a", "done")]


def test_running_batch_offers_pause_and_cancel(fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    controller = Controller()
    controller.add_paths([str(a)])
    seen = []
    when(
        controller,
        _extracting(controller, "a.7z"),
        lambda: seen.append(controller.batch_view()),
    )

    controller.start()

    (view,) = seen
    assert (view.state, view.text) == (BatchState.RUNNING, "Extracting…")
    assert _flags(view) == (False, True, False, True)
    assert view.safe_to_exit is False


def test_pause_reached_between_two_entries_is_paused_with_resume(fake_7z, tmp_path):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    controller = Controller()
    controller.add_paths([str(a), str(b)])
    # During the last (the only) archive of the first entry.
    when(controller, _extracting(controller, "a.7z"), controller.pause)

    controller.start()

    view = controller.batch_view()
    assert (view.state, view.text) == (BatchState.PAUSED, "Paused")
    assert _flags(view) == (False, False, True, True)
    assert states(controller) == [("a", "done"), ("b", "waiting")]
    assert fake_7z["extracted"] == ["a.7z"]
    assert os.listdir(b) == ["b.7z"]  # not touched

    assert controller.resume() is True

    assert states(controller) == [("a", "done"), ("b", "done")]
    assert controller.batch_view().state is BatchState.IDLE


def test_resume_before_the_pause_took_effect_just_goes_on(fake_7z, tmp_path):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    controller = Controller()
    controller.add_paths([str(a), str(b)])
    batch_states = _batch_states(controller)

    def pause_and_resume():
        controller.pause()
        controller.resume()

    when(controller, _extracting(controller, "a.7z"), pause_and_resume)
    controller.start()

    assert BatchState.PAUSED not in batch_states
    assert states(controller) == [("a", "done"), ("b", "done")]


def test_late_news_of_a_pause_does_not_undo_a_resume(fake_7z, tmp_path):
    a = make_root(fake_7z, tmp_path, "a")
    controller = Controller()
    controller.add_paths([str(a)])
    (entry,) = controller.entries
    seen = []

    def late_pause():
        controller.apply(up.RunPaused(entry.id))  # posted before a resume
        seen.append(controller.batch_view().state)

    when(controller, _extracting(controller, "a.7z"), late_pause)
    controller.start()

    assert seen == [BatchState.RUNNING]


def test_pause_does_not_outlive_its_batch(fake_7z, tmp_path):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    controller = Controller()
    controller.add_paths([str(a)])
    when(controller, _extracting(controller, "a.7z"), controller.pause)

    controller.start()

    # Nothing was left to pause before: the batch has ended.
    assert controller.batch_view().state is BatchState.IDLE
    controller.add_paths([str(b)])
    controller.start()
    assert states(controller) == [("a", "done"), ("b", "done")]


def test_pause_resume_and_cancel_without_a_batch_do_nothing(fake_7z, tmp_path):
    controller = Controller()

    assert controller.pause() is False
    assert controller.resume() is False
    assert controller.cancel() is False
    assert controller.batch_view().state is BatchState.IDLE


# ------------------------------
# Cancel
# ------------------------------


def test_cancel_ends_the_running_entry_and_leaves_the_rest_waiting(
    fake_7z, monkeypatch, tmp_path
):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    controls = []
    real = main.extract_files

    def extract_files(paths, **kwargs):
        controls.append(kwargs["control"])
        return real(paths, **kwargs)

    monkeypatch.setattr(main, "extract_files", extract_files)
    controller = Controller()
    controller.add_paths([str(a), str(b)])
    batch_states = _batch_states(controller)
    seen = {}
    _cancel_at(fake_7z, controller, "a.7z")
    when(
        controller,
        lambda: controller.batch_view().state is BatchState.CANCELLING,
        lambda: seen.update(view=controller.batch_view()),
    )
    first = entry_of(controller, a)
    finishing = []
    controller.subscribe(
        lambda change: first.live and finishing.append(first.live.finishing)
    )

    assert controller.start() is True

    assert seen["view"].text == "Cancelling; the current folder is being finished…"
    assert _flags(seen["view"]) == (False, False, False, False)
    assert finishing[-1] is True  # the engine left its loop and finalizes
    assert states(controller) == [("a", "cancelled"), ("b", "waiting")]
    assert first.result.status == "cancelled"
    assert first.result.headline == "Cancelled. What was finished is kept."
    assert batch_states == [
        BatchState.RUNNING,
        BatchState.CANCELLING,
        BatchState.IDLE,
    ]
    assert os.listdir(a) == ["a.7z"]  # finalized: no work directory
    assert os.listdir(b) == ["b.7z"]
    view = controller.batch_view()
    assert view.can_start and view.safe_to_exit

    # A cancel applies to its batch only: the next one runs normally.
    del fake_7z["failures"]["a.7z"]
    controller.start()

    assert states(controller) == [("a", "cancelled"), ("b", "done")]
    assert len(controls) == 2 and controls[0] is not controls[1]
    assert controls[0].cancelled and not controls[1].cancelled


def test_cancel_while_paused_between_entries_ends_the_batch_at_once(fake_7z, tmp_path):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    controller = Controller()
    controller.add_paths([str(a), str(b)])
    when(controller, _extracting(controller, "a.7z"), controller.pause)
    controller.start()
    assert controller.batch_view().state is BatchState.PAUSED

    assert controller.cancel() is True

    assert controller.batch_view().state is BatchState.IDLE
    assert states(controller) == [("a", "done"), ("b", "waiting")]
    assert os.listdir(b) == ["b.7z"]

    controller.start()
    assert states(controller) == [("a", "done"), ("b", "done")]


def test_cancel_while_pausing_wins(fake_7z, tmp_path):
    a = make_root(
        fake_7z, tmp_path, "a", {"a1.7z": {"1.txt": "1"}, "a2.7z": {"2.txt": "2"}}
    )
    controller = Controller()
    controller.add_paths([str(a)])

    def pause_then_cancel():
        controller.pause()
        controller.cancel()
        assert controller.pause() is False and controller.resume() is False

    when(controller, _extracting(controller, "a1.7z"), pause_then_cancel)
    controller.start()

    # a1 finished; the cancel was seen at the next check point, before a2.
    assert fake_7z["extracted"] == ["a1.7z"]
    assert states(controller) == [("a", "cancelled")]
    assert controller.batch_view().state is BatchState.IDLE


def test_cancel_before_the_entrys_call_puts_the_entry_back(fake_7z, tmp_path):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    controller = Controller()
    controller.add_paths([str(a), str(b)])
    when(
        controller,
        lambda: entry_of(controller, a).state is EntryState.RUNNING,
        controller.cancel,
    )

    controller.start()

    assert states(controller) == [("a", "waiting"), ("b", "waiting")]
    assert fake_7z["extracted"] == []
    assert os.listdir(a) == ["a.7z"]
    assert controller.batch_view().state is BatchState.IDLE


def test_cancel_that_comes_after_the_extraction_leaves_the_entry_done(
    fake_7z, monkeypatch, tmp_path
):
    """The engine's result decides, not the fact that Cancel was pressed."""
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    controller = Controller()

    def extract_files(paths, **kwargs):
        controller.cancel()  # during finalization: the loop has ended
        return [pool_result(paths[0])]

    monkeypatch.setattr(main, "extract_files", extract_files)
    controller.add_paths([str(a), str(b)])

    controller.start()

    assert states(controller) == [("a", "done"), ("b", "waiting")]
    assert controller.batch_view().state is BatchState.IDLE


def test_cancel_from_a_listener_of_a_failed_entry_starts_nothing_more(
    fake_7z, tmp_path
):
    a = make_root(fake_7z, tmp_path, "a")
    outer = make_root(fake_7z, tmp_path, "outer")
    sub = make_root(fake_7z, outer, "sub")
    c = make_root(fake_7z, tmp_path, "c")
    controller = Controller()
    controller.add_paths([str(a), str(sub), str(c)])
    first, second, third = controller.entries
    when(controller, lambda: first.state is EntryState.RUNNING, lambda: rmtree(sub))
    when(controller, lambda: second.state is EntryState.FAILED, controller.cancel)
    third_states = []
    controller.subscribe(lambda change: third_states.append(third.state))

    controller.start()

    assert states(controller) == [("a", "done"), ("sub", "failed"), ("c", "waiting")]
    assert set(third_states) == {EntryState.WAITING}  # it was never started
    assert controller.batch_view().state is BatchState.IDLE
