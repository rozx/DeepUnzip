"""Cross-platform default archiver registration (macOS, Windows, Linux).

All three OS backends are tested here without touching the host machine's
registry, Launch Services, or ~/.local/share, and without a graphical toolkit.
"""

from pathlib import Path
from typing import Optional

import pytest

from deepunzip.gui import file_associations as fa

# ------------------------------
# Format catalog & macOS Info.plist declarations
# ------------------------------


def test_format_catalog_covers_the_seven_common_archive_formats_only():
    ids = [fmt.id for fmt in fa.ARCHIVE_FORMATS]
    assert ids == ["zip", "7z", "rar", "tar", "gz", "bz2", "xz"]

    all_exts = {ext for fmt in fa.ARCHIVE_FORMATS for ext in fmt.extensions}
    assert all_exts == {
        ".zip",
        ".7z",
        ".rar",
        ".tar",
        ".gz",
        ".tgz",
        ".bz2",
        ".tbz2",
        ".xz",
        ".txz",
    }
    # Disk images are deliberately excluded.
    assert not ({".iso", ".img", ".bin"} & all_exts)


def test_macos_document_types_keep_alternate_rank_and_catch_all():
    doc_types = fa.macos_document_types()
    assert all(entry["LSHandlerRank"] == "Alternate" for entry in doc_types)
    assert all(entry["CFBundleTypeRole"] == "Viewer" for entry in doc_types)

    # Catch-all for drops of arbitrary files (including cloaked files) & folders.
    assert any(
        set(entry.get("LSItemContentTypes", [])) == {"public.data", "public.folder"}
        for entry in doc_types
    )
    # Every format UTI is declared.
    declared_utis = {
        uti for entry in doc_types for uti in entry.get("LSItemContentTypes", [])
    }
    for fmt in fa.ARCHIVE_FORMATS:
        assert set(fmt.utis) <= declared_utis

    imported = fa.macos_imported_types()
    imported_ids = {entry["UTTypeIdentifier"] for entry in imported}
    assert {
        "org.7-zip.7-zip-archive",
        "com.rarlab.rar-archive",
        "org.bzip.bzip2-tar-archive",
        "org.tukaani.xz-archive",
        "org.tukaani.tar-xz-archive",
    } <= imported_ids


# ------------------------------
# Linux XDG backend
# ------------------------------


def test_escape_desktop_exec_handles_spaces_quotes_and_percent():
    assert fa.escape_desktop_exec("/opt/DeepUnzip/deepunzip-gui") == (
        '"/opt/DeepUnzip/deepunzip-gui"'
    )
    # Two-layer XDG escaping: Exec argument quoting then `.desktop` string escaping.
    assert fa.escape_desktop_exec('/home/u/my "app" $100% `x` \\y/deepunzip-gui') == (
        '"/home/u/my \\\\"app\\\\" \\\\$100%% \\\\`x\\\\` \\\\\\\\y/deepunzip-gui"'
    )


def test_linux_desktop_entry_launches_with_gio_from_special_char_dir(tmp_path):
    """When `gio` is available (Linux), verify GIO actually parses and launches
    the generated `.desktop` file from paths with `$`, `"`, `` ` ``, `\\`, and spaces.
    """
    import shutil
    import subprocess
    import sys

    if sys.platform != "linux" or shutil.which("gio") is None:
        pytest.skip("gio launch verification runs on Linux with gio installed")

    for label, dirname in [
        ("dollar", "dir$one"),
        ("quote", 'dir"two'),
        ("backtick", "dir`three"),
        ("backslash", "dir\\four"),
        ("space", "dir with space"),
    ]:
        case_dir = tmp_path / label
        app_dir = case_dir / dirname
        app_dir.mkdir(parents=True)
        marker = case_dir / "launched.txt"
        exe = app_dir / "deepunzip-gui"
        exe.write_text(
            f"#!/bin/sh\nprintf '%s\\n' \"$@\" > '{marker}'\n",
            encoding="utf-8",
        )
        exe.chmod(0o755)
        data_home = case_dir / "share"
        config_home = case_dir / "config"
        backend = fa.LinuxBackend(
            executable=exe,
            data_home=data_home,
            config_home=config_home,
            icon_source=None,
            run_update_db=lambda _p: None,
            query_xdg_mime=lambda _m: None,
            available=True,
        )
        outcome = backend.set_defaults(["zip"], {})
        assert outcome.error == ""
        desktop_file = data_home / "applications" / fa.DESKTOP_ID
        sample = case_dir / "sample.zip"
        sample.write_bytes(b"PK")
        done = subprocess.run(
            ["gio", "launch", str(desktop_file), str(sample)],
            capture_output=True,
            text=True,
            timeout=10,
        )
        assert done.returncode == 0, f"{label}: {done.stderr}"
        assert marker.read_text(encoding="utf-8").splitlines() == [
            "--open",
            str(sample),
        ]


