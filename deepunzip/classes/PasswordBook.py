"""
Password books.
密码本。

Two scopes, both files named `passwords.txt`:

- the global book, in the program folder, tried on every input root;
- a folder book, in an input root's folder, tried on that root only.

`BookFile` is one such file. `PasswordBooks` hands out exactly one `BookFile`
per path, so an editor and a running extraction work on the same object.
`PasswordBook` is the view of one input root: the global file plus the root's
folder file. Nothing here prints or emits; callers report what a save did.
"""

import io
import os
import re
import stat
import sys
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional, Union

from deepunzip.modules import program_folder, utils
from deepunzip.modules.const import LOCK_PREFIX
from deepunzip.modules.utils import write_text_atomic

if sys.platform == "win32":
    import msvcrt
else:
    import fcntl

# How long a save waits for another program's save of the same book.
LOCK_TIMEOUT = 10.0
_LOCK_POLL = 0.05

BOOK_FILENAME = "passwords.txt"
BACKUP_SUFFIX = ".bak"

_BOM = chr(0xFEFF)
# A password that really starts with # is written with a leading backslash
# (\#abc), like .gitignore; one backslash is added on save, removed on load.
_ESCAPED_HASH_RE = re.compile(r"^\\+#")
_NEEDS_ESCAPE_RE = re.compile(r"^\\*#")

# Tried in order. The Unicode ones are unambiguous; the code pages are a
# guess (GBK accepts most Big5 bytes), so a book read through one of them is
# backed up before it is rewritten as UTF-8.
_UNICODE_ENCODINGS = ("utf-8-sig", "utf-8")
_LEGACY_ENCODINGS = ("gbk", "gb2312", "big5")
_UTF16_ENCODINGS = ("utf-16", "utf-16-le", "utf-16-be")
_LOSSY = "lossy"


def _password_token(line: str) -> Optional[str]:
    """Return the password on a line, or None for blank/# comment lines."""
    token = line.strip().strip(_BOM)  # remove BOM if any and trim
    if not token or token.startswith("#"):
        return None
    if _ESCAPED_HASH_RE.match(token):
        return token[1:]
    return token


def _password_line(password: str) -> str:
    """Return the file line for a password, escaping a leading #."""
    if _NEEDS_ESCAPE_RE.match(password):
        return "\\" + password
    return password


# The largest book that is read: a bigger file is not a list of passwords,
# and reading it whole could exhaust memory. It loads as empty and a save
# refuses to rewrite it.
MAX_BOOK_BYTES = 8 * 1024 * 1024


def _regular_or_missing(path: str) -> bool:
    try:
        return stat.S_ISREG(os.stat(path).st_mode)
    except OSError:
        return True  # missing or unreadable: open() below handles it


def _read_lines(path: str, strict: bool = False) -> tuple[list[str], str]:
    """Read a book's lines and say how they were decoded ("" when unread).

    A missing file is an empty book. Any other failure to read is an empty
    book only when not `strict`; a save reads strictly, so a book it cannot
    read is never replaced by the passwords it added.
    """
    if not _regular_or_missing(path):
        # A named pipe or device would block open() or never end: no book,
        # and a save must not replace it with a regular file.
        if strict:
            raise OSError(f"not a regular file: {path}")
        return [], ""
    try:
        with open(path, "rb") as handle:
            data = handle.read(MAX_BOOK_BYTES + 1)
    except FileNotFoundError:
        return [], ""
    except OSError:
        if strict:
            raise
        return [], ""  # unreadable: nothing to load
    if len(data) > MAX_BOOK_BYTES:
        if strict:
            raise OSError(f"password book too large: {path}")
        return [], ""
    for encoding in (*_UNICODE_ENCODINGS, *_LEGACY_ENCODINGS, *_UTF16_ENCODINGS):
        try:
            text = data.decode(encoding, errors="strict")
        except UnicodeError:
            continue
        lines = _split_lines(text)
        if lines:
            return lines, encoding
        break
    # Best-effort fallback that ignores decode errors.
    lines = _split_lines(data.decode("utf-8", errors="ignore"))
    return lines, (_LOSSY if lines else "")


