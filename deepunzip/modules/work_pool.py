"""
Work pool: round-based extraction of one input root.
工作池：按轮次解压一个输入根目录。

Every file, whether scanned from the input root or extracted at any depth,
becomes a WorkItem in one pool and goes through the same cycle: uncloak →
classify → group → extract. Containers are opened one level per round;
multipart sets are assembled from the whole pool by widening scope once no
container is pending; sources are deleted only at the end, based on lineage.
See openspec/changes/archive/2026-10-25-redesign-work-pool-extraction/design.md.

7-Zip access, prompting, uncloaking, deletion and output go through injected
callables so the whole loop can be tested without real archives.

With a `RunControl` a caller can pause the pool between two archives and
cancel it at any time; a cancelled root is still finalized in an orderly
state (see `WorkPool.run` and
openspec/changes/archive/2026-11-29-add-run-control/design.md).
"""

import contextlib
import errno
import hashlib
import json
import os
import re
import shutil
import socket
import sys
import uuid
from dataclasses import dataclass, field
from enum import Enum
from typing import Callable, Optional, Protocol, Sequence, Union

from deepunzip.modules import multipart_assembly as ma
from deepunzip.modules.events import (  # re-exported for callers
    Event,
    ItemOpened,
    ItemStarted,
    ItemUnresolved,
    Notice,
    PromptNeeded,
    RootFinished,
    RoundStarted,
    RunCancelled,
    RunPaused,
    RunResumed,
    SetAssembled,
)
from deepunzip.modules.const import OUTPUT_FOLDER, RESERVING_PREFIX, WORK_DIR_PREFIX
from deepunzip.modules.file_utils import normalize_output_relative_path
from deepunzip.modules.output_location import inside_work_dir
from deepunzip.modules.run_control import ExtractionCancelled, RunControl
from deepunzip.modules.utils import sanitize_filename, write_text_atomic

ASSEMBLY_DIR_NAME = ".assemble"
DEFAULT_MAX_DEPTH = 10
# Reason of an item that a cancel left unfinished (see WorkPool._mark_cancelled).
CANCELLED = "cancelled"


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
    def record(self, original: str, renamed: str) -> None:
        ...

    def clear(self, renamed: str) -> None:
        ...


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


class _SkipAll:
    def __repr__(self) -> str:
        return "SKIP_ALL"


# Returned by a prompt to skip every further password prompt in the run.
SKIP_ALL = _SkipAll()
PromptAnswer = Union[str, None, _SkipAll]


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


@dataclass
class _SetState:
    version: int = -1
    probes: int = 0
    password_failures: int = 0
    other_failures: int = 0
    last_status: str = ""
    prompted: bool = False
    # Learned-password count at the last attempt (see WorkPool._learn).
    password_epoch: int = -1


# ------------------------------
# Helpers
# ------------------------------

_ARCHIVE_SUFFIXES = (
    ".zip",
    ".zipx",
    ".7z",
    ".rar",
    ".tar",
    ".gz",
    ".bz2",
    ".xz",
    ".iso",
    ".img",
    ".bin",
    ".cab",
    ".ace",
    ".arj",
    ".lzh",
    ".lha",
)


def derive_folder_name(filename: str) -> str:
    """Folder name for an archive's contents: the name without archive suffixes."""
    name = filename
    while True:
        stem, ext = os.path.splitext(name)
        ext_low = ext.lower()
        if not ext_low:
            break
        if len(ext_low) == 4 and ext_low[1:].isdigit():
            name = stem
        elif re.fullmatch(r"\.(?:zx|[zrac])[0-9]{2}", ext_low):
            name = stem
        elif ext_low.startswith(".part") and ext_low[5:].isdigit():
            name = stem
        elif ext_low in _ARCHIVE_SUFFIXES:
            name = stem
        else:
            break
    return sanitize_filename(name) or "archive"


def _unique_dir(base: str) -> str:
    candidate, counter = base, 2
    while os.path.exists(candidate):
        candidate = f"{base}_{counter}"
        counter += 1
    os.makedirs(candidate)
    return candidate


def _md5(path: str, cache: dict[str, str]) -> str:
    if path not in cache:
        with open(path, "rb") as handle:
            digest = hashlib.file_digest(
                handle, lambda: hashlib.md5(usedforsecurity=False)
            )
        cache[path] = digest.hexdigest()
    return cache[path]


def _same_content(path: str, existing: str, cache: dict[str, str]) -> bool:
    """True if `existing` is a file with the same size and MD5 as `path`.

    An empty file is the same only when it is not reserved: while another
    run holds it as a placeholder of the name (`_publish` where hard links
    are not possible, marked by `RESERVING_PREFIX`), it is not yet filled.
    """
    try:
        size = os.path.getsize(path)
        if not (os.path.isfile(existing) and os.path.getsize(existing) == size):
            return False
        if size == 0:
            # One consistent observation: the same empty file before and
            # after a marker check that found none. A placeholder is created
            # after its marker and the marker removed only after the real
            # file replaced it, so a placeholder seen here either still has
            # its marker or is gone by the second look.
            before = os.stat(existing)
            if before.st_size != 0 or _being_reserved(existing):
                return False
            after = os.stat(existing)
            return (after.st_dev, after.st_ino, after.st_size) == (
                before.st_dev,
                before.st_ino,
                0,
            )
        return _md5(existing, cache) == _md5(path, cache)
    except OSError:
        return False


def _reservation_marker(destination: str) -> str:
    """The marker beside `destination`, with a bounded name (a long output
    name plus the prefix could exceed a file system's 255-byte limit)."""
    folder, name = os.path.split(destination)
    digest = hashlib.sha256(name.encode("utf-8", "surrogateescape")).hexdigest()
    return os.path.join(folder, RESERVING_PREFIX + digest[:32])


