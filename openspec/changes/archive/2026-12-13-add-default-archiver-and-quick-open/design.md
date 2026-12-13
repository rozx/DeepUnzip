## Context

DeepUnzip GUI (`deepunzip/gui/`) separates all state and decision logic into a toolkit-free layer (`controller.py`, `settings.py`, `settings_store.py`, etc.) and keeps PySide6 widgets in `views/` and `app.py`/`bridge.py`. Previously:
- `app._run` passed command-line paths and macOS `QFileOpenEvent` paths straight to `MainWindow.add_paths`, which queued them without starting.
- `scripts/build.py` declared only `public.data` and `public.folder` (`LSHandlerRank: Alternate`) in `DeepUnzip.app`'s `Info.plist`.
- Opening multiple files from Windows Explorer or double-clicking a second archive on Linux spawned a second process, risking `root_in_use` collisions on the same folder.

## Goals / Non-Goals

**Goals:**
- Provide opt-in quick-open behavior (auto-start extraction on OS open, and optional auto-close on clean completion) with conservative defaults (`false`) so existing behavior is preserved until enabled.
- Allow users on macOS, Windows, and Linux to view, set, and unset DeepUnzip as the default archive extractor per common format directly from the Settings page without administrator privileges.
- Forward paths from subsequent launches to an already-running window for the same user data folder.
- Keep all decision logic and OS-association logic testable without a GUI toolkit or modifying the host machine's real associations.

**Non-Goals:**
- Bypassing or forging Windows 10/11 `UserChoice` cryptographic hashes (unsupported, fragile, and violates OS protection; instead register cleanly in `HKCU` and open Windows Default Apps when `UserChoice` already owns an extension).
- Registering disk-image formats (`.iso`, `.img`, `.bin`) as default archive formats.
- Changing the console CLI (`deepunzip`) or reading GUI settings from the console program.

## Decisions

### D1. Two independent quick-open settings, both off by default
`Settings` adds `auto_extract_on_open: bool = False` and `auto_close_after_extract: bool = False` (strict `isinstance(..., bool)` validation on load, same as `permanent_delete`). Leaving both off by default preserves existing tests and specs (`deepunzip-gui <path>` queues without starting). In the UI, the auto-close checkbox is enabled only when auto-extract is on, while its saved boolean is preserved if auto-extract is toggled off and back on.

### D2. Quick-open state machine lives in `Controller`
`Controller` receives two callables (`auto_extract_on_open`, `auto_close_after_extract`) and exposes `open_external_paths(paths, *, launched=False)`:
- When `auto_extract_on_open()` is `False`, it queues paths like `add_paths` and starts nothing.
- When `auto_extract_on_open()` is `True`, it queues paths and starts extraction immediately if idle, or marks `_pending_auto_start = True` if a batch is already running so newly arrived external paths start when the current batch ends (unless cancelled).
- Auto-close is armed (`_auto_close_eligible = True`) **only** when `launched=True` and the queue had no prior manual session and no missing paths were reported.
- Any manual action (`add_paths`, `requeue`, `cancel`), any check failure, or any entry finishing in a state other than `EntryState.DONE` disarms `_auto_close_eligible`.
- When the batch finishes cleanly with no remaining waiting entries, no pending auto-start, `_auto_close_eligible` still True, and `auto_close_after_extract()` True, `Controller._end_batch` emits `"exit"` instead of `"attention"`, which closes `MainWindow` via its existing `_exit_now()` path.
- On macOS, Finder launches `DeepUnzip.app` with empty `argv` and delivers `QFileOpenEvent` shortly after startup; `app._run` treats early `QFileOpenEvent`s (and the first `QFileOpenEvent` arriving on an untouched empty window within `INITIAL_OPEN_WINDOW_SECONDS = 2.0` of start) as `launched=True`, and later events as `launched=False`.

### D3. Single-instance forwarding scoped to the user data folder
`deepunzip/gui/instance.py` uses `PySide6.QtNetwork.QLocalServer` / `QLocalSocket` with a short server name derived from a hash of `program_folder.program_folder()` (`deepunzip-gui-<16hex>`). Scoping by `program_folder` isolates OS users and isolates pytest temporary `program_dir` fixtures automatically.
- Uses `UserAccessOption` on POSIX so other local users cannot send paths to the window.
- Race-free startup: try connect → try listen → on `AddressInUseError`, retry connect (catches simultaneous Explorer multi-select launches) → only on connection refusal remove stale socket and listen.
- Sends absolute paths as a UTF-8 JSON line (`{"paths": [...]}\n`) and waits for `"ok\n"`; the running instance raises/activates its window and calls `window.open_external_paths(paths, launched=False)`.
- `--self-check` skips single-instance completely.

