"""
The view model of the graphical program: plain data that the views render.
图形界面的视图模型：供视图渲染的纯数据。

Everything here is a dataclass of strings, numbers and other such
dataclasses. Texts are already in the language of the run. The controller
changes these objects on the interface thread only; a view never changes
them, and nothing here refers to an object of the engine.
"""

import os
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Union

from deepunzip.modules.const import OUTPUT_FOLDER
from deepunzip.modules.i18n import t


class EntryState(Enum):
    WAITING = "waiting"
    RUNNING = "running"
    NEEDS_ANSWER = "needs_answer"
    DONE = "done"
    DONE_UNRESOLVED = "done_unresolved"
    CANCELLED = "cancelled"
    FAILED = "failed"


class BatchState(Enum):
    IDLE = "idle"
    RUNNING = "running"
    PAUSING = "pausing"
    PAUSED = "paused"
    CANCELLING = "cancelling"


# Where a typed password that worked is saved (`extract_files(save_destination)`).
SAVE_GLOBAL = "global"
SAVE_FOLDER = "folder"
# Use the password for this run only: the engine tries it for the rest of
# the run and saves it to no book. Offered in every prompt.
SAVE_RUN = "run"

# Whether a root's prompt can save a password for that folder alone.
FOLDER_AVAILABLE = "available"
FOLDER_DATA = "data_folder"  # the root is the data folder: its book is global
FOLDER_LINKED_OUT = "linked_out"  # its passwords.txt links out of the folder

# Result status of a finished entry.
RESOLVED = "resolved"
UNRESOLVED = "unresolved"
CANCELLED = "cancelled"
FAILED = "failed"

# Where an unresolved item is after the run.
PLACE_INPUT = "input"
PLACE_OUTPUT = "output"
PLACE_DISCARDED = "discarded"
PLACE_WORK_DIR = "work_dir"


@dataclass(frozen=True)
class Message:
    """A warning or information message of the engine (a `Notice` event)."""

    level: str
    text: str


# ------------------------------
# While an entry runs
# ------------------------------


@dataclass(frozen=True)
class CurrentItem:
    """The archive or set in progress."""

    item_id: int
    name: str
    percent: int = 0
    bytes_done: Optional[int] = None
    bytes_total: Optional[int] = None
    # "1.2/2.9 GB" when the sizes are known.
    bytes_text: str = ""


@dataclass(frozen=True)
class LiveLine:
    """One line of the running list: a finished item, or an item the engine
    reported as unresolved (a provisional mark, see `LiveView`)."""

    item_id: int
    name: str
    text: str
    unresolved: bool = False
    files: int = 0
    # "password #2", the text for a typed password, or "".
    password: str = ""
    reason: str = ""


@dataclass
class LiveView:
    """Progress of a running entry, from the engine's events.

    An unresolved mark is provisional: it goes when the engine works on the
    item again, and the entry's result replaces the whole list.
    """

    round: int = 0
    done: int = 0
    pending: int = 0
    current: Optional[CurrentItem] = None
    lines: list[LiveLine] = field(default_factory=list)
    # A cancel ended the extraction; the folder is being finished in order.
    finishing: bool = False
    # "3/7 archives" and "round 2".
    archives_text: str = ""
    round_text: str = ""

    @property
    def overall_percent(self) -> int:
        """How far the entry is, 0 to 100: the finished archives plus the
        share of the one in work, of all that are known now. It can go back
        when an archive turns out to hold more archives."""
        total = self.done + self.pending  # the pending ones include `current`
        if total <= 0:
            return 0
        share = self.current.percent / 100 if self.current is not None else 0.0
        return max(0, min(100, int((self.done + share) * 100 / total)))


# ------------------------------
# The result of an entry
# ------------------------------


@dataclass(frozen=True)
class UnresolvedRow:
    """An item that was not extracted, under the name it has on disk now."""

    name: str
    # The engine's reason ("password", "missing volume", "cancelled", ...).
    reason: str
    reason_text: str
    # One of the PLACE_ constants.
    place: str
    # Where it is, for people.
    location: str
    # Where the file is now; empty when it was not kept.
    path: str
    # The whole row as one line.
    text: str


@dataclass(frozen=True)
class LineageVolume:
    """One volume of an assembled set and where it came from."""

    label: str
    source: str
    # The name before uncloaking, or "".
    original_name: str
    text: str
    # "uncloaked from <original name>", or "".
    note: str = ""


@dataclass(frozen=True)
class LineageNode:
    """An extracted archive or set, with what was extracted out of it."""

    # "archive" or "set".
    kind: str
    name: str
    files: int
    password: str
    original_name: str
    text: str
    # "uncloaked from <original name>", or "".
    note: str = ""
    volumes: tuple[LineageVolume, ...] = ()
    children: tuple["LineageNode", ...] = ()


@dataclass(frozen=True)
class ResultView:
    """What an entry ended with. Built after the engine call has returned."""

    # One of RESOLVED, UNRESOLVED, CANCELLED, FAILED.
    status: str
    headline: str
    output_dir: str = ""
    unresolved: tuple[UnresolvedRow, ...] = ()
    lineage: tuple[LineageNode, ...] = ()
    # Lines like the console's summary: output, sources removed and kept.
    summary: tuple[str, ...] = ()
    files_written: int = 0
    sources_removed: int = 0
    sources_kept: int = 0
    # How the removed sources went: True recycle bin, False deleted.
    recycle_bin: bool = True
    duplicates_skipped: int = 0
    # The work directory when the engine had to keep it, or "".
    work_dir_kept: str = ""