def test_linux_set_status_and_unset_round_trip(tmp_path):
    data_home = tmp_path / "share"
    config_home = tmp_path / "config"
    config_home.mkdir()
    mimeapps = config_home / "mimeapps.list"
    mimeapps.write_text(
        "# User config\n"
        "[Default Applications]\n"
        "application/zip=org.gnome.FileRoller.desktop\n"
        "text/plain=org.gnome.TextEditor.desktop\n\n"
        "[Added Associations]\n"
        "application/zip=org.gnome.FileRoller.desktop;\n",
        encoding="utf-8",
    )
    icon_src = tmp_path / "app_icon.png"
    icon_src.write_bytes(b"PNG-DATA")
    exe = tmp_path / "deepunzip-gui"
    exe.write_bytes(b"ELF")
    db_updates = []

    backend = fa.LinuxBackend(
        executable=exe,
        data_home=data_home,
        config_home=config_home,
        icon_source=icon_src,
        run_update_db=db_updates.append,
        query_xdg_mime=lambda _mime: None,
        available=True,
    )

    # Initially nothing is handled by DeepUnzip.
    assert backend.statuses()["zip"] == fa.STATUS_OTHER
    assert backend.statuses()["7z"] == fa.STATUS_OTHER

    # Set .zip and .7z as default.
    outcome = backend.set_defaults(["zip", "7z"], {})
    assert outcome.error == ""
    assert outcome.changed == ("zip", "7z")
    assert outcome.previous_handlers["linux:application/zip"] == (
        "org.gnome.FileRoller.desktop"
    )
    assert "linux:application/x-7z-compressed" not in outcome.previous_handlers

    desktop_file = data_home / "applications" / fa.DESKTOP_ID
    assert desktop_file.is_file()
    desktop_text = desktop_file.read_text(encoding="utf-8")
    assert f"Exec={fa.escape_desktop_exec(str(exe))} --open %F" in desktop_text
    assert "application/zip;" in desktop_text
    assert "application/x-7z-compressed;" in desktop_text
    installed_icon = (
        data_home / "icons" / "hicolor" / "256x256" / "apps" / "deepunzip-gui.png"
    )
    assert installed_icon.read_bytes() == b"PNG-DATA"
    assert db_updates == [data_home / "applications"]

    # Unrelated entries and comments in mimeapps.list survive.
    updated_text = mimeapps.read_text(encoding="utf-8")
    assert "# User config" in updated_text
    assert "text/plain=org.gnome.TextEditor.desktop" in updated_text
    assert "application/zip=deepunzip-gui.desktop" in updated_text
    assert "application/x-7z-compressed=deepunzip-gui.desktop" in updated_text

    statuses = backend.statuses()
    assert statuses["zip"] == fa.STATUS_DEFAULT
    assert statuses["7z"] == fa.STATUS_DEFAULT
    assert statuses["rar"] == fa.STATUS_OTHER

    # Unset .zip only: restores FileRoller, keeps .desktop for .7z.
    prev = dict(outcome.previous_handlers)
    unset_zip = backend.unset_defaults(["zip"], prev)
    assert unset_zip.error == ""
    assert unset_zip.changed == ("zip",)
    assert "linux:application/zip" not in unset_zip.previous_handlers
    assert desktop_file.is_file()
    assert "application/zip=org.gnome.FileRoller.desktop" in mimeapps.read_text(
        encoding="utf-8"
    )
    assert backend.statuses()["zip"] == fa.STATUS_OTHER
    assert backend.statuses()["7z"] == fa.STATUS_DEFAULT

    # Unset .7z: removes override and cleans up .desktop and icon.
    unset_7z = backend.unset_defaults(["7z"], unset_zip.previous_handlers)
    assert unset_7z.error == ""
    assert unset_7z.changed == ("7z",)
    assert "application/x-7z-compressed=" not in mimeapps.read_text(encoding="utf-8")
    assert not desktop_file.exists()
    assert not installed_icon.exists()
    assert backend.statuses()["7z"] == fa.STATUS_OTHER