def _split_lines(text: str) -> list[str]:
    """Split like a file opened in text mode (universal newlines)."""
    return io.StringIO(text, newline=None).readlines()


def _passwords_in(lines: list[str]) -> list[str]:
    tokens = (_password_token(line) for line in lines)
    return list(dict.fromkeys(token for token in tokens if token is not None))


@dataclass(frozen=True)
class SaveReport:
    """What a save did: the file written and the backup it made, if any."""

    path: str
    backup: Optional[str] = None


class BookFile:
    """One `passwords.txt`: its passwords in file order, safe from two threads."""

    def __init__(self, path: Union[str, Path]) -> None:
        self.path = Path(path)
        self._lock = threading.RLock()
        self._saved: list[str] = []  # as on disk at the last load or save
        self._added: list[str] = []
        self._removed: set[str] = set()
        # Counts additions to the list; the work pool retries password-failed
        # sets when it changes.
        self.growth = 0
        self.reload()

    def reload(self) -> None:
        with self._lock:
            lines, _encoding = _read_lines(str(self.path))
            self._saved = _passwords_in(lines)
            self._added = []
            self._removed = set()

    def entries(self) -> list[str]:
        with self._lock:
            kept = [p for p in self._saved if p not in self._removed]
            return kept + self._added

    def add(self, password: str) -> bool:
        """Add a password; False when it is empty or already in the book."""
        with self._lock:
            if not password or password in self.entries():
                return False
            if password in self._removed:
                self._removed.discard(password)
            else:
                self._added.append(password)
            self.growth += 1
            return True

    def remove(self, password: str) -> None:
        with self._lock:
            if password in self._added:
                self._added.remove(password)
            elif password in self._saved and password not in self._removed:
                self._removed.add(password)
            else:
                raise ValueError(f"Password not found in {self.path}")

    def has_unsaved_changes(self) -> bool:
        with self._lock:
            return bool(self._added or self._removed)

    def save(
        self, keep: tuple[str, ...] = (), timeout: Optional[float] = None
    ) -> Optional[SaveReport]:
        """Merge the pending changes into the file; None when there are none.

        The file is read again, so lines someone added by hand survive: only
        passwords removed here are dropped, and passwords added here are
        appended. Comments, blank lines and order are kept. The file is
        replaced in one step; on failure nothing changes, here or on disk,
        and a file that exists but cannot be read is a failure.

        `keep` are passwords that must be in the file afterwards even if this
        object believes they are saved already: another program may have
        removed them meanwhile.

        `timeout` is how long to wait for another program's save of this
        book (default `LOCK_TIMEOUT`); then `BookBusyError` is raised.
        """
        with self._lock:
            if not self.has_unsaved_changes() and not keep:
                return None
            path = _save_target(str(self.path))
        # The wait for another program happens before this book's in-process
        # lock is taken again: reads and other saves here (the window's
        # editors, with their short timeout) are not held up behind it.
        with _BookLock(path, timeout=timeout):
            return self._save_locked(path, keep)

    def edit(
        self,
        add: Optional[str] = None,
        remove: Optional[str] = None,
        keep: tuple[str, ...] = (),
        timeout: Optional[float] = None,
    ) -> tuple[bool, Optional[SaveReport]]:
        """Add or remove one password and save, as one step under the lock.

        For an editor: nothing is staged in this shared book until the lock
        is held, so an edit that cannot get it (`BookBusyError`) is not
        written by another save of this book meanwhile, and one whose save
        fails is taken back. Returns whether the book changed, and the save
        report. Adding a password already there changes nothing (False);
        removing one that is not there raises ValueError.
        """
        with self._lock:
            path = _save_target(str(self.path))
        with _BookLock(path, timeout=timeout):
            with self._lock:
                added = add is not None and self.add(add)
                removed = None
                if not added and remove is not None:
                    self.remove(remove)  # ValueError when it is not there
                    removed = remove
                changed = added or removed is not None
                if not changed and not keep:
                    return False, None
                try:
                    report = self._save_locked(path, keep)
                except BaseException:
                    if added and add is not None:
                        self.remove(add)
                    if removed is not None:
                        self.add(removed)
                    raise
                return changed, report

    def _save_locked(self, path: str, keep: tuple[str, ...]) -> Optional[SaveReport]:
        """The read, merge and replace of `save`, under the book's lock."""
        with self._lock:
            lines, encoding = _read_lines(path, strict=True)
            on_disk = set(_passwords_in(lines))
            if not self.has_unsaved_changes() and set(keep) <= on_disk:
                return None
            removed = self._removed - set(keep)

            kept: list[str] = []
            for line in lines:
                token = _password_token(line)
                if token is not None and token in removed:
                    continue
                kept.append(line.rstrip("\r\n").lstrip(_BOM))
            present = set(_passwords_in(kept))
            kept.extend(
                _password_line(password)
                for password in dict.fromkeys([*self._added, *keep])
                if password not in present
            )

            # The first save creates the folder (the graphical program's
            # folder of the user's files does not exist before it).
            Path(path).parent.mkdir(parents=True, exist_ok=True)
            backup = self._back_up(path, encoding)
            # The approved target is replaced as an entry: a link put at its
            # name meanwhile is not followed.
            write_text_atomic(
                path, "".join(f"{line}\n" for line in kept), follow_link=False
            )

            before = set(self.entries())
            self._saved = _passwords_in(kept)
            self._added = []
            self._removed = set()
            if set(self._saved) - before:
                self.growth += 1  # lines someone added to the file meanwhile
            return SaveReport(path, backup)

    def _back_up(self, path: str, encoding: str) -> Optional[str]:
        """Keep the original bytes of a book that was decoded by guessing.

        The backup is created exclusively and owner-only from its creation
        (POSIX 0600, Windows an owner-only protected list): an earlier
        backup, or a link at its name, is never written. The book's own list
        is not copied: it would be read by path after the bytes were, so a
        book replaced in between could lend the backup broader access.
        """
        if encoding not in _LEGACY_ENCODINGS and encoding != _LOSSY:
            return None
        backup = path + BACKUP_SUFFIX
        with open(path, "rb") as source:
            data = source.read()
        try:
            fd = utils.create_private(backup, None)
        except FileExistsError:
            return None  # never overwrite an earlier backup
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(data)
        except OSError:
            try:
                os.remove(backup)
            except OSError:
                pass
            raise
        return backup


