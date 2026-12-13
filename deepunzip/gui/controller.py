"""
The controller of the graphical program: every decision, no toolkit.
图形界面的控制器：所有决定都在这里，不依赖图形工具包。

The views call the methods of `Controller` for what the user does and render
its view model (`view_model.py`); `subscribe` tells them what changed. The
controller extracts through `main.extract_files`, one call per queue entry,
and does around it what `main.run` does for the command line: the checks
before anything is touched and the engine check.

Threads (see `threads.py`). The interface thread calls every public method
and `apply`, and is the only one that changes the view model. The worker
runs one engine call per job: it copies each engine event into an update
(`updates.snapshot`), posts it, and waits for the answer to a prompt.
See openspec/changes/archive/2026-11-29-add-gui-app/design.md.
"""

import dataclasses
import os
from dataclasses import dataclass, field
from typing import Any, Callable, Optional, Sequence

import deepunzip.main as main
from deepunzip.classes.PasswordBook import PasswordBook, PasswordBooks
from deepunzip.gui import updates as up
from deepunzip.gui import view_model as vm
from deepunzip.gui.queue_model import (
    QueueModel,
    _within,
    missing_path,
    refused_outputs,
    root_in_use,
)
from deepunzip.gui.result_view import Extracted, build_result, failed_result
from deepunzip.gui.threads import AnswerSlot, InlineThreads, Threads
from deepunzip.gui.view_model import BatchState, EntryState
from deepunzip.modules import archive_utils, events, output_location, password_util
from deepunzip.modules.i18n import t
from deepunzip.modules.run_control import RunControl
from deepunzip.modules.work_pool import SKIP_ALL, PromptAnswer


@dataclass
class _Batch:
    """The entries taken by one Start, and their one run control."""

    control: RunControl
    pending: list[int]
    # What Start took of each pending entry: its root and paths. An entry
    # that changed since (a folder added around it) waits for a new Start.
    taken: dict[int, tuple[str, tuple[str, ...]]] = field(default_factory=dict)
    # Every entry ID originally taken by Start (for clean-completion checks).
    started_ids: tuple[int, ...] = ()
    had_check_failure: bool = False
    state: BatchState = BatchState.RUNNING
    # The job whose engine call is under way; None between two entries.
    job: Optional["_Job"] = None
    # "Skip every further password question" holds until the batch ends; the
    # engine forgets it with each root. Worker thread only.
    skip_all: bool = False


@dataclass
class _Job:
    """One engine call: a copy of the entry as it was when it started.

    Only the worker thread reads and changes a job once it is given out.
    """

    entry_id: int
    root: str
    paths: tuple[str, ...]
    # The folder chosen, else the Settings page's default; None: `unzipped`.
    output: Optional[str]
    recycle_bin: bool
    batch: _Batch
    books: PasswordBooks
    # Where the last typed password is saved if it works.
    destination: str = vm.SAVE_GLOBAL
    # Whether the books the engine took for the root have a folder book
    # (None until the root starts), and whether its book links out.
    folder_book: Optional[bool] = None
    folder_linked_out: bool = False
    # What the events reported as extracted, for the result's lineage.
    extracted: list[Extracted] = field(default_factory=list)


def _note_books(job: _Job, view: PasswordBook) -> None:
    job.folder_book = view.folder_file is not None
    job.folder_linked_out = view.folder_unavailable is not None


@dataclass(frozen=True)
class _Typed:
    """The answer "use this password", and where to save it if it works."""

    password: str
    destination: str


@dataclass
class _OpenPrompt:
    """The prompt on screen and where the worker waits for its answer."""

    view: vm.Prompt
    slot: AnswerSlot