def test_linux_partial_status_when_only_one_mime_of_gz_is_default(tmp_path):
    data_home = tmp_path / "share"
    config_home = tmp_path / "config"
    (data_home / "applications").mkdir(parents=True)
    (data_home / "applications" / fa.DESKTOP_ID).write_text(
        "[Desktop Entry]\nExec=/bin/deepunzip-gui --open %F\n", encoding="utf-8"
    )
    config_home.mkdir()
    (config_home / "mimeapps.list").write_text(
        "[Default Applications]\napplication/gzip=deepunzip-gui.desktop\n",
        encoding="utf-8",
    )
    backend = fa.LinuxBackend(
        executable=Path("/bin/deepunzip-gui"),
        data_home=data_home,
        config_home=config_home,
        icon_source=None,
        run_update_db=lambda _p: None,
        query_xdg_mime=lambda _m: None,
        available=True,
    )

    assert backend.statuses()["gz"] == fa.STATUS_PARTIAL


# ------------------------------
# Windows HKCU backend
# ------------------------------


class FakeWindowsRegistry:
    """In-memory HKCU registry + AssocQueryStringW + UserChoice stand-in."""

    def __init__(self) -> None:
        self.keys: dict[str, dict[str, str]] = {}
        self.user_choices: dict[str, str] = {}
        self.assoc_exes: dict[str, str] = {}
        self.notified = 0

    def get_value(self, subkey: str, name: str = "") -> Optional[str]:
        return self.keys.get(subkey, {}).get(name)

    def set_value(self, subkey: str, name: str, value: str) -> None:
        self.keys.setdefault(subkey, {})[name] = value

    def delete_value(self, subkey: str, name: str) -> None:
        bucket = self.keys.get(subkey)
        if bucket is not None:
            bucket.pop(name, None)

    def delete_tree(self, subkey: str) -> None:
        prefix = subkey.lower() + "\\"
        for key in list(self.keys):
            if key.lower() == subkey.lower() or key.lower().startswith(prefix):
                del self.keys[key]

    def list_values(self, subkey: str) -> dict[str, str]:
        return dict(self.keys.get(subkey, {}))

    def query_assoc_executable(self, ext: str) -> Optional[str]:
        if ext in self.assoc_exes:
            return self.assoc_exes[ext]
        progid = self.user_choices.get(ext) or self.get_value(
            rf"Software\Classes\{ext}", ""
        )
        if not progid:
            return None
        cmd = self.get_value(rf"Software\Classes\{progid}\shell\open\command", "")
        if cmd and cmd.startswith('"'):
            return cmd.split('"')[1]
        return None

    def user_choice_progid(self, ext: str) -> Optional[str]:
        return self.user_choices.get(ext)

    def notify_assoc_changed(self) -> None:
        self.notified += 1


