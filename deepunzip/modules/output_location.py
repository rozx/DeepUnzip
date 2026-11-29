"""
The output folder chosen for an input root, and the one check it must pass.
为输入根目录选定的输出文件夹，以及它必须通过的检查。

Extracted files go to `<root>/unzipped/` unless a caller chooses another
folder for the root. `resolve_output_dirs` alone decides whether a chosen
folder can be used: the command line and every other caller of
`main.extract_files` go through it. It compares folders by where they are on
disk, never by spelling, and it creates nothing; the work pool creates the
folder when the first file arrives.
See openspec/changes/archive/2026-11-29-add-output-location/design.md.
"""

import os
import sys
from typing import Mapping, Optional, Sequence

from deepunzip.modules.const import WORK_DIR_PREFIX

# Refusal codes. They are the `code` of the JSON `error` event.
MULTIPLE_ROOTS = "output_multiple_roots"
IS_ROOT = "output_is_root"
CONTAINS_ROOT = "output_contains_root"
IN_OTHER_ROOT = "output_in_other_root"
CONTAINS_INPUT = "output_contains_input"
IN_WORK_DIR = "output_in_work_dir"
SHARED = "output_shared"
CONFLICT = "output_conflict"
NOT_WRITABLE = "output_not_writable"


class OutputRefused(Exception):
    """A chosen output folder cannot be used.

    `code` is machine-readable. `folder` is the refused folder, `root` the
    input root it was chosen for, and `other` what it collides with (another
    root, an input path or a second folder), when there is one. The text for
    people is the message-catalog entry `error.<code>` with `params`.
    """

    def __init__(self, code: str, folder: str, root: str = "", other: str = "") -> None:
        super().__init__(f"{code}: {folder}")
        self.code = code
        self.folder = folder
        self.root = root
        self.other = other

    @property
    def params(self) -> dict[str, str]:
        return {"folder": self.folder, "root": self.root, "other": self.other}


def _same_place(first: str, second: str) -> bool:
    """True if both paths name one place on disk, whatever spelling, letter
    case or symbolic link was used."""
    exists = os.path.exists(first), os.path.exists(second)
    if all(exists):
        try:
            return os.path.samefile(first, second)
        except OSError:
            return False
    if any(exists):
        return False  # only one is there, so they cannot be one place

    # Neither exists: they are one place if they hang below one existing
    # folder by the same names, compared as that folder's file system
    # compares them.
    first_base, first_names = _existing_ancestor(first)
    second_base, second_names = _existing_ancestor(second)
    if len(first_names) != len(second_names):
        return False
    try:
        if not os.path.samefile(first_base, second_base):
            return False
    except OSError:
        return False
    if _ignores_case(first_base):
        return [n.casefold() for n in first_names] == [
            n.casefold() for n in second_names
        ]
    return first_names == second_names


def place_key(path: str, cache: Optional[dict[str, bool]] = None) -> tuple:
    """A key that is equal for two paths exactly when `_same_place` says
    they are one place: the file's identity when it exists, else the nearest
    existing folder's identity and the names below it, folded when that
    folder's file system ignores letter case. One probe per path, so many
    paths can be matched in linear time; `cache` remembers the case rule of
    each folder already asked."""
    if os.path.exists(path):
        try:
            found = os.stat(path)
        except OSError:
            return ("unknown", os.path.abspath(path))
        return ("file", found.st_dev, found.st_ino)
    base, names = _existing_ancestor(path)
    try:
        found = os.stat(base)
    except OSError:
        return ("unknown", os.path.abspath(path))
    if cache is None:
        cache = {}
    if base not in cache:
        cache[base] = _ignores_case(base)
    if cache[base]:
        names = [name.casefold() for name in names]
    return ("below", found.st_dev, found.st_ino, tuple(names))


def _existing_ancestor(path: str) -> tuple[str, list[str]]:
    """The nearest existing folder of `path`, and the names below it."""
    current = os.path.realpath(path)
    names: list[str] = []
    while not os.path.exists(current):
        parent, name = os.path.split(current)
        if parent == current:
            break
        names.insert(0, name)
        current = parent
    return current, names


def _ignores_case(folder: str) -> bool:
    """True if the file system of the existing `folder` ignores letter case.

    It is asked, not assumed: the first name on the way up that has letters
    is looked up in the other case. Without such a name the platform's usual
    file system decides (Windows and macOS ignore case).
    """
    current = os.path.realpath(folder)
    while True:
        parent, name = os.path.split(current)
        if parent == current:
            return sys.platform in ("win32", "darwin")
        if name.swapcase() != name:
            other = os.path.join(parent, name.swapcase())
            try:
                return os.path.samefile(current, other)
            except OSError:
                return False
        current = parent


