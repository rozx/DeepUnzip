"""
The threading seam of the graphical program.
图形界面的线程接缝。

The controller decides everything on the interface thread and runs each
engine call on a worker. All it needs from the threads is here:

- `run_on_worker(job)`: run one engine call;
- `post(update)`: hand an update from the worker to the controller's `apply`
  on the interface thread;
- `wait(slot)`: block the worker until the interface thread has answered.

`InlineThreads` does all three on the calling thread, which is what the tests
use: the controller is then driven with plain function calls. `WorkerThreads`
uses a real thread; the toolkit bridge gives it (or overrides) the way an
update reaches the interface thread, where it may also merge progress
updates. No other module of the package knows about threads.
"""

import threading
from collections import deque
from typing import Any, Callable, Optional, Protocol


class AnswerSlot:
    """One answer, given once by the interface thread and taken once by the
    worker. The value is dropped when it is taken, so a typed password does
    not stay here."""

    def __init__(self) -> None:
        self._changed = threading.Condition()
        self._answered = False
        self._value: Any = None

    @property
    def answered(self) -> bool:
        with self._changed:
            return self._answered

    def put(self, value: Any) -> bool:
        """Give the answer; False if there already was one (the first counts)."""
        with self._changed:
            if self._answered:
                return False
            self._answered = True
            self._value = value
            self._changed.notify_all()
            return True

    def take(self) -> Any:
        with self._changed:
            value, self._value = self._value, None
            return value

    def wait(self) -> Any:
        """Block until the answer is there, then take it."""
        with self._changed:
            while not self._answered:
                self._changed.wait()
        return self.take()


class InlineThreads:
    """Everything on the calling thread: for tests and for a caller that has
    no interface thread.

    A job that is given while another runs (the controller starts the next
    entry when it applies the end of the previous one) runs after it, not
    inside it. An answer must be given while the question is posted, by a
    listener of the controller; there is nobody to wait for.
    """

    def __init__(self) -> None:
        # Set by the controller: its `apply`.
        self.deliver: Callable[[Any], None] = lambda update: None
        self._jobs: deque[Callable[[], None]] = deque()
        self._running = False

    def run_on_worker(self, job: Callable[[], None]) -> None:
        self._jobs.append(job)
        if self._running:
            return
        self._running = True
        try:
            while self._jobs:
                self._jobs.popleft()()
        finally:
            self._jobs.clear()
            self._running = False

    def post(self, update: Any) -> None:
        self.deliver(update)

    def wait(self, slot: AnswerSlot) -> Any:
        if not slot.answered:
            raise RuntimeError("no answer was given while the question was posted")
        return slot.take()


class WorkerThreads:
    """One engine call at a time on a worker thread.

    `to_interface` runs a callable on the interface thread, in the order
    given (with Qt: a queued signal). The bridge may instead override `post`
    to merge progress updates before they cross.
    """

    def __init__(
        self, to_interface: Optional[Callable[[Callable[[], None]], None]] = None
    ) -> None:
        self.deliver: Callable[[Any], None] = lambda update: None
        self._to_interface = to_interface
        self._thread: Optional[threading.Thread] = None

    def run_on_worker(self, job: Callable[[], None]) -> None:
        # The controller gives the next job only after the previous one has
        # posted its end, so at most its last few statements still run.
        self._thread = threading.Thread(target=job, name="deepunzip-worker")
        self._thread.start()

    def post(self, update: Any) -> None:
        if self._to_interface is None:
            raise RuntimeError("no way to the interface thread was given")
        self._to_interface(lambda: self.deliver(update))

    def wait(self, slot: AnswerSlot) -> Any:
        return slot.wait()

    def join(self, timeout: Optional[float] = None) -> bool:
        """Wait for the worker to end (before the program exits); True if it
        has ended."""
        thread = self._thread
        if thread is None:
            return True
        thread.join(timeout)
        return not thread.is_alive()


class Threads(Protocol):
    """What the controller needs from the threads (see the module text)."""

    deliver: Callable[[Any], None]

    def run_on_worker(self, job: Callable[[], None]) -> None:
        ...

    def post(self, update: Any) -> None:
        ...

    def wait(self, slot: AnswerSlot) -> Any:
        ...
