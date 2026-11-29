"""
The queue of the graphical program: one entry per input root.
图形界面的队列：每个输入根目录一个条目。

An entry is an input root with the paths the user added for it: a folder, or
files of one folder. `work_pool.group_input_roots` decides which root a path
belongs to, exactly as it does for the command line. A path merges into an
entry only while that entry waits; nothing here reads a folder's contents,
renames or moves anything.

Used on the interface thread only. See
openspec/changes/archive/2026-11-29-add-gui-app/design.md
(D3, D4).
"""

import os
from typing import Optional, Sequence

from deepunzip.gui.view_model import AddResult, EntryState, QueueEntry
from deepunzip.modules import output_location, work_pool
from deepunzip.modules.const import OUTPUT_FOLDER


def _key(path: str) -> str:
    """One spelling per place, as the engine compares input roots."""
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def _within(path: str, folder: str) -> bool:
    path, folder = _key(path), _key(folder)
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def group_overlapping(
    paths: Sequence[str],
) -> list[tuple[str, list[str], list[str]]]:
    """Group paths into the queue's entries: `(root, listed, covered)`.

    Paths share an entry only when their contents overlap (a file or folder
    inside a queued folder: it would be extracted twice) or when they are
    files of one folder. A file next to a queued folder, or in its parent
    folder, gets an entry of its own: nothing of it is in the folder. The
    root is the outermost folder of the group, or the folder of its files.
    `covered` are the paths another path of the group holds; they are not
    listed. Groups keep the order in which they first appear.
    """
    items = []
    for path in paths:
        absolute = os.path.abspath(path)
        is_folder = os.path.isdir(absolute)
        items.append(
            (path, is_folder, absolute if is_folder else os.path.dirname(absolute))
        )
    leader = list(range(len(items)))

    def find(index: int) -> int:
        while leader[index] != index:
            leader[index] = leader[leader[index]]
            index = leader[index]
        return index

    for i, (first, first_folder, first_root) in enumerate(items):
        for j in range(i + 1, len(items)):
            second, second_folder, second_root = items[j]
            files_of_one_folder = (
                not first_folder
                and not second_folder
                and _key(first_root) == _key(second_root)
            )
            overlap = (first_folder and _within(second, first)) or (
                second_folder and _within(first, second)
            )
            if files_of_one_folder or overlap:
                leader[find(j)] = find(i)

    groups: dict[int, list[int]] = {}
    for index in range(len(items)):
        groups.setdefault(find(index), []).append(index)
    result = []
    for members in groups.values():
        folders = [items[index][0] for index in members if items[index][1]]
        listed: list[str] = []
        covered: list[str] = []
        for index in members:
            path = items[index][0]
            holder = next(
                (
                    folder
                    for folder in folders
                    if _key(folder) != _key(path) and _within(path, folder)
                ),
                None,
            )
            if holder is not None:
                covered.append(path)
            elif all(_key(path) != _key(other) for other in listed):
                listed.append(path)
        outer = next(
            (
                folder
                for folder in folders
                if not any(
                    _key(other) != _key(folder) and _within(folder, other)
                    for other in folders
                )
            ),
            None,
        )
        root = os.path.abspath(outer) if outer is not None else items[members[0]][2]
        result.append((root, listed, covered))
    return result


FolderIdentity = tuple[bool, str]


def folder_identity(path: str) -> Optional[FolderIdentity]:
    """Which folder `path` names: whether the path itself is a link (or a
    Windows junction), and the real place it leads to. None if it is not a
    folder now.

    A folder made again at the same place without a link is the folder the
    user chose; its file id may differ, so the inode is not part of this.
    """
    try:
        if not os.path.isdir(path):
            return None
        linked = os.path.islink(path) or os.path.isjunction(path)
        return (linked, os.path.normcase(os.path.realpath(path)))
    except OSError:
        return None


