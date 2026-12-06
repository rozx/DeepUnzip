"""
Input roots and run work directories: which roots a run has, which work
directories are leftovers, and which belong to a run that is still going.
输入根目录与运行工作目录：遗留目录与仍在运行的目录。

Split out of `work_pool`, which re-exports the public names here.
"""

import contextlib
import json
import os
import socket
import sys
from typing import Optional, Sequence

from deepunzip.modules.const import OUTPUT_FOLDER, WORK_DIR_PREFIX
from deepunzip.modules.utils import write_text_atomic


def list_files(folder: str) -> list[str]:
    """Every file below `folder`, sorted."""
    found = []
    for current, _dirs, names in os.walk(folder):
        for name in names:
            found.append(os.path.join(current, name))
    return sorted(found)


def norm_path(path: str) -> str:
    return os.path.normcase(os.path.normpath(os.path.abspath(path)))


def group_input_roots(paths: Sequence[str]) -> list[tuple[str, list[str]]]:
    """Map CLI paths to input roots (a folder, or a file's folder).

    A root nested inside another root is merged into the outer one. Roots
    keep the order in which they first appear.
    """
    roots = []
    for path in paths:
        absolute = os.path.abspath(path)
        root = absolute if os.path.isdir(absolute) else os.path.dirname(absolute)
        roots.append((path, root))

    def outermost(root: str) -> str:
        best = root
        for _path, other in roots:
            other_n, best_n = norm_path(other), norm_path(best)
            if other_n != best_n and best_n.startswith(other_n.rstrip(os.sep) + os.sep):
                best = other
        return best

    grouped: dict[str, tuple[str, list[str]]] = {}
    for path, root in roots:
        outer = outermost(root)
        grouped.setdefault(norm_path(outer), (outer, []))[1].append(path)
    return list(grouped.values())


def leftover_work_dirs(root: str) -> list[str]:
    """Run work directories left in `root` by an interrupted run."""
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return []
    return [
        os.path.join(root, name)
        for name in names
        if name.startswith(WORK_DIR_PREFIX) and os.path.isdir(os.path.join(root, name))
    ]


# Written into each run's work directory: which process on which computer owns it.
OWNER_FILE = ".owner"


def mark_work_dir(work_dir: str, pid: Optional[int] = None) -> None:
    """Record that this process (or `pid`) owns `work_dir`."""
    owner = {"pid": os.getpid() if pid is None else pid, "host": socket.gethostname()}
    path = os.path.join(work_dir, OWNER_FILE)
    with contextlib.suppress(OSError):
        # Own exclusive staging file; a link at either name is replaced,
        # never written through.
        write_text_atomic(path, json.dumps(owner), follow_link=False)


def work_dir_in_use(work_dir: str) -> bool:
    """True if the run that owns `work_dir` may still be running.

    A directory without an owner marker, or with a damaged one (an older
    version, or a run that died before marking it), is a leftover; a marker
    that exists but cannot be read counts as running. An owner on another
    computer cannot be checked, so it counts as running. This process never
    owns a leftover: its PID belonged to an earlier process.
    """
    try:
        with open(os.path.join(work_dir, OWNER_FILE), encoding="utf-8") as handle:
            owner = json.load(handle)
        pid, host = int(owner["pid"]), str(owner["host"])
    except FileNotFoundError:
        return False
    except OSError:
        # A marker that exists but cannot be read (another account's private
        # marker on a shared root): its run may be live, so keep its files.
        return True
    except (ValueError, TypeError, KeyError):
        return False
    if host != socket.gethostname():
        return True
    return pid != os.getpid() and _process_running(pid)


def live_work_dir_overlapping(root: str) -> Optional[str]:
    """A work directory of another running process whose run overlaps a run
    on `root`, or None.

    That is one anywhere in what a scan of `root` takes in (below `root`,
    skipping the output folders and work directories as `read_dir` does,
    following no links): that run is working on part of this input. And
    one directly in an ancestor of `root`: a run there scans `root` too.
    The search stops at the first one found.
    """
    for folder, dirs, _files in os.walk(root):
        keep = []
        for name in dirs:
            path = os.path.join(folder, name)
            if name.startswith(WORK_DIR_PREFIX):
                if work_dir_in_use(path):
                    return path
            elif name != OUTPUT_FOLDER:
                keep.append(name)
        dirs[:] = keep
    current = os.path.abspath(root)
    while True:
        parent = os.path.dirname(current)
        if parent == current:
            return None
        for leftover in leftover_work_dirs(parent):
            if work_dir_in_use(leftover):
                return leftover
        current = parent


def _process_running(pid: int) -> bool:
    if pid <= 0:
        return False
    if sys.platform == "win32":
        # os.kill(pid, 0) would terminate the process on Windows.
        import ctypes
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
        kernel32.OpenProcess.restype = wintypes.HANDLE
        kernel32.GetExitCodeProcess.argtypes = (
            wintypes.HANDLE,
            ctypes.POINTER(wintypes.DWORD),
        )
        kernel32.GetExitCodeProcess.restype = wintypes.BOOL
        kernel32.CloseHandle.argtypes = (wintypes.HANDLE,)
        query_limited_information, still_active, access_denied = 0x1000, 259, 5
        handle = kernel32.OpenProcess(query_limited_information, False, pid)
        if not handle:
            return ctypes.get_last_error() == access_denied
        try:
            code = wintypes.DWORD()
            if not kernel32.GetExitCodeProcess(handle, ctypes.byref(code)):
                return True
            return code.value == still_active
        finally:
            kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except PermissionError:
        return True  # exists, owned by another user
    except OSError:
        return False
    return True
