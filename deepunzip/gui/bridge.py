"""
The bridge: worker thread to interface thread, through a queued Qt signal.
桥接：工作线程通过排队的 Qt 信号到达界面线程。

The only module that knows both threads and Qt signals (design D1, D2).
`QtThreads` is the `threads.Threads` the controller of a real window gets:

- `run_on_worker` and `wait` are those of `WorkerThreads`: one engine call
  on a worker thread, which blocks on the answer slot while a prompt is open;
- `post` puts the update in a queue and wakes the interface thread with a
  queued signal; the interface thread then hands the queued updates to the
  controller, in the order they were posted.

Progress is merged on the way: a progress update replaces the one before it
when that one is still waiting and belongs to the same entry. Only the
newest update in the queue is ever replaced, so the order of the others is
kept and a percentage never lands on the next archive.

`QtBackground` is for short work beside the engine (the rules page's "try a
file"): a job on a thread of its own, its result back on the interface thread.

The Qt object that receives the wake (`_Wake`) lives on the interface thread
and is destroyed only there. Python's garbage collector runs on whichever
thread happens to allocate, also on the worker, and Qt may be delivering an
event to the object at that moment; so the object is not Python's to destroy
(see `_wake_for`).
"""

import threading
import weakref
from collections import deque
from typing import Any, Callable, Deque

from PySide6.QtCore import QCoreApplication, QObject, Qt, Signal, Slot

from deepunzip.gui import updates as up
from deepunzip.gui.threads import WorkerThreads


class _Wake(QObject):
    """Lives on the interface thread; `wake` may be emitted from any thread."""

    wake = Signal()

    def __init__(self, on_wake: Callable[[], None]) -> None:
        # A child of the application object: Qt owns it, so the collector
        # cannot destroy it on the thread it happens to run on.
        super().__init__(QCoreApplication.instance())
        # Weakly: this object must not keep its bridge alive.
        self._on_wake = weakref.WeakMethod(on_wake)
        # Queued explicitly: the slot must never run on the emitting thread.
        self.wake.connect(self._woken, Qt.ConnectionType.QueuedConnection)

    @Slot()
    def _woken(self) -> None:
        on_wake = self._on_wake()
        if on_wake is not None:  # the bridge is gone: nobody waits
            on_wake()


def _wake_for(owner: object, on_wake: Callable[[], None]) -> _Wake:
    """The wake of a bridge, which lives as long as `owner` does.

    `on_wake` is a method of `owner`. When `owner` is dropped, on whatever
    thread, the Qt object is handed to its own thread to be deleted
    (`deleteLater` may be called from any thread).
    """
    wake = _Wake(on_wake)
    weakref.finalize(owner, wake.deleteLater).atexit = False
    return wake


class QtThreads(WorkerThreads):
    """Worker threads whose updates reach the thread that created this
    object (the interface thread) through the Qt event loop."""

    def __init__(self) -> None:
        super().__init__()
        self._lock = threading.Lock()
        self._waiting: Deque[Any] = deque()
        self._wake = _wake_for(self, self._deliver_waiting)

    def post(self, update: Any) -> None:
        """Called on the worker thread."""
        with self._lock:
            newest = self._waiting[-1] if self._waiting else None
            if (
                isinstance(update, up.ItemProgress)
                and isinstance(newest, up.ItemProgress)
                and newest.entry_id == update.entry_id
            ):
                self._waiting[-1] = update
                return  # something waits, so a wake is already on its way
            was_empty = not self._waiting
            self._waiting.append(update)
        if was_empty:
            self._wake.wake.emit()

    def _deliver_waiting(self) -> None:
        """Interface thread: hand over what waits, oldest first.

        One update is taken at a time, so one that is posted meanwhile is
        delivered in its turn, and a wake that finds nothing does nothing.
        """
        while True:
            with self._lock:
                if not self._waiting:
                    return
                update = self._waiting.popleft()
            try:
                self.deliver(update)
            except BaseException:
                # The rest must not be stranded: nothing else would wake us.
                with self._lock:
                    stranded = bool(self._waiting)
                if stranded:
                    self._wake.wake.emit()
                raise


class QtBackground:
    """Runs a job on a thread of its own and hands what it returned to
    `done` on the thread that created this object (the interface thread),
    through the Qt event loop: `rule_editor.Background` for a real window.

    It is for short work that reads files and must not hold up the window
    ("try a file" of the rules page), not for engine calls. The thread is a
    daemon: work that never ends does not keep the program from exiting.
    `job` must not raise; `done` is never called inside `run`.
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._finished: Deque[Callable[[], None]] = deque()
        self._wake = _wake_for(self, self._deliver_finished)

    def run(self, job: Callable[[], Any], done: Callable[[Any], None]) -> None:
        def work() -> None:
            result = job()
            with self._lock:
                self._finished.append(lambda: done(result))
            try:
                self._wake.wake.emit()
            except RuntimeError:
                pass  # the application is gone: nobody waits for the answer

        threading.Thread(target=work, name="deepunzip-background", daemon=True).start()

    def _deliver_finished(self) -> None:
        """Interface thread: hand over the answers, in the order they came."""
        while True:
            with self._lock:
                if not self._finished:
                    return
                call = self._finished.popleft()
            call()
