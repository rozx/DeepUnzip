import platform
from pathlib import Path
from types import SimpleNamespace

import pytest

from scripts import build


@pytest.mark.parametrize(
    "system,machine,files",
    [
        (
            "Windows",
            "AMD64",
            ["7z/windows-x64/7z.exe", "7z/windows-x64/7z.dll"],
        ),
        ("Darwin", "arm64", ["7z/macos/7zz"]),
        ("Linux", "x86_64", ["7z/linux-x64/7zzs"]),
        ("Linux", "aarch64", ["7z/linux-arm64/7zzs"]),
    ],
)
def test_spec_packages_only_native_engine(monkeypatch, system, machine, files):
    monkeypatch.setattr(platform, "system", lambda: system)
    monkeypatch.setattr(platform, "machine", lambda: machine)
    root = Path(__file__).resolve().parents[1]
    analysis = {}
    executable = {}

    def build_executable(*args, **kwargs):
        executable.update(kwargs)
        assert ("X utf8", None, "OPTION") in args[-1]

    def analyze(*args, **kwargs):
        analysis.update(kwargs)
        return SimpleNamespace(pure=[], scripts=[], binaries=[], datas=[])

    exec(
        build.generate_spec_content(root, root / "scripts"),
        {
            "Analysis": analyze,
            "PYZ": lambda x: x,
            "EXE": build_executable,
        },
    )
    assert analysis["binaries"] == [
        (str(root / file), Path(file).parent.as_posix()) for file in files
    ]
    license_path = Path(files[0]).parent / "License.txt"
    assert (str(root / license_path), license_path.parent.as_posix()) in analysis[
        "datas"
    ]
    assert bool(executable["icon"]) == (system == "Windows")
    # The built-in uncloaking rules travel inside the package.
    assert (
        str(root / "deepunzip" / "config" / "cloaked_file_rules.json"),
        "deepunzip/config",
    ) in analysis["datas"]


@pytest.mark.parametrize("missing", ["engine", "library", "license"])
def test_missing_assets_keep_previous_build(monkeypatch, tmp_path, capsys, missing):
    monkeypatch.setattr(platform, "system", lambda: "Windows")
    monkeypatch.setattr(platform, "machine", lambda: "AMD64")
    monkeypatch.setattr(build, "__file__", str(tmp_path / "scripts" / "build.py"))
    (tmp_path / "scripts").mkdir()
    assets = {"engine": "7z.exe", "library": "7z.dll", "license": "License.txt"}
    engine_dir = tmp_path / "7z" / "windows-x64"
    engine_dir.mkdir(parents=True)
    for kind, name in assets.items():
        if kind != missing:
            (engine_dir / name).touch(mode=0o755)
    previous = tmp_path / "dist" / "previous.exe"
    previous.parent.mkdir()
    previous.write_bytes(b"previous build")
    assert build.main([]) == 1
    assert str(engine_dir / assets[missing]) in capsys.readouterr().out
    assert previous.read_bytes() == b"previous build"


def _macos_project(monkeypatch, tmp_path, with_rules=True):
    """A project tree with the macOS engine, and the built-in rules if asked."""
    monkeypatch.setattr(platform, "system", lambda: "Darwin")
    monkeypatch.setattr(platform, "machine", lambda: "arm64")
    engine_dir = tmp_path / "7z" / "macos"
    engine_dir.mkdir(parents=True)
    (engine_dir / "7zz").touch(mode=0o755)
    (engine_dir / "License.txt").touch()
    rules = tmp_path / "deepunzip" / "config" / "cloaked_file_rules.json"
    if with_rules:
        rules.parent.mkdir(parents=True)
        rules.write_text('{"rules": []}', encoding="utf-8")
    return rules


def test_build_does_not_embed_personal_passwords(monkeypatch, tmp_path):
    _macos_project(monkeypatch, tmp_path)
    (tmp_path / "passwords.txt").write_text("private-password", encoding="utf-8")
    spec = build.generate_spec_content(tmp_path, tmp_path / "scripts")
    assert "passwords.txt" not in spec


def test_build_does_not_embed_the_user_rules_file(monkeypatch, tmp_path):
    built_in = _macos_project(monkeypatch, tmp_path)
    user_file = tmp_path / "cloaked_file_rules.json"
    user_file.write_text('{"rules": []}', encoding="utf-8")
    spec = build.generate_spec_content(tmp_path, tmp_path / "scripts")
    assert str(built_in) in spec
    assert repr(str(user_file)) not in spec and f'"{user_file}"' not in spec


