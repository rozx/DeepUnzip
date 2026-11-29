## Why

The graphical program keeps the user's files (the global `passwords.txt`, the user rules file, its settings) in the program folder: the folder that holds `DeepUnzip.app`, or the folder of `deepunzip-gui.exe`. Where people put a graphical program, that folder is often not theirs to write: `/Applications` is shared by every user of a Mac and not writable for a standard user; a downloaded app that still carries the quarantine flag runs from a hidden read-only copy, so nothing can be saved at all; `Program Files` on Windows needs administrator rights. The owner chose to keep the graphical program's files in a folder of the user on every platform.

## What Changes

- **BREAKING (graphical program only, never released)**: the graphical program keeps the user's files in a per-user folder, packaged or run from source:
  - macOS: `~/Library/Application Support/DeepUnzip`;
  - Windows: `%APPDATA%\DeepUnzip`;
  - Linux and others: `$XDG_CONFIG_HOME/deepunzip`, or `~/.config/deepunzip` when that variable is not set to an absolute path.
- The folder is created by the first save, not by starting the program.
- The console program is unchanged: its files stay in the folder of its executable (or the repository root for a source run). The console program and the graphical program therefore keep separate global password books.
- The Settings page shows that folder as the folder of the user's files, with the button that opens it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `cross-platform-runtime`: "Program folder for user files" names the per-user folder of the graphical program.
- `gui-settings`: "About" shows the per-user folder.

## Impact

- Code: `deepunzip/modules/program_folder.py` (the per-user folder, and the switch the graphical program makes at its start), `deepunzip/gui/app.py` (makes the switch first), the three stores that write into the folder (`PasswordBook.BookFile`, `cloak_rule_store`, `gui/settings_store.py`: create the folder when they save), the Settings page's texts.
- Tests: the per-user folder on each platform; the switch; the first save creates the folder; tests never write into the developer's home folder.
- Documentation: the five READMEs (where the graphical program keeps its files), `AGENTS.md`, `CLAUDE.md`.
- Dependency order: after `scope-password-books`, `add-gui-settings` and `package-gui-release`; it ships in release 3.0.0. No released version ever kept graphical files elsewhere, so nothing is migrated.