class Controller:
    """The queue, the running batch and the prompts of one window."""

    def __init__(
        self,
        threads: Optional[Threads] = None,
        books: Optional[PasswordBooks] = None,
        recycle_bin: Callable[[], bool] = lambda: True,
        default_output_folder: Callable[[], Optional[str]] = lambda: None,
        auto_extract_on_open: Callable[[], bool] = lambda: False,
        auto_close_after_extract: Callable[[], bool] = lambda: False,
    ) -> None:
        """`threads` is the seam of `threads.py` (inline when not given).

        `books` is the password store shared with the engine; one is opened
        at the first use when none is given. `recycle_bin` says how sources
        are removed, True for the recycle bin; it is asked when each entry
        starts. `default_output_folder` is the Settings page's folder for
        extracted files (None: each root's own `unzipped`); it is asked now,
        at `refresh_outputs` and at Start. `auto_extract_on_open` and
        `auto_close_after_extract` govern paths arriving from the OS.
        """
        self._threads: Threads = threads or InlineThreads()
        self._threads.deliver = self.apply
        self._books = books
        self._recycle_bin = recycle_bin
        self._default_output_folder = default_output_folder
        self._auto_extract_on_open = auto_extract_on_open
        self._auto_close_after_extract = auto_close_after_extract
        self._queue = QueueModel()
        self._queue.set_default_folder(default_output_folder())
        self._batch: Optional[_Batch] = None
        self._prompt: Optional[_OpenPrompt] = None
        self._exit_requested = False
        # Quick-open session state: armed only on launched external open.
        self._auto_close_eligible = False
        self._auto_start_ids: set[int] = set()
        self._session_all_clean = True
        self._listeners: list[Callable[[vm.Change], None]] = []

    # ------------------------------
    # The view model
    # ------------------------------

    @property
    def entries(self) -> list[vm.QueueEntry]:
        """The queue, in the order it is shown and run."""
        return self._queue.entries

    @property
    def books(self) -> PasswordBooks:
        """The password store every engine call of this window shares."""
        if self._books is None:
            self._books = password_util.open_books()
        return self._books

    @property
    def prompt(self) -> Optional[vm.Prompt]:
        """The question the engine waits for, or None."""
        return self._prompt.view if self._prompt is not None else None

    def entry(self, entry_id: int) -> Optional[vm.QueueEntry]:
        return self._queue.get(entry_id)

    def batch_view(self) -> vm.BatchView:
        batch = self._batch
        state = batch.state if batch is not None else BatchState.IDLE
        waiting = len(self._queue.waiting())
        return vm.BatchView(
            state=state,
            text="" if batch is None else t(f"gui.batch.{state.value}"),
            can_start=batch is None and waiting > 0,
            can_pause=state is BatchState.RUNNING,
            can_resume=state in (BatchState.PAUSING, BatchState.PAUSED),
            can_cancel=batch is not None and state is not BatchState.CANCELLING,
            safe_to_exit=batch is None,
            waiting=waiting,
            can_clear=any(entry.removable for entry in self._queue.entries),
            title=self._title(batch),
        )

    def _title(self, batch: Optional[_Batch]) -> str:
        """The window's title: the product, and what the batch is doing."""
        product = t("product")
        if batch is None:
            return product
        if self._prompt is not None:
            return t("gui.title.question", product=product)
        if batch.state is BatchState.PAUSED:
            return t("gui.title.state", state=t("gui.batch.paused"), product=product)
        entry = self._running_entry(batch.job.entry_id) if batch.job else None
        live = entry.live if entry is not None else None
        if live is None or live.done + live.pending == 0:
            return product
        return t(
            "gui.title.progress",
            done=live.done,
            total=live.done + live.pending,
            product=product,
        )

    def subscribe(self, listener: Callable[[vm.Change], None]) -> None:
        """Call `listener` on the interface thread after each change."""
        self._listeners.append(listener)

    def _changed(self, kind: str, entry_id: Optional[int] = None) -> None:
        change = vm.Change(kind, entry_id)
        for listener in list(self._listeners):
            listener(change)

    # ------------------------------
    # The queue
    # ------------------------------

    def _queue_paths(self, paths: Sequence[str]) -> vm.AddResult:
        added = self._queue.add(paths)
        problems = tuple(t("gui.add.missing", path=path) for path in added.missing)
        # Said, so that a path that is not listed on its own is no surprise.
        problems += tuple(
            t("gui.add.merged", path=path, root=root) for path, root in added.merged
        )
        self._changed("queue")
        return vm.AddResult(added.entry_ids, added.missing, problems, added.merged)

    def add_paths(self, paths: Sequence[str]) -> vm.AddResult:
        """Queue folders and files manually. Nothing is scanned, renamed or started."""
        # Manual additions mean the user is working with the window interactively.
        self._auto_close_eligible = False
        result = self._queue_paths(paths)
        # Any waiting entry that absorbed a manually queued path requires an
        # explicit Start rather than automatic extraction.
        self._auto_start_ids.difference_update(result.entry_ids)
        self._prune_auto_start_ids()
        return result

    def disarm_auto_close(self) -> None:
        """Keep the window open once extraction finishes (e.g. after the user
        switches to another page or interacts with the window)."""
        self._auto_close_eligible = False

    def open_external_paths(
        self, paths: Sequence[str], *, launched: bool = False
    ) -> vm.AddResult:
        """Queue paths delivered from the OS (double-click, Open With, CLI
        arguments, macOS file-open events, or single-instance forwarding).

        Starts extraction automatically only for the externally opened entries
        when `auto_extract_on_open` is on, keeping any manually queued entries
        (and any merged entry that absorbed a manual entry) waiting for an
        explicit Start. Arms automatic close only when `launched` is True and
        no prior entries or missing paths exist.
        """
        was_empty = not self._queue.entries and self._batch is None
        manual_before = {
            entry.id: tuple(entry.paths)
            for entry in self._queue.waiting()
            if entry.id not in self._auto_start_ids
        }
        result = self._queue_paths(paths)
        manual_holders = self._manual_holder_ids(manual_before)
        self._auto_start_ids.difference_update(manual_holders)
        self._prune_auto_start_ids()
        if not self._auto_extract_on_open():
            return result
        if result.missing:
            self._auto_close_eligible = False
        elif launched and was_empty and result.entry_ids:
            self._auto_close_eligible = True
            self._session_all_clean = True
        external_ids = {
            entry_id for entry_id in result.entry_ids if entry_id not in manual_holders
        }
        self._auto_start_ids.update(external_ids)
        self._prune_auto_start_ids()
        if external_ids and self._batch is None:
            auto_ids = self._take_auto_start_ids()
            if auto_ids and not self._start_entries(auto_ids):
                self._auto_close_eligible = False
        return result

    def _manual_holder_ids(self, manual_before: dict[int, tuple[str, ...]]) -> set[int]:
        """Waiting entry IDs that either were manual already or absorbed a
        disappeared manual waiting entry during regrouping."""
        waiting_after = self._queue.waiting()
        waiting_ids = {entry.id for entry in waiting_after}
        holders: set[int] = set(manual_before) & waiting_ids
        absorbed_paths = [
            path
            for entry_id, entry_paths in manual_before.items()
            if entry_id not in waiting_ids
            for path in entry_paths
        ]
        if absorbed_paths:
            for entry in waiting_after:
                if any(
                    _within(path, held)
                    for path in absorbed_paths
                    for held in entry.paths
                ):
                    holders.add(entry.id)
        return holders

    def _prune_auto_start_ids(self) -> None:
        waiting_ids = {entry.id for entry in self._queue.waiting()}
        self._auto_start_ids.intersection_update(waiting_ids)

    def _take_auto_start_ids(self) -> set[int]:
        self._prune_auto_start_ids()
        return set(self._auto_start_ids)

    def remove(self, entry_id: int) -> bool:
        """Remove an entry that is not running from the queue; no file is
        touched."""
        removed = self._queue.remove(entry_id)
        if removed:
            self._auto_start_ids.discard(entry_id)
            self._auto_close_eligible = False
            self._changed("queue")
        return removed

    def recycle_bin_for_next_start(self) -> bool:
        """How an entry that starts now removes its sources: True for the
        recycle bin (the overview of a waiting entry says it)."""
        return bool(self._recycle_bin())

    def clear(self) -> int:
        """Remove every entry that is not running; returns how many."""
        removed = self._queue.clear()
        if removed:
            self._prune_auto_start_ids()
            self._auto_close_eligible = False
            self._changed("queue")
        return removed

    def refresh_outputs(self) -> None:
        """The Settings page's default folder changed: show the waiting
        entries' folders as Start would use them."""
        self._queue.set_default_folder(self._default_output_folder())
        self._changed("queue")

    def set_output(self, entry_id: int, folder: Optional[str]) -> Optional[str]:
        """Choose the output folder of a waiting entry (None: the default).

        Returns None when the folder is taken, otherwise why it is refused,
        for the user; the entry then keeps the folder it had.
        """
        try:
            self._queue.choose_output(entry_id, folder)
        except output_location.OutputRefused as refused:
            return _refusal_text(refused)
        self._changed("entry", entry_id)
        return None

    def requeue(self, entry_id: int) -> vm.AddResult:
        """Queue the root of a finished entry again: its paths that still
        exist, with the output folder it had. The finished entry stays."""
        self._auto_close_eligible = False
        entry = self._queue.get(entry_id)
        if entry is None or not entry.is_finished:
            return vm.AddResult()
        before = {other.id for other in self._queue.entries}
        added = self.add_paths(list(entry.paths))
        for new_id in added.entry_ids:
            if new_id not in before and entry.chosen_output is not None:
                # A folder that is no longer allowed is left out.
                self.set_output(new_id, entry.chosen_output)
        return added

    # ------------------------------
    # Start
    # ------------------------------

    def start(self) -> bool:
        """Run the entries that wait now, one after another, in queue order.

        Every one of them is checked before anything is touched; an entry
        that fails a check is not run. Returns False when no batch started.
        """
        self._auto_close_eligible = False
        return self._start_entries(None)

    def _start_entries(self, only_ids: Optional[set[int]]) -> bool:
        if self._batch is not None:
            return False
        # The batch's roots are distinct and none is inside another, and
        # their folders follow the Settings page as it is now.
        self._queue.default_folder = self._default_output_folder()
        manual_before = (
            {
                e.id: tuple(e.paths)
                for e in self._queue.waiting()
                if e.id not in only_ids
            }
            if only_ids is not None
            else {}
        )
        self._queue.regroup()
        if only_ids is None:
            self._auto_start_ids.clear()
            waiting = self._queue.waiting()
        else:
            manual_holders = self._manual_holder_ids(manual_before)
            self._auto_start_ids.difference_update(manual_holders)
            waiting = [
                entry
                for entry in self._queue.waiting()
                if entry.id in only_ids and entry.id not in manual_holders
            ]
            self._auto_start_ids.difference_update(entry.id for entry in waiting)
            self._prune_auto_start_ids()
        runnable = self._check(waiting)
        had_check_failure = len(runnable) < len(waiting)
        if had_check_failure:
            self._auto_close_eligible = False
        if not runnable:
            return False
        ids = [entry.id for entry in runnable]
        self._batch = _Batch(
            RunControl(),
            ids,
            {entry.id: _taken(entry) for entry in runnable},
            started_ids=tuple(ids),
            had_check_failure=had_check_failure,
        )
        # The window's own sink, for the length of the batch.
        events.set_sink(self._on_event)
        self._changed("batch")
        self._advance()
        return True

    def _check(self, entries: list[vm.QueueEntry]) -> list[vm.QueueEntry]:
        """The checks at Start; returns the entries that may run."""
        passed = []
        for entry in entries:
            problem = _problem(entry)
            if problem is None:
                passed.append(entry)
            else:
                self._fail(entry, problem)
        # An entry that does not run (busy in another program, say) still
        # names input folders: an output placed inside one would be scanned
        # or cleaned up by its next run, so they stay in the check.
        refused = refused_outputs([*passed, *self._protected_inputs(passed)])
        for entry in passed:
            if entry.id in refused:
                self._fail(entry, _refusal_text(refused[entry.id]))
        return [entry for entry in passed if entry.id not in refused]

    def _protected_inputs(
        self, running: Sequence[vm.QueueEntry], batch: Sequence[int] = ()
    ) -> list[vm.QueueEntry]:
        """The other entries of the queue, for the check of `running`.

        An entry of the same batch (`batch`: pending, running or done) keeps
        its output folder, so two entries of one batch never share one. Any
        other entry counts as inputs only: an output of `running` must not be
        placed inside them, while their own folders are checked when they
        run, so a refusal of theirs cannot fail an entry that does. Paths that
        no longer exist are left out; the rest still protect their folder.
        """
        ids = {entry.id for entry in running}
        keep = set(batch) - ids
        roots = [entry.root for entry in running]

        def same_root(entry: vm.QueueEntry) -> bool:
            # The finished entry of a root queued again: the same input.
            return any(
                output_location.place_within(entry.root, root)
                and output_location.place_within(root, entry.root)
                for root in roots
            )

        others = []
        for entry in self._queue.entries:
            if entry.id in ids or same_root(entry):
                continue
            surviving = [path for path in entry.paths if os.path.lexists(path)]
            if not surviving:
                continue
            if (
                entry.id in keep
                and entry.state is not EntryState.FAILED  # its output is unused
                and len(surviving) == len(entry.paths)
            ):
                others.append(entry)
            else:
                others.append(
                    dataclasses.replace(
                        entry,
                        paths=surviving,
                        chosen_output=None,
                        default_output=None,
                    )
                )
        return others

    def _fail(self, entry: vm.QueueEntry, reason: str) -> None:
        entry.state = EntryState.FAILED
        entry.failure = reason
        entry.live = None
        entry.result = failed_result(reason)
        self._changed("entry", entry.id)

    def _advance(self) -> None:
        """Start the next entry of the batch, or end the batch."""
        batch = self._batch
        while batch is not None:
            # Looked at again each time round: a listener of the changes
            # made below may have cancelled or ended the batch.
            if self._batch is not batch or batch.job is not None:
                return
            if batch.control.cancelled or not batch.pending:
                self._end_batch()  # what did not start stays waiting
                return
            entry = self._queue.get(batch.pending[0])
            if (
                entry is None
                or not entry.is_waiting
                or batch.taken.get(entry.id) != _taken(entry)
            ):
                # Removed, or merged away, meanwhile; or it took in paths
                # Start did not take: it waits for the next Start.
                batch.pending.pop(0)
                continue
            if batch.control.pause_requested:
                # A pause reached between two entries: the next one stays
                # waiting until `resume`.
                if batch.state is not BatchState.PAUSED:
                    batch.state = BatchState.PAUSED
                    self._changed("batch")
                return
            batch.pending.pop(0)
            # Again, right before it runs: it may have waited for hours.
            problem = _problem(entry)
            if problem is None:
                # Its folder may have changed since Start (the Settings
                # page): checked again with every other entry's inputs,
                # those still to come and those that will not run alike.
                others = self._protected_inputs([entry], list(batch.taken))
                refused = refused_outputs([*others, entry]).get(entry.id)
                if refused is not None:
                    problem = _refusal_text(refused)
            if problem is not None:
                self._fail(entry, problem)
                continue
            entry.state = EntryState.RUNNING
            entry.recycle_bin = bool(self._recycle_bin())
            entry.live = vm.LiveView()
            entry.messages = []
            job = _Job(
                entry.id,
                entry.root,
                tuple(entry.paths),
                entry.given_output,
                entry.recycle_bin,
                batch,
                # Opened here if need be, not on the worker.
                self.books,
            )
            batch.job = job
            self._changed("entry", entry.id)
            self._threads.run_on_worker(lambda: self._run(job))
            return

    # ------------------------------
    # Pause, resume, cancel
    # ------------------------------

    def pause(self) -> bool:
        """Pause the batch after the archive in progress."""
        batch = self._batch
        if batch is None or batch.state is not BatchState.RUNNING:
            return False
        batch.state = BatchState.PAUSING
        batch.control.request_pause()
        self._changed("batch")
        return True

    def resume(self) -> bool:
        """Go on, whether the pause had taken effect or not."""
        batch = self._batch
        if batch is None or batch.state not in (
            BatchState.PAUSING,
            BatchState.PAUSED,
        ):
            return False
        batch.state = BatchState.RUNNING
        batch.control.resume()
        self._changed("batch")
        self._advance()  # the next entry, when the pause was between two
        return True

    def cancel(self) -> bool:
        """Cancel the batch: the running entry is ended and finished in
        order, entries that have not started stay waiting."""
        batch = self._batch
        if batch is None or batch.state is BatchState.CANCELLING:
            return False
        self._auto_close_eligible = False
        self._auto_start_ids.clear()
        batch.state = BatchState.CANCELLING
        # First the request, then the prompt: the engine looks at the
        # control when the prompt returns and does not try its answer.
        batch.control.request_cancel()
        self._answer(None)
        self._changed("batch")
        self._advance()  # ends the batch now when no entry is running
        return True

    def request_exit(self) -> bool:
        """The user closes the window (and confirmed it, if a batch runs).

        Without a batch, True: the program can exit now. Otherwise an open
        prompt gets its default answer and the batch is cancelled; the
        running entry is finished in order, and listeners get the change
        "exit" when the program can exit.
        """
        if self._batch is None:
            return True
        self._exit_requested = True
        self.cancel()
        return self._batch is None

    def _end_batch(self) -> None:
        batch = self._batch
        events.set_sink(None)
        self._batch = None
        self._changed("batch")
        if self._exit_requested:
            self._exit_requested = False
            self._auto_close_eligible = False
            self._auto_start_ids.clear()
            self._changed("exit")
            return
        batch_cancelled = batch is not None and batch.control.cancelled
        if batch_cancelled:
            self._auto_close_eligible = False
            self._auto_start_ids.clear()
            self._changed("attention")
            return
        batch_clean = (
            batch is not None
            and not batch.had_check_failure
            and bool(batch.started_ids)
            and all(
                (entry := self._queue.get(entry_id)) is not None
                and entry.state is EntryState.DONE
                for entry_id in batch.started_ids
            )
        )
        if not batch_clean:
            self._session_all_clean = False
            self._auto_close_eligible = False
        auto_ids = self._take_auto_start_ids()
        if auto_ids:
            if self._start_entries(auto_ids):
                return
            self._auto_close_eligible = False
            self._changed("attention")
            return
        if (
            self._auto_close_eligible
            and self._session_all_clean
            and self._auto_close_after_extract()
            and not self._queue.waiting()
        ):
            self._auto_close_eligible = False
            self._changed("exit")
            return
        self._auto_close_eligible = False
        self._changed("attention")

    # ------------------------------
    # Answers to the prompts
    # ------------------------------

    def answer_password(self, password: str, destination: str = vm.SAVE_GLOBAL) -> bool:
        """Try a typed password. If it opens the archive it is saved to
        the global book, or with `SAVE_FOLDER` to the root's folder book.
        The password is handed to the engine and kept nowhere here."""
        return self._answer(_Typed(password, destination), vm.PasswordPrompt)

    def skip_password(self) -> bool:
        """Skip this archive."""
        return self._answer(None, vm.PasswordPrompt)

    def skip_all_passwords(self) -> bool:
        """Skip this archive and every further password question of the
        batch."""
        return self._answer(SKIP_ALL, vm.PasswordPrompt)

    def answer_recovery(self, revert: bool) -> bool:
        """Revert the renames of the interrupted run, or keep the names."""
        return self._answer(bool(revert), vm.RecoveryPrompt)

    def close_prompt(self) -> bool:
        """The dialog was closed: the default answer (skip, keep)."""
        return self._answer(None)

    def _answer(self, value: Any, kind: Optional[type] = None) -> bool:
        """Give the open prompt its answer; False when there is none (of
        that kind). None is the default answer of either prompt."""
        asked = self._prompt
        if asked is None or (kind is not None and not isinstance(asked.view, kind)):
            return False
        self._prompt = None
        asked.slot.put(value)
        entry = self._queue.get(asked.view.entry_id)
        if entry is not None and entry.state is EntryState.NEEDS_ANSWER:
            entry.state = EntryState.RUNNING
            self._changed("entry", entry.id)
        self._changed("prompt", asked.view.entry_id)
        return True

    # ------------------------------
    # The worker's side
    # ------------------------------

    def _run(self, job: _Job) -> None:
        """One engine call. Its end is posted, also when it raised."""
        try:
            finished = self._extract(job)
        except Exception as exc:
            finished = _failed(job, t("error.unexpected", detail=exc))
        self._threads.post(finished)

    def _extract(self, job: _Job) -> up.EntryFinished:
        control = job.batch.control
        if control.cancelled:
            return up.EntryFinished(job.entry_id, EntryState.WAITING)
        # Without this check a missing engine would be reported as "not a
        # valid archive" for every file, after names were restored.
        problem = engine_problem()
        if problem is not None:
            return _failed(job, problem)
        output_dirs = (
            {path: job.output for path in job.paths} if job.output is not None else None
        )
        try:
            results = main.extract_files(
                list(job.paths),
                use_recycle_bin=job.recycle_bin,
                interactive=False,
                books=job.books,
                save_destination=lambda: job.destination,
                output_dirs=output_dirs,
                control=control,
                prompt=lambda path: self._ask_password(job, path),
                recover=lambda question: self._ask_recovery(job, question),
                on_root_books=lambda _root, view: _note_books(job, view),
            )
        except output_location.OutputRefused as refused:
            return _failed(job, _refusal_text(refused))
        if not results:
            # A cancel came before the root was started: nothing was touched.
            return up.EntryFinished(job.entry_id, EntryState.WAITING)
        result = results[0]
        if result.cancelled:
            state = EntryState.CANCELLED
        elif result.unresolved:
            state = EntryState.DONE_UNRESOLVED
        else:
            state = EntryState.DONE
        # Only now, after the call: kept sources have their names back.
        view = build_result(result, job.recycle_bin, job.extracted)
        return up.EntryFinished(job.entry_id, state, view)

    def _on_event(self, event: events.Event) -> None:
        """The event sink. The fields that are shown are copied here, on
        the thread the event arrives on, and only the copy is posted."""
        batch = self._batch
        job = batch.job if batch is not None else None
        if job is None:
            return
        if isinstance(event, events.ItemOpened):
            job.extracted.append(Extracted(event.item.id, event.files))
        elif isinstance(event, events.SetAssembled):
            volume_ids = tuple(volume.id for volume in event.volumes)
            job.extracted.append(Extracted(event.primary.id, event.files, volume_ids))
        update = up.snapshot(job.entry_id, event)
        if update is not None:
            self._threads.post(update)

    def _ask_password(self, job: _Job, path: str) -> PromptAnswer:
        """The engine's password prompt: blocks until the interface answers."""
        batch = job.batch
        if batch.control.cancelled:
            return None
        if batch.skip_all:
            return SKIP_ALL
        name = os.path.basename(path)
        if job.folder_book is None:
            _note_books(job, self.books.for_root(job.root))
        if job.folder_book:
            reason, note, default = vm.FOLDER_AVAILABLE, "", vm.SAVE_GLOBAL
        elif job.folder_linked_out:
            reason = vm.FOLDER_LINKED_OUT
            note = t("gui.password.folder_linked_out")
            default = vm.SAVE_RUN
        else:
            reason = vm.FOLDER_DATA
            note = t("gui.password.folder_is_global")
            default = vm.SAVE_GLOBAL
        prompt = vm.PasswordPrompt(
            job.entry_id,
            job.root,
            name,
            t("prompt.title", name=name),
            default_destination=default,
            folder_reason=reason,
            folder_note=note,
        )
        answer = self._ask(job, prompt)
        if answer is SKIP_ALL:
            batch.skip_all = True
            return SKIP_ALL
        if isinstance(answer, _Typed):
            # "This run only" is the engine's "run" destination: the
            # password is tried for the rest of the run and saved nowhere.
            job.destination = answer.destination
            return answer.password
        return None

    def _ask_recovery(self, job: _Job, question: main.RecoveryQuestion) -> bool:
        """The engine's interrupted-run question; True reverts the renames."""
        if job.batch.control.cancelled:
            return False
        names = [
            (
                main.recovery_path(renamed, question.root),
                main.recovery_path(original, question.root),
            )
            for renamed, original in question.renames
        ]
        shown = names[: main.RECOVERY_LIST_LIMIT]
        more = len(names) - len(shown)
        restored, other = question.restored, question.other_root
        prompt = vm.RecoveryPrompt(
            entry_id=job.entry_id,
            root=job.root,
            restored=restored,
            restored_text=t("recovery.restored", count=restored) if restored else "",
            total=len(names),
            pending_text=t("recovery.pending", count=len(names)),
            renames=tuple(shown),
            rename_lines=tuple(
                t("recovery.entry", renamed=renamed, original=original)
                for renamed, original in shown
            ),
            more=more,
            more_text=t("recovery.more", count=more) if more else "",
            other_root=other or "",
            other_root_text=t("recovery.other_root", root=other) if other else "",
            question=t("gui.recovery.ask"),
        )
        return self._ask(job, prompt) is True

    def _ask(self, job: _Job, prompt: vm.Prompt) -> Any:
        """Post a question and wait for its answer (None: the default)."""
        slot = AnswerSlot()
        self._threads.post(up.PromptAsked(job.entry_id, prompt, slot))
        return self._threads.wait(slot)

    # ------------------------------
    # Updates from the worker
    # ------------------------------

    def apply(self, update: up.Update) -> None:
        """Take an update of the worker. Interface thread only."""
        if isinstance(update, up.EntryFinished):
            self._entry_finished(update)
            return
        if isinstance(update, up.PromptAsked):
            self._prompt_asked(update)
            return
        entry = self._running_entry(update.entry_id)
        if entry is None or entry.live is None:
            return  # late news of an entry that is no longer running
        live = entry.live
        if isinstance(update, up.MessageAdded):
            entry.messages.append(vm.Message(update.level, update.text))
        elif isinstance(update, up.RoundStarted):
            live.round = update.number
            live.done, live.pending = update.done, update.pending
        elif isinstance(update, up.ItemStarted):
            # Worked on again: a mark it got earlier no longer holds.
            _drop_lines(live, (update.item_id,))
            live.current = vm.CurrentItem(update.item_id, update.name)
        elif isinstance(update, up.ItemProgress):
            if live.current is not None:
                live.current = dataclasses.replace(
                    live.current,
                    percent=update.percent,
                    bytes_done=update.bytes_done,
                    bytes_total=update.bytes_total,
                    bytes_text=update.bytes_text,
                )
        elif isinstance(update, up.ItemFinished):
            _drop_lines(live, update.member_ids)
            live.lines.append(
                vm.LiveLine(
                    item_id=update.item_id,
                    name=update.name,
                    text=update.text,
                    files=update.files,
                    password=update.password,
                )
            )
            live.done += 1
            live.pending = max(live.pending - 1, 0)
            live.current = None
        elif isinstance(update, up.ItemUnresolved):
            _drop_lines(live, (update.item_id,))
            live.lines.append(
                vm.LiveLine(
                    item_id=update.item_id,
                    name=update.name,
                    text=update.text,
                    unresolved=True,
                    reason=update.reason,
                )
            )
            if live.current is not None and live.current.item_id == update.item_id:
                live.current = None
        elif isinstance(update, up.RunCancelled):
            live.finishing = True
            live.current = None
        elif isinstance(update, up.RunPaused):
            self._pause_reached()
            return
        else:
            return
        live.round_text = t("live.round", number=live.round)
        live.archives_text = t(
            "live.archives", done=live.done, total=live.done + live.pending
        )
        self._changed("entry", entry.id)

    def _prompt_asked(self, update: up.PromptAsked) -> None:
        batch = self._batch
        entry = self._running_entry(update.entry_id)
        if (
            entry is None
            or batch is None
            or batch.state is BatchState.CANCELLING
            or self._prompt is not None
        ):
            # Cancel was pressed while the question was on its way: it
            # gets its default answer and is not shown.
            update.slot.put(None)
            return
        self._prompt = _OpenPrompt(update.prompt, update.slot)
        entry.state = EntryState.NEEDS_ANSWER
        self._changed("entry", entry.id)
        self._changed("prompt", entry.id)
        self._changed("attention", entry.id)

    def _pause_reached(self) -> None:
        """The engine says it is paused. Only a pause that is still wanted
        counts: this news may arrive after the user resumed or cancelled."""
        batch = self._batch
        if batch is not None and batch.state is BatchState.PAUSING:
            batch.state = BatchState.PAUSED
            self._changed("batch")

    def _running_entry(self, entry_id: int) -> Optional[vm.QueueEntry]:
        """The entry whose engine call is under way, if it is `entry_id`."""
        batch = self._batch
        if batch is None or batch.job is None or batch.job.entry_id != entry_id:
            return None
        return self._queue.get(entry_id)

    def _entry_finished(self, update: up.EntryFinished) -> None:
        batch = self._batch
        if batch is not None and batch.job is not None:
            if batch.job.entry_id == update.entry_id:
                batch.job = None
        if self._prompt is not None and self._prompt.view.entry_id == update.entry_id:
            self._answer(None)  # cannot be open any more: its call returned
        entry = self._queue.get(update.entry_id)
        if entry is not None:
            entry.live = None
            if update.state is EntryState.WAITING:
                self._queue.wait_again(entry.id)
                self._changed("queue")
            elif update.state is EntryState.FAILED:
                self._fail(entry, update.failure)
            else:
                entry.state = update.state
                entry.result = update.result
                self._changed("entry", entry.id)
        self._advance()