def test_missing_built_in_rules_fail_the_build_and_keep_the_previous_one(
    monkeypatch, tmp_path, capsys
):
    rules = _macos_project(monkeypatch, tmp_path, with_rules=False)
    monkeypatch.setattr(build, "__file__", str(tmp_path / "scripts" / "build.py"))
    (tmp_path / "scripts").mkdir()
    previous = tmp_path / "dist" / "previous"
    previous.parent.mkdir()
    previous.write_bytes(b"previous build")

    assert build.main([]) == 1

    assert str(rules) in capsys.readouterr().out
    assert previous.read_bytes() == b"previous build"


# --- Two targets: the console program and the graphical program -------------

TOOLKIT = ("PySide6", "shiboken6")


def _run_spec(spec):
    """Execute a generated spec with stand-ins and return what each step got."""
    seen = {}

    def step(name, result=None):
        def record(*args, **kwargs):
            seen[name] = SimpleNamespace(args=args, kwargs=kwargs)
            return result

        return record

    analysis = SimpleNamespace(pure="pure", scripts="scripts", binaries="b", datas="d")
    exec(
        spec,
        {
            "Analysis": step("Analysis", analysis),
            "PYZ": step("PYZ", "pyz"),
            "EXE": step("EXE", "exe"),
            "COLLECT": step("COLLECT", "coll"),
            "BUNDLE": step("BUNDLE", "app"),
        },
    )
    return seen


def _host(monkeypatch, system, machine):
    monkeypatch.setattr(platform, "system", lambda: system)
    monkeypatch.setattr(platform, "machine", lambda: machine)
    return Path(__file__).resolve().parents[1]


def test_console_spec_keeps_the_toolkit_out(monkeypatch):
    root = _host(monkeypatch, "Darwin", "arm64")
    seen = _run_spec(build.generate_spec_content(root, root / "scripts"))

    analysis = seen["Analysis"]
    assert set(TOOLKIT) <= set(analysis.kwargs["excludes"])
    assert analysis.args[0] == [str(root / "scripts" / "standalone_main.py")]
    for name in analysis.kwargs["hiddenimports"]:
        assert name.split(".")[0] not in TOOLKIT
        assert not name.startswith("deepunzip.gui")
    # One file with a console, as before; no folder and no app bundle.
    assert seen["EXE"].kwargs["console"] is True
    assert seen["EXE"].kwargs["name"] == "deepunzip"
    assert "COLLECT" not in seen and "BUNDLE" not in seen


GUI_HOSTS = [
    ("Windows", "AMD64", ["7z/windows-x64/7z.exe", "7z/windows-x64/7z.dll"]),
    ("Darwin", "arm64", ["7z/macos/7zz"]),
    ("Linux", "x86_64", ["7z/linux-x64/7zzs"]),
    ("Linux", "aarch64", ["7z/linux-arm64/7zzs"]),
]


@pytest.mark.parametrize("system,machine,files", GUI_HOSTS)
def test_gui_spec_is_a_windowed_program_with_its_data(
    monkeypatch, system, machine, files
):
    root = _host(monkeypatch, system, machine)
    seen = _run_spec(build.generate_gui_spec_content(root, root / "scripts"))

    analysis = seen["Analysis"]
    assert analysis.args[0] == [str(root / "scripts" / "standalone_gui.py")]
    assert not set(TOOLKIT) & set(analysis.kwargs["excludes"])
    # The same engine at the same place as in the console program.
    assert analysis.kwargs["binaries"] == [
        (str(root / file), Path(file).parent.as_posix()) for file in files
    ]
    engine_dir = Path(files[0]).parent
    datas = analysis.kwargs["datas"]
    assert (str(root / engine_dir / "License.txt"), engine_dir.as_posix()) in datas
    assert (
        str(root / "deepunzip" / "config" / "cloaked_file_rules.json"),
        "deepunzip/config",
    ) in datas
    assert (str(root / "7z" / "manifest.json"), "7z") in datas
    notices = sorted((root / "licenses" / "pyside6").glob("*.txt"))
    assert root / "licenses" / "pyside6" / "NOTICE.txt" in notices
    assert len(notices) >= 2
    for notice in notices:
        assert (str(notice), "licenses/pyside6") in datas
    # The window icon, where `services.app_icon_path` looks for it.
    assert (str(root / "icons" / "app_icon.png"), "icons") in datas

    exe = seen["EXE"]
    assert exe.kwargs["console"] is False
    assert exe.kwargs["name"] == "deepunzip-gui"
    assert exe.kwargs["upx"] is False
    assert ("X utf8", None, "OPTION") in exe.args[-1]

    if system == "Windows":
        assert exe.kwargs["icon"] == str(root / "icons" / "app_icon.ico")
    else:
        assert exe.kwargs["icon"] is None
    assert ("BUNDLE" in seen) == (system == "Darwin")