def test_windows_set_takes_unclaimed_and_flags_user_choice_for_zip():
    reg = FakeWindowsRegistry()
    # Windows Explorer owns .zip via UserChoice; .7z has no UserChoice.
    reg.user_choices[".zip"] = "CompressedFolder"
    reg.assoc_exes[".zip"] = r"C:\Windows\explorer.exe"
    reg.set_value(r"Software\Classes\.7z", "", "OldSevenZip")
    exe = Path(r"C:\Apps\DeepUnzip\deepunzip-gui.exe")

    backend = fa.WindowsBackend(executable=exe, registry=reg, available=True)

    assert backend.statuses()["zip"] == fa.STATUS_OTHER
    assert backend.statuses()["7z"] == fa.STATUS_OTHER

    outcome = backend.set_defaults(["zip", "7z"], {})
    assert outcome.error == ""
    assert outcome.needs_system_settings is True
    assert outcome.settings_url == fa.WINDOWS_DEFAULT_APPS_URL
    assert reg.notified == 1

    # RegisteredApplications and Capabilities are written for Windows Default Apps.
    assert (
        reg.get_value(r"Software\RegisteredApplications", "DeepUnzip")
        == r"Software\DeepUnzip\Capabilities"
    )
    assert (
        reg.get_value(r"Software\DeepUnzip\Capabilities\FileAssociations", ".zip")
        == "DeepUnzip.Archive.zip"
    )
    assert (
        reg.get_value(r"Software\DeepUnzip\Capabilities\FileAssociations", ".7z")
        == "DeepUnzip.Archive.7z"
    )
    assert (
        reg.get_value(r"Software\Classes\DeepUnzip.Archive.7z\shell\open\command", "")
        == f'"{exe}" --open "%1"'
    )
    assert (
        reg.get_value(r"Software\Classes\.zip\OpenWithProgids", "DeepUnzip.Archive.zip")
        == ""
    )
    # Unclaimed .7z was taken over directly and its prior ProgID was recorded.
    assert reg.get_value(r"Software\Classes\.7z", "") == "DeepUnzip.Archive.7z"
    assert outcome.previous_handlers["windows:.7z"] == "OldSevenZip"
    # .zip UserChoice was NOT touched.
    assert reg.user_choices[".zip"] == "CompressedFolder"
    assert backend.statuses()["7z"] == fa.STATUS_DEFAULT
    assert backend.statuses()["zip"] == fa.STATUS_OTHER

    # Simulate the user confirming .zip in Windows Default Apps.
    reg.user_choices[".zip"] = "DeepUnzip.Archive.zip"
    del reg.assoc_exes[".zip"]
    assert backend.statuses()["zip"] == fa.STATUS_DEFAULT

    # Unset both: restores .7z immediately, but keeps DeepUnzip's Windows
    # registration and active .zip ProgID intact while .zip's UserChoice still
    # points to DeepUnzip so Windows Default Apps can open DeepUnzip's page.
    unset = backend.unset_defaults(["zip", "7z"], outcome.previous_handlers)
    assert unset.error == ""
    assert unset.changed == ("7z",)
    assert unset.needs_system_settings is True
    assert unset.settings_url == fa.WINDOWS_DEFAULT_APPS_URL
    assert reg.get_value(r"Software\Classes\.7z", "") == "OldSevenZip"
    assert reg.get_value(r"Software\Classes\DeepUnzip.Archive.7z", "") is None
    assert (
        reg.get_value(r"Software\DeepUnzip\Capabilities\FileAssociations", ".7z")
        is None
    )
    assert (
        reg.get_value(r"Software\RegisteredApplications", "DeepUnzip")
        == r"Software\DeepUnzip\Capabilities"
    )
    assert (
        reg.get_value(r"Software\DeepUnzip\Capabilities\FileAssociations", ".zip")
        == "DeepUnzip.Archive.zip"
    )
    assert (
        reg.get_value(r"Software\Classes\DeepUnzip.Archive.zip\shell\open\command", "")
        == f'"{exe}" --open "%1"'
    )
    assert backend.statuses()["7z"] == fa.STATUS_OTHER
    assert backend.statuses()["zip"] == fa.STATUS_DEFAULT
    assert reg.notified == 2

    # Once the user reassigns .zip in Windows Default Apps, unsetting cleans up
    # the remaining ProgID, Capabilities, and RegisteredApplications entries.
    reg.user_choices[".zip"] = "CompressedFolder"
    assert backend.statuses()["zip"] == fa.STATUS_OTHER
    cleanup = backend.unset_defaults(["zip"], unset.previous_handlers)
    assert cleanup.error == ""
    assert cleanup.needs_system_settings is False
    assert reg.get_value(r"Software\Classes\DeepUnzip.Archive.zip", "") is None
    assert reg.get_value(r"Software\RegisteredApplications", "DeepUnzip") is None
    assert reg.get_value(r"Software\DeepUnzip\Capabilities", "ApplicationName") is None
    assert reg.notified == 3


def test_windows_set_does_not_require_system_settings_when_no_user_choice():
    reg = FakeWindowsRegistry()
    exe = Path(r"C:\Apps\deepunzip-gui.exe")
    backend = fa.WindowsBackend(executable=exe, registry=reg, available=True)

    outcome = backend.set_defaults(["7z", "rar"], {})
    assert outcome.error == ""
    assert outcome.needs_system_settings is False
    assert backend.statuses()["7z"] == fa.STATUS_DEFAULT
    assert backend.statuses()["rar"] == fa.STATUS_DEFAULT


def test_windows_set_refreshes_saved_handler_when_displacing_new_hkcu_default():
    reg = FakeWindowsRegistry()
    reg.set_value(r"Software\Classes\.7z", "", "AppA.7z")
    exe = Path(r"C:\Apps\deepunzip-gui.exe")
    backend = fa.WindowsBackend(executable=exe, registry=reg, available=True)

    first = backend.set_defaults(["7z"], {})
    assert first.previous_handlers["windows:.7z"] == "AppA.7z"

    # Re-applying while DeepUnzip is already default keeps AppA.7z.
    repeat = backend.set_defaults(["7z"], first.previous_handlers)
    assert repeat.previous_handlers["windows:.7z"] == "AppA.7z"

    # User switches to AppB externally, then sets DeepUnzip again -> records AppB.
    reg.set_value(r"Software\Classes\.7z", "", "AppB.7z")
    second = backend.set_defaults(["7z"], repeat.previous_handlers)
    assert second.previous_handlers["windows:.7z"] == "AppB.7z"

    unset = backend.unset_defaults(["7z"], second.previous_handlers)
    assert unset.error == ""
    assert reg.get_value(r"Software\Classes\.7z", "") == "AppB.7z"


