"""Exercise source or frozen CLI with nested, encrypted and split archives.

For the graphical program it runs the program's own self-check instead:
`--gui-executable` on the built program, `--gui-package` on the program
unpacked from its release archive.
"""

import argparse
import io
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from pathlib import Path

from deepunzip import __version__
from deepunzip.modules.archive_utils import (
    ArchivePasswordError,
    readArchiveContentWith7z,
    resolve_seven_zip_path,
)
from scripts import release

# Seconds the graphical self-check may take before it counts as hung.
SELF_CHECK_TIMEOUT = 120


def smoke(executable: Path | None = None) -> None:
    """Verify native extraction and output bytes without touching user archives."""
    command = (
        [str(executable.resolve())]
        if executable
        else [sys.executable, "-m", "deepunzip"]
    )
    engine = resolve_seven_zip_path()
    with tempfile.TemporaryDirectory(prefix="deepunzip-smoke-") as temporary:
        root = Path(temporary)
        if executable:
            portable = root / "portable tool"
            portable.mkdir()
            copied = portable / executable.name
            shutil.copy2(executable, copied)
            command = [str(copied)]
            # The frozen CLI must find this from a different working directory.
            (portable / "passwords.txt").write_text("测试 password\n", encoding="utf-8")

        def run(arguments: list[str], cwd: Path = root) -> bytes:
            result = subprocess.run(
                arguments,
                cwd=cwd,
                stdin=subprocess.DEVNULL,
                capture_output=True,
                timeout=120,
                env={
                    **os.environ,
                    "PYTHONUTF8": "0" if sys.platform == "win32" else "1",
                    "PYTHONIOENCODING": "gbk" if sys.platform == "win32" else "utf-8",
                },
            )
            if result.returncode:
                raise RuntimeError(
                    f"Smoke command failed (exit {result.returncode}):\n"
                    + result.stdout.decode("utf-8", errors="replace")
                    + result.stderr.decode("utf-8", errors="replace")
                )
            return result.stdout

        run(command + ["--help"])
        run(command + ["--version"])
        source = root / "source"
        source.mkdir()
        payload = source / "中文 file.txt"
        payload.write_bytes(bytes(range(256)) * 1024)
        for case_name in (
            "nested",
            "encrypted",
            "multipart",
            "multipart-file",
            "multipart-cloaked-file",
        ):
            case = root / f"{case_name} archives"
            case.mkdir()
            if case_name == "nested":
                inner = io.BytesIO()
                with zipfile.ZipFile(inner, "w") as archive:
                    archive.writestr(payload.name, payload.read_bytes())
                with zipfile.ZipFile(case / "outer.zip", "w") as archive:
                    archive.writestr("inner.zip", inner.getvalue())
            elif case_name == "encrypted":
                protected = case / "protected.7z"
                run(
                    [
                        engine,
                        "a",
                        str(protected),
                        payload.name,
                        "-p测试 password",
                        "-mhe=on",
                    ],
                    source,
                )
                try:
                    readArchiveContentWith7z(str(protected), password="wrong")
                except ArchivePasswordError:
                    pass
                else:
                    raise AssertionError("Wrong password was accepted")
                if not executable:
                    (case / "passwords.txt").write_text(
                        "测试 password\n", encoding="utf-8"
                    )
            else:
                run(
                    [
                        engine,
                        "a",
                        str(case / "split.7z"),
                        payload.name,
                        "-mx=0",
                        "-v16k",
                    ],
                    source,
                )
                assert (case / "split.7z.002").is_file()
                if case_name == "multipart-cloaked-file":
                    for part in case.glob("split.7z.*"):
                        part.rename(part.with_name(part.name + "删除"))
            originals = [p for p in case.iterdir() if p.name != "passwords.txt"]
            target = case
            single_input = case_name in {"multipart-file", "multipart-cloaked-file"}
            if single_input:
                suffix = "删除" if case_name == "multipart-cloaked-file" else ""
                target = case / f"split.7z.001{suffix}"
                unrelated = case / "split.zip"
                with zipfile.ZipFile(unrelated, "w") as archive:
                    archive.writestr("unrelated.txt", b"keep me")
                unrelated_bytes = unrelated.read_bytes()
            output = run(command + ["--permanent-delete", str(target)])
            assert __version__ in output.decode("utf-8"), case_name
            outputs = [p for p in (case / "unzipped").rglob("*") if p.is_file()]
            assert any(
                p.read_bytes() == payload.read_bytes() for p in outputs
            ), case_name
            assert all(not p.exists() for p in originals), case_name
            if single_input:
                assert unrelated.read_bytes() == unrelated_bytes
                assert not list(case.glob("split.7z.*"))
                assert not (case / ".unzip-rename-history.tmp.json").exists()
        print(
            "Passed: help, version, nested ZIP, encrypted 7z, wrong password, "
            "split 7z (directory, single-file and cloaked input), "
            "redirected UTF-8 output"
        )


