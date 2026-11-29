"""The toolkit bridge with a real Qt event loop on the offscreen platform:
updates posted by a worker thread arrive on the interface thread in order,
progress is merged on the way, and a prompt blocks the worker until the
interface thread answers. Skipped without PySide6.

Nothing here depends on timing: a worker has ended before its updates are
looked at, or events are processed until a condition holds.
"""

import gc
import threading
import weakref

import pytest

pytest.importorskip("PySide6")

from PySide6.QtCore import QObject, Qt, QThread, Slot  # noqa: E402

import test_main  # noqa: E402
import test_password_scopes  # noqa: E402
from deepunzip.gui import updates as up  # noqa: E402
from deepunzip.gui.bridge import QtBackground, QtThreads  # noqa: E402
from deepunzip.gui.controller import Controller  # noqa: E402
from deepunzip.gui.view_model import BatchState, EntryState  # noqa: E402
from deepunzip.modules import events as ev  # noqa: E402

from gui_support import make_root, states  # noqa: E402
from qt_support import TIMEOUT, application, process_events, process_until  # noqa: E402

fake_7z = test_main.fake_7z  # the fixture, shared with test_main.py
locked = test_password_scopes.locked  # every <name>.7z needs a password


@pytest.fixture(autouse=True)
def _application():
    yield application()
    ev.set_sink(None)


def _progress(entry_id, percent):
    return up.ItemProgress(entry_id, percent, percent, 100, f"{percent}/100")


def _post_from_a_worker(threads, updates):
    """Post `updates` on another thread, which has ended on return."""
    worker = threading.Thread(target=lambda: [threads.post(u) for u in updates])
    worker.start()
    worker.join(TIMEOUT)
    assert not worker.is_alive()


def _collector(threads):
    got = []
    threads.deliver = lambda update: got.append((update, threading.current_thread()))
    return got


def test_updates_arrive_on_the_interface_thread_in_the_order_posted():
    threads = QtThreads()
    got = _collector(threads)
    posted = [up.MessageAdded(1, "info", f"message {n}") for n in range(50)]

    _post_from_a_worker(threads, posted)

    assert got == []  # nothing is delivered on the worker's thread
    process_until(lambda: len(got) == len(posted))
    assert [update for update, _thread in got] == posted
    assert {thread for _update, thread in got} == {threading.current_thread()}


def test_progress_is_merged_and_never_overtakes_another_update():
    threads = QtThreads()
    got = _collector(threads)
    first_done = up.ItemFinished(1, 7, "a.7z", "a.7z opened", 3, "", (7,))

    _post_from_a_worker(
        threads,
        [
            up.ItemStarted(1, 7, "a.7z"),
            *(_progress(1, percent) for percent in (10, 20, 30, 40, 50)),
            first_done,
            up.ItemStarted(1, 8, "b.7z"),
            *(_progress(1, percent) for percent in (5, 15)),
        ],
    )
    process_until(lambda: len(got) >= 5)
    process_events()

    assert [update for update, _thread in got] == [
        up.ItemStarted(1, 7, "a.7z"),
        _progress(1, 50),  # the latest of the first archive, before its end
        first_done,
        up.ItemStarted(1, 8, "b.7z"),
        _progress(1, 15),
    ]


def test_progress_of_different_entries_is_not_merged():
    threads = QtThreads()
    got = _collector(threads)

    _post_from_a_worker(threads, [_progress(1, 10), _progress(2, 20), _progress(2, 30)])
    process_until(lambda: len(got) >= 2)
    process_events()

    assert [update for update, _thread in got] == [_progress(1, 10), _progress(2, 30)]


def test_update_posted_while_another_is_delivered_arrives_after_it():
    threads = QtThreads()
    got = []

    def deliver(update):
        got.append(update)
        if len(got) == 1:
            threads.post(up.RunPaused(2))

    threads.deliver = deliver
    _post_from_a_worker(threads, [up.RunPaused(1)])
    process_until(lambda: len(got) == 2)

    assert got == [up.RunPaused(1), up.RunPaused(2)]


