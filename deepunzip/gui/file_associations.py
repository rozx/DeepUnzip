"""
Cross-platform default archive extractor registration (macOS, Windows, Linux).
跨平台默认解压缩软件注册（macOS、Windows、Linux），不依赖图形工具包。

All decisions and OS adapters live here with injectable low-level seams, so
every platform's query/set/unset logic is tested without touching the host
machine's real registry, Launch Services, or ~/.local/share.

- macOS: CoreServices / Launch Services (`LSCopyDefaultRoleHandlerForContentType`,
  `LSSetDefaultRoleHandlerForContentType`, `LSCopyAllRoleHandlersForContentType`,
  `UTTypeCreatePreferredIdentifierForTag`, `LSRegisterURL`) for the `.app` bundle.
- Windows: Per-user `HKCU` registry (`Software\\Classes\\DeepUnzip.Archive.<id>`,
  `Software\\DeepUnzip\\Capabilities`, `Software\\RegisteredApplications`,
  `OpenWithProgids`), `AssocQueryStringW`, and `SHChangeNotify`. Never touches
  or forges Windows 10/11 `UserChoice`; instead opens Windows Default Apps
  settings when an existing `UserChoice` requires user confirmation.
- Linux: Per-user XDG `.desktop` entry (`$XDG_DATA_HOME/applications/`) with
  icon (`$XDG_DATA_HOME/icons/hicolor/256x256/apps/`) and `[Default Applications]`
  in `$XDG_CONFIG_HOME/mimeapps.list`, preserving unrelated entries and comments.
"""

import ctypes
import os
import posixpath
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Mapping, Optional, Protocol, Sequence

import deepunzip
from deepunzip.modules import program_folder, seven_zip_runtime
from deepunzip.modules.utils import write_text_atomic

# Must match `scripts/build.py`'s BUNDLE_IDENTIFIER.
BUNDLE_IDENTIFIER = "io.github.rozx.deepunzip"
DESKTOP_ID = "deepunzip-gui.desktop"
DESKTOP_ICON_NAME = "deepunzip-gui"
WINDOWS_APP_NAME = "DeepUnzip"
WINDOWS_PROG_ID_PREFIX = "DeepUnzip.Archive."
WINDOWS_CAPABILITIES_KEY = r"Software\DeepUnzip\Capabilities"
WINDOWS_REGISTERED_APPS_KEY = r"Software\RegisteredApplications"
WINDOWS_DEFAULT_APPS_URL = "ms-settings:defaultapps?registeredAppUser=DeepUnzip"

# Built-in macOS Archive Utility bundle ID and the UTIs macOS natively handles.
MACOS_ARCHIVE_UTILITY = "com.apple.archiveutility"
_MACOS_BUILTIN_ARCHIVE_UTIS = frozenset(
    {
        "public.zip-archive",
        "public.tar-archive",
        "org.gnu.gnu-zip-archive",
        "org.gnu.gnu-zip-tar-archive",
        "public.bzip2-archive",
        "org.tukaani.xz-archive",
        "org.tukaani.tar-xz-archive",
    }
)

STATUS_DEFAULT = "default"
STATUS_PARTIAL = "partial"
STATUS_OTHER = "other"


@dataclass(frozen=True)
class ArchiveFormat:
    """One selectable archive format group offered in Settings."""

    id: str
    label: str
    extensions: tuple[str, ...]
    mimes: tuple[str, ...]
    utis: tuple[str, ...]
    description: str


# The seven everyday archive format groups (disk images .iso/.img/.bin excluded).
ARCHIVE_FORMATS: tuple[ArchiveFormat, ...] = (
    ArchiveFormat(
        id="zip",
        label=".zip",
        extensions=(".zip",),
        mimes=("application/zip",),
        utis=("public.zip-archive",),
        description="ZIP Archive",
    ),
    ArchiveFormat(
        id="7z",
        label=".7z",
        extensions=(".7z",),
        mimes=("application/x-7z-compressed",),
        utis=("org.7-zip.7-zip-archive",),
        description="7-Zip Archive",
    ),
    ArchiveFormat(
        id="rar",
        label=".rar",
        extensions=(".rar",),
        mimes=(
            "application/vnd.rar",
            "application/x-rar",
            "application/x-rar-compressed",
        ),
        utis=("com.rarlab.rar-archive",),
        description="RAR Archive",
    ),
    ArchiveFormat(
        id="tar",
        label=".tar",
        extensions=(".tar",),
        mimes=("application/x-tar",),
        utis=("public.tar-archive",),
        description="TAR Archive",
    ),
    ArchiveFormat(
        id="gz",
        label=".gz / .tgz",
        extensions=(".gz", ".tgz"),
        mimes=("application/gzip", "application/x-compressed-tar"),
        utis=("org.gnu.gnu-zip-archive", "org.gnu.gnu-zip-tar-archive"),
        description="GZIP Archive",
    ),
    ArchiveFormat(
        id="bz2",
        label=".bz2 / .tbz2",
        extensions=(".bz2", ".tbz2"),
        mimes=("application/x-bzip2", "application/x-bzip-compressed-tar"),
        utis=("public.bzip2-archive", "org.bzip.bzip2-tar-archive"),
        description="BZIP2 Archive",
    ),
    ArchiveFormat(
        id="xz",
        label=".xz / .txz",
        extensions=(".xz", ".txz"),
        mimes=("application/x-xz", "application/x-xz-compressed-tar"),
        utis=("org.tukaani.xz-archive", "org.tukaani.tar-xz-archive"),
        description="XZ Archive",
    ),
)

FORMAT_BY_ID: dict[str, ArchiveFormat] = {fmt.id: fmt for fmt in ARCHIVE_FORMATS}


def macos_document_types() -> list[dict[str, Any]]:
    """`CFBundleDocumentTypes` for `DeepUnzip.app/Contents/Info.plist`.

    Every entry uses `LSHandlerRank: Alternate` so installing the bundle
    never hijacks defaults; the catch-all `public.data` / `public.folder`
    entry preserves dragging any file (including cloaked files) or folder
    onto the app icon.
    """
    entries: list[dict[str, Any]] = [
        {
            "CFBundleTypeName": fmt.description,
            "CFBundleTypeRole": "Viewer",
            "LSHandlerRank": "Alternate",
            "LSItemContentTypes": list(fmt.utis),
            "CFBundleTypeExtensions": [ext.lstrip(".") for ext in fmt.extensions],
        }
        for fmt in ARCHIVE_FORMATS
    ]
    entries.append(
        {
            "CFBundleTypeName": "Files and folders",
            "CFBundleTypeRole": "Viewer",
            "LSHandlerRank": "Alternate",
            "LSItemContentTypes": ["public.data", "public.folder"],
        }
    )
    return entries