def engine_problem() -> Optional[str]:
    """Why the bundled 7-Zip cannot be used, or None when it is there.

    The one engine check of the graphical program: before each entry, before
    the window opens and in the self-check (`app.py`).
    """
    try:
        archive_utils.resolve_seven_zip_path()
    except archive_utils.SevenZipNotFoundError as exc:
        return t("error.engine", detail=exc)
    return None


def _drop_lines(live: vm.LiveView, item_ids: Sequence[int]) -> None:
    live.lines = [line for line in live.lines if line.item_id not in item_ids]


def _problem(entry: vm.QueueEntry) -> Optional[str]:
    """Why `entry` must not run, for the user; None when it may."""
    gone = missing_path(entry)
    if gone is not None:
        return t("gui.failed.missing_path", path=gone)
    if root_in_use(entry.root):
        return t("gui.failed.in_use", root=entry.root)
    return None


def _taken(entry: vm.QueueEntry) -> tuple[str, tuple[str, ...]]:
    return entry.root, tuple(entry.paths)


def _refusal_text(refused: output_location.OutputRefused) -> str:
    return t(f"error.{refused.code}", **refused.params)


def _failed(job: _Job, reason: str) -> up.EntryFinished:
    return up.EntryFinished(job.entry_id, EntryState.FAILED, failure=reason)