class PasswordBook:
    """The passwords of one input root: the global book, then its folder book."""

    def __init__(
        self,
        global_file: BookFile,
        folder_file: Optional[BookFile] = None,
        folder_unavailable: Optional[Path] = None,
    ) -> None:
        # Views come from `PasswordBooks.for_root`, which shares one object
        # per file; a second object for the same file would lose updates.
        self.global_file = global_file
        # None when the root has no book of its own: it is the program folder
        # (its book is the global one), or its book is unavailable.
        self.folder_file = folder_file
        # The root's `passwords.txt` when it links out of the root: no book of
        # this root, so a password for this folder alone is saved nowhere.
        self.folder_unavailable = folder_unavailable
        # Folder-only passwords that could not be saved: tried in this run.
        self._unsaved: list[str] = []
        self._reported = 0
        # Passwords the user chose to use for this run only: saved nowhere.
        self._run_only: list[str] = []

    @property
    def password_file(self) -> Path:
        """The global book's path."""
        return self.global_file.path

    @property
    def growth(self) -> int:
        folder = self.folder_file.growth if self.folder_file is not None else 0
        return (
            self.global_file.growth + folder + len(self._unsaved) + len(self._run_only)
        )

    def files(self) -> list[BookFile]:
        files = [self.global_file]
        if self.folder_file is not None:
            files.append(self.folder_file)
        return files

    # ---------- reading ----------

    def global_passwords(self) -> list[str]:
        return self.global_file.entries()

    def folder_passwords(self) -> list[str]:
        return self.folder_file.entries() if self.folder_file is not None else []

    def get_passwords(self) -> list[str]:
        """Global passwords, then folder passwords that are not also global,
        then folder-only passwords that could not be saved, then those used
        for this run only."""
        return list(
            dict.fromkeys(
                self.global_passwords()
                + self.folder_passwords()
                + self._unsaved
                + self._run_only
            )
        )

    def unsaved_folder_passwords(self) -> int:
        """How many folder-only passwords were kept in memory only since the
        last call (the folder book is unavailable); each is counted once."""
        count = len(self._unsaved) - self._reported
        self._reported = len(self._unsaved)
        return count

    # ---------- the global book ----------

    def add_password(self, password: str) -> None:
        self.global_file.add(password)

    def add_passwords(self, passwords: list[str]) -> None:
        for password in passwords:
            self.global_file.add(password)

    def remove_password(self, password: str) -> None:
        self.global_file.remove(password)

    def use_for_run(self, password: str) -> None:
        """Try `password` for the rest of this run without saving it to any
        book: the user's choice, so nothing is reported as not saved."""
        if password and password not in self._run_only:
            self._run_only.append(password)

    # ---------- the folder book ----------

    def add_folder_password(self, password: str) -> None:
        """Add to the folder book. In the program folder, whose book is the
        global one, that is the global book. When the folder book is
        unavailable (`folder_unavailable`) the password is never saved
        elsewhere: it is kept for this run only."""
        if self.folder_file is not None:
            self.folder_file.add(password)
        elif self.folder_unavailable is not None:
            if password not in self._unsaved:
                self._unsaved.append(password)
        else:
            self.global_file.add(password)

    def remove_folder_password(self, password: str) -> None:
        if self.folder_file is None:
            raise ValueError("This root has no folder book")
        self.folder_file.remove(password)

    def move_to_global(
        self, password: str, timeout: Optional[float] = None
    ) -> list[SaveReport]:
        """Move a folder password to the global book and save both.

        The global book is saved first, so a failure can leave the password
        in both books and never in neither. `timeout` is passed to each save.
        Each book is changed only while its lock is held (`BookFile.edit`),
        and a book whose save fails is taken back; the OSError raised names
        that book in `failed_file`.
        """
        if self.folder_file is None or password not in self.folder_file.entries():
            raise ValueError("Password not found in the folder book")
        folder = self.folder_file
        reports: list[Optional[SaveReport]] = []
        try:
            # Saved with `keep`: the file is read again, so a password another
            # program removed from it since it was loaded is written back
            # before the folder's copy goes.
            reports.append(
                self.global_file.edit(add=password, keep=(password,), timeout=timeout)[
                    1
                ]
            )
        except OSError as error:
            error.failed_file = self.global_file  # type: ignore[attr-defined]
            raise
        try:
            reports.append(folder.edit(remove=password, timeout=timeout)[1])
        except OSError as error:
            error.failed_file = folder  # type: ignore[attr-defined]
            raise
        return [report for report in reports if report is not None]

    # ---------- saving ----------

    def has_unsaved_changes(self) -> bool:
        return any(file.has_unsaved_changes() for file in self.files())

    def save_passwords(self) -> list[SaveReport]:
        """Save every file of this view that has pending changes."""
        reports = [file.save() for file in self.files()]
        return [report for report in reports if report is not None]


