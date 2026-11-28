"""
The program folder: where the files a user owns and edits are kept.
程序文件夹：用户自己维护的文件（passwords.txt 等）所在的位置。

- a release package: the folder of the executable;
- a macOS app bundle: the folder that holds the bundle, never inside it;
- a source run: the repository root.

Never the working directory, and never the folder a packaged program unpacks
itself into. Tests replace `program_folder` with a temporary folder.
"""

import sys
from pathlib import Path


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
