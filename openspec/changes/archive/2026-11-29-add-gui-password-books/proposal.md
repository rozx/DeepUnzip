## Why

Passwords decide whether a folder extracts at all, and they come in two scopes (see `scope-password-books`). In the console a user edits two text files by hand and has to know where they are. The graphical program should show both books where they are needed: the folder's own passwords next to the folder, and the shared passwords on a page of their own.

## What Changes

- A **Folder passwords** tab on every selected root (waiting, running or finished). It shows that root's folder book and lets the user add a password, remove one, and move one to the global book.
- A **Global passwords** page in the navigation. It shows the global book and lets the user add and remove passwords.
- Passwords are shown in plain text in both editors.
- Each password shows its current number in the root's list. A result shows the number a password had when its archive opened; the view says when the two may no longer match.
- A password added to either book while an entry is running is tried on archives and sets that are opened or retried after it was added, also when a password dialog is open.
- A book that cannot be saved (read-only folder) shows the error next to the list and keeps the list as it is on disk.
- No engine change: the editors use the shared book store and the retry rule delivered by `scope-password-books`, and the store that `add-gui-app` passes to the engine.

Dependency order: after `scope-password-books` and `add-gui-app`.

## Capabilities

### New Capabilities
- `gui-password-books`: viewing and editing the folder book of a root and the global book in the graphical program.

### Modified Capabilities

None.

## Impact

- Code: `deepunzip/gui/` (controller for both editors, two views, the tab and the navigation entry); `deepunzip/modules/i18n.py`.
- Tests: Qt-free controller tests, including an end-to-end test with the fake engine for a password added during a run.
- Documentation: Passwords section of the five READMEs (the graphical editors), `AGENTS.md`.
