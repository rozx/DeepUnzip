import contextlib
import os
import re
import stat
import sys
import tempfile
import time
import unicodedata
from difflib import SequenceMatcher
from typing import Optional


def sanitize_filename(filename: str, max_length: int = 100) -> str:
    """
    Sanitize a filename to be safe for Windows file systems.

    Args:
        filename (str): The original filename
        max_length (int): Maximum length for the filename (default: 100)

    Returns:
        str: Sanitized filename safe for Windows
    """
    if not filename:
        return "unnamed"

    # Normalize unicode characters
    filename = unicodedata.normalize("NFKD", filename)

    # Remove or replace invalid Windows filename characters
    # < > : " | ? * and control characters (0-31)
    invalid_chars = r'[<>:"|?*\x00-\x1f]'
    filename = re.sub(invalid_chars, "_", filename)

    # Replace additional problematic characters
    filename = filename.replace("/", "_").replace("\\", "_")

    # Remove leading/trailing spaces and dots (Windows doesn't like these)
    filename = filename.strip(" .")

    # Handle reserved Windows names
    reserved_names = {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        "COM1",
        "COM2",
        "COM3",
        "COM4",
        "COM5",
        "COM6",
        "COM7",
        "COM8",
        "COM9",
        "LPT1",
        "LPT2",
        "LPT3",
        "LPT4",
        "LPT5",
        "LPT6",
        "LPT7",
        "LPT8",
        "LPT9",
    }

    name_without_ext = os.path.splitext(filename)[0].upper()
    if name_without_ext in reserved_names:
        filename = f"_{filename}"

    # Truncate if too long, keeping extension if present
    if len(filename) > max_length:
        name, ext = os.path.splitext(filename)
        if ext:
            max_name_length = max_length - len(ext)
            filename = name[:max_name_length] + ext
        else:
            filename = filename[:max_length]

    # Ensure we don't end up with an empty string
    if not filename or filename == ".":
        filename = "unnamed"

    return filename


def sanitize_path(path: str, max_path_length: int = 200) -> str:
    """
    Sanitize a full path to be safe for Windows file systems.

    Args:
        path (str): The original path
        max_path_length (int): Maximum total path length (default: 200)

    Returns:
        str: Sanitized path safe for Windows
    """
    if not path:
        return ""

    # Split path into components
    drive, path_without_drive = os.path.splitdrive(path)
    path_parts = path_without_drive.split(os.sep)

    # Sanitize each path component
    sanitized_parts = []
    for part in path_parts:
        if part:  # Skip empty parts
            sanitized_part = sanitize_filename(
                part, max_length=80
            )  # Shorter for path components
            sanitized_parts.append(sanitized_part)

    # Reconstruct path
    sanitized_path = os.path.join(drive, *sanitized_parts) if sanitized_parts else drive

    # If path is still too long, truncate path components from the middle
    if len(sanitized_path) > max_path_length and len(sanitized_parts) > 1:
        # Calculate how much we need to reduce
        excess_length = len(sanitized_path) - max_path_length

        # Reduce each component proportionally, but keep at least 10 chars each
        for i in range(len(sanitized_parts)):
            if excess_length <= 0:
                break

            current_len = len(sanitized_parts[i])
            if current_len > 15:  # Only reduce if component is reasonably long
                reduction = min(excess_length, current_len - 10)
                name, ext = os.path.splitext(sanitized_parts[i])
                if ext:
                    new_name_len = len(name) - reduction
                    if new_name_len > 5:
                        sanitized_parts[i] = name[:new_name_len] + ext
                        excess_length -= reduction
                else:
                    new_len = current_len - reduction
                    if new_len > 5:
                        sanitized_parts[i] = sanitized_parts[i][:new_len]
                        excess_length -= reduction

        sanitized_path = os.path.join(drive, *sanitized_parts)

    return sanitized_path


