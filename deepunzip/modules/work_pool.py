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

The pool is split over modules: `pool_types` (items, result, engine
interface), `work_dirs` (input roots, work directories), `output_move`
(publishing files to the output) and `pool_assembly` (multipart sets, a part
of `WorkPool`). Their public names are re-exported here for callers.
"""

import contextlib
import os
import re
import shutil
import uuid
from typing import Callable, Optional, Sequence

from deepunzip.modules import multipart_assembly as ma
from deepunzip.modules.const import OUTPUT_FOLDER, WORK_DIR_PREFIX
from deepunzip.modules.events import (
    Event,
    ItemOpened,
    ItemStarted,
    ItemUnresolved,
    PromptNeeded,
    RootFinished,
    RoundStarted,
    RunCancelled,
    RunPaused,
    RunResumed,
)
from deepunzip.modules.file_utils import normalize_output_relative_path
from deepunzip.modules.output_location import inside_work_dir
from deepunzip.modules.output_move import (
    MAX_NAME_ATTEMPTS,
    NumberedCopies,
    same_content,
)
from deepunzip.modules.pool_assembly import SetAssembly, SetState
from deepunzip.modules.pool_types import (
    CANCELLED,
    Engine,
    Kind,
    MemoryRelocationLog,
    Origin,
    Outcome,
    PromptAnswer,
    RelocationLog,
    SkipAll,
    State,
    WorkItem,
    PoolResult,
)
from deepunzip.modules.run_control import ExtractionCancelled, RunControl
from deepunzip.modules.utils import sanitize_filename
from deepunzip.modules.work_dirs import list_files, mark_work_dir, norm_path

# Re-exported for callers: the names that moved out of this module, and the
# events the pool emits.
from deepunzip.modules.events import Notice, SetAssembled  # noqa: F401
from deepunzip.modules.output_move import PARTIAL_PREFIX, move_file  # noqa: F401
from deepunzip.modules.pool_assembly import ASSEMBLY_DIR_NAME  # noqa: F401
from deepunzip.modules.pool_types import (  # noqa: F401
    SKIP_ALL,
    UNUSED_VOLUME,
    PasswordRef,
)
from deepunzip.modules.work_dirs import (  # noqa: F401
    OWNER_FILE,
    group_input_roots,
    leftover_work_dirs,
    live_work_dir_overlapping,
    work_dir_in_use,
)

DEFAULT_MAX_DEPTH = 10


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


def _inside_output(relative: str, name: str) -> str:
    """Return `relative`, or just `name` if it would leave the output folder.

    A volume stranded in an assembly folder (it could not be moved back) is
    relative to its old folder through "..".
    """
    norm = os.path.normpath(relative)
    if os.path.isabs(norm) or norm == os.pardir or norm.startswith(os.pardir + os.sep):
        return name
    return relative


def _default_remove(path: str) -> bool:
    try:
        os.remove(path)
        return True
    except OSError:
        return False


# ------------------------------
# The pool
# ------------------------------


class WorkPool(SetAssembly):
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
        self._sets: dict[int, SetState] = {}
        # The volumes of each set that extracted (see SetAssembly._superseded).
        self._extracted_sets: list[tuple[WorkItem, ...]] = []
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
            files = list_files(dest)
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
            if isinstance(answer, SkipAll):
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

    # ---------- multipart sets: pool_assembly.SetAssembly ----------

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
        self, item: WorkItem, digests: dict[str, str], copies: NumberedCopies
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
                if same_content(item.path, existing, digests):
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
        for _attempt in range(MAX_NAME_ATTEMPTS):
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
        copies = NumberedCopies()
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
        protected = {
            norm_path(self.root),
            norm_path(self.output_dir),
            norm_path(self.work_dir),
        }
        current = folder
        while norm_path(current) not in protected and norm_path(current).startswith(
            norm_path(self.root)
        ):
            try:
                os.rmdir(current)
            except OSError:
                return
            current = os.path.dirname(current)
