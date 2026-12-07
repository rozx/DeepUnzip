"""
Multipart sets in the work pool: assembling a set from the volumes in the
pool, prompting for its password at quiescence, and the final reasons of
what stayed pending.
工作池中的分卷组装：从池中的分卷组装、静止时询问密码、以及未完成条目的最终原因。

`SetAssembly` is a part of `WorkPool` (its only subclass), kept in its own
module for size; it works on the pool's state, declared below for the type
checker, and calls the pool's intake and run-control methods.
"""

import os
import shutil
from dataclasses import dataclass
from typing import TYPE_CHECKING, Callable, Optional, Sequence

from deepunzip.modules import multipart_assembly as ma
from deepunzip.modules.events import (
    Event,
    ItemStarted,
    Notice,
    PromptNeeded,
    SetAssembled,
)
from deepunzip.modules.pool_types import (
    UNUSED_VOLUME,
    Engine,
    Kind,
    Origin,
    PasswordRef,
    PromptAnswer,
    RelocationLog,
    SkipAll,
    State,
    WorkItem,
)
from deepunzip.modules.work_dirs import list_files, norm_path

ASSEMBLY_DIR_NAME = ".assemble"


@dataclass
class SetState:
    version: int = -1
    probes: int = 0
    password_failures: int = 0
    other_failures: int = 0
    last_status: str = ""
    prompted: bool = False
    # Learned-password count at the last attempt (see WorkPool._learn).
    password_epoch: int = -1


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


class SetAssembly:
    """The multipart-set half of `WorkPool` (see the module docstring)."""

    if TYPE_CHECKING:
        # State and methods of WorkPool that the set methods use.
        root: str
        work_dir: str
        engine: Engine
        max_depth: int
        max_attempts: int
        prompt: Optional[Callable[[str], PromptAnswer]]
        relocations: RelocationLog
        emit: Callable[[Event], None]
        items: list[WorkItem]
        _key_versions: dict[tuple[str, str], int]
        _sets: dict[int, SetState]
        _extracted_sets: list[tuple[WorkItem, ...]]
        _skip_all: bool
        _assembly_count: int
        _keep_work_dir: bool
        _password_epoch: int

        def _checkpoint(self) -> None: ...

        def _stop_if_cancelled(self) -> None: ...

        def _pending(self, kind: Kind) -> list[WorkItem]: ...

        def _take_in(
            self,
            paths: Sequence[str],
            origin: Origin,
            parents: tuple[int, ...],
            depth: int,
            rel_base: str,
        ) -> None: ...

        def _bump(self, key: tuple[str, str]) -> None: ...

        def _unresolve(self, item: WorkItem, reason: str) -> None: ...

        def _container_dest(self, item: WorkItem) -> str: ...

        def _learn(self, password: str) -> None: ...

        def _sync_passwords(self) -> bool: ...

        def _discard_derived(self, item: WorkItem) -> None: ...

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
            state = self._sets.setdefault(primary.id, SetState())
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
        self, primary: WorkItem, state: SetState, password: Optional[str]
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

    def _probe_budget_left(self, primary: WorkItem, state: SetState) -> bool:
        if state.probes >= self.max_attempts:
            self._unresolve(primary, "too many combinations")
            return False
        state.probes += 1
        return True

    def _try_volumes(
        self,
        primary: WorkItem,
        volumes: list[WorkItem],
        state: SetState,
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
                files = list_files(dest) if extracted.ok else []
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
        self._extracted_sets.append(tuple(volumes))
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
        folders = {norm_path(os.path.dirname(v.path)) for v in volumes}
        if len(folders) != 1:
            return False
        folder = os.path.dirname(volumes[0].path)
        chosen = {norm_path(v.path) for v in volumes}
        key = volumes[0].volume.key if volumes[0].volume else None
        for name in os.listdir(folder):
            parsed = ma.parse_volume_name(name)
            if (
                parsed is not None
                and parsed.key == key
                and norm_path(os.path.join(folder, name)) not in chosen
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

    def _superseded(self, item: WorkItem) -> bool:
        """True for a volume that a set beside it extracted without.

        A set that extracted has a volume with this volume's number, and one
        of the set's volumes is from this volume's folder: `X.7z.002` beside
        `X.7z.001`, when the real volume 2 came out of another archive (some
        uploads put a file of that name there, and unpacking by hand would
        overwrite it). A volume in another folder is not judged: it may be
        what is left of another archive with the same name.
        """
        assert item.volume is not None
        folder = norm_path(os.path.dirname(item.path))
        for volumes in self._extracted_sets:
            same_number = any(
                used.volume is not None
                and used.volume.key == item.volume.key
                and used.volume.index == item.volume.index
                for used in volumes
            )
            if same_number and any(
                norm_path(os.path.dirname(used.path)) == folder for used in volumes
            ):
                return True
        return False

    def _keep_unused(self, item: WorkItem) -> None:
        """A volume nothing needed is no failure: a source stays where it is,
        a derived one goes to the output, and the run says which file."""
        item.state = State.KEPT if item.is_source else State.FINAL
        item.reason = UNUSED_VOLUME
        self.emit(Notice("info", "notice.unused_volume", {"name": item.name}))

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
            if isinstance(answer, SkipAll):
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
                if self._superseded(item):
                    self._keep_unused(item)
                else:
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