@pytest.mark.parametrize("system,machine,files", GUI_HOSTS[:1] + GUI_HOSTS[2:])
def test_gui_spec_is_one_file_on_windows_and_linux(monkeypatch, system, machine, files):
    """The libraries and data go into the executable; there is no folder."""
    root = _host(monkeypatch, system, machine)
    seen = _run_spec(build.generate_gui_spec_content(root, root / "scripts"))

    exe = seen["EXE"]
    assert exe.args[:4] == ("pyz", "scripts", "b", "d")
    assert not exe.kwargs.get("exclude_binaries", False)
    assert "COLLECT" not in seen and "BUNDLE" not in seen


def test_gui_spec_is_a_folder_in_an_app_bundle_on_macos(monkeypatch):
    """The app bundle keeps the libraries as separate files."""
    root = _host(monkeypatch, "Darwin", "arm64")
    seen = _run_spec(build.generate_gui_spec_content(root, root / "scripts"))

    exe = seen["EXE"]
    assert exe.kwargs["exclude_binaries"] is True
    assert "b" not in exe.args and "d" not in exe.args
    collect = seen["COLLECT"]
    assert collect.args == ("exe", "b", "d")
    assert collect.kwargs["name"] == "deepunzip-gui"
    assert collect.kwargs["upx"] is False


def test_gui_spec_wraps_the_folder_in_an_app_bundle_on_macos(monkeypatch):
    import deepunzip

    root = _host(monkeypatch, "Darwin", "arm64")
    seen = _run_spec(build.generate_gui_spec_content(root, root / "scripts"))

    bundle = seen["BUNDLE"]
    assert bundle.args == ("coll",)
    assert bundle.kwargs["name"] == "DeepUnzip.app"
    assert bundle.kwargs["icon"] == str(root / "icons" / "app_icon.icns")
    assert bundle.kwargs["version"] == deepunzip.__version__
    assert bundle.kwargs["bundle_identifier"] == "io.github.rozx.deepunzip"
    # Finder offers archive formats and arbitrary drops (all Alternate).
    doc_types = bundle.kwargs["info_plist"]["CFBundleDocumentTypes"]
    assert all(entry["CFBundleTypeRole"] == "Viewer" for entry in doc_types)
    assert all(entry["LSHandlerRank"] == "Alternate" for entry in doc_types)
    assert any(
        set(entry["LSItemContentTypes"]) == {"public.data", "public.folder"}
        for entry in doc_types
    )
    all_utis = {uti for entry in doc_types for uti in entry["LSItemContentTypes"]}
    assert {
        "public.zip-archive",
        "org.7-zip.7-zip-archive",
        "com.rarlab.rar-archive",
    } <= all_utis
    imported = bundle.kwargs["info_plist"]["UTImportedTypeDeclarations"]
    imported_ids = {entry["UTTypeIdentifier"] for entry in imported}
    assert {"org.7-zip.7-zip-archive", "com.rarlab.rar-archive"} <= imported_ids


def test_gui_spec_embeds_no_personal_file(monkeypatch, tmp_path):
    _macos_gui_project(monkeypatch, tmp_path)
    (tmp_path / "passwords.txt").write_text("private-password", encoding="utf-8")
    (tmp_path / "cloaked_file_rules.json").write_text("{}", encoding="utf-8")
    spec = build.generate_gui_spec_content(tmp_path, tmp_path / "scripts")
    assert "passwords.txt" not in spec
    assert repr(str(tmp_path / "cloaked_file_rules.json")) not in spec


def test_gui_entry_script_exits_with_the_code_of_the_program(monkeypatch):
    import runpy

    import deepunzip.gui.app as gui_app

    monkeypatch.setattr(gui_app, "main", lambda: 7)
    script = Path(__file__).resolve().parents[1] / "scripts" / "standalone_gui.py"
    with pytest.raises(SystemExit) as exit_info:
        runpy.run_path(str(script), run_name="__main__")
    assert exit_info.value.code == 7


# --- Validation before cleaning, and cleaning per target --------------------


