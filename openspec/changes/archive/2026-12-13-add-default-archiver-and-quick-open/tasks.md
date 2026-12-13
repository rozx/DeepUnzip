## 1. Tests first (toolkit-free)

- [x] 1.1 `file_associations.py`: format catalog covers the 7 common archive formats (excluding `.iso`/`.img`/`.bin`); macOS backend query/set/unset/restore/no-alternative-handler; Windows backend query/set/unset/UserChoice-detection/SHChangeNotify; Linux backend `.desktop` quoting, icon install, `mimeapps.list` preservation/set/unset/restore/cleanup; source-run availability guard.
- [x] 1.2 `settings_store.py` & `settings.py`: `auto_extract_on_open`, `auto_close_after_extract`, and `previous_default_handlers` persistence, validation, and unknown-key preservation; `SettingsController` quick-open toggles and default-archiver selection/set/unset/refresh/open-system-settings state.
- [x] 1.3 `controller.py`: `open_external_paths` with auto-extract off/on, `launched=True` vs `launched=False`, auto-close on clean completion, staying open on unresolved/failed/cancelled/missing-path/manual-drop, chained auto-start when new external paths arrive while busy.
- [x] 1.4 `scripts/build.py`: macOS `Info.plist` includes archive `CFBundleDocumentTypes` (`Alternate`), catch-all `public.data`/`public.folder`, and `UTImportedTypeDeclarations`.

## 2. Implementation

- [x] 2.1 `deepunzip/gui/file_associations.py` (added to `QT_FREE`).
- [x] 2.2 `deepunzip/gui/settings_store.py` and `deepunzip/gui/settings.py`.
- [x] 2.3 `deepunzip/gui/controller.py` (`open_external_paths`, auto-start/auto-close).
- [x] 2.4 `deepunzip/gui/instance.py` (single-instance `QLocalServer`/`QLocalSocket`), `deepunzip/gui/app.py`, `deepunzip/gui/views/application.py`, `deepunzip/gui/views/main_window.py`.
- [x] 2.5 `deepunzip/gui/theme.py`, `deepunzip/gui/views/settings_page.py`, `deepunzip/modules/i18n.py` (five languages).
- [x] 2.6 `scripts/build.py` (macOS `CFBundleDocumentTypes` & `UTImportedTypeDeclarations`).

## 3. Toolkit & integration tests

- [x] 3.1 `tests/test_gui_instance.py`: single-instance forwarding, primary/secondary handoff, stale socket recovery, isolated per-user-folder server names.
- [x] 3.2 `tests/test_gui_window.py` & `tests/test_gui_settings_views.py` & `tests/test_gui_fit.py`: quick-open auto-start/auto-close through the window, Settings page card interactions (checkboxes, set/unset, Windows default apps button, refresh), five-language button fit at `WINDOW_MINIMUM`.

## 4. Documentation & quality gates

- [x] 4.1 Update `AGENTS.md` and the five READMEs (`README.md`, `README.en.md`, `README.zh-TW.md`, `README.ja.md`, `README.ko.md`).
- [x] 4.2 Run `pytest` (with and without `gui` imports verified), `mypy`, `black`, `flake8`, CLI `--help`, `scripts.release verify-engines`.
