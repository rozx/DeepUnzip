## 0. Preconditions

- [x] 0.1 `externalize-cloak-rules` and `add-gui-app` are implemented and archived; revalidate this change against the canonical specs if they changed.

## 1. Tests first (no Qt import)

- [x] 1.1 View model: rules sorted by priority then file order; built-in or user file in effect.
- [x] 1.2 Edits change only the working copy; unknown fields survive a save.
- [x] 1.3 Create and delete; a new rule starts disabled-safe (valid defaults, unique name).
- [x] 1.4 Validation maps each store problem to its rule and field; Save is unavailable while a rule is invalid.
- [x] 1.5 Save writes the whole list; a refused or failed save keeps the working copy and shows the error.
- [x] 1.6 A root started before a save keeps its rules; a root started after uses the saved list.
- [x] 1.7 Restore asks, removes the user file, reloads the built-ins.
- [x] 1.8 Try a file uses the working copy, names the deciding rule, and never changes the file.
- [x] 1.9 An invalid user file: problem shown, built-ins as working copy, file untouched until save or restore.
- [x] 1.10 Leaving with unsaved edits asks to save or discard.
- [x] 1.11 Field help and enabled fields follow the matching type (`both`, `both` with an empty extension pattern, `filename`, `ext`).
- [x] 1.12 The "built-in rules changed" note appears for a user file based on older built-ins and disappears after a save.
- [x] 1.13 Try a file shows each of the three answers, and the working copy's problems while it is not valid; calling it while an entry runs adds no message to that entry.
- [x] 1.14 Restore always asks for the recycle bin; a failed removal shows the error and keeps the list.
- [x] 1.15 The broad-rule hint appears when no pattern of an enabled rule names an archive type.

## 2. Implementation

- [x] 2.1 Controller for the page on top of `cloak_rule_store`.
- [x] 2.2 View: rule list, field editor with inline problems and per-type field help, try-a-file box (run off the interface thread), Save, New, Delete, Restore, the built-ins-changed note, the navigation entry.
- [x] 2.3 `i18n.py`: new `gui.` keys in five languages, including the field explanations.

## 3. Documentation

- [x] 3.1 FAQ entry about adding a rule in the five READMEs: the editor as the first way, the file as the second.
- [x] 3.2 `AGENTS.md`: the editor and its working-copy rule.

## 4. Validation

- [x] 4.1 `poetry run pytest -q`, `flake8`, `mypy`, `black`.
- [ ] 4.2 Manual: add a rule for a new disguise, try it on a real file, save, extract a folder that needs it, restore the built-ins.
- [x] 4.3 `openspec validate add-gui-rule-editor --strict`.