### D4. Seven common archive formats, toolkit-free per-OS backends
`deepunzip/gui/file_associations.py` defines `ARCHIVE_FORMATS`:
1. `zip` (`.zip`)
2. `7z` (`.7z`)
3. `rar` (`.rar`)
4. `tar` (`.tar`)
5. `gz` (`.gz`, `.tgz`)
6. `bz2` (`.bz2`, `.tbz2`)
7. `xz` (`.xz`, `.txz`)

All three OS backends live in `file_associations.py` with injectable low-level OS callables so every OS path is unit-tested on any host:
- **macOS (`_MacOSBackend`)**: uses `CoreServices.framework` (`LSRegisterURL`, `LSCopyDefaultRoleHandlerForContentType`, `LSSetDefaultRoleHandlerForContentType`, `LSCopyAllRoleHandlersForContentType`, `UTTypeCreatePreferredIdentifierForTag`) via `ctypes` for `io.github.rozx.deepunzip`. Resolves both declared UTIs and active non-dynamic system UTIs per extension. Records prior non-DeepUnzip bundle IDs in `Settings.previous_default_handlers` (stored only when non-empty) so Unset restores the previous app (or `com.apple.archiveutility` / another installed handler).
- **Windows (`_WindowsBackend`)**: uses per-user `HKCU` registry keys (`Software\Classes\DeepUnzip.Archive.<id>`, `Software\Classes\Applications\deepunzip-gui.exe`, `Software\DeepUnzip\Capabilities`, `Software\RegisteredApplications`, `Software\Classes\.<ext>\OpenWithProgids`) and `AssocQueryStringW` + `SHChangeNotify`. Directly takes over extensions with no `UserChoice`; for extensions owned by an existing `UserChoice`, sets `needs_system_settings=True` and supplies `ms-settings:defaultapps?registeredAppUser=DeepUnzip`. Unset removes our `HKCU` keys and restores recorded previous `HKCU\Software\Classes\.<ext>` defaults.
- **Linux (`_LinuxBackend`)**: manages `$XDG_DATA_HOME/applications/deepunzip-gui.desktop`, `$XDG_DATA_HOME/icons/hicolor/256x256/apps/deepunzip-gui.png`, and `$XDG_CONFIG_HOME/mimeapps.list` (`[Default Applications]`) via atomic writes (`utils.write_text_atomic`), plus best-effort `update-desktop-database` (with `**seven_zip_runtime.child_process_options()`). Records prior defaults so Unset restores them or removes our override and cleans up the `.desktop` and icon files once no formats remain.

### D5. Packaged-app guard for OS registration
In source runs (`not getattr(sys, "frozen", False)`), `AssociationManager` reports `available=False` (read-only status) so developers never register a temporary virtualenv `python` executable as the system archiver. Packaged runs (`DeepUnzip.app`, `deepunzip-gui.exe`, `deepunzip-gui`) enable full Set / Unset. Tests inject explicit targets/backends.

### D6. macOS `Info.plist` archive declarations with `LSHandlerRank: Alternate`
`scripts/build.py` generates `CFBundleDocumentTypes` entries for all seven archive format groups alongside the existing `public.data`/`public.folder` catch-all entry (all with `LSHandlerRank: Alternate` so copying `DeepUnzip.app` never hijacks defaults) and adds `UTImportedTypeDeclarations` for `.7z`, `.rar`, `.tbz2`, `.xz`, `.txz`.

## Risks / Trade-offs

- [Windows 10/11 `UserChoice` prevents silent takeover of `.zip` or extensions already owned by 7-Zip/WinRAR] → Register cleanly in `HKCU` + open `ms-settings:defaultapps?registeredAppUser=DeepUnzip` + auto-refresh status when the window regains focus. Unclaimed formats (e.g. `.7z`/`.rar` on fresh Windows) take effect immediately.
- [macOS has no "empty" default handler for a UTI if DeepUnzip is the only app claiming `.rar`/`.7z`] → Restore the recorded previous handler, else `com.apple.archiveutility` for built-in types, else another installed handler; if none exists, report clearly which format has no alternative handler instead of failing silently.
- [Linux desktop environments sometimes consult desktop-specific `<desktop>-mimeapps.list` before `mimeapps.list`] → Standard XDG `mimeapps.list` works across GNOME/KDE/XFCE; we also check `xdg-mime` when querying if available.
- [User double-clicks a file while the quick-open window is already processing another file] → Single-instance forwards the new paths and queues them; `_pending_auto_start` automatically runs them next and waits until all batches finish cleanly before auto-closing.
