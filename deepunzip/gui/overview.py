"""
The overview of a waiting entry: what is in its folder and what will happen
when it runs. No toolkit.
等待中条目的概览：文件夹里有什么、开始后会做什么。不依赖图形工具包。

`look_into` reads the folder the way a run would scan it (`file_utils.read_dir`
skips the output folder, work directories and the program's own files) and
asks the uncloaking detector what it would do (`explain`, which renames
nothing). Nothing on disk is changed. It runs away from the interface thread
(`Background`); `Overviews` keeps one result per entry and its paths, and
builds what the page shows. See
openspec/changes/archive/2026-11-29-gui-waiting-overview.
"""

import os
from dataclasses import dataclass, replace
from typing import Callable, Optional, Sequence

from deepunzip.gui.controller import Controller
from deepunzip.gui.rule_editor import Background
from deepunzip.modules import file_utils
from deepunzip.modules.archive_extension_utils import detect_archive_info
from deepunzip.modules.i18n import t
from deepunzip.modules.multipart_assembly import parse_volume_name

# How many archives the overview lists, and how many files it looks at.
ROWS = 8
FILE_LIMIT = 20000
_UNITS = ("KB", "MB", "GB", "TB")


def format_size(size: int) -> str:
    """Bytes as a file manager shows them: 999 B, 1.5 KB, 4.3 GB."""
    if size < 1024:
        return f"{size} B"
    value = float(size)
    for unit in _UNITS:
        value /= 1024
        if value < 1024 or unit == _UNITS[-1]:
            return f"{value:.1f} {unit}"
    return f"{size} B"  # not reached


@dataclass(frozen=True)
class ArchiveRow:
    """One archive, or one multipart set, as it is named on disk."""

    name: str
    volumes: int
    disguised: bool
    size: int


@dataclass(frozen=True)
class FolderContents:
    """What a run would find. A multipart set counts as one archive."""

    archives: int = 0
    sets: int = 0
    disguised: int = 0
    others: int = 0
    archive_bytes: int = 0
    rows: tuple[ArchiveRow, ...] = ()
    # Archives not in `rows`.
    more: int = 0
    # More than `FILE_LIMIT` files: only the first ones were looked at.
    partial: bool = False
    error: str = ""


def look_into(
    paths: Sequence[str],
    output_dir: Optional[str],
    *,
    rows: int = ROWS,
    limit: int = FILE_LIMIT,
) -> FolderContents:
    """Count what a run of `paths` would find. Reads, never changes."""
    detector = file_utils.create_cloaked_detector()
    files = file_utils.read_dir(list(paths), output_dir=output_dir, detector=detector)
    files = sorted(path for path in files if os.path.isfile(path))
    partial = len(files) > limit
    files = files[:limit]

    singles: list[ArchiveRow] = []
    # (folder, base, family) -> the volumes: (index, on-disk name, size, disguised)
    sets: dict[tuple[str, str, str], list[tuple[int, str, int, bool]]] = {}
    ambiguous: dict[tuple[str, str, str], bool] = {}
    others = 0
    for path in files:
        name = os.path.basename(path)
        try:
            new_path = detector.explain(path).new_path
        except Exception:
            new_path = None
        seen_as = os.path.basename(new_path) if new_path else name
        try:
            size = os.path.getsize(path)
        except OSError:
            size = 0
        volume = parse_volume_name(seen_as)
        if volume is not None:
            key = (os.path.dirname(path), volume.base.lower(), volume.family)
            sets.setdefault(key, []).append(
                (volume.index, name, size, new_path is not None)
            )
            ambiguous[key] = ambiguous.get(key, True) and volume.ambiguous
        elif detect_archive_info(seen_as) is not None:
            singles.append(ArchiveRow(name, 1, new_path is not None, size))
        else:
            others += 1

    set_rows = []
    for key, volumes in sets.items():
        volumes.sort()
        if len(volumes) == 1 and ambiguous[key]:
            # A single .rar or .zip: an archive, not a set.
            _index, name, size, disguised = volumes[0]
            singles.append(ArchiveRow(name, 1, disguised, size))
            continue
        set_rows.append(
            ArchiveRow(
                volumes[0][1],
                len(volumes),
                any(volume[3] for volume in volumes),
                sum(volume[2] for volume in volumes),
            )
        )
    every = sorted([*set_rows, *singles], key=lambda row: (-row.size, row.name))
    return FolderContents(
        archives=len(every),
        sets=sum(1 for row in set_rows if row.volumes > 1),
        disguised=sum(1 for row in every if row.disguised),
        others=others,
        archive_bytes=sum(row.size for row in every),
        rows=tuple(every[:rows]),
        more=max(0, len(every) - rows),
        partial=partial,
    )