class BookBusyError(OSError):
    """Another program held the book's lock for longer than the wait."""


class _BookLock:
    """An exclusive lock on the file beside a book, held by one save.

    Separate programs (two windows, or the window and the console program)
    each read, merge and replace the book; without the lock one of them can
    replace the file with a merge that misses the other's password. The lock
    file is created beside the book and never removed: removing it would let
    a third save lock a new file while the second still holds the old one.
    A link at its name is refused, never followed.
    """

    def __init__(self, book_path: str, timeout: Optional[float] = None) -> None:
        folder, name = os.path.split(book_path)
        self.lock_path = os.path.join(folder or ".", LOCK_PREFIX + name)
        self.timeout = LOCK_TIMEOUT if timeout is None else timeout
        self._fd: Optional[int] = None

    def __enter__(self) -> "_BookLock":
        Path(self.lock_path).parent.mkdir(parents=True, exist_ok=True)
        flags = os.O_RDWR | os.O_CREAT | getattr(os, "O_NOFOLLOW", 0)
        if os.path.islink(self.lock_path):
            raise OSError(f"a link is at the lock name: {self.lock_path}")
        fd = os.open(self.lock_path, flags, 0o600)
        try:
            self._acquire(fd)
        except BaseException:
            os.close(fd)
            raise
        self._fd = fd
        return self

    def _acquire(self, fd: int) -> None:
        deadline = time.monotonic() + self.timeout
        while True:
            try:
                if sys.platform == "win32":
                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                return
            except OSError:
                if time.monotonic() >= deadline:
                    raise BookBusyError(
                        f"another program is saving this book: {self.lock_path}"
                    )
                time.sleep(_LOCK_POLL)

    def __exit__(self, *exc: object) -> None:
        fd, self._fd = self._fd, None
        if fd is None:
            return
        try:
            if sys.platform == "win32":
                os.lseek(fd, 0, os.SEEK_SET)
                msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(fd, fcntl.LOCK_UN)
        finally:
            os.close(fd)