# ------------------------------
# macOS Launch Services backend
# ------------------------------


class FakeLaunchServices:
    """In-memory Launch Services stand-in for macOS tests."""

    def __init__(self) -> None:
        self.registered: list[Path] = []
        self.defaults: dict[str, str] = {
            "public.zip-archive": "com.apple.archiveutility",
            "public.tar-archive": "com.apple.archiveutility",
        }
        self.handlers: dict[str, list[str]] = {
            "public.zip-archive": [
                "com.apple.archiveutility",
                fa.BUNDLE_IDENTIFIER,
            ],
            "org.7-zip.7-zip-archive": ["com.aone.keka", fa.BUNDLE_IDENTIFIER],
            "com.rarlab.rar-archive": [fa.BUNDLE_IDENTIFIER],
        }
        self.ext_utis: dict[str, str] = {
            "zip": "public.zip-archive",
            "7z": "org.7-zip.7-zip-archive",
            "rar": "com.rarlab.rar-archive",
        }

    def register_bundle(self, bundle: Path) -> None:
        self.registered.append(bundle)

    def preferred_uti_for_extension(self, ext_no_dot: str) -> Optional[str]:
        return self.ext_utis.get(ext_no_dot)

    def default_handler(self, uti: str) -> Optional[str]:
        return self.defaults.get(uti)

    def all_handlers(self, uti: str) -> list[str]:
        return list(self.handlers.get(uti, []))

    def set_default_handler(self, uti: str, bundle_id: str) -> int:
        self.defaults[uti] = bundle_id
        return 0


def test_macos_set_status_unset_and_restore_previous_handlers(tmp_path):
    ls = FakeLaunchServices()
    bundle = tmp_path / "DeepUnzip.app"
    bundle.mkdir()
    backend = fa.MacOSBackend(bundle_path=bundle, ls=ls, available=True)

    assert backend.statuses()["zip"] == fa.STATUS_OTHER
    assert backend.statuses()["rar"] == fa.STATUS_OTHER

    outcome = backend.set_defaults(["zip", "7z", "rar"], {})
    assert outcome.error == ""
    assert ls.registered == [bundle]
    assert outcome.changed == ("zip", "7z", "rar")
    assert outcome.previous_handlers["macos:public.zip-archive"] == (
        "com.apple.archiveutility"
    )
    assert backend.statuses()["zip"] == fa.STATUS_DEFAULT
    assert backend.statuses()["7z"] == fa.STATUS_DEFAULT
    assert backend.statuses()["rar"] == fa.STATUS_DEFAULT

    # Unset all three:
    # - zip restores recorded com.apple.archiveutility
    # - 7z falls back to other installed handler com.aone.keka
    # - rar has no other installed handler -> reported in unrestored
    unset = backend.unset_defaults(["zip", "7z", "rar"], outcome.previous_handlers)
    assert unset.error == ""
    assert ls.defaults["public.zip-archive"] == "com.apple.archiveutility"
    assert ls.defaults["org.7-zip.7-zip-archive"] == "com.aone.keka"
    assert unset.unrestored == ("rar",)
    assert backend.statuses()["zip"] == fa.STATUS_OTHER
    assert backend.statuses()["7z"] == fa.STATUS_OTHER
    assert backend.statuses()["rar"] == fa.STATUS_DEFAULT


def test_macos_set_refreshes_saved_handler_when_displacing_new_os_default(tmp_path):
    ls = FakeLaunchServices()
    bundle = tmp_path / "DeepUnzip.app"
    bundle.mkdir()
    backend = fa.MacOSBackend(bundle_path=bundle, ls=ls, available=True)

    # First set displaces App A (Archive Utility).
    first = backend.set_defaults(["zip"], {})
    assert first.previous_handlers["macos:public.zip-archive"] == (
        "com.apple.archiveutility"
    )

    # Repeating set while DeepUnzip is still default preserves App A.
    repeat = backend.set_defaults(["zip"], first.previous_handlers)
    assert repeat.previous_handlers["macos:public.zip-archive"] == (
        "com.apple.archiveutility"
    )

    # User switches to App B (Keka) in macOS, then sets DeepUnzip again -> records B.
    ls.defaults["public.zip-archive"] = "com.aone.keka"
    second = backend.set_defaults(["zip"], repeat.previous_handlers)
    assert second.previous_handlers["macos:public.zip-archive"] == "com.aone.keka"

    # Unset restores App B (not stale App A).
    unset = backend.unset_defaults(["zip"], second.previous_handlers)
    assert unset.error == ""
    assert ls.defaults["public.zip-archive"] == "com.aone.keka"


