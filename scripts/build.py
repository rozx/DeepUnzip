#!/usr/bin/env python3
"""
Build script for the standalone programs of DeepUnzip.

- `poetry run build`: the console program, one file: `dist/deepunzip`
  (`dist\\deepunzip.exe` on Windows). It never contains the graphical toolkit.
- `poetry run build --gui`: the graphical program, windowed. On Windows and
  Linux one file, `dist/deepunzip-gui[.exe]`, that unpacks its libraries into
  a temporary folder at each start; on macOS `dist/DeepUnzip.app`, which keeps
  them as separate files in the bundle.

Everything a target needs is checked before anything is removed, and each
target removes only its own earlier output and its own PyInstaller work
folder, so one can be built after the other.
"""

import argparse
import importlib.util
import platform
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, NamedTuple, Optional, Sequence, Tuple

import deepunzip
from deepunzip.gui import file_associations
from deepunzip.modules.render import configure_redirected_output
from deepunzip.modules.seven_zip_runtime import (
    SevenZipNotFoundError,
    bundled_engine_path,
    validate_engine,
)

# The graphical toolkit. The console program must not contain it.
TOOLKIT_MODULES = ("PySide6", "shiboken6")

# One generated spec per target. PyInstaller's work folder is
# `build/<spec name>`, so the name also keeps the work folders apart.
CONSOLE_SPEC_NAME = "build_standalone_generated"
GUI_SPEC_NAME = "build_gui_generated"

CONSOLE_NAME = "deepunzip"
GUI_NAME = "deepunzip-gui"
APP_BUNDLE_NAME = "DeepUnzip.app"
BUNDLE_IDENTIFIER = file_associations.BUNDLE_IDENTIFIER

# Finder offers archive types and drops on the app icon only for declared
# document types. "Alternate" keeps installing the bundle from becoming the
# default program until the user asks for it in Settings or Finder.
BUNDLE_DOCUMENT_TYPES = file_associations.macos_document_types()
BUNDLE_IMPORTED_TYPES = file_associations.macos_imported_types()

Pairs = List[Tuple[str, str]]


class BuildInputNotFoundError(FileNotFoundError):
    """Something the build needs is missing."""


class BuiltInRulesNotFoundError(BuildInputNotFoundError):
    """`deepunzip/config/cloaked_file_rules.json` is missing."""


class NativeInputs(NamedTuple):
    """What both programs bundle: the host's engine, its licence and the
    built-in uncloaking rules."""

    binaries: Pairs
    engine_destination: str
    license_file: Path
    rules_file: Path


def toolkit_installed() -> bool:
    """True when the graphical toolkit can be imported by this interpreter."""
    return importlib.util.find_spec(TOOLKIT_MODULES[0]) is not None


def _native_inputs(project_root: Path) -> NativeInputs:
    """Find and check the files both programs bundle."""
    # Include only the native engine; PyInstaller preserves executable mode.
    engine = bundled_engine_path(project_root)
    validate_engine(engine, bundled=True)
    destination = engine.parent.relative_to(project_root).as_posix()
    binaries = [(str(engine), destination)]
    if platform.system() == "Windows":
        binaries.append((str(engine.with_suffix(".dll")), destination))
    license_file = engine.parent / "License.txt"
    if not license_file.is_file():
        raise SevenZipNotFoundError(f"7-Zip license not found at: {license_file}")

    # The built-in uncloaking rules. A package without them would restore no
    # disguised name, so a missing file fails the build. The user's own rules
    # file (in the program folder) is never bundled.
    rules_file = project_root / "deepunzip" / "config" / "cloaked_file_rules.json"
    if not rules_file.is_file():
        raise BuiltInRulesNotFoundError(
            f"Built-in uncloaking rules not found at: {rules_file}"
        )
    return NativeInputs(binaries, destination, license_file, rules_file)


