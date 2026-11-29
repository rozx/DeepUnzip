"""Version, native archive packaging, and checksum checks for GitHub releases."""

import argparse
import ast
import configparser
import hashlib
import json
import os
import re
import tarfile
import time
import tomllib
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TARGETS = {
    "windows-x64": (".exe", "7z/windows-x64", ".zip"),
    "macos-x64": ("", "7z/macos", ".tar.gz"),
    "macos-arm64": ("", "7z/macos", ".tar.gz"),
    "linux-x64": ("", "7z/linux-x64", ".tar.gz"),
    "linux-arm64": ("", "7z/linux-arm64", ".tar.gz"),
}
# The graphical program: the folder and executable of its one-folder build
# (`poetry run build --gui`), the app bundle that build makes on macOS, and
# the toolkit's notices in the repository and in the archive.
GUI_NAME = "deepunzip-gui"
APP_BUNDLE = "DeepUnzip.app"
TOOLKIT_NOTICES = "licenses/pyside6"


def read_version(root: Path = ROOT) -> str:
    """Require one stable version across the project's version declarations."""
    version = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))[
        "tool"
    ]["poetry"]["version"]
    if not re.fullmatch(r"(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)", version):
        raise ValueError("Releases require a stable X.Y.Z project version")
    module = ast.parse((root / "deepunzip/__init__.py").read_text(encoding="utf-8"))
    package_versions = [
        ast.literal_eval(node.value)
        for node in module.body
        if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == "__version__" for t in node.targets)
    ]
    config = configparser.ConfigParser()
    config.read(root / ".bumpversion.cfg", encoding="utf-8")
    if (
        package_versions != [version]
        or config["bumpversion"]["current_version"] != version
    ):
        raise ValueError("Project, package, and bumpversion versions must match")
    return str(version)


def verify_branch(ref: str, root: Path = ROOT) -> None:
    """Require a release branch whose version-like suffix matches the project.

    `release/2.0.0` and `release/v2.0.0` must name the project version; a
    suffix that is not a version (`release/rename`) is accepted.
    """
    if not ref.startswith("release/"):
        raise ValueError(f"Release branches must start with release/: {ref}")
    suffix = ref[len("release/") :]
    suffix = suffix[1:] if suffix.startswith("v") else suffix
    version = read_version(root)
    if re.fullmatch(r"\d+\.\d+\.\d+", suffix) and suffix != version:
        raise ValueError(f"Branch {ref} does not match the project version {version}")


def read_release_notes(root: Path = ROOT) -> str:
    """Read the required release notes for the exact project version."""
    path = root / "docs" / "releaseNotes" / f"v{read_version(root)}.md"
    if not path.is_file():
        raise ValueError(f"Release notes not found: {path}")
    notes = path.read_text(encoding="utf-8")
    if not notes.strip():
        raise ValueError(f"Release notes are empty: {path}")
    return notes


def verify_engines(root: Path = ROOT) -> None:
    """Check the bundled official files against their recorded hashes."""
    manifest = json.loads((root / "7z/manifest.json").read_text(encoding="utf-8"))
    for package_info in manifest["packages"]:
        for name, digest in package_info["files"].items():
            if hashlib.sha256((root / "7z" / name).read_bytes()).hexdigest() != digest:
                raise ValueError(f"Bundled 7-Zip checksum mismatch: {name}")


def archive_name(version: str, target: str, gui: bool = False) -> str:
    """The file name of one release archive."""
    program = GUI_NAME if gui else "deepunzip"
    return f"{program}-v{version}-{target}{TARGETS[target][2]}"


def _notices(root: Path, engine_dir: str) -> dict[str, Path]:
    """The notices every archive carries, by their name in the archive."""
    return {
        "LICENSE": root / "LICENSE",
        "README.md": root / "README.md",
        "README.en.md": root / "README.en.md",
        "7-Zip-License.txt": root / engine_dir / "License.txt",
        "7-Zip-manifest.json": root / "7z/manifest.json",
    }


def _require_files(files: dict[str, Path]) -> None:
    for path in files.values():
        if not path.is_file():
            raise FileNotFoundError(path)


def _tree(top: Path) -> list[tuple[str, Path]]:
    """Every folder, file and link below `top`, by its path relative to it.

    A link is listed and never followed, also when it points to a folder. A
    link that leaves `top` is refused: unpacked on another machine it would
    point at nothing, or at something that is not part of the package.
    """
    entries = []
    for folder, folders, files in os.walk(top):
        for name in folders + files:
            path = Path(folder) / name
            relative = path.relative_to(top)
            if path.is_symlink():
                target = os.readlink(path)
                # Where the link leads, counted from `top`, without asking
                # the disk: the link is judged by what is written in it.
                leads_to = os.path.normpath(os.path.join(relative.parent, target))
                if os.path.isabs(target) or leads_to.split(os.sep)[0] == os.pardir:
                    raise ValueError(
                        f"Link points outside the package: {path} -> {target}"
                    )
            entries.append((relative.as_posix(), path))
    return sorted(entries)


