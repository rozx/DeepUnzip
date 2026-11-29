"""
The program folder: where the files a user owns and edits are kept.
程序文件夹：用户自己维护的文件（passwords.txt 等）所在的位置。

- a release package: the folder of the executable;
- a macOS app bundle: the folder that holds the bundle, never inside it;
- a source run: the repository root.

Never the working directory, and never the folder a packaged program unpacks
itself into. Tests replace `program_folder` with a temporary folder.

The installation folder is another thing: the folder that holds the program's
own files when it is delivered as a folder (a one-folder package, or the app
bundle itself). The input scan never enters it: see `file_utils.read_dir`.
"""

import sys
from pathlib import Path

# The folder a one-folder package keeps its libraries in, next to the
# executable (PyInstaller's name for it).
INTERNAL_FOLDER = "_internal"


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


def program_folder() -> Path:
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
    # The one-file console program: a single executable among the user's files.
    return None


def installation_folder() -> Path | None:
    """The folder of the running program's own files: the folder of a
    one-folder package, or the macOS app bundle. None for a source run and
    for the one-file console program."""
    return resolve_installation_folder(
        frozen=bool(getattr(sys, "frozen", False)),
        executable=sys.executable,
        platform=sys.platform,
    )