def _look_safely(paths: Sequence[str], output_dir: str) -> FolderContents:
    try:
        return look_into(paths, output_dir)
    except OSError as failed:
        reason = failed.strerror or str(failed)
        return FolderContents(error=t("gui.overview.unreadable", detail=reason))
    except Exception as failed:
        return FolderContents(error=t("gui.overview.unreadable", detail=failed))


@dataclass(frozen=True)
class OverviewRow:
    name: str
    # "3 volumes", "name looks disguised", or both.
    note: str
    size: str
    disguised: bool


@dataclass(frozen=True)
class OverviewView:
    """What the overview of a waiting entry shows."""

    # The folder is still being looked into.
    looking: bool
    summary: str = ""
    disguised: str = ""
    others: str = ""
    contents: tuple[OverviewRow, ...] = ()
    more: str = ""
    error: str = ""
    passwords: str = ""
    originals: str = ""


class Overviews:
    """The overviews of the waiting entries of one window. Interface thread
    only; the folder is looked into through `background`."""

    def __init__(self, controller: Controller, background: Background) -> None:
        self._controller = controller
        self._background = background
        self._results: dict[tuple[tuple[str, ...], str], FolderContents] = {}
        self._asked: set[tuple[tuple[str, ...], str]] = set()
        self._listeners: list[Callable[[], None]] = []

    def subscribe(self, listener: Callable[[], None]) -> None:
        """Call `listener` when a folder has been looked into."""
        self._listeners.append(listener)

    def view(self, entry_id: int) -> Optional[OverviewView]:
        """The overview of a waiting entry; None for any other."""
        entry = self._controller.entry(entry_id)
        if entry is None or not entry.is_waiting:
            return None
        key = (tuple(entry.paths), entry.output_dir)
        if key not in self._asked:
            self._asked.add(key)
            paths, output_dir = list(entry.paths), entry.output_dir
            self._background.run(
                lambda: _look_safely(paths, output_dir),
                lambda result: self._done(key, result),
            )
        contents = self._results.get(key)
        passwords, originals = self._plan(entry.root)
        if contents is None:
            return OverviewView(looking=True, passwords=passwords, originals=originals)
        return replace(
            self._contents(contents), passwords=passwords, originals=originals
        )

    def _done(self, key: tuple[tuple[str, ...], str], contents: FolderContents) -> None:
        self._results[key] = contents
        for listener in list(self._listeners):
            listener()

    @staticmethod
    def _contents(contents: FolderContents) -> OverviewView:
        if contents.error:
            return OverviewView(looking=False, error=contents.error)
        rows = tuple(
            OverviewRow(
                row.name,
                " · ".join(
                    note
                    for note in (
                        (
                            t("gui.overview.volumes", count=row.volumes)
                            if row.volumes > 1
                            else ""
                        ),
                        t("gui.overview.disguised") if row.disguised else "",
                    )
                    if note
                ),
                format_size(row.size),
                row.disguised,
            )
            for row in contents.rows
        )
        more = [t("gui.overview.more", count=contents.more)] if contents.more else []
        if contents.partial:
            more.append(t("gui.overview.partial", count=FILE_LIMIT))
        return OverviewView(
            looking=False,
            summary=(
                t(
                    "gui.overview.summary",
                    archives=contents.archives,
                    sets=contents.sets,
                    size=format_size(contents.archive_bytes),
                )
                if contents.archives
                else t("gui.overview.no_archives")
            ),
            disguised=(
                t("gui.overview.disguised_count", count=contents.disguised)
                if contents.disguised
                else ""
            ),
            others=(
                t("gui.overview.others", count=contents.others)
                if contents.others
                else ""
            ),
            contents=rows,
            more=" ".join(more),
        )

    def _plan(self, root: str) -> tuple[str, str]:
        book = self._controller.books.for_root(root)
        shared = book.global_passwords()
        known = set(shared)  # a list would make this quadratic in the books
        own = [
            password for password in book.folder_passwords() if password not in known
        ]
        tried = len(dict.fromkeys([*shared, *own]))
        return (
            (
                t(
                    "gui.overview.passwords",
                    count=tried,
                    shared=len(dict.fromkeys(shared)),
                    own=len(dict.fromkeys(own)),
                )
                if tried
                else t("gui.overview.no_passwords")
            ),
            t(
                "gui.overview.recycle"
                if self._controller.recycle_bin_for_next_start()
                else "gui.overview.delete"
            ),
        )