def get_string_similarity(str1, str2):
    """
    Calculate similarity between two strings using SequenceMatcher.

    Args:
        str1 (str): First string to compare
        str2 (str): Second string to compare

    Returns:
        float: Similarity ratio between 0.0 (no similarity) and 1.0 (identical)
    """
    if not str1 and not str2:
        return 1.0
    if not str1 or not str2:
        return 0.0

    return SequenceMatcher(None, str1.lower(), str2.lower()).ratio()


def write_text_atomic(path: str, text: str, follow_link: bool = True) -> None:
    """Write `text` as UTF-8 through a temporary file that replaces `path`.

    A reader sees the old file or the new one, never half of it. On failure
    the temporary file is removed and the error is raised.

    Every save stages its own file, `.deepunzip-staging-<random>.tmp`
    beside `path` (one reserved name, whatever the target is called, so one
    ignore rule covers every leftover), created exclusively: another save
    in progress, or a link at any name, is never touched. The staging file
    is never broader than the file it replaces, from its creation: on POSIX
    its mode is owner-only, no more than the owner had (0600 for a new
    file); on Windows a new file is owner-only, while a replacement is
    created with a protected copy of every entry of the replaced file's
    access list (explicit and inherited), which may grant other users what
    that file did. The copy is frozen: later permission changes on the
    folder no longer reach the saved file, but nothing the folder grants is
    ever added to it. A save whose access list cannot be copied, or whose
    OWNER RIGHTS entries would apply to another owner, is refused.
    When `path` is
    a link, the file it points to is replaced and the link is kept; with
    `follow_link=False` the entry at `path` itself is replaced, so a link
    put there after the caller chose `path` is never followed. On Windows a
    replace refused because another program is reading the file is tried
    again for a short while.
    """
    if follow_link and os.path.islink(path):
        path = os.path.realpath(path)
    try:
        dest: Optional[os.stat_result] = (
            os.stat(path) if follow_link else os.lstat(path)
        )
    except OSError:
        dest = None
    if dest is not None and stat.S_ISLNK(dest.st_mode):
        dest = None  # a link's own mode says nothing: owner-only
    directory = os.path.dirname(path) or "."
    fd, tmp_path = _create_staging(directory, path if dest is not None else None)
    created = os.fstat(fd)
    handed_over = False  # once os.fdopen owns `fd`, it closes it
    try:
        _set_staging_mode(fd, dest)
        handed_over = True
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(text)
        _replace(tmp_path, path, retry_sharing=sys.platform == "win32")
    except OSError:
        if not handed_over:
            # Windows cannot remove a file that is still open.
            with contextlib.suppress(OSError):
                os.close(fd)
        _remove_if_same(tmp_path, created)
        raise


STAGING_PREFIX = ".deepunzip-staging-"
STAGING_SUFFIX = ".tmp"


def _create_staging(directory: str, source: Optional[str]) -> tuple[int, str]:
    """Create a new staging file in `directory`: `(fd, path)`, open for
    writing. `source` is the file it will replace (None for a new file).

    On Windows the file is created with its access list already in place,
    so no handle is ever opened under the folder's inherited one.
    """
    if sys.platform == "win32":
        return _create_staging_windows(directory, source)
    return tempfile.mkstemp(prefix=STAGING_PREFIX, suffix=STAGING_SUFFIX, dir=directory)


def _set_staging_mode(fd: int, dest: Optional[os.stat_result]) -> None:
    """Give a POSIX staging file its owner-only mode (Windows: its access
    list was set at creation; there the mode bits only mean read-only)."""
    if sys.platform != "win32" and hasattr(os, "fchmod"):
        os.fchmod(fd, _staging_mode(dest))


def _staging_mode(dest: Optional[os.stat_result]) -> int:
    """The mode a staging file gets: owner-only, never more than the owner
    had on the file it replaces.

    Group and other bits are not restored: on a file with an access list
    they stand for entries (a named user, through the group mask) that the
    new file would not carry, so restoring them could widen access.
    """
    if dest is None:
        return 0o600
    return stat.S_IMODE(dest.st_mode) & 0o700


_SHARING_RETRY_SECONDS = 2.0
_SHARING_ERRORS = (32, 33)  # ERROR_SHARING_VIOLATION, ERROR_LOCK_VIOLATION


