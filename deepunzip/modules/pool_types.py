"""
Work pool data: the items of the pool, its result and the engine it drives.
工作池的数据类型：条目、结果与引擎接口。

Split out of `work_pool`, which re-exports every name here.
"""

import os
from dataclasses import dataclass, field
from enum import Enum
from typing import Optional, Protocol, Union

from deepunzip.modules import multipart_assembly as ma

# Reason of an item that a cancel left unfinished (see WorkPool._mark_cancelled).
CANCELLED = "cancelled"

# Reason of a volume that its set extracted without (see
# SetAssembly._keep_unused): not a failure, the file is kept.
UNUSED_VOLUME = "unused volume"


class Origin(Enum):
    SOURCE = "source"
    DERIVED = "derived"


class Kind(Enum):
    CONTAINER = "container"
    VOLUME = "volume"
    REGULAR = "regular"


class State(Enum):
    PENDING = "pending"
    CONSUMED = "consumed"
    FINAL = "final"
    KEPT = "kept"
    UNRESOLVED = "unresolved"


# 0 = empty password, N = 1-based password-book index, "entered" = typed by
# the user, None = not encrypted. Raw passwords never leave the engine/pool.
PasswordRef = Union[int, str, None]


@dataclass(frozen=True)
class Outcome:
    """Result of an engine call. `status` is one of ok, password,
    missing_volume, unsupported or failed."""

    status: str
    password: Optional[str] = None
    password_ref: PasswordRef = None
    detail: str = ""
    # Volumes 7-Zip actually used, when it reports them (probe only).
    volumes: Optional[int] = None

    @property
    def ok(self) -> bool:
        return self.status == "ok"


class Engine(Protocol):
    def classify(self, path: str) -> str:
        """Return "container", "regular" or "broken"."""

    def extract(
        self, archive: str, dest: str, password: Optional[str] = None
    ) -> Outcome:
        """Extract one level. Without `password`, try the password book."""

    def probe(self, archive: str, password: Optional[str] = None) -> Outcome:
        """List headers only. Without `password`, try the password book."""

    def remember(self, password: str) -> None:
        """Add a user-entered password to the password book."""


class RelocationLog(Protocol):
    def record(self, original: str, renamed: str) -> None: ...

    def clear(self, renamed: str) -> None: ...


class MemoryRelocationLog:
    """In-memory relocation log (the real one is persisted with RenameHistory)."""

    def __init__(self) -> None:
        self.entries: dict[str, str] = {}
        self.recorded: list[tuple[str, str]] = []

    def record(self, original: str, renamed: str) -> None:
        self.entries[renamed] = original
        self.recorded.append((original, renamed))

    def clear(self, renamed: str) -> None:
        self.entries.pop(renamed, None)


class SkipAll:
    def __repr__(self) -> str:
        return "SKIP_ALL"


# Returned by a prompt to skip every further password prompt in the run.
SKIP_ALL = SkipAll()
PromptAnswer = Union[str, None, SkipAll]


@dataclass(eq=False)
class WorkItem:
    id: int
    path: str
    origin: Origin
    lineage: frozenset[int]
    depth: int
    # Folder that output paths of this item are computed relative to.
    rel_base: str
    kind: Kind = Kind.REGULAR
    state: State = State.PENDING
    reason: str = ""
    volume: Optional[ma.VolumeName] = None
    original_name: Optional[str] = None
    parents: tuple[int, ...] = ()
    password_ref: PasswordRef = None
    output_path: Optional[str] = None
    # A consumed derived archive that could not be removed is kept as output.
    keep_in_output: bool = False
    # Not moved: an identical file was already at its output path.
    duplicate_in_output: bool = False
    tried_as_container: bool = False

    @property
    def is_source(self) -> bool:
        return self.origin is Origin.SOURCE

    @property
    def name(self) -> str:
        return os.path.basename(self.path)


@dataclass
class PoolResult:
    root: str
    items: list[WorkItem]
    output_dir: str
    work_dir: str
    work_dir_kept: bool
    deleted_sources: list[str] = field(default_factory=list)
    kept_sources: list[str] = field(default_factory=list)
    # The extraction loop was left early because of a cancel. A request that
    # arrived after the loop had ended does not set it.
    cancelled: bool = False

    @property
    def unresolved(self) -> list[WorkItem]:
        return [i for i in self.items if i.state is State.UNRESOLVED]

    @property
    def output_files(self) -> list[str]:
        paths = (i.output_path for i in self.items if i.output_path)
        return list(dict.fromkeys(paths))

    @property
    def duplicates_skipped(self) -> list[WorkItem]:
        return [i for i in self.items if i.duplicate_in_output]

    def item(self, item_id: int) -> WorkItem:
        return next(i for i in self.items if i.id == item_id)

    def sources_of(self, item: WorkItem) -> list[WorkItem]:
        """The sources `item` descends from: extracting them produces it again
        (an item discarded after a cancel is listed with these)."""
        return [i for i in self.items if i.is_source and i.id in item.lineage]
