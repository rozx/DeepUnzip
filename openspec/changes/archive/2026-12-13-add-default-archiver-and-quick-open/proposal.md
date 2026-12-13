## Why

Opening an archive with DeepUnzip currently always queues it and waits for the user to press Start, and leaves the window open after extraction finishes (issue #40). In addition, DeepUnzip offers no way to register or unregister itself as the default archive extractor on macOS, Windows, or Linux, and `DeepUnzip.app` only declares generic `public.data` / `public.folder` document types in its `Info.plist`.

Users who want DeepUnzip as their daily archiver want to double-click a `.zip`, `.7z`, `.rar`, or `.tar.*` file to extract it right away and optionally close the window when everything resolves cleanly, and want a clear place on the Settings page to configure which archive formats DeepUnzip handles by default (and undo it cleanly).

## What Changes

- **Quick-open behavior choices** (saved in `deepunzip-gui-settings.json`, both default `false`):
  - **Auto-start extraction on open** (`auto_extract_on_open`): when paths arrive from the OS (double-click / Open With / macOS file-open events / program arguments / forwarded from another instance), queue them and start extracting automatically. Dropping onto the open window or using Add folder / Add files still only queues them.
  - **Auto-close after clean extraction** (`auto_close_after_extract`): when the graphical program was launched specifically for opened files and automatic extraction finishes with every entry cleanly resolved (`done`) and no remaining waiting entries or errors, close the window automatically. Any unresolved archive, failure, cancel, missing path, manual addition, or pre-existing manual window keeps the window open.
- **Single-instance forwarding**: on Windows and Linux (and CLI launches on macOS), starting `deepunzip-gui` while another instance for the same user folder is already running forwards the opened paths to the running window (raising it) and exits cleanly, preventing same-folder `root_in_use` collisions when opening multiple archives at once. `--self-check` stays isolated and never connects to or creates an instance socket.
- **Default archiver management on the Settings page** (macOS, Windows, Linux — no admin privileges required):
  - Lists the seven common archive format groups (`.zip`, `.7z`, `.rar`, `.tar`, `.gz / .tgz`, `.bz2 / .tbz2`, `.xz / .txz`, excluding disk images `.iso`/`.img`/`.bin`) with checkboxes, Select all / Clear selection, per-format live default status, Set as default, Unset / Restore default, and Refresh status.
  - **macOS**: declares archive document types (`LSHandlerRank: Alternate`) and `UTImportedTypeDeclarations` in `DeepUnzip.app/Contents/Info.plist`; registers/restores default role handlers per UTI via Launch Services (`CoreServices.framework`) without admin rights, remembering previous handlers so Unset restores them.
  - **Windows**: registers per-user ProgIDs, `Capabilities`, `RegisteredApplications`, and `OpenWithProgids` under `HKCU` (no elevation), directly takes over extensions without a `UserChoice`, notifies Explorer (`SHChangeNotify`), and opens Windows Default Apps (`ms-settings:defaultapps?registeredAppUser=DeepUnzip`) for extensions already protected by Windows `UserChoice` (such as `.zip`). Unset cleans up the `HKCU` entries and restores prior defaults.
  - **Linux**: creates/updates `~/.local/share/applications/deepunzip-gui.desktop` (with bundled icon) and updates `[Default Applications]` in `$XDG_CONFIG_HOME/mimeapps.list` (recording previous defaults for clean restore on Unset, and cleaning up the `.desktop` entry when no formats remain).
  - Source runs (non-packaged) show the current OS status read-only and explain that system registration requires the packaged app, while the quick-open toggles work in both source and packaged runs.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `gui-app`: "Queue of input roots" and "Extraction starts only on request" (quick-open auto-start, auto-close on clean launch, single-instance forwarding, `--open` flag).
- `gui-settings`: "Settings page with the engine's existing choices" and "Remember the choices in the program folder" (quick-open toggles, default archiver selection/status/set/unset, previous-handler backup).

## Impact

- Code:
  - Toolkit-free: `deepunzip/gui/file_associations.py` (format catalog, macOS/Windows/Linux backends with injected OS adapters, manager), `deepunzip/gui/settings_store.py`, `deepunzip/gui/settings.py`, `deepunzip/gui/controller.py` (`open_external_paths`, auto-start/auto-close state machine).
  - Toolkit layer: `deepunzip/gui/instance.py` (`QLocalServer`/`QLocalSocket` single-instance transport), `deepunzip/gui/app.py` (`--open`, single-instance wiring, initial macOS `QFileOpenEvent` handling), `deepunzip/gui/views/application.py`, `deepunzip/gui/views/main_window.py`, `deepunzip/gui/views/settings_page.py`, `deepunzip/gui/theme.py` (`QCheckBox` styling).
  - Packaging: `scripts/build.py` (macOS `CFBundleDocumentTypes` and `UTImportedTypeDeclarations`).
  - Localization: `deepunzip/modules/i18n.py` (five languages: `en`, `zh`, `zh-TW`, `ja`, `ko`).
- No extraction engine change: `main.extract_files` and the console CLI remain untouched.