def _replace(source: str, target: str, retry_sharing: bool) -> None:
    """`os.replace`, tried again for a short while when `retry_sharing` and
    the target is held open by a reader (Windows sharing violation)."""
    delay, waited = 0.02, 0.0
    while True:
        try:
            os.replace(source, target)
            return
        except PermissionError as error:
            # Only a sharing or lock violation passes; a lasting denial (an
            # access list, a read-only file) is reported at once.
            sharing = getattr(error, "winerror", None) in _SHARING_ERRORS
            if not (retry_sharing and sharing) or waited >= _SHARING_RETRY_SECONDS:
                raise
        time.sleep(delay)
        waited += delay
        delay = min(delay * 2, 0.25)


_SE_FILE_OBJECT = 1
_DACL_SECURITY_INFORMATION = 0x00000004
# A new file's access list: full access for its owner only, protected so the
# folder's inheritable entries are not added.
_OWNER_ONLY_SDDL = "D:P(A;;FA;;;OW)"
_GENERIC_WRITE = 0x40000000
_READ_CONTROL = 0x00020000
_OWNER_SECURITY_INFORMATION = 0x00000001
_CREATE_NEW = 1
_FILE_ATTRIBUTE_NORMAL = 0x80
_ERROR_FILE_EXISTS = 80
_ERROR_ALREADY_EXISTS = 183


def _create_staging_windows(directory: str, source: Optional[str]) -> tuple[int, str]:
    """Create the staging file under a free random name (`_create_windows`)."""
    for _ in range(100):
        name = os.path.join(
            directory, STAGING_PREFIX + os.urandom(6).hex() + STAGING_SUFFIX
        )
        try:
            return _create_windows(name, source), name
        except FileExistsError:
            continue
    raise FileExistsError("no free staging name in " + directory)


def create_private(path: str, source: Optional[str]) -> int:
    """Create `path` exclusively, open for writing, with access no broader
    than `source`'s (or owner-only when `source` is None): an fd.

    It is never created through a link or over an existing file
    (FileExistsError). On POSIX it is owner-only (0600); on Windows it gets
    `source`'s access list at creation (`_create_windows`), so nothing is
    ever written under the folder's inherited one.
    """
    if sys.platform == "win32":
        return _create_windows(path, source)
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
    return os.open(path, flags, 0o600)


def _create_windows(name: str, source: Optional[str]) -> int:
    """Create the file `name` exclusively with CreateFileW and a protected
    security descriptor already in place (`_creation_sddl`): a frozen copy
    of `source`'s entries, or an owner-only one. Raises FileExistsError if
    the name is taken, OSError on any other failure, leaving nothing behind.
    """
    if sys.platform != "win32":
        raise OSError("files are created this way on Windows only")
    import ctypes
    import msvcrt
    from ctypes import wintypes

    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    kernel32.CreateFileW.restype = wintypes.HANDLE
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel32.CloseHandle.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p

    class _SecurityAttributes(ctypes.Structure):
        _fields_ = [
            ("nLength", wintypes.DWORD),
            ("lpSecurityDescriptor", ctypes.c_void_p),
            ("bInheritHandle", wintypes.BOOL),
        ]

    invalid = ctypes.c_void_p(-1).value
    creation = _creation_sddl(source)
    descriptor = _security_descriptor(creation)
    try:
        attributes = _SecurityAttributes(
            ctypes.sizeof(_SecurityAttributes), descriptor, False
        )
        handle = kernel32.CreateFileW(
            name,
            _GENERIC_WRITE | _READ_CONTROL,
            0,
            ctypes.byref(attributes),
            _CREATE_NEW,
            _FILE_ATTRIBUTE_NORMAL,
            None,
        )
        if handle is None or handle == invalid:
            error = ctypes.get_last_error()
            if error in (_ERROR_FILE_EXISTS, _ERROR_ALREADY_EXISTS):
                raise FileExistsError(error, "the file exists", name)
            raise ctypes.WinError(error)
        try:
            if source is not None and _owner_rights_at_risk(
                creation, _path_owner(source), _handle_owner(handle)
            ):
                # OWNER RIGHTS entries stand for whoever owns the file: with
                # another owner they would grant or deny someone else.
                raise OSError("the replacement would have another owner")
            return int(msvcrt.open_osfhandle(handle, os.O_WRONLY | os.O_BINARY))
        except OSError:
            kernel32.CloseHandle(handle)
            with contextlib.suppress(OSError):
                os.remove(name)
            raise
    finally:
        kernel32.LocalFree(descriptor)


