"""
Moving files to an output folder: a file is there under its final name only
when complete, never replaces a file already there, and an identical file
already there can be recognized.
移动文件到输出目录：只有完整的文件才以最终名称出现，绝不覆盖已有文件。

Split out of `work_pool`, which re-exports `move_file` and `PARTIAL_PREFIX`.
"""

import contextlib
import errno
import hashlib
import os
import re
import shutil
import sys
import uuid


def _md5(path: str, cache: dict[str, str]) -> str:
    if path not in cache:
        with open(path, "rb") as handle:
            digest = hashlib.file_digest(
                handle, lambda: hashlib.md5(usedforsecurity=False)
            )
        cache[path] = digest.hexdigest()
    return cache[path]


def same_content(path: str, existing: str, cache: dict[str, str]) -> bool:
    """True if `existing` is a file with the same size and MD5 as `path`.

    An empty file is never the same: it may be another run's placeholder of
    the name (`_publish` where hard links are not possible), not yet filled.
    A run tried again may therefore add a numbered copy of an empty file.
    """
    try:
        size = os.path.getsize(path)
        if size == 0:
            return False
        if not (os.path.isfile(existing) and os.path.getsize(existing) == size):
            return False
        return _md5(existing, cache) == _md5(path, cache)
    except OSError:
        return False


_NUMBERED_STEM = re.compile(r"(.+)_([1-9][0-9]*)")


class NumberedCopies:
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


# A file being copied to an output folder on another volume has this name
# prefix until it is complete.
PARTIAL_PREFIX = ".deepunzip-part-"
# How many numbered names a move tries when other writers keep taking them.
MAX_NAME_ATTEMPTS = 100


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
    # The empty placeholder reserves the name: FileExistsError if it is
    # taken; only this writer then replaces it.
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY | getattr(os, "O_NOFOLLOW", 0)
    os.close(os.open(destination, flags, 0o600))
    try:
        os.replace(source, destination)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(destination)
        raise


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
