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

    def folded(path: str) -> str:
        return os.path.normcase(os.path.realpath(path)).casefold()

    return folded(first) == folded(second)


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
    if below_root is not None and any(
        name.casefold().startswith(WORK_DIR_PREFIX) for name in below_root
    ):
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