def test_linux_set_refreshes_saved_handler_when_displacing_new_os_default(tmp_path):
    data_home = tmp_path / "share"
    config_home = tmp_path / "config"
    config_home.mkdir()
    mimeapps = config_home / "mimeapps.list"
    mimeapps.write_text(
        "[Default Applications]\napplication/zip=org.gnome.FileRoller.desktop\n",
        encoding="utf-8",
    )
    exe = tmp_path / "deepunzip-gui"
    exe.write_bytes(b"ELF")
    backend = fa.LinuxBackend(
        executable=exe,
        data_home=data_home,
        config_home=config_home,
        icon_source=None,
        run_update_db=lambda _p: None,
        query_xdg_mime=lambda _m: None,
        available=True,
    )

    first = backend.set_defaults(["zip"], {})
    assert first.previous_handlers["linux:application/zip"] == (
        "org.gnome.FileRoller.desktop"
    )

    # Repeating set while DeepUnzip is still default preserves FileRoller.
    repeat = backend.set_defaults(["zip"], first.previous_handlers)
    assert repeat.previous_handlers["linux:application/zip"] == (
        "org.gnome.FileRoller.desktop"
    )

    # User switches to Ark externally, then sets DeepUnzip again -> records Ark.
    mimeapps.write_text(
        "[Default Applications]\napplication/zip=org.kde.ark.desktop\n",
        encoding="utf-8",
    )
    second = backend.set_defaults(["zip"], repeat.previous_handlers)
    assert second.previous_handlers["linux:application/zip"] == "org.kde.ark.desktop"

    unset = backend.unset_defaults(["zip"], second.previous_handlers)
    assert unset.error == ""
    assert "application/zip=org.kde.ark.desktop" in mimeapps.read_text(encoding="utf-8")


def test_linux_honors_desktop_specific_mimeapps_precedence(tmp_path):
    data_home = tmp_path / "share"
    config_home = tmp_path / "config"
    (data_home / "applications").mkdir(parents=True)
    config_home.mkdir()
    # Generic mimeapps.list points to DeepUnzip, but higher-priority
    # gnome-mimeapps.list selects FileRoller.
    (data_home / "applications" / fa.DESKTOP_ID).write_text(
        "[Desktop Entry]\nExec=/bin/deepunzip-gui --open %F\n", encoding="utf-8"
    )
    mimeapps = config_home / "mimeapps.list"
    mimeapps.write_text(
        "[Default Applications]\napplication/zip=deepunzip-gui.desktop\n",
        encoding="utf-8",
    )
    gnome_mimeapps = config_home / "gnome-mimeapps.list"
    gnome_mimeapps.write_text(
        "[Default Applications]\n"
        "application/zip=org.gnome.FileRoller.desktop\n"
        "text/plain=org.gnome.TextEditor.desktop\n",
        encoding="utf-8",
    )
    exe = tmp_path / "deepunzip-gui"
    exe.write_bytes(b"ELF")
    backend = fa.LinuxBackend(
        executable=exe,
        data_home=data_home,
        config_home=config_home,
        icon_source=None,
        run_update_db=lambda _p: None,
        query_xdg_mime=lambda _m: None,
        desktops=("ubuntu", "gnome"),
        available=True,
    )

    # Higher-priority gnome-mimeapps.list shadows generic mimeapps.list.
    assert backend.statuses()["zip"] == fa.STATUS_OTHER

    # set_defaults updates gnome-mimeapps.list as well and preserves unrelated lines.
    outcome = backend.set_defaults(["zip"], {})
    assert outcome.error == ""
    assert outcome.changed == ("zip",)
    assert backend.statuses()["zip"] == fa.STATUS_DEFAULT
    gnome_text = gnome_mimeapps.read_text(encoding="utf-8")
    assert "application/zip=deepunzip-gui.desktop" in gnome_text
    assert "text/plain=org.gnome.TextEditor.desktop" in gnome_text

    # unset_defaults restores FileRoller in gnome-mimeapps.list and removes .desktop.
    unset = backend.unset_defaults(["zip"], outcome.previous_handlers)
    assert unset.error == ""
    assert "application/zip=org.gnome.FileRoller.desktop" in gnome_mimeapps.read_text(
        encoding="utf-8"
    )
    assert "application/zip=" not in mimeapps.read_text(encoding="utf-8")
    assert not (data_home / "applications" / fa.DESKTOP_ID).exists()
    assert backend.statuses()["zip"] == fa.STATUS_OTHER