def _save_target(path: str) -> str:
    """The file a save of the book at `path` writes.

    A book that is a link is written through to the file it points to, but
    only when that file is in the link's own folder: a link that came with an
    input folder must not let a save rewrite a file anywhere else.
    """
    if not os.path.islink(path):
        return path
    target = os.path.realpath(path)
    if not _same_folder(os.path.dirname(target), os.path.dirname(path) or "."):
        raise OSError(f"password book links outside its folder: {path}")
    return target


def _same_folder(first: Union[str, Path], second: Union[str, Path]) -> bool:
    try:
        return os.path.samefile(first, second)
    except OSError:
        return _path_key(first) == _path_key(second)


def _path_key(path: Union[str, Path]) -> str:
    return os.path.normcase(os.path.realpath(path))


class PasswordBooks:
    """All password books of one program: one object per file."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._files: dict[str, BookFile] = {}
        self.program_folder = program_folder.program_folder()
        self.global_file = self.file(self.program_folder / BOOK_FILENAME)

    def file(self, path: Union[str, Path]) -> BookFile:
        key = _path_key(path)
        with self._lock:
            if key not in self._files:
                self._files[key] = BookFile(path)
            return self._files[key]

    def for_root(self, root: Union[str, Path]) -> PasswordBook:
        """The view of an input root: its folder book is `<root>/passwords.txt`."""
        if _same_folder(root, self.program_folder):
            return PasswordBook(self.global_file, None)
        candidate = Path(root) / BOOK_FILENAME
        if os.path.islink(candidate) and not _same_folder(
            os.path.dirname(os.path.realpath(candidate)), root
        ):
            # A book that leads out of its folder is no book of this root:
            # the cache would hand it another folder's (or the global) object,
            # and its folder-only passwords would land there. Unlike the
            # program folder, nothing typed for it goes to the global book.
            return PasswordBook(self.global_file, None, folder_unavailable=candidate)
        folder_file = self.file(candidate)
        if folder_file is self.global_file:
            # The folder's book is a link to the global one: one book, global.
            return PasswordBook(self.global_file, None)
        return PasswordBook(self.global_file, folder_file)