def _creation_sddl(source: Optional[str]) -> str:
    """The access list a new file is created with, as SDDL: owner-only for
    a new file; for a replacement every entry of `source`, explicit and
    inherited alike, as one protected list. The copy is frozen: permission
    changes made later on its folder do not reach the saved file, but
    nothing the folder grants now is ever added to it. Raises OSError for a
    list that cannot be copied entry by entry, so the save is refused."""
    if source is None:
        return _OWNER_ONLY_SDDL
    entries = _plain_entries(_path_sddl(source))
    if entries == ["NO_ACCESS_CONTROL"]:
        raise OSError("a file without an access list is not copied")
    return "D:P" + "".join("(" + entry + ")" for entry in entries)


def _owner_rights_at_risk(sddl: str, book_owner: str, new_owner: str) -> bool:
    """True if `sddl` has OWNER RIGHTS ("OW") entries and the replacement
    would be owned by someone else, which would change what they mean."""
    has_owner_rights = any(
        entry.split(";")[5] == "OW" for entry in _plain_entries(sddl)
    )
    return has_owner_rights and book_owner != new_owner


def _security_descriptor(sddl: str) -> int:
    """A self-relative security descriptor for `sddl` (LocalFree it).
    Windows only."""
    if sys.platform != "win32":
        raise OSError("security descriptors are built on Windows only")
    import ctypes
    from ctypes import wintypes

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    descriptor = ctypes.c_void_p()
    convert = advapi32.ConvertStringSecurityDescriptorToSecurityDescriptorW
    convert.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,
    ]
    convert.restype = wintypes.BOOL
    if not convert(sddl, 1, ctypes.byref(descriptor), None):
        raise ctypes.WinError(ctypes.get_last_error())
    if not descriptor.value:
        raise OSError("no security descriptor")
    return descriptor.value


def _without_auto_inherited(sddl: str) -> str:
    """An access list's SDDL without the "AI" (auto-inherited) control flag,
    which is bookkeeping for propagation and says nothing about access.
    Every other flag ("P", "AR", "NO_ACCESS_CONTROL") and entry is kept."""
    if not sddl.startswith("D:"):
        return sddl
    body = sddl[2:]
    cut = body.find("(")
    control, entries = (body, "") if cut < 0 else (body[:cut], body[cut:])
    if control == "NO_ACCESS_CONTROL":
        return sddl
    return "D:" + control.replace("AI", "") + entries


_ACE = re.compile(r"\(([^()]*)\)")


def _plain_entries(sddl: str) -> list[str]:
    """The entries of an access list's SDDL with their "ID" (inherited) flag
    removed. Raises OSError for a list it cannot read entry by entry."""
    body = _without_auto_inherited(sddl)[2:]
    if body == "NO_ACCESS_CONTROL":
        return ["NO_ACCESS_CONTROL"]
    cut = body.find("(")
    text = "" if cut < 0 else body[cut:]
    entries = _ACE.findall(text)
    if "".join("(" + entry + ")" for entry in entries) != text:
        raise OSError("an access list entry could not be compared")
    plain = []
    for entry in entries:
        fields = entry.split(";")
        if len(fields) != 6:
            raise OSError("an access list entry could not be compared")
        flags = fields[1]
        tokens = [flags[i : i + 2] for i in range(0, len(flags), 2)]
        fields[1] = "".join(token for token in tokens if token != "ID")
        plain.append(";".join(fields))
    return plain