def test_linux_statuses_and_set_defaults_trust_effective_xdg_mime_query(tmp_path):
    data_home = tmp_path / "share"
    config_home = tmp_path / "config"
    exe = tmp_path / "deepunzip-gui"
    exe.write_bytes(b"ELF")
    backend = fa.LinuxBackend(
        executable=exe,
        data_home=data_home,
        config_home=config_home,
        icon_source=None,
        run_update_db=lambda _p: None,
        query_xdg_mime=lambda _m: "org.gnome.FileRoller.desktop",
        available=True,
    )

    outcome = backend.set_defaults(["zip"], {})
    assert backend.statuses()["zip"] == fa.STATUS_OTHER
    assert outcome.changed == ()
    assert outcome.error != ""


def test_linux_unset_handles_legacy_data_home_mimeapps_and_keeps_desktop_while_used(
    tmp_path,
):
    data_home = tmp_path / "share"
    config_home = tmp_path / "config"
    legacy_dir = data_home / "applications"
    legacy_dir.mkdir(parents=True)
    config_home.mkdir()
    desktop_file = legacy_dir / fa.DESKTOP_ID
    desktop_file.write_text(
        "[Desktop Entry]\nExec=/bin/deepunzip-gui --open %F\n", encoding="utf-8"
    )
    (config_home / "mimeapps.list").write_text(
        "[Default Applications]\napplication/zip=deepunzip-gui.desktop\n",
        encoding="utf-8",
    )
    legacy_mimeapps = legacy_dir / "mimeapps.list"
    legacy_mimeapps.write_text(
        "[Default Applications]\n"
        "application/x-7z-compressed=deepunzip-gui.desktop\n"
        "text/plain=org.gnome.TextEditor.desktop\n",
        encoding="utf-8",
    )
    exe = tmp_path / "deepunzip-gui"
    exe.write_bytes(b"ELF")
    backend = fa.LinuxBackend(
        executable=exe,
        data_home=data_home,
        config_home=config_home,
        icon_source=None,
        run_update_db=lambda _p: None,
        query_xdg_mime=lambda _m: None,
        available=True,
    )

    assert backend.statuses()["zip"] == fa.STATUS_DEFAULT
    assert backend.statuses()["7z"] == fa.STATUS_DEFAULT

    # Unsetting .zip alone must keep .desktop alive because .7z still uses it
    # in the legacy $XDG_DATA_HOME/applications/mimeapps.list.
    unset_zip = backend.unset_defaults(["zip"], {})
    assert unset_zip.error == ""
    assert unset_zip.changed == ("zip",)
    assert desktop_file.is_file()
    assert backend.statuses()["zip"] == fa.STATUS_OTHER
    assert backend.statuses()["7z"] == fa.STATUS_DEFAULT

    # Unsetting .7z removes the legacy override (preserving unrelated lines)
    # and now cleans up .desktop.
    unset_7z = backend.unset_defaults(["7z"], unset_zip.previous_handlers)
    assert unset_7z.error == ""
    assert unset_7z.changed == ("7z",)
    legacy_text = legacy_mimeapps.read_text(encoding="utf-8")
    assert "application/x-7z-compressed=" not in legacy_text
    assert "text/plain=org.gnome.TextEditor.desktop" in legacy_text
    assert not desktop_file.exists()
    assert backend.statuses()["7z"] == fa.STATUS_OTHER