def _app_bundle(executable: Path) -> Path | None:
    """The app bundle of a macOS program (`X.app/Contents/MacOS/x`)."""
    macos_dir = executable.parent
    bundle = macos_dir.parent.parent
    if (
        macos_dir.name == "MacOS"
        and macos_dir.parent.name == "Contents"
        and bundle.suffix == ".app"
    ):
        return bundle
    return None


def _work_folder(prefix: str) -> "tempfile.TemporaryDirectory[str]":
    """A temporary folder for a copy of the graphical program. Windows can
    still hold a file of a program that has just ended; a folder that cannot
    be removed at once is not a failed check."""
    return tempfile.TemporaryDirectory(prefix=prefix, ignore_cleanup_errors=True)


def _run_self_check(program: Path, report: Path) -> None:
    """Run `program --self-check` and judge it by its exit code and report.

    The report file is the program's own word: a windowed Windows program
    may have no output streams at all, so they are only added to a failure
    message when they hold something.
    """
    # The program chooses the offscreen platform itself; a choice left in the
    # caller's environment must not make the check pass.
    environment = {k: v for k, v in os.environ.items() if k != "QT_QPA_PLATFORM"}
    try:
        result = subprocess.run(
            [str(program), "--self-check", "--self-check-report", str(report)],
            cwd=report.parent,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=SELF_CHECK_TIMEOUT,
            env=environment,
        )
    except subprocess.TimeoutExpired as error:
        raise RuntimeError(
            f"Graphical self-check did not finish in {SELF_CHECK_TIMEOUT} seconds"
        ) from error
    reason = None
    if report.is_file():
        reason = report.read_text(encoding="utf-8", errors="replace").strip()
    if result.returncode == 0 and reason == "ok":
        return
    if reason is None:
        said = "it wrote no report"
    elif result.returncode == 0:
        said = f'its report is not "ok": {reason!r}'
    else:
        said = reason
    streams = (result.stdout + result.stderr).decode("utf-8", errors="replace").strip()
    raise RuntimeError(
        f"Graphical self-check failed (exit {result.returncode}): {said}"
        + (f"\n{streams}" if streams else "")
    )


def gui_self_check(executable: Path) -> None:
    """Self-check the built graphical program, in a copy: of the app bundle
    on macOS, of the one file elsewhere.

    A copy, as for the console program: the built program is packaged next,
    and nothing a start might write may end up in the release archive. It
    also shows that the program runs from another place than `dist/`, by
    itself.
    """
    executable = executable.absolute()
    if not executable.is_file():
        raise FileNotFoundError(executable)
    bundle = _app_bundle(executable)
    with _work_folder("deepunzip-gui-check-") as temporary:
        place = Path(temporary) / "portable program"
        if bundle is not None:
            shutil.copytree(bundle, place / bundle.name, symlinks=True)
            copy = place / bundle.name / executable.relative_to(bundle)
        else:
            place.mkdir()
            copy = Path(shutil.copy2(executable, place / executable.name))
        _run_self_check(copy, Path(temporary) / "report.txt")
    print("Passed: graphical program self-check")


