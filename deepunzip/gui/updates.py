"""
Updates: what the worker thread tells the interface thread.
更新：工作线程告诉界面线程的内容。

The engine's events carry the live `WorkItem`, which the work pool keeps
changing. `snapshot` runs on the worker thread, where the event arrives,
and copies the fields that are shown (id, name, reason, counts) into a
frozen update of plain values, with its text already written. The interface
thread gets only these copies and never reads an engine object (design D1).
"""

from dataclasses import dataclass
from typing import Any, Optional, Union

from deepunzip.gui.threads import AnswerSlot
from deepunzip.gui.view_model import EntryState, Prompt, ResultView
from deepunzip.modules import events as ev
from deepunzip.modules import render
from deepunzip.modules.i18n import t
from deepunzip.modules.work_pool import PasswordRef


def password_label(ref: PasswordRef) -> str:
    """ "password #2", the text for a typed password, or "" (never the
    password itself)."""
    return render.password_text(ref).strip(" ·")


@dataclass(frozen=True)
class RoundStarted:
    entry_id: int
    number: int
    done: int
    pending: int


@dataclass(frozen=True)
class ItemStarted:
    """An archive or a set is being worked on."""

    entry_id: int
    item_id: int
    name: str


@dataclass(frozen=True)
class ItemProgress:
    """Progress of the item in work. Only the latest one matters, so the
    bridge may drop the older ones of an entry that are still under way."""

    entry_id: int
    percent: int
    bytes_done: Optional[int]
    bytes_total: Optional[int]
    bytes_text: str


@dataclass(frozen=True)
class ItemFinished:
    """An archive was opened or a set assembled. `member_ids` are the items
    this settles: the item itself and, for a set, its volumes."""

    entry_id: int
    item_id: int
    name: str
    text: str
    files: int
    password: str
    member_ids: tuple[int, ...]


@dataclass(frozen=True)
class ItemUnresolved:
    entry_id: int
    item_id: int
    name: str
    reason: str
    reason_text: str
    text: str


@dataclass(frozen=True)
class MessageAdded:
    entry_id: int
    level: str
    text: str


@dataclass(frozen=True)
class RunPaused:
    entry_id: int


@dataclass(frozen=True)
class RunResumed:
    entry_id: int


@dataclass(frozen=True)
class RunCancelled:
    """The extraction of the entry was left for a cancel; it is being
    finished in order."""

    entry_id: int


@dataclass(frozen=True)
class PromptAsked:
    """The worker waits for the answer to `prompt` in `slot`."""

    entry_id: int
    prompt: Prompt
    slot: AnswerSlot


@dataclass(frozen=True)
class EntryFinished:
    """The engine call of an entry has returned (or was never made).

    `state` WAITING means the entry was not started: a cancel came first.
    """

    entry_id: int
    state: EntryState
    result: Optional[ResultView] = None
    failure: str = ""


Update = Union[
    RoundStarted,
    ItemStarted,
    ItemProgress,
    ItemFinished,
    ItemUnresolved,
    MessageAdded,
    RunPaused,
    RunResumed,
    RunCancelled,
    PromptAsked,
    EntryFinished,
]


def _progress(entry_id: int, event: ev.Progress) -> ItemProgress:
    done, total = event.bytes_done, event.bytes_total
    text = render.format_byte_pair(done, total) if done is not None and total else ""
    return ItemProgress(entry_id, event.percent, done, total, text)


def _opened(entry_id: int, event: ev.ItemOpened) -> ItemFinished:
    item = event.item
    text = t(
        "line.opened",
        name=item.name,
        files=render.files_text(event.files),
        password=render.password_text(item.password_ref),
    )
    return ItemFinished(
        entry_id,
        item.id,
        item.name,
        text,
        event.files,
        password_label(item.password_ref),
        (item.id,),
    )


def _assembled(entry_id: int, event: ev.SetAssembled) -> ItemFinished:
    primary = event.primary
    text = t(
        "line.assembled",
        name=primary.name,
        volumes=len(event.volumes),
        files=render.files_text(event.files),
        password=render.password_text(primary.password_ref),
    )
    members = (primary.id, *(volume.id for volume in event.volumes))
    return ItemFinished(
        entry_id,
        primary.id,
        primary.name,
        text,
        event.files,
        password_label(primary.password_ref),
        tuple(dict.fromkeys(members)),
    )


def _unresolved(entry_id: int, event: ev.ItemUnresolved) -> ItemUnresolved:
    item = event.item
    reason_text = render.reason_text(item.reason)
    text = t("line.unresolved", name=item.name, reason=reason_text)
    return ItemUnresolved(entry_id, item.id, item.name, item.reason, reason_text, text)


def _message(entry_id: int, event: ev.Notice) -> MessageAdded:
    # Written here: a parameter can be an exception or a path object.
    params: dict[str, Any] = dict(event.params)
    return MessageAdded(entry_id, event.level, t(event.key, **params))


def snapshot(entry_id: int, event: ev.Event) -> Optional[Update]:
    """The update for an engine event of the entry that is running, or None
    for an event the window does not show."""
    if isinstance(event, ev.RoundStarted):
        return RoundStarted(entry_id, event.number, event.done, event.pending)
    if isinstance(event, ev.ItemStarted):
        return ItemStarted(entry_id, event.item.id, event.item.name)
    if isinstance(event, ev.Progress):
        return _progress(entry_id, event)
    if isinstance(event, ev.ItemOpened):
        return _opened(entry_id, event)
    if isinstance(event, ev.SetAssembled):
        return _assembled(entry_id, event)
    if isinstance(event, ev.ItemUnresolved):
        return _unresolved(entry_id, event)
    if isinstance(event, ev.Notice):
        return _message(entry_id, event)
    if isinstance(event, ev.RunPaused):
        return RunPaused(entry_id)
    if isinstance(event, ev.RunResumed):
        return RunResumed(entry_id)
    if isinstance(event, ev.RunCancelled):
        return RunCancelled(entry_id)
    return None