def _graphical_entries(
    root: Path, target: str, suffix: str, engine_dir: str
) -> list[tuple[str, Path]]:
    """The content of a graphical archive, checked before anything is written.

    Windows and Linux: one folder `deepunzip-gui/` with the built folder's
    content and the notices. macOS: `DeepUnzip.app` and the notices beside it.
    """
    if target.startswith("macos"):
        built = root / "dist" / APP_BUNDLE
        executable = built / "Contents" / "MacOS" / GUI_NAME
        top, beside = APP_BUNDLE, ""
    else:
        built = root / "dist" / GUI_NAME
        executable = built / f"{GUI_NAME}{suffix}"
        top, beside = GUI_NAME, f"{GUI_NAME}/"
    if not executable.is_file():
        raise FileNotFoundError(executable)
    if beside and not (built / "_internal").is_dir():
        # A one-folder build keeps its libraries here, as separate files.
        raise FileNotFoundError(built / "_internal")
    notices = _notices(root, engine_dir)
    toolkit = root / TOOLKIT_NOTICES
    notices[f"{TOOLKIT_NOTICES}/NOTICE.txt"] = toolkit / "NOTICE.txt"
    _require_files(notices)
    texts = [(name, path) for name, path in _tree(toolkit) if path.is_file()]
    if len(texts) < 2:
        # The notice names the licence; its text has to come with it.
        raise FileNotFoundError(f"No licence text beside the notice in {toolkit}")
    for name, path in texts:
        notices[f"{TOOLKIT_NOTICES}/{name}"] = path
    entries = [(top, built)]
    entries += [(f"{top}/{name}", path) for name, path in _tree(built)]
    names = {name for name, _ in entries}
    for name, path in notices.items():
        if beside + name in names:
            raise ValueError(f"The build output already has {beside}{name}")
        entries.append((beside + name, path))
    return entries


def _write_archive(archive: Path, entries: list[tuple[str, Path]]) -> None:
    """Write files, folders and links; a link stays a link, a mode stays."""
    if archive.name.endswith(".zip"):
        with zipfile.ZipFile(archive, "w", zipfile.ZIP_DEFLATED) as zipped:
            for name, path in entries:
                if path.is_symlink():
                    # The Unix convention for a link in a ZIP file: the mode
                    # says it is one, the content is where it points.
                    status = os.lstat(path)
                    link = zipfile.ZipInfo(name, time.localtime(status.st_mtime)[:6])
                    link.create_system = 3
                    link.external_attr = (status.st_mode & 0xFFFF) << 16
                    zipped.writestr(link, os.readlink(path))
                else:
                    zipped.write(path, name)
    else:
        with tarfile.open(archive, "w:gz") as tar:
            for name, path in entries:
                tar.add(path, arcname=name, recursive=False)


def package(root: Path, target: str, output: Path, gui: bool = False) -> Path:
    """Archive a tested standalone program with its redistribution notices.

    The console archive holds the one executable and the notices. With `gui`
    it is the graphical program: a folder tree (an app bundle on macOS).
    """
    suffix, engine_dir, _ = TARGETS[target]
    version = read_version(root)
    if gui:
        entries = _graphical_entries(root, target, suffix, engine_dir)
    else:
        executable = f"deepunzip{suffix}"
        files = {executable: root / "dist" / executable, **_notices(root, engine_dir)}
        _require_files(files)
        entries = list(files.items())
    output.mkdir(parents=True, exist_ok=True)
    archive = output / archive_name(version, target, gui)
    _write_archive(archive, entries)
    digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    archive.with_name(archive.name + ".sha256").write_text(
        f"{digest}  {archive.name}\n", encoding="utf-8"
    )
    return archive


def verify_assets(directory: Path, version: str) -> Path:
    """Reject incomplete or mixed releases before producing the public index."""
    names = [
        archive_name(version, target, gui)
        for target in TARGETS
        for gui in (False, True)
    ]
    expected = set(names) | {name + ".sha256" for name in names}
    actual = {p.name for p in directory.iterdir()} - {"SHA256SUMS"}
    if actual != expected:
        raise ValueError(
            "Release must contain exactly ten archives (five console, five "
            "graphical) and their hashes"
        )
    lines = []
    for name in sorted(names):
        digest = hashlib.sha256((directory / name).read_bytes()).hexdigest()
        line = f"{digest}  {name}\n"
        if (directory / (name + ".sha256")).read_text(encoding="utf-8") != line:
            raise ValueError(f"Release checksum mismatch: {name}")
        lines.append(line)
    index = directory / "SHA256SUMS"
    index.write_text("".join(lines), encoding="utf-8")
    return index


def main() -> None:
    """Run release helpers without network access."""
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("version")
    commands.add_parser("verify-notes")
    commands.add_parser("verify-engines")
    branch = commands.add_parser("verify-branch")
    branch.add_argument("ref")
    pack = commands.add_parser("package")
    pack.add_argument("target", choices=TARGETS)
    pack.add_argument(
        "--gui",
        action="store_true",
        help="package the graphical program instead of the console program",
    )
    pack.add_argument("--output", type=Path, default=ROOT / "artifacts")
    verify = commands.add_parser("verify-assets")
    verify.add_argument("directory", type=Path)
    args = parser.parse_args()
    if args.command == "version":
        print(read_version())
    elif args.command == "verify-notes":
        read_release_notes()
    elif args.command == "verify-engines":
        verify_engines()
    elif args.command == "verify-branch":
        verify_branch(args.ref)
    elif args.command == "package":
        print(package(ROOT, args.target, args.output, gui=args.gui))
    else:
        print(verify_assets(args.directory, read_version()))


if __name__ == "__main__":
    main()