def test_update_that_breaks_its_delivery_does_not_strand_the_next_ones(capsys):
    threads = QtThreads()
    got = []

    def deliver(update):
        if update.entry_id == 1:
            raise RuntimeError("a view broke")
        got.append(update)

    threads.deliver = deliver
    _post_from_a_worker(threads, [up.RunPaused(1), up.RunPaused(2), up.RunPaused(3)])
    process_until(lambda: len(got) == 2)

    assert got == [up.RunPaused(2), up.RunPaused(3)]
    assert "a view broke" in capsys.readouterr().err  # Qt reports it


# ------------------------------
# The controller on the bridge
# ------------------------------


def _idle(controller):
    return lambda: controller.batch_view().state is BatchState.IDLE


def test_batch_runs_on_the_worker_and_the_view_changes_on_the_interface_thread(
    fake_7z, monkeypatch, tmp_path
):
    a, b = (make_root(fake_7z, tmp_path, name) for name in "ab")
    threads = QtThreads()
    controller = Controller(threads=threads)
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
    process_until(_idle(controller))

    assert states(controller) == [("a", "done"), ("b", "done")]
    assert fake_7z["extracted"] == ["a.7z", "b.7z"]
    assert engine_threads and here not in engine_threads
    assert change_threads == {here}
    assert threads.join(TIMEOUT) is True


def test_prompt_blocks_the_worker_until_the_interface_thread_answers(locked, tmp_path):
    mods = tmp_path / "mods"
    mods.mkdir()
    (mods / "mods.7z").write_bytes(b"encrypted fixture")
    locked["needs"]["mods.7z"] = "typed"
    threads = QtThreads()
    controller = Controller(threads=threads)
    controller.add_paths([str(mods)])
    (entry,) = controller.entries

    controller.start()
    process_until(lambda: controller.prompt is not None)

    assert entry.state is EntryState.NEEDS_ANSWER
    # The worker waits for the answer: it has not ended and tried nothing new.
    assert threads.join(0.05) is False
    assert locked["tried"]["mods.7z"] == [""]

    controller.answer_password("typed")
    process_until(_idle(controller))

    assert entry.state is EntryState.DONE
    assert locked["tried"]["mods.7z"] == ["", "typed"]
    assert threads.join(TIMEOUT) is True


class _Witness(QObject):
    """Told, on the thread that destroys it, when a Qt object is destroyed."""

    def __init__(self):
        super().__init__()
        self.destroyed_on = []

    @Slot()
    def gone(self):
        on_interface = QThread.currentThread() is self.thread()
        self.destroyed_on.append("interface" if on_interface else "other")


def _collect_on_another_thread():
    worker = threading.Thread(target=gc.collect)
    worker.start()
    worker.join(TIMEOUT)
    assert not worker.is_alive()


@pytest.mark.parametrize("make", [QtThreads, QtBackground])
def test_qt_object_of_a_dropped_bridge_is_never_destroyed_on_another_thread(make):
    """The garbage collector may run on the worker thread. A Qt object that
    lives on the interface thread must not be destroyed there: Qt may be
    delivering an event to it at that moment."""
    witness = _Witness()
    bridge = make()
    # As the controller does: the bridge and its user refer to each other.
    bridge.deliver = lambda update, bridge=bridge: None
    bridge._wake.destroyed.connect(witness.gone, Qt.ConnectionType.DirectConnection)
    gc.collect()

    del bridge
    _collect_on_another_thread()

    assert witness.destroyed_on == []
    process_events()
    assert witness.destroyed_on == ["interface"]


@pytest.mark.parametrize("make", [QtThreads, QtBackground])
def test_wake_that_arrives_after_its_bridge_was_dropped_does_nothing(make):
    bridge = make()
    wake = bridge._wake
    dropped = weakref.ref(bridge)

    del bridge
    gc.collect()

    # The wake does not keep its bridge alive, and waking nobody is harmless.
    assert dropped() is None
    wake.wake.emit()
    process_events()