def macos_imported_types() -> list[dict[str, Any]]:
    """`UTImportedTypeDeclarations` for archive types macOS may not define."""
    return [
        {
            "UTTypeIdentifier": "org.7-zip.7-zip-archive",
            "UTTypeDescription": "7-Zip Archive",
            "UTTypeConformsTo": ["public.data", "public.archive"],
            "UTTypeTagSpecification": {
                "public.filename-extension": ["7z"],
                "public.mime-type": ["application/x-7z-compressed"],
            },
        },
        {
            "UTTypeIdentifier": "com.rarlab.rar-archive",
            "UTTypeDescription": "RAR Archive",
            "UTTypeConformsTo": ["public.data", "public.archive"],
            "UTTypeTagSpecification": {
                "public.filename-extension": ["rar"],
                "public.mime-type": [
                    "application/vnd.rar",
                    "application/x-rar-compressed",
                ],
            },
        },
        {
            "UTTypeIdentifier": "org.bzip.bzip2-tar-archive",
            "UTTypeDescription": "BZIP2 TAR Archive",
            "UTTypeConformsTo": ["public.data", "public.archive"],
            "UTTypeTagSpecification": {
                "public.filename-extension": ["tbz", "tbz2"],
                "public.mime-type": ["application/x-bzip-compressed-tar"],
            },
        },
        {
            "UTTypeIdentifier": "org.tukaani.xz-archive",
            "UTTypeDescription": "XZ Archive",
            "UTTypeConformsTo": ["public.data", "public.archive"],
            "UTTypeTagSpecification": {
                "public.filename-extension": ["xz"],
                "public.mime-type": ["application/x-xz"],
            },
        },
        {
            "UTTypeIdentifier": "org.tukaani.tar-xz-archive",
            "UTTypeDescription": "XZ TAR Archive",
            "UTTypeConformsTo": ["public.data", "public.archive"],
            "UTTypeTagSpecification": {
                "public.filename-extension": ["txz"],
                "public.mime-type": ["application/x-xz-compressed-tar"],
            },
        },
    ]


@dataclass(frozen=True)
class AssociationOutcome:
    """Result of setting or unsetting default associations."""

    changed: tuple[str, ...]
    previous_handlers: dict[str, str]
    needs_system_settings: bool = False
    settings_url: str = ""
    unrestored: tuple[str, ...] = ()
    error: str = ""


class AssociationBackend(Protocol):
    """Platform-specific implementation of default-archiver registration."""

    platform_key: str
    available: bool
    system_settings_url: str

    def statuses(self) -> dict[str, str]: ...

    def set_defaults(
        self, format_ids: Sequence[str], previous: Mapping[str, str]
    ) -> AssociationOutcome: ...

    def unset_defaults(
        self, format_ids: Sequence[str], previous: Mapping[str, str]
    ) -> AssociationOutcome: ...


def _combine_status(matches: Sequence[bool]) -> str:
    if matches and all(matches):
        return STATUS_DEFAULT
    if any(matches):
        return STATUS_PARTIAL
    return STATUS_OTHER


def _valid_formats(format_ids: Sequence[str]) -> list[ArchiveFormat]:
    seen: set[str] = set()
    chosen: list[ArchiveFormat] = []
    for fid in format_ids:
        fmt = FORMAT_BY_ID.get(fid)
        if fmt is not None and fid not in seen:
            seen.add(fid)
            chosen.append(fmt)
    return chosen


def _unavailable_outcome(previous: Mapping[str, str]) -> AssociationOutcome:
    return AssociationOutcome(
        changed=(),
        previous_handlers=dict(previous),
        error="Default archiver registration requires the packaged application.",
    )


# ------------------------------
# Linux (Freedesktop / XDG)
# ------------------------------


def escape_desktop_exec(path: str) -> str:
    """Quote and escape an executable path for a `.desktop` `Exec=` value.

    Freedesktop desktop entries apply two escaping layers:
    1. Exec argument quoting inside `"..."` (`\\`, `"`, `$`, `` ` `` escaped
       with `\\`, and `%` doubled as `%%`).
    2. `.desktop` `string` value escaping (`\\` doubled as `\\\\`, plus
       control whitespace), which parsers like GIO apply before splitting
       the `Exec=` command line.
    """
    exec_arg = (
        path.replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("$", "\\$")
        .replace("`", "\\`")
        .replace("%", "%%")
    )
    quoted = f'"{exec_arg}"'
    return (
        quoted.replace("\\", "\\\\")
        .replace("\n", "\\n")
        .replace("\r", "\\r")
        .replace("\t", "\\t")
    )


def _parse_mimeapps_section(text: str, section_name: str) -> dict[str, str]:
    """Read key=value entries of one `[Section]` in `mimeapps.list`."""
    entries: dict[str, str] = {}
    in_section = False
    target = f"[{section_name}]"
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith(";"):
            continue
        if line.startswith("[") and line.endswith("]"):
            in_section = line == target
            continue
        if in_section and "=" in line:
            key, value = line.split("=", 1)
            entries[key.strip()] = value.strip()
    return entries


def _update_mimeapps_section(
    text: str, section_name: str, updates: Mapping[str, Optional[str]]
) -> str:
    """Update keys in `[section_name]` while preserving comments and other sections."""
    if not updates:
        return text
    remaining = dict(updates)
    target = f"[{section_name}]"
    lines = text.splitlines()
    out: list[str] = []
    in_section = False
    found_section = False

    def flush_remaining() -> None:
        for key, value in list(remaining.items()):
            if value is not None:
                out.append(f"{key}={value}")
        remaining.clear()

    for raw in lines:
        stripped = raw.strip()
        if stripped.startswith("[") and stripped.endswith("]"):
            if in_section:
                flush_remaining()
            in_section = stripped == target
            if in_section:
                found_section = True
            out.append(raw)
            continue
        if in_section and "=" in stripped and not stripped.startswith(("#", ";")):
            key = stripped.split("=", 1)[0].strip()
            if key in remaining:
                new_value = remaining.pop(key)
                if new_value is not None:
                    out.append(f"{key}={new_value}")
                continue
        out.append(raw)

    if in_section:
        flush_remaining()
    elif any(value is not None for value in remaining.values()):
        if out and out[-1].strip():
            out.append("")
        if not found_section:
            out.append(target)
        flush_remaining()

    return ("\n".join(out) + "\n") if out else ""