def _marker_is_stale(marker: str) -> bool:
    """True if the marker names a writer on this computer that is gone.

    A marker that cannot be read, or names another computer or a live
    process, is a live reservation.
    """
    try:
        with open(marker, encoding="utf-8") as handle:
            owner = json.load(handle)
        pid, host = int(owner["pid"]), str(owner["host"])
    except (OSError, ValueError, TypeError, KeyError):
        return False
    if host != socket.gethostname() or pid == os.getpid():
        return False
    return not _process_running(pid)


def _being_reserved(destination: str) -> bool:
    marker = _reservation_marker(destination)
    if not os.path.lexists(marker):
        return False
    if _marker_is_stale(marker):
        with contextlib.suppress(OSError):
            os.unlink(marker)
        return False
    return True


def _create_marker(marker: str) -> None:
    """Create the reservation marker exclusively, naming this writer. A stale
    marker (its writer is gone) is cleared once and the creation retried."""
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0)
    try:
        fd = os.open(marker, flags, 0o644)
    except FileExistsError:
        if not _marker_is_stale(marker):
            raise
        with contextlib.suppress(FileNotFoundError):
            os.unlink(marker)
        fd = os.open(marker, flags, 0o644)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        json.dump({"pid": os.getpid(), "host": socket.gethostname()}, handle)


_NUMBERED_STEM = re.compile(r"(.+)_([1-9][0-9]*)")


class _NumberedCopies:
    """The numbered copies (`a_1.txt`, ...) in each output folder.

    A folder is listed once, at its first name collision, and kept up to date
    as files are moved in, so finalization stays linear in the number of files.
    """

    def __init__(self) -> None:
        self._folders: dict[str, dict[tuple[str, str], list[tuple[int, str]]]] = {}

    def of(self, destination: str) -> list[str]:
        """`destination` and every numbered copy of it, also past a gap."""
        folder, name = os.path.split(destination)
        stem, ext = os.path.splitext(name)
        index = self._index(folder)
        key = (os.path.normcase(stem), os.path.normcase(ext))
        return [destination] + [path for _, path in sorted(index.get(key, []))]

    def added(self, path: str) -> None:
        folder, name = os.path.split(path)
        if folder in self._folders:
            self._add(self._folders[folder], folder, name)

    def _index(self, folder: str) -> dict[tuple[str, str], list[tuple[int, str]]]:
        if folder not in self._folders:
            index: dict[tuple[str, str], list[tuple[int, str]]] = {}
            try:
                names = os.listdir(folder)
            except OSError:
                names = []
            for name in names:
                self._add(index, folder, name)
            self._folders[folder] = index
        return self._folders[folder]

    @staticmethod
    def _add(
        index: dict[tuple[str, str], list[tuple[int, str]]], folder: str, name: str
    ) -> None:
        stem, ext = os.path.splitext(name)
        match = _NUMBERED_STEM.fullmatch(stem)
        if match is not None:
            key = (os.path.normcase(match.group(1)), os.path.normcase(ext))
            copy = (int(match.group(2)), os.path.join(folder, name))
            index.setdefault(key, []).append(copy)


def _volumes_used(primary: WorkItem, reported: Optional[int], chosen: int) -> int:
    """Return how many of the chosen volumes 7-Zip actually used.

    7-Zip reports no volume count for a plain archive, so an ambiguous primary
    (.zip, .rar, ...) without one used only itself: a continuation found
    elsewhere was not read and must not be consumed.
    """
    if reported is not None:
        return reported
    if primary.volume is not None and primary.volume.ambiguous:
        return 1
    return chosen


def _inside_output(relative: str, name: str) -> str:
    """Return `relative`, or just `name` if it would leave the output folder.

    A volume stranded in an assembly folder (it could not be moved back) is
    relative to its old folder through "..".
    """
    norm = os.path.normpath(relative)
    if os.path.isabs(norm) or norm == os.pardir or norm.startswith(os.pardir + os.sep):
        return name
    return relative


def _list_files(folder: str) -> list[str]:
    found = []
    for current, _dirs, names in os.walk(folder):
        for name in names:
            found.append(os.path.join(current, name))
    return sorted(found)