# The window plug-in a desktop of each system needs. The self-check runs on
# Qt's offscreen platform, which passes without it.
NATIVE_PLUGINS = {
    "windows": "qwindows.dll",
    "macos": "libqcocoa.dylib",
    "linux": "libqxcb.so",
}


def embedded_files(program: Path) -> list[str]:
    """The names of the files a one-file program unpacks at its start (the
    table of contents PyInstaller writes into the executable)."""
    from PyInstaller.archive.readers import CArchiveReader

    try:
        return list(CArchiveReader(str(program)).toc)
    except Exception as error:
        raise RuntimeError(f"Not a one-file program: {program}: {error}") from error


def _check_native_plugin(target: str, unpacked: Path, program: Path) -> None:
    """The app bundle holds the plug-in as a file; a one-file program holds
    it inside the executable."""
    name = NATIVE_PLUGINS[target.split("-")[0]]
    if target.startswith("macos"):
        held = [path.parent.name for path in unpacked.rglob(name)]
    else:
        held = [
            Path(entry).parent.name
            for entry in embedded_files(program)
            if Path(entry).name == name
        ]
    if "platforms" not in held:
        raise RuntimeError(f"The graphical package holds no platforms/{name}")


def gui_package_self_check(target: str, artifacts: Path) -> None:
    """Unpack the target's graphical release archive and self-check what came
    out of it: the file a user downloads, not the folder it was made from."""
    archive = artifacts / release.archive_name(release.read_version(), target, True)
    if not archive.is_file():
        raise FileNotFoundError(archive)
    programs = [
        f"{release.APP_BUNDLE}/Contents/MacOS/{release.GUI_NAME}",
        f"{release.GUI_NAME}.exe",
        release.GUI_NAME,
    ]
    with _work_folder("deepunzip-gui-package-") as temporary:
        unpacked = Path(temporary) / "unpacked package"
        if archive.name.endswith(".zip"):
            with zipfile.ZipFile(archive) as zipped:
                zipped.extractall(unpacked)
        else:
            with tarfile.open(archive) as tar:
                # Our own archive, unpacked as `tar` would: links and modes
                # as they are (the option exists from Python 3.11.4).
                tar.extractall(unpacked, filter="fully_trusted")
        found = [unpacked / name for name in programs if (unpacked / name).is_file()]
        if not found:
            raise RuntimeError(
                f"{archive.name} holds no graphical program: " + ", ".join(programs)
            )
        _check_native_plugin(target, unpacked, found[0])
        _run_self_check(found[0], Path(temporary) / "report.txt")
    print(f"Passed: self-check of the program unpacked from {archive.name}")


def main() -> None:
    """Run against the source CLI, the standalone executable, or the
    graphical program (its self-check only: no window is opened)."""
    parser = argparse.ArgumentParser(description=__doc__)
    checks = parser.add_mutually_exclusive_group()
    checks.add_argument("--executable", type=Path)
    checks.add_argument(
        "--gui-executable",
        type=Path,
        help="self-check the built graphical program (the executable itself; "
        "on macOS the one inside the app bundle)",
    )
    checks.add_argument(
        "--gui-package",
        choices=release.TARGETS,
        metavar="TARGET",
        help="unpack that target's graphical release archive and self-check it",
    )
    parser.add_argument(
        "--artifacts",
        type=Path,
        default=release.ROOT / "artifacts",
        help="where --gui-package looks for the archive",
    )
    arguments = parser.parse_args()
    if arguments.gui_executable:
        gui_self_check(arguments.gui_executable)
    elif arguments.gui_package:
        gui_package_self_check(arguments.gui_package, arguments.artifacts)
    else:
        smoke(arguments.executable)


if __name__ == "__main__":
    main()