def generate_spec_content(project_root: Path, scripts_dir: Path) -> str:
    """Generate the PyInstaller spec of the console program."""

    # Define paths
    main_script = scripts_dir / "standalone_main.py"

    native = _native_inputs(project_root)
    binaries = native.binaries
    data_files = [
        f"    ({str(native.license_file)!r}, {native.engine_destination!r}),",
        f'    (r"{native.rules_file}", "deepunzip/config"),',
    ]
    data_files_str = "\n".join(data_files)

    # Check for icon file
    icon_path = project_root / "icons" / "app_icon.ico"
    icon_line = (
        repr(str(icon_path))
        if platform.system() == "Windows" and icon_path.exists()
        else "None"
    )

    spec_content = f"""# -*- mode: python ; coding: utf-8 -*-
# This file is generated automatically by the build script

import os

# Project paths
project_root = r"{project_root}"
scripts_dir = r"{scripts_dir}"
main_script = r"{main_script}"

# Data files to include
datas = [
{data_files_str}
]

a = Analysis(
    [main_script],
    pathex=[project_root],
    binaries={binaries!r},
    datas=datas,
    hiddenimports=[
        'deepunzip',
        'deepunzip.main',
        'deepunzip.modules.archive_utils',
        'deepunzip.modules.file_utils',
        'deepunzip.modules.password_util',
        'deepunzip.modules.events',
        'deepunzip.modules.i18n',
        'deepunzip.modules.render',
        'deepunzip.modules.seven_zip_progress',
        'deepunzip.modules.work_pool',
        'deepunzip.modules.pool_types',
        'deepunzip.modules.pool_assembly',
        'deepunzip.modules.work_dirs',
        'deepunzip.modules.output_move',
        'deepunzip.modules.pool_engine',
        'deepunzip.modules.program_folder',
        'deepunzip.modules.const',
        'deepunzip.modules.utils',
        'deepunzip.modules.regex',
        'deepunzip.modules.archive_extension_utils',
        'deepunzip.modules.cloaked_file_detector',
        'deepunzip.classes.PasswordBook',
    ],
    hookspath=[],
    hooksconfig={{}},
    runtime_hooks=[],
    # The graphical toolkit stays out, also when it is installed.
    excludes={list(TOOLKIT_MODULES)!r},
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [('X utf8', None, 'OPTION')],  # Preserve Chinese output in redirected CI logs.
    name={CONSOLE_NAME!r},
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=True,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=True,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon={icon_line},
)
"""
    return spec_content


def _gui_datas(project_root: Path) -> Pairs:
    """Find and check the data only the graphical program bundles."""
    # The Settings page reads the 7-Zip version from the manifest.
    manifest = project_root / "7z" / "manifest.json"
    if not manifest.is_file():
        raise BuildInputNotFoundError(f"7-Zip manifest not found at: {manifest}")
    datas = [(str(manifest), "7z")]

    # The toolkit's notice and licence texts must travel with its libraries.
    notices_dir = project_root / "licenses" / "pyside6"
    notice = notices_dir / "NOTICE.txt"
    if not notice.is_file():
        raise BuildInputNotFoundError(f"Toolkit notice not found at: {notice}")
    notices = sorted(notices_dir.glob("*.txt"))
    if len(notices) < 2:
        raise BuildInputNotFoundError(
            f"Toolkit licence texts not found in: {notices_dir}"
        )
    datas.extend((str(path), "licenses/pyside6") for path in notices)

    # The window icon, where `gui.views.services.app_icon_path` looks for it.
    window_icon = project_root / "icons" / "app_icon.png"
    if window_icon.is_file():
        datas.append((str(window_icon), "icons"))
    return datas


def _icon(project_root: Path, name: str) -> Optional[str]:
    path = project_root / "icons" / name
    return str(path) if path.exists() else None


def generate_gui_spec_content(project_root: Path, scripts_dir: Path) -> str:
    """Generate the PyInstaller spec of the graphical program: windowed; one
    file on Windows and Linux, an app bundle around a folder on macOS."""
    system = platform.system()
    main_script = scripts_dir / "standalone_gui.py"

    native = _native_inputs(project_root)
    datas = [
        (str(native.license_file), native.engine_destination),
        (str(native.rules_file), "deepunzip/config"),
        *_gui_datas(project_root),
    ]
    exe_icon = _icon(project_root, "app_icon.ico") if system == "Windows" else None

    # UPX stays off for this target: it is known to damage Qt's libraries and
    # plug-ins.
    if system == "Darwin":
        # A folder, wrapped in the app bundle below: PyInstaller deprecates a
        # one-file program inside a bundle, and the bundle is one item anyway.
        inside, exclude = "", "exclude_binaries=True,"
        layout = "One folder: the libraries stay separate files beside the executable."
    else:
        inside, exclude = "a.binaries,\n    a.datas,", ""
        layout = "One file: the libraries and data are inside the executable."
    spec_content = f"""# -*- mode: python ; coding: utf-8 -*-
# This file is generated automatically by the build script

a = Analysis(
    [{str(main_script)!r}],
    pathex=[{str(project_root)!r}],
    binaries={native.binaries!r},
    datas={datas!r},
    hiddenimports=['deepunzip.gui.app'],
    hookspath=[],
    hooksconfig={{}},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

# {layout}
exe = EXE(
    pyz,
    a.scripts,
    {inside}
    [('X utf8', None, 'OPTION')],  # The same text decoding as the console program.
    {exclude}
    name={GUI_NAME!r},
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon={exe_icon!r},
)
"""
    if system == "Darwin":
        info_plist = {
            "CFBundleDocumentTypes": BUNDLE_DOCUMENT_TYPES,
            "UTImportedTypeDeclarations": BUNDLE_IMPORTED_TYPES,
        }
        spec_content += f"""
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name={GUI_NAME!r},
)

app = BUNDLE(
    coll,
    name={APP_BUNDLE_NAME!r},
    icon={_icon(project_root, "app_icon.icns")!r},
    bundle_identifier={BUNDLE_IDENTIFIER!r},
    version={deepunzip.__version__!r},
    info_plist={info_plist!r},
)
"""
    return spec_content


