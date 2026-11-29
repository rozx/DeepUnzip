"""
The queue of the graphical program: one entry per input root.
图形界面的队列：每个输入根目录一个条目。

An entry is an input root with the paths the user added for it: a folder, or
files of one folder. `work_pool.group_input_roots` decides which root a path
belongs to, exactly as it does for the command line. A path merges into an
entry only while that entry waits; nothing here reads a folder's contents,
renames or moves anything.

Used on the interface thread only. See openspec/changes/add-gui-app/design.md
(D3, D4).
"""

import os
from typing import Optional, Sequence

from deepunzip.gui.view_model import AddResult, EntryState, QueueEntry
from deepunzip.modules import output_location, work_pool


def _key(path: str) -> str:
    """One spelling per place, as the engine compares input roots."""
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def _within(path: str, folder: str) -> bool:
    path, folder = _key(path), _key(folder)
    return path == folder or path.startswith(folder.rstrip(os.sep) + os.sep)


def missing_path(entry: QueueEntry) -> Optional[str]:
    """The first path of `entry` that is no longer what was added, or None.

    That is a path that does not exist, and also one whose kind changed (a
    folder that is now a file, or the reverse): the engine would then work
    in another folder than the entry's root.
    """
    for path in entry.paths:
        if not os.path.exists(path):
            return path
        own_root = path if os.path.isdir(path) else os.path.dirname(path)
        if not _within(own_root, entry.root):
            return path
    groups = work_pool.group_input_roots(entry.paths)
    if len(groups) != 1 or _key(groups[0][0]) != _key(entry.root):
        return entry.paths[0] if entry.paths else entry.root
    return None


def root_in_use(root: str) -> bool:
    """True if another running process has a work directory in `root`."""
    return any(
        work_pool.work_dir_in_use(folder)
        for folder in work_pool.leftover_work_dirs(root)
    )


def refused_outputs(
    entries: Sequence[QueueEntry],
) -> dict[int, output_location.OutputRefused]:
    """Check the chosen output folders of `entries` together.

    The engine's validator decides (`output_location.resolve_output_dirs`),
    so one root's output cannot be another root or its output. Returns the
    refusal of each entry whose folder cannot be used, by entry id; the
    other entries are then checked without it.
    """
    remaining = list(entries)
    refused: dict[int, output_location.OutputRefused] = {}
    while True:
        roots = [(entry.root, list(entry.paths)) for entry in remaining]
        # Chosen folders and the Settings page's defaults alike.
        chosen = {
            path: entry.given_output
            for entry in remaining
            if entry.given_output is not None
            for path in entry.paths
        }
        try:
            output_location.resolve_output_dirs(roots, chosen)
            return refused
        except output_location.OutputRefused as refusal:
            choosers = [e for e in remaining if e.given_output is not None]
            culprit = next(
                (e for e in choosers if e.root == refusal.root),
                choosers[0] if choosers else None,
            )
            if culprit is None:  # cannot happen: nothing chosen, nothing refused
                return refused
            refused[culprit.id] = refusal
            remaining.remove(culprit)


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
        self._regroup(existing)
        wanted = {_key(path) for path in existing}
        holders = tuple(
            entry.id
            for entry in self._groupable()
            if any(_key(path) in wanted for path in entry.paths)
        )
        return AddResult(holders, tuple(missing))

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

    def _regroup(self, new_paths: Sequence[str]) -> None:
        """Group the paths of the waiting entries, plus `new_paths`, by root.

        Grouping looks at the disk as it is now, and a path that is gone
        counts as a file of its parent folder. So a waiting entry with a path
        that vanished, or changed its kind, is left out and keeps its root:
        it must not turn into an entry for the parent folder, nor pull other
        entries in. It fails at Start with its own reason.
        """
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

        for root, group in work_pool.group_input_roots(ordered):
            members: list[QueueEntry] = []
            for path in group:
                for holder in owners.get(_key(path), []):
                    if holder not in members:
                        members.append(holder)
            if not members:
                self._insert(QueueEntry(self._next_id, root, list(group)))
                self._next_id += 1
                continue
            # The first entry takes the others in and keeps its own output.
            keeper = min(members, key=self.entries.index)
            for other in members:
                if other is not keeper:
                    self.entries.remove(other)
            keeper.root = root
            keeper.paths = list(group)
        self._assign_defaults()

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