def _norm(path: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def group_input_roots(paths: Sequence[str]) -> list[tuple[str, list[str]]]:
    """Map CLI paths to input roots (a folder, or a file's folder).

    A root nested inside another root is merged into the outer one. Roots
    keep the order in which they first appear.
    """
    roots = []
    for path in paths:
        absolute = os.path.abspath(path)
        root = absolute if os.path.isdir(absolute) else os.path.dirname(absolute)
        roots.append((path, root))

    def outermost(root: str) -> str:
        best = root
        for _path, other in roots:
            other_n, best_n = _norm(other), _norm(best)
            if other_n != best_n and best_n.startswith(other_n.rstrip(os.sep) + os.sep):
                best = other
        return best

    grouped: dict[str, tuple[str, list[str]]] = {}
    for path, root in roots:
        outer = outermost(root)
        grouped.setdefault(_norm(outer), (outer, []))[1].append(path)
    return list(grouped.values())


def leftover_work_dirs(root: str) -> list[str]:
    """Run work directories left in `root` by an interrupted run."""
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return []
    return [
        os.path.join(root, name)
        for name in names
        if name.startswith(WORK_DIR_PREFIX) and os.path.isdir(os.path.join(root, name))
    ]


# Written into each run's work directory: which process on which computer owns it.
OWNER_FILE = ".owner"


def mark_work_dir(work_dir: str, pid: Optional[int] = None) -> None:
    """Record that this process (or `pid`) owns `work_dir`."""
    owner = {"pid": os.getpid() if pid is None else pid, "host": socket.gethostname()}
    path = os.path.join(work_dir, OWNER_FILE)
    with contextlib.suppress(OSError):
        # Own exclusive staging file; a link at either name is replaced,
        # never written through.
        write_text_atomic(path, json.dumps(owner), follow_link=False)


def work_dir_in_use(work_dir: str) -> bool:
    """True if the run that owns `work_dir` may still be running.

    A directory without an owner marker, or with a damaged one (an older
    version, or a run that died before marking it), is a leftover; a marker
    that exists but cannot be read counts as running. An owner on another
    computer cannot be checked, so it counts as running. This process never
    owns a leftover: its PID belonged to an earlier process.
    """
    try:
        with open(os.path.join(work_dir, OWNER_FILE), encoding="utf-8") as handle:
            owner = json.load(handle)
        pid, host = int(owner["pid"]), str(owner["host"])
    except FileNotFoundError:
        return False
    except OSError:
        # A marker that exists but cannot be read (another account's private
        # marker on a shared root): its run may be live, so keep its files.
        return True
    except (ValueError, TypeError, KeyError):
        return False
    if host != socket.gethostname():
        return True
    return pid != os.getpid() and _process_running(pid)


def _process_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        # os.kill(pid, 0) would terminate the process on Windows.
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.GetExitCodeProcess.argtypes = (
            wintypes.HANDLE,
            ctypes.POINTER(wintypes.DWORD),
        )
        kernel32.GetExitCodeProcess.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        query_limited_information, still_active, access_denied = 0x1000, 259, 5
        handle = kernel32.OpenProcess(query_limited_information, False, pid)
        if not handle:
            return ctypes.get_last_error() == access_denied
        try:
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == still_active
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True  # exists, owned by another user
    except OSError:
        return False
    return True


def _default_remove(path: str) -> bool:
    try:
        os.remove(path)
        return True
    except OSError:
        return False


# A file being copied to an output folder on another volume has this name
# prefix until it is complete.
PARTIAL_PREFIX = ".deepunzip-part-"
# How many numbered names a move tries when other writers keep taking them.
_MAX_NAME_ATTEMPTS = 100


def _publish(source: str, destination: str) -> None:
    """Rename `source` to `destination`, never replacing a file already there.

    Another run may publish a file of the same name between the check for a
    free name and the move; it then keeps its file and this one raises
    FileExistsError. On Windows a rename refuses an existing destination. On
    other systems a rename would replace it, so the file is hard-linked under
    the new name, which fails if the name is taken, and the old name removed.
    Where hard links are not possible (some file systems, a symbolic link)
    the name is first reserved with an empty file created exclusively, which
    only this writer can then replace.
    """
    if sys.platform == "win32":
        os.rename(source, destination)
        return
    if not os.path.islink(source):
        try:
            os.link(source, destination, follow_symlinks=False)
        except FileExistsError:
            raise
        except OSError as error:
            if error.errno == errno.EXDEV:
                raise
        else:
            try:
                os.unlink(source)
            except OSError:
                with contextlib.suppress(OSError):
                    os.unlink(destination)
                raise
            return
    # The marker says the empty placeholder below is a reservation, not a
    # finished empty file. Each raises FileExistsError if the name is taken
    # (another writer reserving it); nobody else can take it once both exist.
    marker = _reservation_marker(destination)
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0)
    _create_marker(marker)
    try:
        os.close(os.open(destination, flags, 0o600))
        try:
            os.replace(source, destination)
        except BaseException:
            with contextlib.suppress(OSError):
                os.unlink(destination)
            raise
    finally:
        with contextlib.suppress(OSError):
            os.unlink(marker)


def _copy_complete(source: str, destination: str) -> None:
    """Copy a file so that `destination` exists only once it is complete."""
    folder = os.path.dirname(destination)
    partial = os.path.join(folder, PARTIAL_PREFIX + uuid.uuid4().hex[:8])
    try:
        if os.path.islink(source):
            os.symlink(os.readlink(source), partial)
        else:
            shutil.copy2(source, partial)
        _publish(partial, destination)
    except BaseException:
        with contextlib.suppress(OSError):
            os.remove(partial)
        raise


def move_file(source: str, destination: str) -> None:
    """Move a file to the output; it is under its final name only when complete.

    On the same volume the move is a rename. A rename cannot reach another
    volume: the file is then copied under a temporary name in the destination
    folder and renamed when the copy is complete, and a failed copy removes
    the temporary file. A partial file under the final name would pass for a
    different file of that name in the next run. Neither way replaces a file
    that is already under `destination`: FileExistsError, nothing moved.
    """
    try:
        _publish(source, destination)
        return
    except FileExistsError:
        raise
    except OSError:
        pass  # another volume, most likely; a copy tells the real reason
    _copy_complete(source, destination)
    os.unlink(source)


# ------------------------------
# The pool
# ------------------------------