def _first_desktop_id(value: str) -> str:
    for item in value.split(";"):
        token = item.strip()
        if token:
            return token
    return ""


def _drop_desktop_id(value: str, desktop_id: str) -> Optional[str]:
    kept = [
        token
        for item in value.split(";")
        if (token := item.strip()) and token != desktop_id
    ]
    return (";".join(kept) + ";") if kept else None


def _xdg_dir(env: Mapping[str, str], variable: str, fallback: Path) -> Path:
    value = env.get(variable, "")
    return Path(value) if posixpath.isabs(value) else fallback


def _run_update_desktop_database(applications_dir: Path) -> None:
    tool = shutil.which("update-desktop-database")
    if tool is None:
        return
    try:
        subprocess.run(
            [tool, str(applications_dir)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=10,
            **seven_zip_runtime.child_process_options(),
        )
    except (OSError, subprocess.SubprocessError):
        pass


def _query_xdg_mime(mime: str) -> Optional[str]:
    tool = shutil.which("xdg-mime")
    if tool is None:
        return None
    try:
        done = subprocess.run(
            [tool, "query", "default", mime],
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
            timeout=5,
            **seven_zip_runtime.child_process_options(),
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if done.returncode != 0:
        return None
    result = done.stdout.strip()
    return result or None


def _bundled_icon_path() -> Optional[Path]:
    path = Path(deepunzip.__file__).resolve().parent.parent / "icons" / "app_icon.png"
    return path if path.is_file() else None


def _xdg_desktops(environ: Mapping[str, str]) -> tuple[str, ...]:
    """Lowercased desktop identifiers from `$XDG_CURRENT_DESKTOP`, in order."""
    seen: list[str] = []
    for raw in environ.get("XDG_CURRENT_DESKTOP", "").split(":"):
        name = raw.strip().lower()
        if name and name not in seen:
            seen.append(name)
    return tuple(seen)


class LinuxBackend:
    """Freedesktop `.desktop` + `mimeapps.list` default-archiver backend."""

    platform_key = "linux"
    system_settings_url = ""

    def __init__(
        self,
        executable: Optional[Path],
        data_home: Path,
        config_home: Path,
        icon_source: Optional[Path] = None,
        run_update_db: Optional[Callable[[Path], None]] = None,
        query_xdg_mime: Optional[Callable[[str], Optional[str]]] = None,
        desktops: Sequence[str] = (),
        available: bool = True,
    ) -> None:
        self._executable = executable
        self._data_home = data_home
        self._config_home = config_home
        self._icon_source = icon_source
        self._run_update_db = run_update_db or _run_update_desktop_database
        self._query_xdg_mime = query_xdg_mime or _query_xdg_mime
        self._desktops = tuple(
            dict.fromkeys(d.strip().lower() for d in desktops if d.strip())
        )
        self.available = available and executable is not None

    @property
    def _desktop_path(self) -> Path:
        return self._data_home / "applications" / DESKTOP_ID

    @property
    def _icon_path(self) -> Path:
        return (
            self._data_home
            / "icons"
            / "hicolor"
            / "256x256"
            / "apps"
            / f"{DESKTOP_ICON_NAME}.png"
        )

    @property
    def _mimeapps_path(self) -> Path:
        return self._config_home / "mimeapps.list"

    def _desktop_config_mimeapps_paths(self) -> tuple[Path, ...]:
        """Higher-priority `$XDG_CONFIG_HOME/$desktop-mimeapps.list` paths."""
        return tuple(
            self._config_home / f"{desktop}-mimeapps.list" for desktop in self._desktops
        )

    def _read_mimeapps_paths(self) -> tuple[Path, ...]:
        """User `mimeapps.list` files in Freedesktop precedence order."""
        legacy_dir = self._data_home / "applications"
        ordered = (
            *self._desktop_config_mimeapps_paths(),
            self._mimeapps_path,
            *(legacy_dir / f"{desktop}-mimeapps.list" for desktop in self._desktops),
            legacy_dir / "mimeapps.list",
        )
        return tuple(dict.fromkeys(ordered))

    @staticmethod
    def _read_file(path: Path) -> str:
        try:
            return path.read_text(encoding="utf-8")
        except (OSError, UnicodeError):
            return ""

    @staticmethod
    def _read_file_strict(path: Path) -> str:
        """Read an existing MIME file, returning empty only when missing.

        Permission errors and decode errors propagate so mutations never
        clobber an unreadable configuration file.
        """
        try:
            return path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return ""

    def _file_backup_key(self, path: Path, mime: str) -> str:
        if path == self._mimeapps_path:
            return f"linux:{mime}"
        if path.parent == self._config_home:
            return f"linux-file:{path.name}:{mime}"
        return f"linux-legacy:{path.name}:{mime}"

    def statuses(self) -> dict[str, str]:
        if not self._desktop_path.is_file():
            return {fmt.id: STATUS_OTHER for fmt in ARCHIVE_FORMATS}
        # Parse user-level mimeapps files in exact Freedesktop precedence order
        # (desktop-specific config files before generic `mimeapps.list`).
        layered_defaults = [
            _parse_mimeapps_section(self._read_file(path), "Default Applications")
            for path in self._read_mimeapps_paths()
            if path.is_file()
        ]
        result: dict[str, str] = {}
        for fmt in ARCHIVE_FORMATS:
            matches: list[bool] = []
            for mime in fmt.mimes:
                queried = self._query_xdg_mime(mime)
                if queried:
                    handler = _first_desktop_id(queried)
                else:
                    handler = ""
                    for defaults in layered_defaults:
                        raw = defaults.get(mime)
                        if raw is not None:
                            handler = _first_desktop_id(raw)
                            if handler:
                                break
                matches.append(handler == DESKTOP_ID)
            result[fmt.id] = _combine_status(matches)
        return result

    def set_defaults(
        self, format_ids: Sequence[str], previous: Mapping[str, str]
    ) -> AssociationOutcome:
        if not self.available or self._executable is None:
            return _unavailable_outcome(previous)
        chosen = _valid_formats(format_ids)
        if not chosen:
            return AssociationOutcome((), dict(previous))
        committed_prev = dict(previous)
        target_mimes = [mime for fmt in chosen for mime in fmt.mimes]
        try:
            # Read every existing file strictly before touching disk so an
            # unreadable configuration file aborts cleanly without clobbering.
            desktop_texts: list[tuple[Path, str]] = [
                (path, self._read_file_strict(path))
                for path in self._desktop_config_mimeapps_paths()
                if path.is_file()
            ]
            generic_text = self._read_file_strict(self._mimeapps_path)

            self._install_desktop_entry()
            # Update any existing desktop-specific config file that defines one
            # of these MIME types so it does not shadow generic `mimeapps.list`.
            for path, text in desktop_texts:
                current_defaults = _parse_mimeapps_section(text, "Default Applications")
                updates: dict[str, Optional[str]] = {}
                staged_prev = dict(committed_prev)
                for mime in target_mimes:
                    if mime not in current_defaults:
                        continue
                    existing = current_defaults[mime]
                    first = _first_desktop_id(existing)
                    key = self._file_backup_key(path, mime)
                    if first != DESKTOP_ID:
                        if existing:
                            staged_prev[key] = existing
                        else:
                            staged_prev.pop(key, None)
                    elif key not in staged_prev:
                        fallback = _drop_desktop_id(existing, DESKTOP_ID)
                        if fallback:
                            staged_prev[key] = fallback
                    updates[mime] = DESKTOP_ID
                if updates:
                    updated = _update_mimeapps_section(
                        text, "Default Applications", updates
                    )
                    write_text_atomic(str(path), updated)
                    committed_prev = staged_prev

            current_defaults = _parse_mimeapps_section(
                generic_text, "Default Applications"
            )
            generic_updates: dict[str, Optional[str]] = {}
            staged_prev = dict(committed_prev)
            for mime in target_mimes:
                existing = current_defaults.get(mime, "")
                first = _first_desktop_id(existing)
                key = self._file_backup_key(self._mimeapps_path, mime)
                if first != DESKTOP_ID:
                    if existing:
                        staged_prev[key] = existing
                    else:
                        staged_prev.pop(key, None)
                elif key not in staged_prev:
                    fallback = _drop_desktop_id(existing, DESKTOP_ID)
                    if fallback:
                        staged_prev[key] = fallback
                generic_updates[mime] = DESKTOP_ID
            updated = _update_mimeapps_section(
                generic_text, "Default Applications", generic_updates
            )
            self._mimeapps_path.parent.mkdir(parents=True, exist_ok=True)
            write_text_atomic(str(self._mimeapps_path), updated)
            committed_prev = staged_prev
        except (OSError, UnicodeError) as exc:
            detail = (
                exc.strerror if isinstance(exc, OSError) and exc.strerror else str(exc)
            )
            return AssociationOutcome((), committed_prev, error=detail)
        self._run_update_db(self._desktop_path.parent)
        effective = self.statuses()
        applied = tuple(
            fmt.id for fmt in chosen if effective.get(fmt.id) == STATUS_DEFAULT
        )
        not_applied = [
            fmt.label for fmt in chosen if effective.get(fmt.id) != STATUS_DEFAULT
        ]
        return AssociationOutcome(
            changed=applied,
            previous_handlers=committed_prev,
            error=", ".join(not_applied),
        )

    def unset_defaults(
        self, format_ids: Sequence[str], previous: Mapping[str, str]
    ) -> AssociationOutcome:
        if not self.available:
            return _unavailable_outcome(previous)
        chosen = _valid_formats(format_ids)
        if not chosen:
            return AssociationOutcome((), dict(previous))
        committed_prev = dict(previous)
        changed_ids: set[str] = set()
        mimeapps_paths = self._read_mimeapps_paths()
        try:
            # Read all existing MIME files strictly before modifying anything.
            readable_texts: list[tuple[Path, str]] = []
            for path in mimeapps_paths:
                is_generic = path == self._mimeapps_path
                if not is_generic and not path.is_file():
                    continue
                readable_texts.append((path, self._read_file_strict(path)))

            remaining_texts: dict[Path, str] = {}
            for path, text in readable_texts:
                current_defaults = _parse_mimeapps_section(text, "Default Applications")
                current_added = _parse_mimeapps_section(text, "Added Associations")
                default_updates: dict[str, Optional[str]] = {}
                added_updates: dict[str, Optional[str]] = {}
                staged_prev = dict(committed_prev)
                file_changed_ids: set[str] = set()
                for fmt in chosen:
                    for mime in fmt.mimes:
                        key = self._file_backup_key(path, mime)
                        saved = staged_prev.pop(key, None)
                        existing = current_defaults.get(mime, "")
                        if _first_desktop_id(existing) == DESKTOP_ID:
                            if saved and _first_desktop_id(saved) != DESKTOP_ID:
                                default_updates[mime] = saved
                            else:
                                default_updates[mime] = _drop_desktop_id(
                                    existing, DESKTOP_ID
                                )
                            file_changed_ids.add(fmt.id)
                        added = current_added.get(mime, "")
                        if DESKTOP_ID in added:
                            added_updates[mime] = _drop_desktop_id(added, DESKTOP_ID)
                if not default_updates and not added_updates:
                    remaining_texts[path] = text
                    committed_prev = staged_prev
                    continue
                updated = _update_mimeapps_section(
                    text, "Default Applications", default_updates
                )
                updated = _update_mimeapps_section(
                    updated, "Added Associations", added_updates
                )
                if path.exists() or updated:
                    path.parent.mkdir(parents=True, exist_ok=True)
                    write_text_atomic(str(path), updated)
                remaining_texts[path] = updated
                committed_prev = staged_prev
                changed_ids.update(file_changed_ids)

            still_used = False
            for text in remaining_texts.values():
                remaining_defaults = _parse_mimeapps_section(
                    text, "Default Applications"
                )
                if any(
                    _first_desktop_id(remaining_defaults.get(mime, "")) == DESKTOP_ID
                    for fmt in ARCHIVE_FORMATS
                    for mime in fmt.mimes
                ):
                    still_used = True
                    break
            if not still_used:
                self._remove_desktop_entry()
        except (OSError, UnicodeError) as exc:
            detail = (
                exc.strerror if isinstance(exc, OSError) and exc.strerror else str(exc)
            )
            return AssociationOutcome((), committed_prev, error=detail)
        self._run_update_db(self._desktop_path.parent)
        changed = tuple(fmt.id for fmt in chosen if fmt.id in changed_ids)
        return AssociationOutcome(changed=changed, previous_handlers=committed_prev)

    def _install_desktop_entry(self) -> None:
        assert self._executable is not None
        self._desktop_path.parent.mkdir(parents=True, exist_ok=True)
        icon_line = DESKTOP_ICON_NAME
        if self._icon_source is not None and self._icon_source.is_file():
            self._icon_path.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(self._icon_source, self._icon_path)
        all_mimes = ";".join(mime for fmt in ARCHIVE_FORMATS for mime in fmt.mimes)
        content = (
            "[Desktop Entry]\n"
            "Type=Application\n"
            "Name=DeepUnzip\n"
            "Comment=Extract nested and password-protected archives\n"
            f"Exec={escape_desktop_exec(str(self._executable))} --open %F\n"
            f"Icon={icon_line}\n"
            "Terminal=false\n"
            "Categories=Utility;Archiving;Compression;\n"
            f"MimeType={all_mimes};\n"
            "StartupWMClass=deepunzip-gui\n"
        )
        write_text_atomic(str(self._desktop_path), content)

    def _remove_desktop_entry(self) -> None:
        for path in (self._desktop_path, self._icon_path):
            try:
                path.unlink()
            except FileNotFoundError:
                pass


# ------------------------------
# Windows (HKCU + SHChangeNotify + AssocQueryStringW)
# ------------------------------


class WindowsRegistry(Protocol):
    """Low-level Windows registry and Shell association seam."""

    def get_value(self, subkey: str, name: str = "") -> Optional[str]: ...

    def set_value(self, subkey: str, name: str, value: str) -> None: ...

    def delete_value(self, subkey: str, name: str) -> None: ...

    def delete_tree(self, subkey: str) -> None: ...

    def list_values(self, subkey: str) -> dict[str, str]: ...

    def query_assoc_executable(self, ext: str) -> Optional[str]: ...

    def user_choice_progid(self, ext: str) -> Optional[str]: ...

    def notify_assoc_changed(self) -> None: ...


def _winreg() -> Any:
    import winreg

    return winreg


class _WinRegAdapter:
    """Real `HKCU` winreg + shlwapi/shell32 adapter on Windows."""

    def get_value(self, subkey: str, name: str = "") -> Optional[str]:
        winreg = _winreg()
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey) as key:
                value, _kind = winreg.QueryValueEx(key, name)
                return str(value) if isinstance(value, str) else None
        except OSError:
            return None

    def set_value(self, subkey: str, name: str, value: str) -> None:
        winreg = _winreg()
        with winreg.CreateKey(winreg.HKEY_CURRENT_USER, subkey) as key:
            winreg.SetValueEx(key, name, 0, winreg.REG_SZ, value)

    def delete_value(self, subkey: str, name: str) -> None:
        winreg = _winreg()
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER, subkey, 0, winreg.KEY_SET_VALUE
            ) as key:
                winreg.DeleteValue(key, name)
        except FileNotFoundError:
            pass
        except OSError:
            pass

    def delete_tree(self, subkey: str) -> None:
        winreg = _winreg()
        try:
            with winreg.OpenKey(
                winreg.HKEY_CURRENT_USER,
                subkey,
                0,
                winreg.KEY_READ | winreg.KEY_WRITE,
            ) as key:
                children: list[str] = []
                index = 0
                while True:
                    try:
                        children.append(str(winreg.EnumKey(key, index)))
                        index += 1
                    except OSError:
                        break
            for child in children:
                self.delete_tree(f"{subkey}\\{child}")
            winreg.DeleteKey(winreg.HKEY_CURRENT_USER, subkey)
        except FileNotFoundError:
            pass
        except OSError:
            pass

    def list_values(self, subkey: str) -> dict[str, str]:
        winreg = _winreg()
        values: dict[str, str] = {}
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, subkey) as key:
                index = 0
                while True:
                    try:
                        name, value, _kind = winreg.EnumValue(key, index)
                        if isinstance(value, str):
                            values[str(name)] = value
                        index += 1
                    except OSError:
                        break
        except OSError:
            pass
        return values

    def query_assoc_executable(self, ext: str) -> Optional[str]:
        # ASSOCF_NONE = 0, ASSOCSTR_EXECUTABLE = 2
        try:
            shlwapi = getattr(ctypes, "windll").shlwapi
            size = ctypes.c_uint32(0)
            shlwapi.AssocQueryStringW(0, 2, ext, "open", None, ctypes.byref(size))
            if size.value == 0:
                return None
            buf = ctypes.create_unicode_buffer(size.value)
            hr = int(
                shlwapi.AssocQueryStringW(0, 2, ext, "open", buf, ctypes.byref(size))
            )
            return str(buf.value) if hr == 0 and buf.value else None
        except Exception:
            return None

    def user_choice_progid(self, ext: str) -> Optional[str]:
        # Windows 11 24H2+ uses UserChoiceLatest\ProgId; earlier uses UserChoice.
        base = rf"Software\Microsoft\Windows\CurrentVersion\Explorer\FileExts\{ext}"
        latest = self.get_value(rf"{base}\UserChoiceLatest\ProgId", "ProgId")
        if latest:
            return latest
        return self.get_value(rf"{base}\UserChoice", "ProgId")

    def notify_assoc_changed(self) -> None:
        # SHCNE_ASSOCCHANGED = 0x08000000, SHCNF_IDLIST = 0x0000
        try:
            shell32 = getattr(ctypes, "windll").shell32
            shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
        except Exception:
            pass


