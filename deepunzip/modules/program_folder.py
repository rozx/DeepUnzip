"""
The program folder: where the files a user owns and edits are kept.
程序文件夹：用户自己维护的文件（passwords.txt 等）所在的位置。

- the console program from a release package: the folder of the executable;
- the console program from a source run: the repository root;
- the graphical program, packaged or from source: a folder of the user
  (`resolve_user_folder`), chosen by `use_user_folder()` at its start. A
  graphical program often sits where the user cannot write (/Applications,
  Program Files, a quarantined app's hidden copy).

Never the working directory, never the folder a packaged program unpacks
itself into, never inside an app bundle. Nothing here creates the folder: the
first save does. Tests replace `program_folder` with a temporary folder.

The installation folder is another thing: the folder that holds the program's
own files when it is delivered as a folder (a one-folder package, or the app
bundle itself). A one-file program has no such folder: its own files are the
executable and the folder it unpacks itself into at each start. The input
scan never takes any of them (`installation_paths`, `file_utils.read_dir`).
"""

import os
import posixpath
import sys
from pathlib import Path
from typing import Mapping, Optional

# The folder a one-folder package keeps its libraries in, next to the
# executable (PyInstaller's name for it).
INTERNAL_FOLDER = "_internal"
# The graphical program's folder in the user's folders (lower case on Linux).
USER_FOLDER_NAME = "DeepUnzip"


def _app_bundle(executable: Path) -> Path | None:
    """The `.app` bundle this executable is in (`X.app/Contents/MacOS/x`)."""
    macos_dir = executable.parent
    contents = macos_dir.parent
    bundle = contents.parent
    if (
        macos_dir.name == "MacOS"
        and contents.name == "Contents"
        and bundle.suffix == ".app"
    ):
        return bundle
    return None


def resolve_program_folder(
    frozen: bool, executable: str, module_file: str, platform: str
) -> Path:
    if not frozen:
        # <repo>/deepunzip/modules/program_folder.py
        return Path(module_file).resolve().parents[2]
    program = Path(executable).absolute()
    if platform == "darwin":
        bundle = _app_bundle(program)
        if bundle is not None:
            return bundle.parent
    return program.parent


def resolve_user_folder(
    platform: str, environment: Mapping[str, str], home: Path
) -> Path:
    """The graphical program's folder for the user's files: a folder of the
    user who runs it, never beside the program (openspec gui-user-folder)."""
    if platform == "darwin":
        return home / "Library" / "Application Support" / USER_FOLDER_NAME
    if platform == "win32":
        roaming = environment.get("APPDATA")
        base = Path(roaming) if roaming else home / "AppData" / "Roaming"
        return base / USER_FOLDER_NAME
    configuration = environment.get("XDG_CONFIG_HOME", "")
    # The variable counts only as an absolute path (XDG base directories),
    # read by POSIX rules whatever system evaluates this.
    absolute = posixpath.isabs(configuration)
    base = Path(configuration) if absolute else home / ".config"
    return base / USER_FOLDER_NAME.lower()


# Set by the graphical program at its start (`use_user_folder`).
_per_user = False


def use_user_folder() -> None:
    """From now on, `program_folder()` is the user's folder. The graphical
    program calls this first; the console program never does. Nothing is
    created here: the first save creates the folder."""
    global _per_user
    _per_user = True


def program_folder() -> Path:
    if _per_user:
        return resolve_user_folder(sys.platform, os.environ, Path.home())
    return resolve_program_folder(
        frozen=bool(getattr(sys, "frozen", False)),
        executable=sys.executable,
        module_file=__file__,
        platform=sys.platform,
    )


def resolve_installation_folder(
    frozen: bool, executable: str, platform: str
) -> Path | None:
    if not frozen:
        return None
    program = Path(executable).absolute()
    if platform == "darwin":
        bundle = _app_bundle(program)
        if bundle is not None:
            return bundle
    if (program.parent / INTERNAL_FOLDER).is_dir():
        return program.parent
    # A one-file program: a single executable among the user's files.
    return None


def installation_folder() -> Path | None:
    """The folder of the running program's own files: the folder of a
    one-folder package, or the macOS app bundle. None for a source run and
    for a one-file program (see `installation_paths`)."""
    return resolve_installation_folder(
        frozen=bool(getattr(sys, "frozen", False)),
        executable=sys.executable,
        platform=sys.platform,
    )


def resolve_installation_paths(
    frozen: bool, executable: str, platform: str, unpacked: Optional[str]
) -> tuple[Path, ...]:
    """The program's own places on disk. A one-folder package or an app
    bundle: that folder. A one-file program: its executable, and `unpacked`,
    the folder it unpacked itself into (PyInstaller's `sys._MEIPASS`)."""
    if not frozen:
        return ()
    folder = resolve_installation_folder(frozen, executable, platform)
    if folder is not None:
        return (folder,)
    program = (Path(executable).absolute(),)
    return program + ((Path(unpacked),) if unpacked else ())


def installation_paths() -> tuple[Path, ...]:
    """The running program's own places on disk, which the input scan skips:
    `installation_folder()` when there is one, else for a one-file program
    its executable and the folder it unpacked itself into. Empty for a
    source run."""
    folder = installation_folder()
    if folder is not None:
        return (folder,)
    return resolve_installation_paths(
        frozen=bool(getattr(sys, "frozen", False)),
        executable=sys.executable,
        platform=sys.platform,
        unpacked=getattr(sys, "_MEIPASS", None),
    )
