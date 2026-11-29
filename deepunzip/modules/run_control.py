"""
Run control: cancel, pause and resume of an extraction.
运行控制：取消、暂停和继续解压。

A caller that wants to stop or pause a run creates one `RunControl`, passes it
to `main.extract_files` and calls `request_cancel()`, `request_pause()` or
`resume()` from any thread. The engine side (work pool, 7-Zip runner) only
reads it. Without a control nothing in the engine changes.

A control belongs to one call of `extract_files`; a cancelled control is
never reused. See openspec/changes/archive/2026-11-29-add-run-control/design.md.
"""

import threading
from typing import Callable, Optional


class ExtractionCancelled(BaseException):
    """The run was cancelled while 7-Zip was running or about to be started.

    Like KeyboardInterrupt it is not an `Exception`: the handlers around the
    7-Zip calls catch `Exception` or `ArchiveError` to mean "not an archive",
    "broken" or "try the next password", and a cancellation is none of those.
    It is caught in one place only, `WorkPool.run`.
    """


class RunControl:
    """Thread-safe cancel and pause requests for one run."""

    def __init__(self) -> None:
        self._changed = threading.Condition()
        self._cancel = False
        self._pause = False

    # ---------- caller side ----------

    def request_cancel(self) -> None:
        """Stop the run: the running 7-Zip is ended, nothing new starts."""
        with self._changed:
            self._cancel = True
            self._changed.notify_all()

    def request_pause(self) -> None:
        """Pause at the next point between two archives."""
        with self._changed:
            self._pause = True

    def resume(self) -> None:
        with self._changed:
            self._pause = False
            self._changed.notify_all()

    # ---------- engine side ----------

    @property
    def cancelled(self) -> bool:
        with self._changed:
            return self._cancel

    @property
    def pause_requested(self) -> bool:
        with self._changed:
            return self._pause

    def wait_if_paused(self, on_paused: Optional[Callable[[], None]] = None) -> bool:
        """Block while a pause is requested, until resumed or cancelled.

        `on_paused` is called once, on this thread, right before blocking.
        Returns True if the call had to wait.
        """
        with self._changed:
            if not self._pause or self._cancel:
                return False
        if on_paused is not None:
            on_paused()
        with self._changed:
            while self._pause and not self._cancel:
                self._changed.wait()
        return True