def _norm_win_path(path: str) -> str:
    return path.strip().strip('"').replace("/", "\\").lower()


class WindowsBackend:
    """Per-user HKCU file-association backend for Windows 10/11."""

    platform_key = "windows"
    system_settings_url = WINDOWS_DEFAULT_APPS_URL

    def __init__(
        self,
        executable: Optional[Path],
        registry: Optional[WindowsRegistry] = None,
        available: bool = True,
    ) -> None:
        self._executable = executable
        self._reg: WindowsRegistry = registry or _WinRegAdapter()
        self.available = available and executable is not None

    @staticmethod
    def _prog_id(fmt_id: str) -> str:
        return f"{WINDOWS_PROG_ID_PREFIX}{fmt_id}"

    def _is_ext_default(self, fmt: ArchiveFormat, ext: str) -> bool:
        expected_prog = self._prog_id(fmt.id)
        choice = self._reg.user_choice_progid(ext)
        if choice is not None:
            if choice.lower() != expected_prog.lower():
                return False
            # Confirm our ProgID still exists (and matches this executable if known).
            cmd = self._reg.get_value(
                rf"Software\Classes\{expected_prog}\shell\open\command", ""
            )
            if not cmd:
                return False
            if self._executable is None:
                return True
            return _norm_win_path(str(self._executable)) in _norm_win_path(cmd)
        assoc_exe = self._reg.query_assoc_executable(ext)
        if assoc_exe and self._executable is not None:
            return _norm_win_path(assoc_exe) == _norm_win_path(str(self._executable))
        hkcu_default = self._reg.get_value(rf"Software\Classes\{ext}", "")
        return bool(hkcu_default and hkcu_default.lower() == expected_prog.lower())

    def statuses(self) -> dict[str, str]:
        return {
            fmt.id: _combine_status(
                [self._is_ext_default(fmt, ext) for ext in fmt.extensions]
            )
            for fmt in ARCHIVE_FORMATS
        }

    def set_defaults(
        self, format_ids: Sequence[str], previous: Mapping[str, str]
    ) -> AssociationOutcome:
        if not self.available or self._executable is None:
            return _unavailable_outcome(previous)
        chosen = _valid_formats(format_ids)
        if not chosen:
            return AssociationOutcome((), dict(previous))
        prev = dict(previous)
        exe_str = str(self._executable)
        command = f'"{exe_str}" --open "%1"'
        app_key = rf"Software\Classes\Applications\{self._executable.name}"
        needs_settings = False
        try:
            self._reg.set_value(rf"{app_key}\shell\open\command", "", command)
            self._reg.set_value(
                WINDOWS_CAPABILITIES_KEY, "ApplicationName", WINDOWS_APP_NAME
            )
            self._reg.set_value(
                WINDOWS_CAPABILITIES_KEY,
                "ApplicationDescription",
                "Extract nested and password-protected archives",
            )
            self._reg.set_value(
                WINDOWS_REGISTERED_APPS_KEY,
                WINDOWS_APP_NAME,
                WINDOWS_CAPABILITIES_KEY,
            )
            for fmt in chosen:
                prog_id = self._prog_id(fmt.id)
                prog_key = rf"Software\Classes\{prog_id}"
                self._reg.set_value(prog_key, "", fmt.description)
                self._reg.set_value(rf"{prog_key}\DefaultIcon", "", f'"{exe_str}",0')
                self._reg.set_value(rf"{prog_key}\shell\open\command", "", command)
                for ext in fmt.extensions:
                    self._reg.set_value(rf"{app_key}\SupportedTypes", ext, "")
                    self._reg.set_value(
                        rf"{WINDOWS_CAPABILITIES_KEY}\FileAssociations", ext, prog_id
                    )
                    self._reg.set_value(
                        rf"Software\Classes\{ext}\OpenWithProgids", prog_id, ""
                    )
                    choice = self._reg.user_choice_progid(ext)
                    if choice is None:
                        existing = self._reg.get_value(rf"Software\Classes\{ext}", "")
                        key = f"windows:{ext}"
                        is_ours = bool(
                            existing
                            and existing.lower().startswith(
                                WINDOWS_PROG_ID_PREFIX.lower()
                            )
                        )
                        self._reg.set_value(rf"Software\Classes\{ext}", "", prog_id)
                        if not is_ours:
                            if existing:
                                prev[key] = existing
                            else:
                                prev.pop(key, None)
                    elif choice.lower() != prog_id.lower():
                        needs_settings = True
        except OSError as exc:
            return AssociationOutcome((), prev, error=exc.strerror or str(exc))
        self._reg.notify_assoc_changed()
        return AssociationOutcome(
            changed=tuple(fmt.id for fmt in chosen),
            previous_handlers=prev,
            needs_system_settings=needs_settings,
            settings_url=WINDOWS_DEFAULT_APPS_URL,
        )

    def unset_defaults(
        self, format_ids: Sequence[str], previous: Mapping[str, str]
    ) -> AssociationOutcome:
        if not self.available or self._executable is None:
            return _unavailable_outcome(previous)
        chosen = _valid_formats(format_ids)
        if not chosen:
            return AssociationOutcome((), dict(previous))
        prev = dict(previous)
        app_key = rf"Software\Classes\Applications\{self._executable.name}"
        needs_settings = False
        changed: list[str] = []
        try:
            for fmt in chosen:
                prog_id = self._prog_id(fmt.id)
                keep_prog_id = False
                fmt_changed = False
                for ext in fmt.extensions:
                    choice = self._reg.user_choice_progid(ext)
                    if choice and choice.lower() == prog_id.lower():
                        # Windows protects UserChoice with a hash: retain our
                        # ProgID, Capabilities and RegisteredApplications entry
                        # so Default Apps can open DeepUnzip's page and the
                        # extension stays valid until the user reassigns it.
                        needs_settings = True
                        keep_prog_id = True
                        continue
                    self._reg.delete_value(
                        rf"Software\Classes\{ext}\OpenWithProgids", prog_id
                    )
                    self._reg.delete_value(
                        rf"{WINDOWS_CAPABILITIES_KEY}\FileAssociations", ext
                    )
                    self._reg.delete_value(rf"{app_key}\SupportedTypes", ext)
                    key = f"windows:{ext}"
                    saved = prev.get(key)
                    existing = self._reg.get_value(rf"Software\Classes\{ext}", "")
                    if existing and existing.lower() == prog_id.lower():
                        if saved:
                            self._reg.set_value(rf"Software\Classes\{ext}", "", saved)
                        else:
                            self._reg.delete_value(rf"Software\Classes\{ext}", "")
                    prev.pop(key, None)
                    fmt_changed = True
                if not keep_prog_id:
                    self._reg.delete_tree(rf"Software\Classes\{prog_id}")
                if fmt_changed:
                    changed.append(fmt.id)

            remaining = self._reg.list_values(
                rf"{WINDOWS_CAPABILITIES_KEY}\FileAssociations"
            )
            if not remaining:
                self._reg.delete_value(WINDOWS_REGISTERED_APPS_KEY, WINDOWS_APP_NAME)
                self._reg.delete_tree(WINDOWS_CAPABILITIES_KEY)
                self._reg.delete_tree(app_key)
        except OSError as exc:
            return AssociationOutcome((), prev, error=exc.strerror or str(exc))
        self._reg.notify_assoc_changed()
        return AssociationOutcome(
            changed=tuple(changed),
            previous_handlers=prev,
            needs_system_settings=needs_settings,
            settings_url=WINDOWS_DEFAULT_APPS_URL,
        )