class WorkPool:
    """Extract every source of one input root (see module docstring)."""

    def __init__(
        self,
        root: str,
        sources: Sequence[str],
        engine: Engine,
        *,
        output_dir: Optional[str] = None,
        max_depth: int = DEFAULT_MAX_DEPTH,
        max_attempts: int = ma.MAX_ASSEMBLY_ATTEMPTS,
        prompt: Optional[Callable[[str], PromptAnswer]] = None,
        uncloak: Optional[Callable[[str, bool], str]] = None,
        remove: Optional[Callable[[str], bool]] = None,
        relocations: Optional[RelocationLog] = None,
        mover: Optional[Callable[[str, str], object]] = None,
        emit: Optional[Callable[[Event], None]] = None,
        run_id: Optional[str] = None,
        password_growth: Optional[Callable[[], int]] = None,
        control: Optional[RunControl] = None,
    ) -> None:
        self.root = os.path.abspath(root)
        self.sources = [os.path.abspath(s) for s in sources]
        self.engine = engine
        self.output_dir = output_dir or os.path.join(self.root, OUTPUT_FOLDER)
        self.work_dir = os.path.join(
            self.root, WORK_DIR_PREFIX + (run_id or uuid.uuid4().hex[:8])
        )
        self.max_depth = max_depth
        self.max_attempts = max_attempts
        self.prompt = prompt
        self.uncloak = uncloak or (lambda path, _is_source: path)
        self.remove = remove or _default_remove
        self.relocations: RelocationLog = relocations or MemoryRelocationLog()
        self.mover = mover or move_file
        self.emit = emit or (lambda _event: None)

        self.items: list[WorkItem] = []
        self._by_id: dict[int, WorkItem] = {}
        self._next_id = 1
        self._key_versions: dict[tuple[str, str], int] = {}
        self._sets: dict[int, _SetState] = {}
        self._skip_all = False
        self._assembly_count = 0
        # Set when a relocated volume could not be moved back (see _restore).
        self._keep_work_dir = False
        # Bumped whenever a password is learned, so sets that failed on a
        # password are retried with it before anyone is prompted again.
        self._password_epoch = 0
        # A counter of additions to the root's password list. Someone else may
        # add a password while the pool runs (an editor on another thread);
        # the pool then treats it like a learned password.
        self._password_growth = password_growth
        self._seen_growth = password_growth() if password_growth else 0
        # Pause and cancel requests of the caller; None: never asked.
        self.control = control

    # ---------- driver ----------

    def run(self) -> PoolResult:
        os.makedirs(self.work_dir, exist_ok=True)
        mark_work_dir(self.work_dir)
        cancelled = False
        try:
            self._take_in(sorted(self.sources), Origin.SOURCE, (), 0, self.work_dir)
            self._run_rounds()
        except ExtractionCancelled:
            # The only place a cancel is caught. Moved volumes are home
            # already (_try_volumes); what was not finished is marked, and
            # the root is then finalized like any other. The control is not
            # looked at again, so a later request changes nothing.
            cancelled = True
            self.emit(RunCancelled(self.root))
            self._mark_cancelled()

        self._fail_remaining()
        work_dir_kept = self._finalize()
        result = PoolResult(
            self.root,
            self.items,
            self.output_dir,
            self.work_dir,
            work_dir_kept,
            cancelled=cancelled,
        )
        self._cleanup_sources(result)
        self.emit(RootFinished(result))
        return result

    def _run_rounds(self) -> None:
        round_number = 0
        while True:
            round_number += 1
            self.emit(RoundStarted(round_number, *self._archive_counts()))
            self._sync_passwords()
            containers = self._pending(Kind.CONTAINER)
            if containers:
                for item in sorted(containers, key=lambda i: i.path):
                    if item.kind is Kind.CONTAINER and item.state is State.PENDING:
                        self._checkpoint()
                        self._open_container(item)
                continue
            if self._assemble_ready_sets():
                continue
            if self._prompt_deferred_sets():
                continue
            if self._fall_back_to_containers():
                continue
            # A cancel that came while nothing reached a check point (an
            # empty scan, only regular files or continuation volumes) is
            # still a cancel: the caller then keeps earlier work directories.
            self._stop_if_cancelled()
            break

    # ---------- run control ----------

    def _checkpoint(self) -> None:
        """Between two archives: wait while paused, leave the loop on a cancel.

        Called before a container is opened, before a set is attempted and
        before a prompt, never inside an extraction or an intake.
        """
        control = self.control
        if control is None:
            return
        if control.wait_if_paused(lambda: self.emit(RunPaused(self.root))):
            if not control.cancelled:
                self.emit(RunResumed(self.root))
        self._stop_if_cancelled()

    def _stop_if_cancelled(self) -> None:
        if self.control is not None and self.control.cancelled:
            raise ExtractionCancelled()

    def _mark_cancelled(self) -> None:
        """Everything the cancel left undone becomes unresolved `cancelled`.

        That is every pending item, including the archive that was being
        extracted or classified. An item that already has an outcome keeps
        it, and so do the pending continuation volumes of a primary that
        already failed: they get the usual reason (_fail_remaining), so the
        volumes of a failed set are still preserved together.
        """
        failed_sets = {
            item.volume.key
            for item in self.items
            if item.kind is Kind.VOLUME
            and item.volume is not None
            and item.volume.is_primary
            and item.state is State.UNRESOLVED
        }
        for item in self.items:
            if item.state is not State.PENDING:
                continue
            if (
                item.kind is Kind.VOLUME
                and item.volume is not None
                and not item.volume.is_primary
                and item.volume.key in failed_sets
            ):
                continue
            self._unresolve(item, CANCELLED)

    def _pending(self, kind: Kind) -> list[WorkItem]:
        return [i for i in self.items if i.kind is kind and i.state is State.PENDING]

    def _archive_counts(self) -> tuple[int, int]:
        """(finished, pending) archives: containers plus sets by their primary."""
        done = pending = 0
        for item in self.items:
            is_archive = item.kind is Kind.CONTAINER or (
                item.kind is Kind.VOLUME
                and item.volume is not None
                and item.volume.is_primary
            )
            if not is_archive:
                continue
            if item.state is State.CONSUMED:
                done += 1
            elif item.state is State.PENDING:
                pending += 1
        return done, pending

    # ---------- intake ----------

    def _take_in(
        self,
        paths: Sequence[str],
        origin: Origin,
        parents: tuple[int, ...],
        depth: int,
        rel_base: str,
    ) -> None:
        """Add files to the pool: uncloak, track and classify each in turn.

        Intake is atomic with respect to a cancel. Classifying runs 7-Zip and
        can end with ExtractionCancelled; the files not reached by then are
        still tracked, as they are and pending, so no file exists in the work
        directory without an item and no source goes unreported.
        """
        reached = 0
        try:
            for path in paths:
                reached += 1
                if origin is Origin.DERIVED or os.path.isfile(path):
                    self._add(path, origin, parents, depth, rel_base)
        finally:
            for path in paths[reached:]:
                if origin is Origin.DERIVED or os.path.isfile(path):
                    self._track(path, path, origin, parents, depth, rel_base)

    def _add(
        self,
        path: str,
        origin: Origin,
        parents: tuple[int, ...],
        depth: int,
        rel_base: str,
    ) -> WorkItem:
        new_path = self.uncloak(path, origin is Origin.SOURCE)
        item = self._track(path, new_path, origin, parents, depth, rel_base)
        self._classify(item)
        return item

    def _track(
        self,
        path: str,
        new_path: str,
        origin: Origin,
        parents: tuple[int, ...],
        depth: int,
        rel_base: str,
    ) -> WorkItem:
        """Create the pending item of a file (`new_path`: its name now)."""
        original_name = os.path.basename(path)
        item_id = self._next_id
        self._next_id += 1
        if origin is Origin.SOURCE:
            lineage = frozenset({item_id})
        else:
            lineage = frozenset().union(*(self._get(p).lineage for p in parents))
        item = WorkItem(
            id=item_id,
            path=new_path,
            origin=origin,
            lineage=lineage,
            depth=depth,
            rel_base=rel_base,
            parents=parents,
            original_name=(
                original_name if os.path.basename(new_path) != original_name else None
            ),
        )
        self.items.append(item)
        self._by_id[item_id] = item
        return item

    def _classify(self, item: WorkItem) -> None:
        parsed = ma.parse_volume_name(item.path)
        item.volume = parsed
        if parsed is not None and (
            not parsed.ambiguous or self._has_pending_continuation(parsed.key)
        ):
            item.kind = Kind.VOLUME
            self._bump(parsed.key)
            if not parsed.is_primary:
                self._promote_ambiguous(parsed.key)
            return
        verdict = self.engine.classify(item.path)
        if verdict == "container":
            item.kind = Kind.CONTAINER
        elif verdict == "broken" and item.is_source:
            item.kind = Kind.REGULAR
            self._unresolve(item, "not a valid archive")
        else:
            item.kind = Kind.REGULAR
            item.state = State.KEPT if item.is_source else State.FINAL

    def _has_pending_continuation(self, key: tuple[str, str]) -> bool:
        return any(
            i.kind is Kind.VOLUME
            and i.state is State.PENDING
            and i.volume is not None
            and i.volume.key == key
            and not i.volume.is_primary
            for i in self.items
        )

    def _promote_ambiguous(self, key: tuple[str, str]) -> None:
        """A continuation arrived: matching ambiguous primaries become set primaries.

        7-Zip cannot list a spanned `.zip` without its `.z01`, so such a primary
        may have been classified as a broken (source) or regular (derived) file
        before its continuation surfaced; it is promoted as well.
        """
        for item in self.items:
            if (
                item.volume is not None
                and item.volume.ambiguous
                and item.volume.key == key
                and item.kind is not Kind.VOLUME
                and item.state in (State.PENDING, State.UNRESOLVED, State.FINAL)
            ):
                item.kind = Kind.VOLUME
                item.state = State.PENDING
                item.reason = ""

    def _bump(self, key: tuple[str, str]) -> None:
        self._key_versions[key] = self._key_versions.get(key, 0) + 1

    def _get(self, item_id: int) -> WorkItem:
        return self._by_id[item_id]

    def _unresolve(self, item: WorkItem, reason: str) -> None:
        item.state = State.UNRESOLVED
        item.reason = reason
        self.emit(ItemUnresolved(item))

    # ---------- containers ----------

    def _container_dest(self, item: WorkItem) -> str:
        parent = self.work_dir if item.is_source else os.path.dirname(item.path)
        return _unique_dir(os.path.join(parent, derive_folder_name(item.name)))

    def _open_container(self, item: WorkItem) -> None:
        item.tried_as_container = True
        if item.depth > self.max_depth:
            self._unresolve(item, "max depth")
            return
        self.emit(ItemStarted(item))
        dest = self._container_dest(item)

        def attempt(password: Optional[str]) -> Outcome:
            shutil.rmtree(dest, ignore_errors=True)
            os.makedirs(dest, exist_ok=True)
            return self.engine.extract(item.path, dest, password)

        outcome = attempt(None)
        set_state = self._sets.get(item.id)
        if set_state is None or not set_state.prompted:
            # A set primary falling back to a container was already asked once.
            outcome = self._with_prompt(item.path, outcome, attempt)
        if outcome.ok:
            files = _list_files(dest)
            if not files:
                shutil.rmtree(dest, ignore_errors=True)
                self._unresolve(item, "empty")
                return
            item.state = State.CONSUMED
            item.password_ref = outcome.password_ref
            rel_base = dest if item.is_source else item.rel_base
            self._take_in(files, Origin.DERIVED, (item.id,), item.depth + 1, rel_base)
            self.emit(ItemOpened(item, len(files)))
            if not item.is_source:
                self._discard_derived(item)
            return

        shutil.rmtree(dest, ignore_errors=True)
        if outcome.status == "missing_volume" and item.volume is not None:
            item.kind = Kind.VOLUME
            self._bump(item.volume.key)
            return
        reasons = {
            "password": "password",
            "missing_volume": "missing volume",
            "unsupported": "unsupported",
        }
        self._unresolve(item, reasons.get(outcome.status, "error"))

    def _with_prompt(
        self,
        name: str,
        outcome: Outcome,
        retry: Callable[[Optional[str]], Outcome],
    ) -> Outcome:
        """Prompt for a password while the outcome is a password failure.

        A password that entered the list since the failed attempt is tried
        first, before the user is asked and again after a skipped prompt
        (it may have been added while the prompt was open).
        """
        while (
            outcome.status == "password"
            and self.prompt is not None
            and not self._skip_all
        ):
            if self._sync_passwords():
                outcome = retry(None)
                continue
            self._checkpoint()
            self.emit(PromptNeeded(name))
            answer = self.prompt(name)
            # A caller that cancels also ends its prompt; whatever that
            # prompt returned is not tried.
            self._stop_if_cancelled()
            if isinstance(answer, _SkipAll):
                self._skip_all = True
                break
            if answer is None:
                break
            outcome = retry(answer)
            if outcome.ok:
                self._learn(answer)
                return Outcome("ok", answer, "entered", outcome.detail, outcome.volumes)
        if outcome.status == "password" and self._sync_passwords():
            outcome = retry(None)
        return outcome

    def _learn(self, password: str) -> None:
        """Remember a typed password and let password-failed sets retry."""
        self.engine.remember(password)
        self._password_epoch += 1
        if self._password_growth is not None:
            # Remembering grew the list; that growth is this epoch already.
            self._seen_growth = self._password_growth()

    def _sync_passwords(self) -> bool:
        """True when the root's password list grew since the pool last looked;
        password-failed sets are then due for a retry."""
        if self._password_growth is None:
            return False
        growth = self._password_growth()
        if growth == self._seen_growth:
            return False
        self._seen_growth = growth
        self._password_epoch += 1
        return True

    def _discard_derived(self, item: WorkItem) -> None:
        """Clean up a consumed derived file now; keep it as output if that fails."""
        if os.path.exists(item.path) and not self.remove(item.path):
            item.keep_in_output = True

    # ---------- multipart sets ----------

    def _primaries(self) -> list[WorkItem]:
        return sorted(
            (
                i
                for i in self._pending(Kind.VOLUME)
                if i.volume is not None and i.volume.is_primary
            ),
            key=lambda i: i.path,
        )

    def _assemble_ready_sets(self) -> bool:
        attempted = False
        for primary in self._primaries():
            if primary.state is not State.PENDING or primary.volume is None:
                continue
            state = self._sets.setdefault(primary.id, _SetState())
            version = self._key_versions.get(primary.volume.key, 0)
            retry_password = (
                state.password_failures > 0
                and state.password_epoch != self._password_epoch
            )
            if state.version == version and not retry_password:
                continue
            self._checkpoint()
            state.version = version
            state.password_epoch = self._password_epoch
            attempted = True
            if primary.depth > self.max_depth:
                self._unresolve(primary, "max depth")
                continue
            self._attempt_set(primary, state, None)
        return attempted

    def _attempt_set(
        self, primary: WorkItem, state: _SetState, password: Optional[str]
    ) -> bool:
        assert primary.volume is not None
        self.emit(ItemStarted(primary))
        key = primary.volume.key
        members = {
            os.path.abspath(i.path): i
            for i in self._pending(Kind.VOLUME)
            if i.volume is not None and i.volume.key == key
        }
        candidates = [
            c
            for c in (ma.Candidate.from_path(p, i.volume) for p, i in members.items())
            if c is not None
        ]
        primary_candidate = ma.Candidate.from_path(primary.path, primary.volume)
        if primary_candidate is None:
            return False
        combinations = ma.iter_combinations(primary_candidate, candidates, self.root)
        for examined, (_scope, combo) in enumerate(combinations):
            if examined >= ma.MAX_COMBINATIONS_PER_ATTEMPT:
                self._unresolve(primary, "too many combinations")
                return False
            if ma.prefilter(combo) is not None:
                continue
            volumes = [members[c.path] for c in combo]
            if self._try_volumes(primary, volumes, state, password):
                return True
            if primary.state is State.UNRESOLVED:
                return False
        return False

    def _probe_budget_left(self, primary: WorkItem, state: _SetState) -> bool:
        if state.probes >= self.max_attempts:
            self._unresolve(primary, "too many combinations")
            return False
        state.probes += 1
        return True

    def _try_volumes(
        self,
        primary: WorkItem,
        volumes: list[WorkItem],
        state: _SetState,
        password: Optional[str],
    ) -> bool:
        self._stop_if_cancelled()  # before any volume moves
        if not self._probe_budget_left(primary, state):
            return False
        # Create the destination before any volume moves away, so it can never
        # take a path that a temporarily relocated volume must return to.
        dest = self._container_dest(primary)
        moved: list[tuple[WorkItem, str]] = []
        success = False
        # 7-Zip used fewer volumes than chosen: retry with only those, once this
        # attempt is fully undone (never consume a volume 7-Zip did not use).
        retry_with: Optional[list[WorkItem]] = None
        files: list[str] = []
        extracted_ref: PasswordRef = None
        try:
            try:
                self._assemble(volumes, moved)
            except OSError as error:
                # A locked volume: undo the moves made so far (finally) and
                # treat the combination as failed instead of aborting the run.
                state.other_failures += 1
                state.last_status = "failed"
                self.emit(
                    Notice(
                        "warning",
                        "notice.move_failed",
                        {"name": primary.name, "error": error},
                    )
                )
                return False
            probe = self.engine.probe(primary.path, password)
            state.last_status = probe.status
            used_count = _volumes_used(primary, probe.volumes, len(volumes))
            if not probe.ok:
                if probe.status == "password":
                    state.password_failures += 1
                elif probe.status != "missing_volume":
                    state.other_failures += 1
            elif used_count < len(volumes):
                used = volumes[:used_count]
                if len(used) == 1 and primary.volume and primary.volume.ambiguous:
                    state.other_failures += 1
                else:
                    retry_with = used
            else:
                extracted = self.engine.extract(primary.path, dest, probe.password)
                extracted_ref = extracted.password_ref
                files = _list_files(dest) if extracted.ok else []
                if files:
                    success = True
                elif extracted.status == "password":
                    state.password_failures += 1
                else:
                    state.other_failures += 1
                    state.last_status = (
                        extracted.status if not extracted.ok else "empty"
                    )
        finally:
            self._restore(moved, success)
            if not success:
                shutil.rmtree(dest, ignore_errors=True)
        if retry_with is not None:
            return self._try_volumes(primary, retry_with, state, password)
        if not success:
            return False

        ref: PasswordRef = "entered" if password is not None else None
        if ref is None:
            # The probe may not know the password (readable headers).
            ref = extracted_ref if extracted_ref is not None else probe.password_ref
        for volume in volumes:
            volume.state = State.CONSUMED
            volume.password_ref = ref
        # Compare leftovers against the used volumes before those are removed.
        duplicates = self._mark_duplicates(volumes)
        for volume in volumes:
            if not volume.is_source:
                self._discard_derived(volume)
        rel_base = dest if primary.is_source else primary.rel_base
        depth = max(v.depth for v in volumes) + 1
        # Duplicates stand in for the used volumes: their sources must outlive
        # an unresolved output just the same.
        parents = tuple(v.id for v in volumes + duplicates)
        self._take_in(files, Origin.DERIVED, parents, depth, rel_base)
        assert primary.volume is not None
        self._bump(primary.volume.key)
        self.emit(SetAssembled(primary, tuple(volumes), len(files)))
        return True

    def _assemble(
        self, volumes: list[WorkItem], moves: list[tuple[WorkItem, str]]
    ) -> None:
        """Bring the chosen volumes together so 7-Zip sees exactly them.

        Each move made is appended to `moves` as soon as it happens, so
        `_restore` can undo them even if a later move fails. When the volumes
        already share a folder with no other same-set file in it, nothing moves.
        """
        if self._in_place(volumes):
            return
        self._assembly_count += 1
        folder = os.path.join(
            self.work_dir, ASSEMBLY_DIR_NAME, str(self._assembly_count)
        )
        os.makedirs(folder, exist_ok=True)
        for volume in volumes:
            original = volume.path
            target = os.path.join(folder, os.path.basename(original))
            if volume.is_source:
                self.relocations.record(original, target)
            try:
                shutil.move(original, target)
            except OSError:
                if volume.is_source:
                    self.relocations.clear(target)
                raise
            volume.path = target
            moves.append((volume, original))

    def _restore(self, moves: list[tuple[WorkItem, str]], success: bool) -> None:
        """Move every relocated volume back where it came from.

        A volume that cannot be moved back stays where it is, with its
        relocation entry kept for recovery; the work directory is then kept
        so it is never removed along with that volume.
        """
        folders = set()
        for volume, original in moves:
            folders.add(os.path.dirname(volume.path))
            try:
                shutil.move(volume.path, original)
            except OSError:
                self._keep_work_dir = True
                continue
            if volume.is_source:
                self.relocations.clear(volume.path)
            volume.path = original
        for folder in folders:
            try:
                os.rmdir(folder)
            except OSError:
                pass

    def _in_place(self, volumes: list[WorkItem]) -> bool:
        folders = {_norm(os.path.dirname(v.path)) for v in volumes}
        if len(folders) != 1:
            return False
        folder = os.path.dirname(volumes[0].path)
        chosen = {_norm(v.path) for v in volumes}
        key = volumes[0].volume.key if volumes[0].volume else None
        for name in os.listdir(folder):
            parsed = ma.parse_volume_name(name)
            if (
                parsed is not None
                and parsed.key == key
                and _norm(os.path.join(folder, name)) not in chosen
            ):
                return False
        return True

    def _mark_duplicates(self, consumed: list[WorkItem]) -> list[WorkItem]:
        key = consumed[0].volume.key if consumed[0].volume else None
        leftovers = {
            os.path.abspath(i.path): i
            for i in self._pending(Kind.VOLUME)
            if i.volume is not None and i.volume.key == key
        }
        used = [
            c
            for c in (ma.Candidate.from_path(v.path, v.volume) for v in consumed)
            if c is not None
        ]
        rest = [
            c
            for c in (ma.Candidate.from_path(p, i.volume) for p, i in leftovers.items())
            if c is not None
        ]
        duplicates = [leftovers[d.path] for d in ma.find_duplicates(used, rest)]
        for item in duplicates:
            item.state = State.CONSUMED
            item.reason = "duplicate"
            if not item.is_source:
                self._discard_derived(item)
        return duplicates

    # ---------- quiescence ----------

    def _prompt_deferred_sets(self) -> bool:
        if self.prompt is None or self._skip_all:
            return False
        for primary in self._primaries():
            state = self._sets.get(primary.id)
            if state is None or state.prompted:
                continue
            if state.password_failures == 0 or state.other_failures:
                continue
            if self._sync_passwords():
                return True  # the list grew: retry the sets before asking
            self._checkpoint()
            state.prompted = True
            self.emit(PromptNeeded(primary.path))
            answer = self.prompt(primary.path)
            self._stop_if_cancelled()  # the answer is not tried (see _with_prompt)
            if isinstance(answer, _SkipAll):
                self._skip_all = True
                return self._sync_passwords()
            if answer is None:
                if self._sync_passwords():
                    return True  # added while the prompt was open
                continue
            if self._attempt_set(primary, state, answer):
                self._learn(answer)
                return True
        return False

    def _fall_back_to_containers(self) -> bool:
        """Open ambiguous primaries whose set failed as single containers."""
        fell_back = False
        for primary in self._primaries():
            if (
                primary.volume is not None
                and primary.volume.ambiguous
                and not primary.tried_as_container
            ):
                primary.kind = Kind.CONTAINER
                fell_back = True
        return fell_back

    def _fail_remaining(self) -> None:
        for item in self.items:
            if item.state is not State.PENDING:
                continue
            if item.kind is not Kind.VOLUME or item.volume is None:
                self._unresolve(item, "error")
                continue
            if not item.volume.is_primary:
                self._unresolve(item, "unmatched volume")
                continue
            state = self._sets.get(item.id)
            if state is None or state.probes == 0:
                self._unresolve(item, "missing volume")
            elif state.password_failures and not state.other_failures:
                self._unresolve(item, "password")
            elif state.last_status == "missing_volume":
                self._unresolve(item, "missing volume")
            else:
                self._unresolve(item, "assembly failed")

    # ---------- finalization ----------

    def _output_relpath(self, item: WorkItem) -> str:
        if item.kind is Kind.VOLUME and item.state is State.UNRESOLVED and item.volume:
            primary = next(
                (
                    p
                    for p in self.items
                    if p.volume is not None
                    and p.volume.key == item.volume.key
                    and p.volume.is_primary
                    and p.state is State.UNRESOLVED
                ),
                None,
            )
            if primary is not None:
                folder = (
                    ""
                    if primary.is_source
                    else os.path.relpath(
                        os.path.dirname(primary.path), primary.rel_base
                    )
                )
                return _inside_output(
                    normalize_output_relative_path(os.path.join(folder, item.name)),
                    item.name,
                )
        return _inside_output(
            normalize_output_relative_path(os.path.relpath(item.path, item.rel_base)),
            item.name,
        )

    def _move_to_output(
        self, item: WorkItem, digests: dict[str, str], copies: _NumberedCopies
    ) -> bool:
        """Move `item` to the output, or skip it if an identical file is there.

        A different file with the same name is kept: `item` gets a numbered name.
        """
        destination = os.path.join(self.output_dir, self._output_relpath(item))
        if self._refused_destination(os.path.dirname(destination)):
            return False
        if os.path.exists(destination):
            for existing in copies.of(destination):
                if inside_work_dir(existing) or self._leaves_output(existing):
                    continue  # not a lasting file of this output folder
                if _same_content(item.path, existing, digests):
                    with contextlib.suppress(OSError):
                        os.remove(item.path)
                    item.output_path = existing
                    item.duplicate_in_output = True
                    return True
        stem, ext = os.path.splitext(destination)
        counter = 1
        while os.path.exists(destination):
            destination = f"{stem}_{counter}{ext}"
            counter += 1
        try:
            os.makedirs(os.path.dirname(destination), exist_ok=True)
        except OSError:
            return False
        for _attempt in range(_MAX_NAME_ATTEMPTS):
            try:
                self.mover(item.path, destination)
                break
            except FileExistsError:
                # Another writer took the name after it was found free.
                destination = f"{stem}_{counter}{ext}"
                counter += 1
            except OSError:
                return False
        else:
            return False
        copies.added(destination)
        item.output_path = destination
        return True

    def _refused_destination(self, folder: str) -> bool:
        """True if files must not be placed in `folder`, as resolved on disk.

        A folder inside a work directory is removed by a later run as a
        leftover; that covers an output folder (the default one too) that is
        itself a link there. A link below the output folder that leads out
        of it is refused as well: only the output folder was chosen. The
        output folder itself may be a link the user pointed elsewhere.
        """
        return inside_work_dir(folder) or self._leaves_output(folder)

    def _leaves_output(self, path: str) -> bool:
        """True if `path`, with links followed, is not inside the output
        folder (itself resolved once, so a linked output folder is kept).

        Folders are compared by place on disk (`os.path.samefile`), never by
        spelling: a case-insensitive volume may spell the same folder in
        another case, and on a case-sensitive one two spellings are two
        folders. Only the part of `path` that exists is compared; what does
        not exist yet is created below it and cannot hold a link.
        """
        base = os.path.realpath(self.output_dir)
        if not os.path.isdir(base):
            real, folded = os.path.realpath(path), os.path.normcase(base)
            real = os.path.normcase(real)
            return real != folded and not real.startswith(
                folded.rstrip(os.sep) + os.sep
            )
        current = os.path.realpath(path)
        while not os.path.exists(current):
            parent = os.path.dirname(current)
            if parent == current:
                return True
            current = parent
        while True:
            try:
                if os.path.samefile(current, base):
                    return False
            except OSError:
                return True
            parent = os.path.dirname(current)
            if parent == current:
                return True
            current = parent

    def _finalize(self) -> bool:
        """Move outputs and unresolved derived items out; True if work dir kept."""
        failed = False
        digests: dict[str, str] = {}
        copies = _NumberedCopies()
        for item in self.items:
            if item.is_source or not os.path.exists(item.path):
                continue
            if item.state is State.UNRESOLVED and item.reason == CANCELLED:
                # Left unfinished by a cancel: it goes with the work
                # directory. Its sources are kept (_cleanup_sources) and
                # produce it again; a copy in the output would only be a
                # stale archive that no later run looks at.
                continue
            wanted = (
                item.state in (State.FINAL, State.UNRESOLVED) or item.keep_in_output
            )
            if wanted and not self._move_to_output(item, digests, copies):
                failed = True
                self._unresolve(item, "move failed")
        if failed or self._keep_work_dir:
            return True
        shutil.rmtree(self.work_dir, ignore_errors=True)
        return False

    def _cleanup_sources(self, result: PoolResult) -> None:
        descendants_of: dict[int, list[WorkItem]] = {}
        for item in self.items:
            for source_id in item.lineage:
                if source_id != item.id:
                    descendants_of.setdefault(source_id, []).append(item)
        for source in (i for i in self.items if i.is_source):
            if source.state is State.KEPT:
                continue
            descendants = descendants_of.get(source.id, [])
            deletable = (
                source.state is State.CONSUMED
                and bool(descendants)
                and all(d.state is not State.UNRESOLVED for d in descendants)
            )
            if deletable and self.remove(source.path):
                result.deleted_sources.append(source.path)
                self._remove_empty_parents(os.path.dirname(source.path))
            else:
                result.kept_sources.append(source.path)

    def _remove_empty_parents(self, folder: str) -> None:
        protected = {_norm(self.root), _norm(self.output_dir), _norm(self.work_dir)}
        current = folder
        while _norm(current) not in protected and _norm(current).startswith(
            _norm(self.root)
        ):
            try:
                os.rmdir(current)
            except OSError:
                return
            current = os.path.dirname(current)