def inside_work_dir(path: str) -> bool:
    """True if a folder on the way to `path`, as resolved on disk, is named
    like a work directory: a run on that folder removes it as a leftover."""
    real = os.path.realpath(path)
    while True:
        parent, name = os.path.split(real)
        if parent == real:
            return False
        if name.casefold().startswith(WORK_DIR_PREFIX):
            return True
        real = parent


def _names_below(path: str, folder: str) -> Optional[list[str]]:
    """The names leading from `folder` down to `path`: empty when they are
    the same place, None when `path` is not inside `folder`."""
    current = os.path.realpath(path)
    names: list[str] = []
    while not _same_place(current, folder):
        parent, name = os.path.split(current)
        if parent == current:
            return None
        names.insert(0, name)
        current = parent
    return names


def place_within(path: str, folder: str) -> bool:
    """True if `path` is `folder` or inside it, compared by place on disk
    (links, junctions and the file system's letter case taken into account),
    never by spelling."""
    return _names_below(path, folder) is not None


def _can_be_written(folder: str) -> bool:
    """True if the nearest existing ancestor is a directory that can be
    written. Nothing is created to find out."""
    current = folder
    while not os.path.exists(current):
        parent = os.path.dirname(current)
        if parent == current:
            return False
        current = parent
    return os.path.isdir(current) and os.access(current, os.W_OK | os.X_OK)


def _check(
    root: str,
    folder: str,
    roots: Sequence[tuple[str, Sequence[str]]],
    taken: Mapping[str, str],
) -> str:
    """Return the folder to use for `root`, or raise OutputRefused."""
    if not folder.strip():
        raise OutputRefused(NOT_WRITABLE, folder, root)
    absolute = os.path.abspath(folder)
    below_root = _names_below(absolute, root)
    if below_root == []:
        raise OutputRefused(IS_ROOT, absolute, root)
    if _names_below(root, absolute) is not None:
        raise OutputRefused(CONTAINS_ROOT, absolute, root)
    for other, _paths in roots:
        if other != root and _names_below(absolute, other) is not None:
            raise OutputRefused(IN_OTHER_ROOT, absolute, root, other)
    for _root, paths in roots:
        for path in paths:
            if _names_below(path, absolute) is not None:
                raise OutputRefused(
                    CONTAINS_INPUT, absolute, root, os.path.abspath(path)
                )
    # Below the root it may be named like the root's own work directory;
    # anywhere on its resolved path, even above the root, it may be the
    # work directory of another folder.
    in_work_dir = (
        below_root is not None
        and any(name.casefold().startswith(WORK_DIR_PREFIX) for name in below_root)
    ) or inside_work_dir(absolute)
    if in_work_dir:
        # It would be removed as the leftover of an interrupted run.
        raise OutputRefused(IN_WORK_DIR, absolute, root)
    for other, other_folder in taken.items():
        if _same_place(absolute, other_folder):
            raise OutputRefused(SHARED, absolute, root, other)
    if not _can_be_written(absolute):
        raise OutputRefused(NOT_WRITABLE, absolute, root)
    # A folder inside the root is spelled below the root, whatever link or
    # letter case named it, so the scan and the output can tell it is inside.
    return os.path.join(root, *below_root) if below_root else absolute


def resolve_output_dirs(
    roots: Sequence[tuple[str, Sequence[str]]],
    output_dirs: Mapping[str, str],
) -> dict[str, str]:
    """Check the output folders chosen for the input roots of one run.

    `roots` is the result of `work_pool.group_input_roots`. `output_dirs`
    maps an input path, as given, to the folder chosen for the root that path
    belongs to. Returns the folder of each root that has one, keyed by root;
    a root without one keeps the default. Raises OutputRefused for the first
    folder that cannot be used.
    """
    known = {path for _root, paths in roots for path in paths}
    for path in output_dirs:
        if path not in known:
            raise ValueError(f"output folder given for a path that is no input: {path}")

    chosen: dict[str, str] = {}
    for root, paths in roots:
        folders = [output_dirs[path] for path in paths if path in output_dirs]
        if not folders:
            continue
        for other in folders[1:]:
            if not _same_place(folders[0], other):
                raise OutputRefused(
                    CONFLICT,
                    os.path.abspath(folders[0]),
                    root,
                    os.path.abspath(other),
                )
        chosen[root] = folders[0]

    resolved: dict[str, str] = {}
    for root, folder in chosen.items():
        resolved[root] = _check(root, folder, roots, resolved)
    return resolved