# ------------------------------
# One queue entry
# ------------------------------


@dataclass
class QueueEntry:
    """One input root of the queue with the paths that were added for it."""

    id: int
    root: str
    paths: list[str]
    # The output folder the user chose; None: the default.
    chosen_output: Optional[str] = None
    # The default from the Settings page (`<folder>/<root name>`); None:
    # `<root>/unzipped`. Kept as it was once the entry has started.
    default_output: Optional[str] = None
    state: EntryState = EntryState.WAITING
    # Why a failed entry failed.
    failure: str = ""
    # Deletion mode read when the entry started: True recycle bin.
    recycle_bin: bool = True
    live: Optional[LiveView] = None
    messages: list[Message] = field(default_factory=list)
    result: Optional[ResultView] = None
    # Whether each path was a folder when it was added, by its spelling in
    # `paths`: a path whose kind changed since is not what was added.
    folders: dict[str, bool] = field(default_factory=dict)
    # Which folder on disk each folder path was when it was added (see
    # `queue_model.folder_identity`): one replaced since, by another folder
    # or by a link to one, is not what was added either.
    identities: dict[str, tuple[bool, str]] = field(default_factory=dict)

    @property
    def output_dir(self) -> str:
        """The output folder that will be (or was) used."""
        return (
            self.chosen_output
            or self.default_output
            or os.path.join(self.root, OUTPUT_FOLDER)
        )

    @property
    def given_output(self) -> Optional[str]:
        """The output folder the engine is given: chosen, else the default
        folder of the settings; None leaves the engine's `<root>/unzipped`."""
        return self.chosen_output or self.default_output

    @property
    def state_text(self) -> str:
        return t(f"gui.state.{self.state.value}")

    @property
    def is_waiting(self) -> bool:
        return self.state is EntryState.WAITING

    @property
    def removable(self) -> bool:
        """Removing it from the queue is allowed: it is not running and not
        waiting for an answer. Removing never touches a file."""
        return self.is_waiting or self.is_finished

    @property
    def is_finished(self) -> bool:
        return self.state in (
            EntryState.DONE,
            EntryState.DONE_UNRESOLVED,
            EntryState.CANCELLED,
            EntryState.FAILED,
        )


# ------------------------------
# Prompts and the batch
# ------------------------------


@dataclass(frozen=True)
class PasswordPrompt:
    """The engine asks for the password of one archive.

    Answers: a typed password with where to save it, skip this archive
    (also when the dialog is closed), or skip every further question.
    """

    entry_id: int
    root: str
    archive: str
    text: str
    default_destination: str = SAVE_GLOBAL
    # Whether a password can be saved for this folder alone, and if not,
    # why (FOLDER_DATA, FOLDER_LINKED_OUT). Chosen by the controller.
    folder_reason: str = FOLDER_AVAILABLE
    # The text that explains `folder_reason` (empty when available).
    folder_note: str = ""

    @property
    def folder_book(self) -> bool:
        return self.folder_reason == FOLDER_AVAILABLE


@dataclass(frozen=True)
class RecoveryPrompt:
    """An interrupted run left renames in the root that is starting.

    Answers: revert them, or keep the names (the default, also when the
    dialog is closed). `renames` are the first ones as (current name,
    original name); `more` counts the rest.
    """

    entry_id: int
    root: str
    restored: int
    # "Restored N source volume(s) ..." or "" when none was.
    restored_text: str
    total: int
    pending_text: str
    renames: tuple[tuple[str, str], ...]
    rename_lines: tuple[str, ...]
    more: int
    more_text: str
    # The folder the history was written for, when it is another one.
    other_root: str
    other_root_text: str
    question: str


Prompt = Union[PasswordPrompt, RecoveryPrompt]


@dataclass(frozen=True)
class BatchView:
    """The state of the running batch and what the user may do now."""

    state: BatchState
    # "Pausing after the current archive…", "Paused", ...; "" when idle.
    text: str
    can_start: bool
    can_pause: bool
    can_resume: bool
    can_cancel: bool
    # False while a batch runs: closing the window then asks first.
    safe_to_exit: bool
    # How many entries wait: what Start would take.
    waiting: int = 0
    # Something in the queue can be removed: Clear is available.
    can_clear: bool = False
    # The window's title: how the batch is going, seen in the taskbar or
    # the Dock while the window is not looked at.
    title: str = ""


@dataclass(frozen=True)
class AddResult:
    """What adding paths did: the entries that hold them now, and the paths
    that were not queued because they do not exist."""

    entry_ids: tuple[int, ...] = ()
    missing: tuple[str, ...] = ()
    # One line per path that was not queued, for the view to show.
    problems: tuple[str, ...] = ()
    # (path, root): a path that is extracted with the queued folder `root`
    # it lies in, so it is not listed on its own.
    merged: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class Change:
    """What a listener of the controller is told has changed.

    `kind` is "queue" (entries added, removed or reordered), "entry" (one
    entry: `entry_id`), "batch", "prompt", "exit" (a requested exit can
    happen now) or "attention" (a question opened or the batch ended: the
    window asks the system to point the user at it).
    """

    kind: str
    entry_id: Optional[int] = None
