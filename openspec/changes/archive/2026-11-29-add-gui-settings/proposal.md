## Why

The console program takes its two choices from the command line and the environment each time: `--permanent-delete` and `DEEPUNZIP_LANG`. A window has no command line, so the graphical program needs a place to make the same two choices and to remember them. It also needs an About block: the version, the bundled 7-Zip version, and the project links.

## What Changes

- A **Settings** page in the graphical program with exactly the choices the engine already has:
  - **Language**: follow the system, or one of the five supported languages.
  - **Extracted originals**: move to the recycle bin (default) or delete permanently.
- The choices are remembered in a settings file in the program folder, `deepunzip-gui-settings.json`. A missing or unreadable file means the defaults.
- Language precedence for the graphical program: `DEEPUNZIP_LANG`, then the saved choice, then the system language, then English. A changed language applies the next time the program starts, and the page says so.
- The deletion choice applies to roots started after the change.
- **About**: product name and version, bundled 7-Zip version, the program folder where the user's files are kept, and links to the project page, the issue form, the release notes and the licence.
- The console program does not read the settings file. Its behaviour does not change.

Dependency order: after `add-gui-app`.

## Capabilities

### New Capabilities
- `gui-settings`: the settings page of the graphical program, where its choices are stored, and when they take effect.

### Modified Capabilities
- `output-localization`: "Select one output language per run" gains the saved language choice of the graphical program in its order of precedence.

## Impact

- Code: `deepunzip/gui/settings_store.py` (Qt-free), controller and view for the page; `deepunzip/modules/i18n.py` (`resolve_language` accepts a saved choice; new keys); `deepunzip/gui/app.py` (load settings before the catalog language is fixed).
- Tests: Qt-free store and controller tests; language precedence tests.
- Documentation: Language section of the five READMEs, `AGENTS.md`.