def test_linux_set_retains_committed_backups_when_generic_mimeapps_write_fails(
    tmp_path, monkeypatch
):
    data_home = tmp_path / "share"
    config_home = tmp_path / "config"
    config_home.mkdir()
    gnome_mimeapps = config_home / "gnome-mimeapps.list"
    gnome_mimeapps.write_text(
        "[Default Applications]\napplication/zip=org.gnome.FileRoller.desktop\n",
        encoding="utf-8",
    )
    generic_mimeapps = config_home / "mimeapps.list"
    exe = tmp_path / "deepunzip-gui"
    exe.write_bytes(b"ELF")
    backend = fa.LinuxBackend(
        executable=exe,
        data_home=data_home,
        config_home=config_home,
        icon_source=None,
        run_update_db=lambda _p: None,
        query_xdg_mime=lambda _m: None,
        desktops=("gnome",),
        available=True,
    )

    real_write = fa.write_text_atomic

    def fail_generic(path: str, content: str) -> None:
        if Path(path) == generic_mimeapps:
            raise OSError("disk full")
        real_write(path, content)

    monkeypatch.setattr(fa, "write_text_atomic", fail_generic)
    outcome = backend.set_defaults(["zip"], {})
    assert outcome.error != ""
    assert (
        outcome.previous_handlers["linux-file:gnome-mimeapps.list:application/zip"]
        == "org.gnome.FileRoller.desktop"
    )
    assert "application/zip=deepunzip-gui.desktop" in gnome_mimeapps.read_text(
        encoding="utf-8"
    )

    # Restore real write and verify unset restores FileRoller instead of deleting it.
    monkeypatch.setattr(fa, "write_text_atomic", real_write)
    unset = backend.unset_defaults(["zip"], outcome.previous_handlers)
    assert unset.error == ""
    assert "application/zip=org.gnome.FileRoller.desktop" in gnome_mimeapps.read_text(
        encoding="utf-8"
    )


def test_linux_unset_preserves_alternative_handlers_when_no_backup_exists(tmp_path):
    data_home = tmp_path / "share"
    config_home = tmp_path / "config"
    (data_home / "applications").mkdir(parents=True)
    config_home.mkdir()
    desktop_file = data_home / "applications" / fa.DESKTOP_ID
    desktop_file.write_text(
        "[Desktop Entry]\nExec=/bin/deepunzip-gui --open %F\n", encoding="utf-8"
    )
    mimeapps = config_home / "mimeapps.list"
    mimeapps.write_text(
        "[Default Applications]\n"
        "application/zip=deepunzip-gui.desktop;preferred.desktop;\n",
        encoding="utf-8",
    )
    exe = tmp_path / "deepunzip-gui"
    exe.write_bytes(b"ELF")
    backend = fa.LinuxBackend(
        executable=exe,
        data_home=data_home,
        config_home=config_home,
        icon_source=None,
        run_update_db=lambda _p: None,
        query_xdg_mime=lambda _m: None,
        available=True,
    )

    unset = backend.unset_defaults(["zip"], {})
    assert unset.error == ""
    assert unset.changed == ("zip",)
    assert "application/zip=preferred.desktop;" in mimeapps.read_text(encoding="utf-8")
    assert not desktop_file.exists()


def test_linux_mutations_abort_when_existing_mimeapps_cannot_be_read(
    tmp_path, monkeypatch
):
    data_home = tmp_path / "share"
    config_home = tmp_path / "config"
    config_home.mkdir()
    mimeapps = config_home / "mimeapps.list"
    original = (
        "[Default Applications]\n"
        "application/zip=org.gnome.FileRoller.desktop\n"
        "text/plain=org.gnome.TextEditor.desktop\n"
    )
    mimeapps.write_text(original, encoding="utf-8")
    exe = tmp_path / "deepunzip-gui"
    exe.write_bytes(b"ELF")
    backend = fa.LinuxBackend(
        executable=exe,
        data_home=data_home,
        config_home=config_home,
        icon_source=None,
        run_update_db=lambda _p: None,
        query_xdg_mime=lambda _m: None,
        available=True,
    )

    real_read_text = Path.read_text

    def deny_mimeapps(self: Path, *args, **kwargs):
        if self == mimeapps:
            raise PermissionError(13, "Permission denied", str(self))
        return real_read_text(self, *args, **kwargs)

    monkeypatch.setattr(Path, "read_text", deny_mimeapps)

    set_out = backend.set_defaults(["zip"], {})
    assert set_out.error != ""
    assert set_out.changed == ()
    assert not (data_home / "applications" / fa.DESKTOP_ID).exists()

    unset_out = backend.unset_defaults(["zip"], {})
    assert unset_out.error != ""
    assert unset_out.changed == ()

    monkeypatch.setattr(Path, "read_text", real_read_text)
    assert mimeapps.read_text(encoding="utf-8") == original


# ------------------------------
# Source-run availability guard
# ------------------------------


@pytest.mark.parametrize("platform_name", ["darwin", "win32", "linux"])
def test_source_run_backend_is_read_only_and_refuses_writes(platform_name):
    backend = fa.system_backend(
        platform=platform_name, frozen=False, executable="/usr/bin/python3"
    )

    assert backend.available is False
    outcome = backend.set_defaults(["zip"], {})
    assert outcome.changed == ()
    assert outcome.error != ""