def missing_path(entry: QueueEntry) -> Optional[str]:
    """The first path of `entry` that is no longer what was added, or None.

    That is a path that does not exist, and also one whose kind changed (a
    folder that is now a file, or the reverse), or a folder replaced by
    another one or by a link: the engine would then work in another folder
    than the one that was added.
    """
    for path in entry.paths:
        if not os.path.exists(path):
            return path
        was_folder = entry.folders.get(path)
        if was_folder is not None and was_folder != os.path.isdir(path):
            return path
        identity = entry.identities.get(path)
        if identity is not None and identity != folder_identity(path):
            return path
        own_root = path if os.path.isdir(path) else os.path.dirname(path)
        if not _within(own_root, entry.root):
            return path
    root_identity = entry.identities.get(entry.root)
    if root_identity is not None and root_identity != folder_identity(entry.root):
        return entry.paths[0] if entry.paths else entry.root
    groups = work_pool.group_input_roots(entry.paths)
    if len(groups) != 1 or _key(groups[0][0]) != _key(entry.root):
        return entry.paths[0] if entry.paths else entry.root
    return None


def root_in_use(root: str) -> bool:
    """True if another running process works on part of what a run on
    `root` would scan: in `root`, in a folder below it, or on a folder
    that encloses it (`work_pool.live_work_dir_overlapping`)."""
    return work_pool.live_work_dir_overlapping(root) is not None


def refused_outputs(
    entries: Sequence[QueueEntry],
) -> dict[int, output_location.OutputRefused]:
    """Check the chosen output folders of `entries` together.

    The engine's validator decides (`output_location.resolve_output_dirs`),
    so one root's output cannot be another root or its output. Returns the
    refusal of each entry whose folder cannot be used, by entry id. A
    refused entry stays one of the roots the others are checked against,
    with its own folder left out: it is still an input, and an output
    inside it would be scanned or deleted by it.
    """
    refused: dict[int, output_location.OutputRefused] = {}
    dropped: set[int] = set()  # refused without a chosen folder to leave out
    while True:
        remaining = [entry for entry in entries if entry.id not in dropped]
        roots = [(entry.root, list(entry.paths)) for entry in remaining]
        # Chosen folders and the Settings page's defaults alike.
        chosen = {
            path: entry.given_output
            for entry in remaining
            if entry.given_output is not None and entry.id not in refused
            for path in entry.paths
        }
        try:
            output_location.resolve_output_dirs(roots, chosen)
            return _refuse_defaults_in_inputs(remaining, refused)
        except output_location.OutputRefused as refusal:
            culprit = next(
                (e for e in remaining if _key(e.root) == _key(refusal.root)),
                None,
            )
            if culprit is None:  # cannot happen: every root is an entry's
                return refused
            if culprit.id in refused or culprit.given_output is None:
                # Its own `<root>/unzipped` is refused: nothing to leave out.
                dropped.add(culprit.id)
            refused.setdefault(culprit.id, refusal)


def _refuse_defaults_in_inputs(
    entries: Sequence[QueueEntry],
    refused: dict[int, output_location.OutputRefused],
) -> dict[int, output_location.OutputRefused]:
    """Refuse an entry whose own `<root>/unzipped` is, or holds, another
    entry's input path. The validator above checks chosen folders only: a
    default is left to the engine, which sees one root at a time."""
    for entry in entries:
        if entry.given_output is not None or entry.id in refused:
            continue
        default = os.path.join(entry.root, OUTPUT_FOLDER)
        for other in entries:
            if other is entry:
                continue
            for path, listed_in in _scanned_places(other):
                # By place on disk: a link, a junction or another letter
                # case may name the same folder.
                if output_location.place_within(default, path):
                    code = output_location.IN_OTHER_ROOT
                elif output_location.place_within(path, default):
                    code = output_location.CONTAINS_INPUT
                elif listed_in is not None and output_location.place_within(
                    listed_in, default
                ):
                    # A queued file (possibly a link to elsewhere) listed in
                    # this output: its job looks there for sibling volumes.
                    code = output_location.IN_OTHER_ROOT
                else:
                    continue
                refused[entry.id] = output_location.OutputRefused(
                    code, default, root=entry.root, other=path
                )
                break
            if entry.id in refused:
                break
    return refused


def _scanned_places(entry: QueueEntry) -> list[tuple[str, Optional[str]]]:
    """Each path of an entry with, for a file, the folder it is listed in:
    sibling volumes are looked for directly in that folder even when the
    file itself is a link to somewhere else."""
    places: list[tuple[str, Optional[str]]] = []
    for path in entry.paths:
        is_folder = entry.folders.get(path, os.path.isdir(path))
        listed_in = None if is_folder else os.path.dirname(os.path.abspath(path))
        places.append((path, listed_in))
    return places


