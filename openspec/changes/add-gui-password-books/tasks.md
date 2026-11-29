## 0. Preconditions

- [ ] 0.1 `scope-password-books` and `add-gui-app` are implemented and archived; revalidate this change against the canonical specs if they changed.

## 1. Tests first (no Qt import)

- [x] 1.1 Folder view model: path, passwords as text, current numbers continuing after the global count, a password in both books not listed twice, count of global passwords.
- [x] 1.2 A root that is the program folder shows the "this is the global book" state instead of an editor.
- [x] 1.3 Folder edits: add (creates the file), remove, move to global; each writes at once; the view model then equals the store's list, including a line added to the file by hand.
- [x] 1.4 A failed save shows the error and the edit is taken back: the list is as it was before the edit.
- [x] 1.5 Global view model and edits: add appends, remove asks for confirmation and keeps comments and order.
- [x] 1.6 The controller edits the same store the worker passes to the engine (one object per file).
- [x] 1.7 End to end with the fake engine: a password added during a run retries a deferred set before its dialog; one added while the dialog is open and then skipped gives one more attempt; an archive already unresolved stays unresolved and extracts on "queue again".
- [x] 1.8 The "numbers may no longer match" note appears for a finished entry after its root's list changed.

## 2. Implementation

- [x] 2.1 Controller: folder and global editors on the shared store, immediate save.
- [x] 2.2 Views: the folder passwords tab with its count badge, the global passwords page, the navigation entry, the link between the two.
- [x] 2.3 `i18n.py`: new `gui.` keys in five languages.

## 3. Documentation

- [x] 3.1 Passwords section of the five READMEs: where to edit both books in the graphical program.
- [x] 3.2 `AGENTS.md`: the editors and that they share the engine's book objects.

## 4. Validation

- [x] 4.1 `poetry run pytest -q`, `flake8`, `mypy`, `black`.
- [ ] 4.2 Manual, real engine: start a folder with a locked set, add its password in the folder tab during the run, confirm the set extracts without a dialog; repeat with the dialog open.
- [x] 4.3 `openspec validate add-gui-password-books --strict`.