def _macos_gui_project(monkeypatch, tmp_path, missing=None):
    """A macOS project tree with everything the graphical target needs,
    except the part named by `missing`. Returns the path of each part."""
    monkeypatch.setattr(platform, "system", lambda: "Darwin")
    monkeypatch.setattr(platform, "machine", lambda: "arm64")
    monkeypatch.setattr(build, "__file__", str(tmp_path / "scripts" / "build.py"))
    monkeypatch.setattr(build, "toolkit_installed", lambda: missing != "toolkit")
    (tmp_path / "scripts").mkdir()
    parts = {
        "engine": tmp_path / "7z" / "macos" / "7zz",
        "license": tmp_path / "7z" / "macos" / "License.txt",
        "rules": tmp_path / "deepunzip" / "config" / "cloaked_file_rules.json",
        "manifest": tmp_path / "7z" / "manifest.json",
        "notice": tmp_path / "licenses" / "pyside6" / "NOTICE.txt",
        "licence text": tmp_path / "licenses" / "pyside6" / "LGPL-3.0.txt",
    }
    for kind, path in parts.items():
        path.parent.mkdir(parents=True, exist_ok=True)
        if kind != missing:
            path.touch(mode=0o755)
    return parts


def _previous_builds(root):
    """Output and work folders of both targets, as two earlier builds left
    them. Returns the files that tell whether each is still there."""
    files = {
        "console": root / "dist" / "deepunzip",
        "console work": root / "build" / "build_standalone_generated" / "old.toc",
        "gui folder": root / "dist" / "deepunzip-gui" / "old.bin",
        "gui app": root / "dist" / "DeepUnzip.app" / "Contents" / "old.bin",
        "gui work": root / "build" / "build_gui_generated" / "old.toc",
        "other": root / "dist" / "notes.txt",
    }
    for path in files.values():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"previous build")
    return files


def _fake_pyinstaller(monkeypatch, root, produce):
    """Replace the PyInstaller run: record the command and create `produce`
    (paths below `dist`; one ending in `/` is a folder)."""
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        for name in produce:
            path = root / "dist" / name
            if name.endswith("/"):
                path.mkdir(parents=True, exist_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"new build")

    monkeypatch.setattr(build.subprocess, "run", run)
    return commands


@pytest.mark.parametrize(
    "missing", ["engine", "license", "rules", "manifest", "notice", "licence text"]
)
def test_gui_build_with_a_missing_part_removes_nothing(
    monkeypatch, tmp_path, capsys, missing
):
    parts = _macos_gui_project(monkeypatch, tmp_path, missing=missing)
    previous = _previous_builds(tmp_path)
    commands = _fake_pyinstaller(monkeypatch, tmp_path, [])

    assert build.main(["--gui"]) == 1

    out = capsys.readouterr().out
    assert "❌" in out
    assert str(parts[missing].parent) in out
    assert commands == []
    for path in previous.values():
        assert path.read_bytes() == b"previous build"


def test_gui_build_without_the_toolkit_removes_nothing(monkeypatch, tmp_path, capsys):
    _macos_gui_project(monkeypatch, tmp_path, missing="toolkit")
    previous = _previous_builds(tmp_path)
    commands = _fake_pyinstaller(monkeypatch, tmp_path, [])

    assert build.main(["--gui"]) == 1

    assert "PySide6" in capsys.readouterr().out
    assert commands == []
    for path in previous.values():
        assert path.read_bytes() == b"previous build"


def test_console_build_needs_no_toolkit_and_no_notices(monkeypatch, tmp_path):
    _macos_project(monkeypatch, tmp_path)
    monkeypatch.setattr(build, "__file__", str(tmp_path / "scripts" / "build.py"))
    monkeypatch.setattr(build, "toolkit_installed", lambda: False)
    (tmp_path / "scripts").mkdir()
    _fake_pyinstaller(monkeypatch, tmp_path, ["deepunzip"])

    assert build.main([]) == 0


def test_console_build_leaves_the_graphical_build_alone(monkeypatch, tmp_path):
    _macos_project(monkeypatch, tmp_path)
    monkeypatch.setattr(build, "__file__", str(tmp_path / "scripts" / "build.py"))
    (tmp_path / "scripts").mkdir()
    previous = _previous_builds(tmp_path)
    commands = _fake_pyinstaller(monkeypatch, tmp_path, ["deepunzip"])

    assert build.main([]) == 0

    assert previous["console"].read_bytes() == b"new build"
    assert not previous["console work"].exists()
    for kept in ("gui folder", "gui app", "gui work", "other"):
        assert previous[kept].read_bytes() == b"previous build"
    (command,) = commands
    assert command[-1] == str(tmp_path / "scripts" / "build_standalone_generated.spec")
    assert command[command.index("--distpath") + 1] == str(tmp_path / "dist")
    assert command[command.index("--workpath") + 1] == str(tmp_path / "build")
    assert not (tmp_path / "scripts" / "build_standalone_generated.spec").exists()