# ------------------------------
# macOS (Launch Services via CoreServices ctypes)
# ------------------------------


class LaunchServices(Protocol):
    """Low-level macOS Launch Services seam."""

    def register_bundle(self, bundle: Path) -> None: ...

    def preferred_uti_for_extension(self, ext_no_dot: str) -> Optional[str]: ...

    def default_handler(self, uti: str) -> Optional[str]: ...

    def all_handlers(self, uti: str) -> list[str]: ...

    def set_default_handler(self, uti: str, bundle_id: str) -> int: ...


class _CoreServicesAdapter:
    """Real CoreFoundation + CoreServices/LaunchServices ctypes bridge on macOS."""

    _UTF8 = 0x08000100
    _ROLES_ALL = 0xFFFFFFFF

    def __init__(self) -> None:
        self._cf: Any = None
        self._cs: Any = None

    def _load(self) -> tuple[Any, Any]:
        if self._cf is not None and self._cs is not None:
            return self._cf, self._cs
        cf = ctypes.CDLL(
            "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
        )
        cs = ctypes.CDLL(
            "/System/Library/Frameworks/CoreServices.framework/CoreServices"
        )
        vp = ctypes.c_void_p
        cf.CFStringCreateWithCString.argtypes = [vp, ctypes.c_char_p, ctypes.c_uint32]
        cf.CFStringCreateWithCString.restype = vp
        cf.CFStringGetCString.argtypes = [
            vp,
            ctypes.c_char_p,
            ctypes.c_long,
            ctypes.c_uint32,
        ]
        cf.CFStringGetCString.restype = ctypes.c_bool
        cf.CFRelease.argtypes = [vp]
        cf.CFRelease.restype = None
        cf.CFArrayGetCount.argtypes = [vp]
        cf.CFArrayGetCount.restype = ctypes.c_long
        cf.CFArrayGetValueAtIndex.argtypes = [vp, ctypes.c_long]
        cf.CFArrayGetValueAtIndex.restype = vp
        cf.CFURLCreateFromFileSystemRepresentation.argtypes = [
            vp,
            ctypes.c_char_p,
            ctypes.c_long,
            ctypes.c_bool,
        ]
        cf.CFURLCreateFromFileSystemRepresentation.restype = vp

        cs.LSRegisterURL.argtypes = [vp, ctypes.c_bool]
        cs.LSRegisterURL.restype = ctypes.c_int32
        cs.LSCopyDefaultRoleHandlerForContentType.argtypes = [vp, ctypes.c_uint32]
        cs.LSCopyDefaultRoleHandlerForContentType.restype = vp
        cs.LSCopyAllRoleHandlersForContentType.argtypes = [vp, ctypes.c_uint32]
        cs.LSCopyAllRoleHandlersForContentType.restype = vp
        cs.LSSetDefaultRoleHandlerForContentType.argtypes = [vp, ctypes.c_uint32, vp]
        cs.LSSetDefaultRoleHandlerForContentType.restype = ctypes.c_int32
        cs.UTTypeCreatePreferredIdentifierForTag.argtypes = [vp, vp, vp]
        cs.UTTypeCreatePreferredIdentifierForTag.restype = vp

        self._cf, self._cs = cf, cs
        return cf, cs

    def _cfstr(self, text: str) -> Any:
        cf, _ = self._load()
        return cf.CFStringCreateWithCString(None, text.encode("utf-8"), self._UTF8)

    def _pystr(self, ref: Any) -> Optional[str]:
        if not ref:
            return None
        cf, _ = self._load()
        buf = ctypes.create_string_buffer(1024)
        if not cf.CFStringGetCString(ref, buf, len(buf), self._UTF8):
            return None
        return buf.value.decode("utf-8", errors="replace")

    def register_bundle(self, bundle: Path) -> None:
        try:
            cf, cs = self._load()
            raw = os.fsencode(str(bundle))
            url = cf.CFURLCreateFromFileSystemRepresentation(None, raw, len(raw), True)
            if url:
                try:
                    cs.LSRegisterURL(url, True)
                finally:
                    cf.CFRelease(url)
        except Exception:
            pass

    def preferred_uti_for_extension(self, ext_no_dot: str) -> Optional[str]:
        try:
            cf, cs = self._load()
            tag_class = self._cfstr("public.filename-extension")
            ext_ref = self._cfstr(ext_no_dot)
            try:
                uti_ref = cs.UTTypeCreatePreferredIdentifierForTag(
                    tag_class, ext_ref, None
                )
                if not uti_ref:
                    return None
                try:
                    return self._pystr(uti_ref)
                finally:
                    cf.CFRelease(uti_ref)
            finally:
                if tag_class:
                    cf.CFRelease(tag_class)
                if ext_ref:
                    cf.CFRelease(ext_ref)
        except Exception:
            return None

    def default_handler(self, uti: str) -> Optional[str]:
        try:
            cf, cs = self._load()
            uti_ref = self._cfstr(uti)
            try:
                handler_ref = cs.LSCopyDefaultRoleHandlerForContentType(
                    uti_ref, self._ROLES_ALL
                )
                if not handler_ref:
                    return None
                try:
                    return self._pystr(handler_ref)
                finally:
                    cf.CFRelease(handler_ref)
            finally:
                if uti_ref:
                    cf.CFRelease(uti_ref)
        except Exception:
            return None

    def all_handlers(self, uti: str) -> list[str]:
        try:
            cf, cs = self._load()
            uti_ref = self._cfstr(uti)
            try:
                arr = cs.LSCopyAllRoleHandlersForContentType(uti_ref, self._ROLES_ALL)
                if not arr:
                    return []
                try:
                    count = int(cf.CFArrayGetCount(arr))
                    items: list[str] = []
                    for i in range(count):
                        item = self._pystr(cf.CFArrayGetValueAtIndex(arr, i))
                        if item:
                            items.append(item)
                    return items
                finally:
                    cf.CFRelease(arr)
            finally:
                if uti_ref:
                    cf.CFRelease(uti_ref)
        except Exception:
            return []

    def set_default_handler(self, uti: str, bundle_id: str) -> int:
        cf, cs = self._load()
        uti_ref = self._cfstr(uti)
        bid_ref = self._cfstr(bundle_id)
        try:
            return int(
                cs.LSSetDefaultRoleHandlerForContentType(
                    uti_ref, self._ROLES_ALL, bid_ref
                )
            )
        finally:
            if uti_ref:
                cf.CFRelease(uti_ref)
            if bid_ref:
                cf.CFRelease(bid_ref)