def _sddl_of(
    descriptor: object, where: str, info: int = _DACL_SECURITY_INFORMATION
) -> str:
    """Format part of a security descriptor (`info`: its access list by
    default, or its owner) as SDDL (Windows only)."""
    if sys.platform != "win32":
        raise OSError("access lists are read on Windows only")
    import ctypes
    from ctypes import wintypes

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    convert = advapi32.ConvertSecurityDescriptorToStringSecurityDescriptorW
    convert.argtypes = [
        ctypes.c_void_p,
        wintypes.DWORD,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.LPWSTR),
        ctypes.c_void_p,
    ]
    convert.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    text = wintypes.LPWSTR()
    try:
        if not convert(descriptor, 1, info, ctypes.byref(text), None):
            raise OSError(ctypes.get_last_error(), "could not format", where)
        return str(text.value)
    finally:
        if text:
            kernel32.LocalFree(ctypes.cast(text, ctypes.c_void_p))


def _path_sddl(path: str, info: int = _DACL_SECURITY_INFORMATION) -> str:
    """The access list (or with `info`, the owner) of the file at `path` as
    SDDL (Windows only)."""
    if sys.platform != "win32":
        raise OSError("access lists are read on Windows only")
    import ctypes
    from ctypes import wintypes

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32.GetNamedSecurityInfoW.argtypes = [
        wintypes.LPCWSTR,
        ctypes.c_int,
        wintypes.DWORD,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi32.GetNamedSecurityInfoW.restype = wintypes.DWORD
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    owner = ctypes.c_void_p()
    dacl = ctypes.c_void_p()
    descriptor = ctypes.c_void_p()
    error = advapi32.GetNamedSecurityInfoW(
        path,
        _SE_FILE_OBJECT,
        info,
        ctypes.byref(owner),
        None,
        ctypes.byref(dacl),
        None,
        ctypes.byref(descriptor),
    )
    if error:
        raise OSError(error, "could not read the access list", path)
    try:
        return _sddl_of(descriptor.value, path, info)
    finally:
        kernel32.LocalFree(descriptor)


def _handle_sddl(handle: object, info: int = _DACL_SECURITY_INFORMATION) -> str:
    """The access list (or with `info`, the owner) of the open file `handle`
    as SDDL (Windows only)."""
    if sys.platform != "win32":
        raise OSError("access lists are read on Windows only")
    import ctypes
    from ctypes import wintypes

    advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    advapi32.GetSecurityInfo.argtypes = [
        wintypes.HANDLE,
        ctypes.c_int,
        wintypes.DWORD,
        ctypes.c_void_p,
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
        ctypes.c_void_p,
        ctypes.POINTER(ctypes.c_void_p),
    ]
    advapi32.GetSecurityInfo.restype = wintypes.DWORD
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    owner = ctypes.c_void_p()
    dacl = ctypes.c_void_p()
    descriptor = ctypes.c_void_p()
    error = advapi32.GetSecurityInfo(
        handle,
        _SE_FILE_OBJECT,
        info,
        ctypes.byref(owner),
        None,
        ctypes.byref(dacl),
        None,
        ctypes.byref(descriptor),
    )
    if error:
        raise OSError(error, "could not read the staging file's access list")
    try:
        return _sddl_of(descriptor.value, "staging file", info)
    finally:
        kernel32.LocalFree(descriptor)


def _path_owner(path: str) -> str:
    """The owner of the file at `path`, as SDDL ("O:..."); Windows only."""
    return _path_sddl(path, _OWNER_SECURITY_INFORMATION)


def _handle_owner(handle: object) -> str:
    """The owner of the open file `handle`, as SDDL; Windows only."""
    return _handle_sddl(handle, _OWNER_SECURITY_INFORMATION)


# The tests read access lists through this name.
_dacl_string = _path_sddl


def _remove_if_same(path: str, created: os.stat_result) -> None:
    """Remove `path` only if it is still the file this process created."""
    try:
        current = os.lstat(path)
        if (current.st_dev, current.st_ino) == (created.st_dev, created.st_ino):
            os.remove(path)
    except OSError:
        pass