def test_gui_build_leaves_the_console_build_alone(monkeypatch, tmp_path, capsys):
    _macos_gui_project(monkeypatch, tmp_path)
    previous = _previous_builds(tmp_path)
    commands = _fake_pyinstaller(
        monkeypatch,
        tmp_path,
        ["deepunzip-gui/", "DeepUnzip.app/Contents/MacOS/deepunzip-gui"],
    )

    assert build.main(["--gui"]) == 0

    for kept in ("console", "console work", "other"):
        assert previous[kept].read_bytes() == b"previous build"
    # Its own earlier output is gone, and the new app is there.
    for removed in ("gui folder", "gui app", "gui work"):
        assert not previous[removed].exists()
    app = tmp_path / "dist" / "DeepUnzip.app"
    assert (app / "Contents" / "MacOS" / "deepunzip-gui").read_bytes() == b"new build"
    # On macOS the app bundle is the package; the folder it was made from goes.
    assert not (tmp_path / "dist" / "deepunzip-gui").exists()
    (command,) = commands
    assert command[-1] == str(tmp_path / "scripts" / "build_gui_generated.spec")
    assert not (tmp_path / "scripts" / "build_gui_generated.spec").exists()
    assert str(app) in capsys.readouterr().out


@pytest.mark.parametrize(
    "system,machine,engine_dir,program",
    [
        ("Windows", "AMD64", "windows-x64", "deepunzip-gui.exe"),
        ("Linux", "x86_64", "linux-x64", "deepunzip-gui"),
    ],
)
def test_gui_build_is_one_file_on_windows_and_linux(
    monkeypatch, tmp_path, capsys, system, machine, engine_dir, program
):
    _macos_gui_project(monkeypatch, tmp_path)
    # A folder an earlier version built is this target's own output too.
    previous = _previous_builds(tmp_path)
    monkeypatch.setattr(platform, "system", lambda: system)
    monkeypatch.setattr(platform, "machine", lambda: machine)
    for name in ("7z.exe", "7z.dll", "7zzs", "License.txt"):
        path = tmp_path / "7z" / engine_dir / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(mode=0o755)
    _fake_pyinstaller(monkeypatch, tmp_path, [program])

    assert build.main(["--gui"]) == 0

    assert (tmp_path / "dist" / program).read_bytes() == b"new build"
    assert str(tmp_path / "dist" / program) in capsys.readouterr().out
    assert not previous["gui folder"].exists()
    assert not previous["gui app"].exists()
    for kept in ("console", "console work", "other"):
        assert previous[kept].read_bytes() == b"previous build"


def test_gui_build_fails_when_the_program_was_not_produced(
    monkeypatch, tmp_path, capsys
):
    _macos_gui_project(monkeypatch, tmp_path)
    _fake_pyinstaller(monkeypatch, tmp_path, ["deepunzip-gui/"])

    assert build.main(["--gui"]) == 1
    assert "❌" in capsys.readouterr().out


# --- Toolkit notices ---------------------------------------------------------


def test_toolkit_notice_names_the_locked_version_and_its_licence():
    import tomllib

    root = Path(__file__).resolve().parents[1]
    lock = tomllib.loads((root / "poetry.lock").read_text(encoding="utf-8"))
    versions = {package["name"]: package["version"] for package in lock["package"]}
    notice = (root / "licenses" / "pyside6" / "NOTICE.txt").read_text(encoding="utf-8")

    assert f"PySide6_Essentials {versions['pyside6-essentials']}" in notice
    assert f"shiboken6 {versions['shiboken6']}" in notice
    assert "LGPL-3.0-only" in notice
    assert "https://code.qt.io/cgit/pyside/pyside-setup.git/" in notice
    # A one-file program is changed by rebuilding it: the notice says how.
    assert "poetry run build --gui" in notice
    assert "https://github.com/rozx/DeepUnzip" in notice


def test_toolkit_licence_texts_are_in_the_repository():
    folder = Path(__file__).resolve().parents[1] / "licenses" / "pyside6"
    lesser = (folder / "LGPL-3.0.txt").read_text(encoding="utf-8")
    general = (folder / "GPL-3.0.txt").read_text(encoding="utf-8")
    assert "GNU LESSER GENERAL PUBLIC LICENSE" in lesser.splitlines()[0]
    assert "Version 3, 29 June 2007" in lesser.splitlines()[1]
    assert "GNU GENERAL PUBLIC LICENSE" in general.splitlines()[0]
    assert "Version 3, 29 June 2007" in general.splitlines()[1]
    # Each file of the folder is named in the notice.
    notice = (folder / "NOTICE.txt").read_text(encoding="utf-8")
    for path in folder.iterdir():
        assert path.name == "NOTICE.txt" or path.name in notice