class MacOSBackend:
    """Launch Services default-archiver backend for macOS."""

    platform_key = "macos"
    system_settings_url = ""

    def __init__(
        self,
        bundle_path: Optional[Path],
        bundle_id: str = BUNDLE_IDENTIFIER,
        ls: Optional[LaunchServices] = None,
        available: bool = True,
    ) -> None:
        self._bundle_path = bundle_path
        self._bundle_id = bundle_id
        self._ls: LaunchServices = ls or _CoreServicesAdapter()
        self.available = available and bundle_path is not None

    def _is_ours(self, handler: Optional[str]) -> bool:
        return bool(handler and handler.lower() == self._bundle_id.lower())

    def _utis_for_format(self, fmt: ArchiveFormat) -> tuple[str, ...]:
        utis = list(fmt.utis)
        for ext in fmt.extensions:
            resolved = self._ls.preferred_uti_for_extension(ext.lstrip("."))
            if resolved and not resolved.startswith("dyn.") and resolved not in utis:
                utis.append(resolved)
        return tuple(utis)

    def statuses(self) -> dict[str, str]:
        return {
            fmt.id: _combine_status(
                [
                    self._is_ours(self._ls.default_handler(uti))
                    for uti in self._utis_for_format(fmt)
                ]
            )
            for fmt in ARCHIVE_FORMATS
        }

    def set_defaults(
        self, format_ids: Sequence[str], previous: Mapping[str, str]
    ) -> AssociationOutcome:
        if not self.available or self._bundle_path is None:
            return _unavailable_outcome(previous)
        chosen = _valid_formats(format_ids)
        if not chosen:
            return AssociationOutcome((), dict(previous))
        prev = dict(previous)
        self._ls.register_bundle(self._bundle_path)
        changed: list[str] = []
        errors: list[str] = []
        for fmt in chosen:
            fmt_ok = True
            for uti in self._utis_for_format(fmt):
                current = self._ls.default_handler(uti)
                key = f"macos:{uti}"
                status = self._ls.set_default_handler(uti, self._bundle_id)
                if status == 0:
                    if not self._is_ours(current):
                        if current:
                            prev[key] = current
                        else:
                            prev.pop(key, None)
                else:
                    fmt_ok = False
                    errors.append(f"{fmt.label} ({status})")
            if fmt_ok:
                changed.append(fmt.id)
        return AssociationOutcome(
            changed=tuple(changed),
            previous_handlers=prev,
            error=", ".join(errors),
        )

    def unset_defaults(
        self, format_ids: Sequence[str], previous: Mapping[str, str]
    ) -> AssociationOutcome:
        if not self.available:
            return _unavailable_outcome(previous)
        chosen = _valid_formats(format_ids)
        if not chosen:
            return AssociationOutcome((), dict(previous))
        prev = dict(previous)
        changed: list[str] = []
        unrestored: list[str] = []
        errors: list[str] = []
        for fmt in chosen:
            fmt_changed = False
            fmt_unrestored = False
            for uti in self._utis_for_format(fmt):
                if not self._is_ours(self._ls.default_handler(uti)):
                    prev.pop(f"macos:{uti}", None)
                    continue
                target = self._restore_target(uti, prev.get(f"macos:{uti}"))
                if target is None:
                    fmt_unrestored = True
                    continue
                status = self._ls.set_default_handler(uti, target)
                if status == 0:
                    prev.pop(f"macos:{uti}", None)
                    fmt_changed = True
                else:
                    errors.append(f"{fmt.label} ({status})")
            if fmt_changed:
                changed.append(fmt.id)
            if fmt_unrestored:
                unrestored.append(fmt.id)
        return AssociationOutcome(
            changed=tuple(changed),
            previous_handlers=prev,
            unrestored=tuple(unrestored),
            error=", ".join(errors),
        )

    def _restore_target(self, uti: str, saved: Optional[str]) -> Optional[str]:
        if saved and not self._is_ours(saved):
            return saved
        others = [h for h in self._ls.all_handlers(uti) if not self._is_ours(h)]
        for handler in others:
            if handler.lower() == MACOS_ARCHIVE_UTILITY:
                return handler
        if uti in _MACOS_BUILTIN_ARCHIVE_UTIS:
            return MACOS_ARCHIVE_UTILITY
        return others[0] if others else None