def default_output_name(root: str) -> str:
    """The name of a root's folder in the default output folder: the root's
    own name, or `output` for a root without one (a drive)."""
    return os.path.basename(os.path.normpath(root)) or "output"


class QueueModel:
    """The entries of the queue, in the order they are shown and run."""

    def __init__(self) -> None:
        self.entries: list[QueueEntry] = []
        self._next_id = 1
        # The Settings page's folder for extracted files; None: each root's
        # own `unzipped`.
        self.default_folder: Optional[str] = None

    # ---------- the default output folder ----------

    def set_default_folder(self, folder: Optional[str]) -> None:
        """Use `folder` (None: none) for the waiting entries."""
        self.default_folder = folder
        self._assign_defaults()

    def _assign_defaults(self) -> None:
        """Give each waiting entry without a chosen folder its folder in the
        default folder: `<folder>/<root name>`, numbered ` (2)`, ` (3)`...
        when the name is taken by an entry before it, or by one that has
        started (it keeps its folder). Other entries are not touched."""
        taken = {
            os.path.normcase(entry.default_output)
            for entry in self.entries
            if not entry.is_waiting and entry.default_output is not None
        }
        for entry in self.entries:
            if not entry.is_waiting:
                continue
            if self.default_folder is None or entry.chosen_output is not None:
                entry.default_output = None
                continue
            name = default_output_name(entry.root)
            candidate = os.path.join(self.default_folder, name)
            number = 2
            while os.path.normcase(candidate) in taken:
                candidate = os.path.join(self.default_folder, f"{name} ({number})")
                number += 1
            taken.add(os.path.normcase(candidate))
            entry.default_output = candidate

    # ---------- reading ----------

    def get(self, entry_id: int) -> Optional[QueueEntry]:
        return next((e for e in self.entries if e.id == entry_id), None)

    def waiting(self) -> list[QueueEntry]:
        return [entry for entry in self.entries if entry.is_waiting]

    # ---------- adding ----------

    def add(self, paths: Sequence[str]) -> AddResult:
        """Queue `paths`. Nothing on disk is read beyond "does it exist".

        A path merges into the waiting entry of its root, or of a root that
        now turns out to be inside its own; otherwise it gets a new waiting
        entry, placed after the last entry of the same root. Paths that do
        not exist are not queued. A waiting entry whose own paths changed on
        disk takes nothing in and is not touched (see `_regroup`).
        """
        existing, missing = [], []
        for path in paths:
            absolute = os.path.abspath(path)
            if os.path.exists(absolute):
                existing.append(absolute)
            else:
                missing.append(path)
        merged = self._regroup(existing)
        # The entries that hold the paths now, also by a folder around them.
        holders = tuple(
            entry.id
            for entry in self._groupable()
            if any(_within(path, held) for path in existing for held in entry.paths)
        )
        # Only what changed here can be newly held by a folder around it.
        notes = tuple(merged)
        return AddResult(holders, tuple(missing), merged=notes)

    def wait_again(self, entry_id: int) -> None:
        """Put an entry that was taken for a run, but not started, back.

        A waiting entry that was added for its root meanwhile merges into it.
        """
        entry = self.get(entry_id)
        if entry is None:
            return
        entry.state = EntryState.WAITING
        self.regroup()

    def regroup(self) -> None:
        """Merge waiting entries that have come to share a root: an entry
        that waits again, or one whose vanished folder is back."""
        self._regroup([])

    def _groupable(self) -> list[QueueEntry]:
        """The waiting entries whose paths are still what was added."""
        return [entry for entry in self.waiting() if missing_path(entry) is None]

    def _regroup(self, new_paths: Sequence[str]) -> list[tuple[str, str]]:
        """Group the paths of the waiting entries, plus `new_paths`, by root.

        Grouping looks at the disk as it is now, and a path that is gone
        counts as a file of its parent folder. So a waiting entry with a path
        that vanished, or changed its kind, is left out and keeps its root:
        it must not turn into an entry for the parent folder, nor pull other
        entries in. It fails at Start with its own reason.

        Returns `(path, root)` for each path that is now held by the queued
        folder `root` around it instead of being listed on its own.
        """
        merged: list[tuple[str, str]] = []
        owners: dict[str, list[QueueEntry]] = {}
        ordered: list[str] = []
        for entry in self._groupable():
            for path in entry.paths:
                holders = owners.setdefault(_key(path), [])
                if not holders:
                    ordered.append(path)
                if entry not in holders:
                    holders.append(entry)
        known = set(owners)
        for path in new_paths:
            if _key(path) not in known:
                known.add(_key(path))
                ordered.append(path)

        for root, group, covered in group_overlapping(ordered):
            merged.extend((path, root) for path in covered)
            members: list[QueueEntry] = []
            for path in [*group, *covered]:
                for holder in owners.get(_key(path), []):
                    if holder not in members:
                        members.append(holder)
            # Kinds as they were added; a new path's kind is the one seen now.
            folders = {
                path: next(
                    (
                        holder.folders[path]
                        for holder in owners.get(_key(path), [])
                        if path in holder.folders
                    ),
                    os.path.isdir(path),
                )
                for path in group
            }
            # Likewise which folder each folder path was.
            identities: dict[str, FolderIdentity] = {}
            for path in group:
                if not folders[path]:
                    continue
                known_identity = next(
                    (
                        holder.identities[path]
                        for holder in owners.get(_key(path), [])
                        if path in holder.identities
                    ),
                    None,
                )
                identity = known_identity or folder_identity(path)
                if identity is not None:
                    identities[path] = identity
            # And the folder the entry runs in, also for an entry of files
            # only: its folder could be swapped for a link to another one.
            if root not in identities:
                known_root = next(
                    (
                        holder.identities[root]
                        for holder in members
                        if root in holder.identities
                    ),
                    None,
                )
                root_identity = known_root or folder_identity(root)
                if root_identity is not None:
                    identities[root] = root_identity
            if not members:
                entry = QueueEntry(self._next_id, root, list(group))
                entry.folders = folders
                entry.identities = identities
                self._insert(entry)
                self._next_id += 1
                continue
            # The first entry takes the others in and keeps its own output.
            keeper = min(members, key=self.entries.index)
            for other in members:
                if other is not keeper:
                    self.entries.remove(other)
            keeper.root = root
            keeper.paths = list(group)
            keeper.folders = folders
            keeper.identities = identities
        self._assign_defaults()
        return merged

    def _insert(self, entry: QueueEntry) -> None:
        """Place a new entry after the last entry of its root, else last."""
        same_root = [
            index
            for index, other in enumerate(self.entries)
            if _key(other.root) == _key(entry.root)
        ]
        position = same_root[-1] + 1 if same_root else len(self.entries)
        self.entries.insert(position, entry)

    # ---------- removing ----------

    def remove(self, entry_id: int) -> bool:
        """Remove an entry that is not running and not waiting for an
        answer. Nothing on disk is touched."""
        entry = self.get(entry_id)
        if entry is None or not entry.removable:
            return False
        self.entries.remove(entry)
        self._assign_defaults()
        return True

    def clear(self) -> int:
        """Remove every entry that can be removed; returns how many."""
        before = len(self.entries)
        self.entries = [entry for entry in self.entries if not entry.removable]
        self._assign_defaults()
        return before - len(self.entries)

    # ---------- output folder ----------

    def choose_output(self, entry_id: int, folder: Optional[str]) -> None:
        """Set the output folder of a waiting entry; None: the default.

        The folder is checked with the engine's rules against every other
        waiting entry and its folder. Raises `OutputRefused` and changes
        nothing when it cannot be used.
        """
        entry = self.get(entry_id)
        if entry is None or not entry.is_waiting:
            raise ValueError("the output folder is chosen while an entry waits")
        if folder is None:
            entry.chosen_output = None
            self._assign_defaults()
            return
        previous, entry.chosen_output = entry.chosen_output, folder
        # Last in the check, so a clash with another entry's folder is
        # reported for this one. What another entry got wrong is its own.
        others = [other for other in self._groupable() if other is not entry]
        refusal = refused_outputs([*others, entry]).get(entry.id)
        if refusal is not None:
            entry.chosen_output = previous
            raise refusal
        self._assign_defaults()