def _own_outputs(dist_dir: Path, gui: bool) -> List[Path]:
    """What a target may remove from `dist`: its own earlier output."""
    if gui:
        # The folder of an earlier one-folder build (or the Linux one-file
        # program, which has the same name), the Windows one-file program,
        # the app bundle.
        return [
            dist_dir / GUI_NAME,
            dist_dir / f"{GUI_NAME}.exe",
            dist_dir / APP_BUNDLE_NAME,
        ]
    return [_built_program(dist_dir, gui=False)]


def _built_program(dist_dir: Path, gui: bool) -> Path:
    """The executable a successful build of the target leaves in `dist`."""
    suffix = ".exe" if platform.system() == "Windows" else ""
    if not gui:
        return dist_dir / f"{CONSOLE_NAME}{suffix}"
    if platform.system() == "Darwin":
        return dist_dir / APP_BUNDLE_NAME / "Contents" / "MacOS" / GUI_NAME
    return dist_dir / f"{GUI_NAME}{suffix}"


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        shutil.rmtree(path)
    elif path.exists() or path.is_symlink():
        path.unlink()


def _tree_size(folder: Path) -> int:
    """The bytes of the files in a folder; a symbolic link counts as a link."""
    return sum(
        path.lstat().st_size
        for path in folder.rglob("*")
        if path.is_symlink() or path.is_file()
    )


def _report_console(exe_path: Path) -> None:
    size_mb = exe_path.stat().st_size / (1024 * 1024)
    print(f"📦 Executable created: {exe_path}")
    print(f"📏 Size: {size_mb:.1f} MB")
    print("🎯 You can now distribute this single file!")


def _finish_gui(dist_dir: Path) -> None:
    """Leave one package of the graphical program in `dist` and report it."""
    if platform.system() == "Darwin":
        # The app bundle is the package; the folder it was made from is not.
        _remove(dist_dir / GUI_NAME)
        package = dist_dir / APP_BUNDLE_NAME
        print(f"📦 Application created: {package}")
        size_mb = _tree_size(package) / (1024 * 1024)
        print(f"📏 Size: {size_mb:.1f} MB")
        print("🎯 Distribute it whole: the program needs every file in it!")
    else:
        _report_console(_built_program(dist_dir, gui=True))


def main(argv: Optional[Sequence[str]] = None) -> int:
    configure_redirected_output()  # emoji must survive a GBK pipe on Windows
    parser = argparse.ArgumentParser(
        prog="build",
        description="Build a standalone DeepUnzip program for this platform.",
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="build the graphical program (deepunzip-gui) "
        "instead of the console program (deepunzip)",
    )
    gui = parser.parse_args(sys.argv[1:] if argv is None else argv).gui

    # Get project root directory (parent of scripts directory)
    project_root = Path(__file__).parent.parent.absolute()
    scripts_dir = Path(__file__).parent.absolute()

    # Validate every input before removing any previous build output.
    try:
        if gui:
            if not toolkit_installed():
                raise BuildInputNotFoundError(
                    "The graphical toolkit (PySide6) is not installed. "
                    "Install it with: poetry install --with gui"
                )
            spec_content = generate_gui_spec_content(project_root, scripts_dir)
        else:
            spec_content = generate_spec_content(project_root, scripts_dir)
    except (SevenZipNotFoundError, BuildInputNotFoundError) as exc:
        print(f"❌ Error: {exc}")
        return 1

    # Clean this target's previous build, and nothing else.
    spec_name = GUI_SPEC_NAME if gui else CONSOLE_SPEC_NAME
    build_dir = project_root / "build"
    dist_dir = project_root / "dist"

    print("🧹 Cleaning previous builds...")
    for path in [build_dir / spec_name, *_own_outputs(dist_dir, gui)]:
        _remove(path)

    # Generate spec file dynamically
    print("📝 Generating PyInstaller spec file...")
    spec_file = scripts_dir / f"{spec_name}.spec"

    with open(spec_file, "w", encoding="utf-8") as f:
        f.write(spec_content)

    print(f"✅ Spec file generated: {spec_file}")

    # Run PyInstaller
    if gui:
        print("🔨 Building the graphical program...")
    else:
        print("🔨 Building standalone executable...")
    try:
        subprocess.run(
            [
                sys.executable,
                "-m",
                "PyInstaller",
                "--clean",
                "--noconfirm",
                "--distpath",
                str(dist_dir),
                "--workpath",
                str(build_dir),
                str(spec_file),
            ],
            cwd=project_root,
            check=True,
        )

        print("✅ Build completed successfully!")

        # Check if executable was created
        exe_path = _built_program(dist_dir, gui)
        if not exe_path.exists():
            print("❌ Error: Executable not found in dist folder")
            return 1
        if gui:
            _finish_gui(dist_dir)
        else:
            _report_console(exe_path)

    except subprocess.CalledProcessError as e:
        print(f"❌ Build failed with error code {e.returncode}")
        return 1

    finally:
        # Clean up generated spec file
        if spec_file.exists():
            print("🧹 Cleaning up generated spec file...")
            spec_file.unlink()

    return 0


if __name__ == "__main__":
    sys.exit(main())