# ------------------------------
# System factory
# ------------------------------


def system_backend(
    *,
    platform: Optional[str] = None,
    frozen: Optional[bool] = None,
    executable: Optional[str] = None,
    bundle: Optional[Path] = None,
    env: Optional[Mapping[str, str]] = None,
    home: Optional[Path] = None,
) -> AssociationBackend:
    """Create the default-archiver backend for the current (or given) host."""
    plat = sys.platform if platform is None else platform
    is_frozen = bool(getattr(sys, "frozen", False)) if frozen is None else frozen
    exe = Path(sys.executable if executable is None else executable).absolute()
    if plat == "darwin":
        app_bundle = (
            bundle
            if bundle is not None
            else program_folder.resolve_installation_folder(is_frozen, str(exe), plat)
        )
        return MacOSBackend(bundle_path=app_bundle, available=is_frozen)
    if plat == "win32":
        return WindowsBackend(
            executable=exe if is_frozen else None, available=is_frozen
        )
    environ = os.environ if env is None else env
    user_home = Path.home() if home is None else home
    data_home = _xdg_dir(environ, "XDG_DATA_HOME", user_home / ".local" / "share")
    config_home = _xdg_dir(environ, "XDG_CONFIG_HOME", user_home / ".config")
    return LinuxBackend(
        executable=exe if is_frozen else None,
        data_home=data_home,
        config_home=config_home,
        icon_source=_bundled_icon_path(),
        desktops=_xdg_desktops(environ),
        available=is_frozen,
    )
