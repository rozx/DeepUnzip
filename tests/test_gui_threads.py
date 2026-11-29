"""The threading seam of the graphical program, and the controller on a real
worker thread: the engine runs on the worker, the view model changes on the
interface thread only, and a prompt blocks the worker until it is answered.

The test's own thread plays the interface thread: it runs what the worker
posts, like an event loop. Every wait has a timeout.
"""

import queue
import threading
import time

import pytest

import test_main
import test_password_scopes
from deepunzip.gui import updates as up
from deepunzip.gui.controller import Controller
from deepunzip.gui.threads import AnswerSlot, InlineThreads, WorkerThreads
from deepunzip.gui.view_model import BatchState, EntryState
from deepunzip.modules import events as ev

from gui_support import make_root, states

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py
locked = test_password_scopes.locked  # every <name>.7z needs a password

TIMEOUT = 10


@pytest.fixture(autouse=True)
def _no_sink_left_behind():
    yield
    ev.set_sink(None)


class Loop(WorkerThreads):
    """Worker threads whose updates the test thread runs, in order."""

    def __init__(self):
        self.calls = queue.Queue()
        self.posted = []
        super().__init__(self.calls.put)

    def post(self, update):
        self.posted.append(update)
        super().post(update)

    def run_until(self, done):
        deadline = time.monotonic() + TIMEOUT
        while not done():
            try:
                call = self.calls.get(timeout=max(deadline - time.monotonic(), 0.01))
            except queue.Empty:
                raise AssertionError("timed out waiting for the worker") from None
            call()

    def wait_for_post(self, kind):
        """Wait, without running anything, until the worker posted a `kind`."""
        deadline = time.monotonic() + TIMEOUT
        while not any(isinstance(update, kind) for update in self.posted):
            assert time.monotonic() < deadline, "timed out waiting for the worker"
            time.sleep(0.005)


def _idle(controller):
    return lambda: controller.batch_view().state is BatchState.IDLE


def _locked_root(locked, parent, name, password="secret"):
    root = parent / name
    root.mkdir()
    (root / f"{name}.7z").write_bytes(b"encrypted fixture")
    locked["needs"][f"{name}.7z"] = password
    return root


# ------------------------------
# The seam itself
# ------------------------------


def test_answer_slot_takes_the_first_answer_once():
    slot = AnswerSlot()
    assert slot.answered is False

    assert slot.put("first") is True
    assert slot.put("second") is False

    assert slot.answered is True
    assert slot.take() == "first"
    assert slot.take() is None  # not kept after it was taken


def test_answer_slot_blocks_until_the_answer_is_given():
    slot = AnswerSlot()
    got = []
    worker = threading.Thread(target=lambda: got.append(slot.wait()))
    worker.start()
    worker.join(0.05)
    assert worker.is_alive() and got == []

    slot.put("answer")
    worker.join(TIMEOUT)

    assert got == ["answer"]


def test_inline_job_given_during_a_job_runs_after_it():
    threads = InlineThreads()
    order = []

    def first():
        order.append("first starts")
        threads.run_on_worker(lambda: order.append("second"))
        order.append("first ends")

    threads.run_on_worker(first)

    assert order == ["first starts", "first ends", "second"]


def test_inline_wait_needs_the_answer_to_be_there():
    threads = InlineThreads()
    slot = AnswerSlot()

    with pytest.raises(RuntimeError):
        threads.wait(slot)

    slot.put("answer")
    assert threads.wait(slot) == "answer"


def test_worker_threads_need_a_way_to_the_interface_thread():
    with pytest.raises(RuntimeError):
        WorkerThreads().post(up.RunPaused(1))


# ------------------------------
# The controller on a worker thread
# ------------------------------


def test_engine_runs_on_the_worker_and_the_view_changes_on_the_interface_thread(
    fake_7z, monkeypatch, tmp_path
):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    loop = Loop()
    controller = Controller(threads=loop)
    here = threading.current_thread()
    engine_threads, change_threads = set(), set()
    real = test_main.main.extract_files

    def extract_files(paths, **kwargs):
        engine_threads.add(threading.current_thread())
        return real(paths, **kwargs)

    monkeypatch.setattr(test_main.main, "extract_files", extract_files)
    controller.subscribe(lambda change: change_threads.add(threading.current_thread()))
    controller.add_paths([str(a), str(b)])

    assert controller.start() is True
    loop.run_until(_idle(controller))

    assert states(controller) == [("a", "done"), ("b", "done")]
    assert fake_7z["extracted"] == ["a.7z", "b.7z"]
    assert engine_threads and here not in engine_threads
    assert change_threads == {here}
    assert loop.join(TIMEOUT) is True


def test_prompt_blocks_the_worker_until_the_interface_answers(locked, tmp_path):
    mods = _locked_root(locked, tmp_path, "mods", "typed")
    loop = Loop()
    controller = Controller(threads=loop)
    controller.add_paths([str(mods)])
    (entry,) = controller.entries

    controller.start()
    loop.run_until(lambda: controller.prompt is not None)

    assert entry.state is EntryState.NEEDS_ANSWER
    assert loop.join(0.05) is False  # the worker waits for the answer
    assert locked["tried"]["mods.7z"] == [""]

    controller.answer_password("typed")
    loop.run_until(_idle(controller))

    assert entry.state is EntryState.DONE
    assert locked["tried"]["mods.7z"] == ["", "typed"]
    assert loop.join(TIMEOUT) is True


def test_cancel_releases_a_worker_that_waits_for_an_answer(locked, tmp_path):
    mods = _locked_root(locked, tmp_path, "mods")
    loop = Loop()
    controller = Controller(threads=loop)
    controller.add_paths([str(mods)])
    (entry,) = controller.entries
    controller.start()
    loop.run_until(lambda: controller.prompt is not None)

    assert controller.cancel() is True
    loop.run_until(_idle(controller))

    assert controller.prompt is None
    assert entry.state is EntryState.CANCELLED
    assert locked["tried"]["mods.7z"] == [""]
    assert loop.join(TIMEOUT) is True


def test_cancel_pressed_while_the_question_is_on_its_way_shows_no_prompt(
    locked, tmp_path
):
    mods = _locked_root(locked, tmp_path, "mods")
    loop = Loop()
    controller = Controller(threads=loop)
    controller.add_paths([str(mods)])
    (entry,) = controller.entries
    kinds = []
    controller.subscribe(lambda change: kinds.append(change.kind))
    controller.start()
    # The worker has asked and waits; the interface has not seen it yet.
    loop.wait_for_post(up.PromptAsked)
    assert controller.prompt is None

    controller.cancel()
    loop.run_until(_idle(controller))

    assert "prompt" not in kinds
    assert entry.state is EntryState.CANCELLED
    assert loop.join(TIMEOUT) is True


def test_closing_the_window_exits_after_the_worker_has_finished(locked, tmp_path):
    mods = _locked_root(locked, tmp_path, "mods")
    loop = Loop()
    controller = Controller(threads=loop)
    controller.add_paths([str(mods)])
    kinds = []
    controller.subscribe(lambda change: kinds.append(change.kind))
    controller.start()
    loop.run_until(lambda: controller.prompt is not None)

    assert controller.request_exit() is False
    loop.run_until(lambda: "exit" in kinds)

    assert controller.batch_view().safe_to_exit is True
    assert loop.join(TIMEOUT) is True
    assert sorted(p.name for p in mods.iterdir()) == ["mods.7z"]
