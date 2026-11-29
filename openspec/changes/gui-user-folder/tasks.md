## 1. Tests first

- [x] 1.1 The per-user folder on macOS, Windows (with and without `APPDATA`) and Linux (with an absolute, a relative and no `XDG_CONFIG_HOME`).
- [x] 1.2 Before the switch `program_folder()` is the console program's folder; after `use_user_folder()` it is the per-user folder; the switch creates nothing.
- [x] 1.3 `app.main` makes the switch before the settings are read, in a start and in `--self-check`; tests never keep the switch (conftest).
- [x] 1.4 The first save of the global password book, the user rules file and the settings file creates a missing folder.

## 2. Implementation

- [x] 2.1 `program_folder.py`: `resolve_user_folder`, `use_user_folder`, `program_folder()` after the switch.
- [x] 2.2 `gui/app.py`: the switch first.
- [x] 2.3 `BookFile.save`, `cloak_rule_store.save`, `settings_store.save`: create the folder first.
- [x] 2.4 Settings page texts: the folder of the user's files.

## 3. Documentation

- [x] 3.1 Five READMEs: where the graphical program keeps its files, and that the console program keeps its own beside its executable.
- [x] 3.2 `AGENTS.md`, `CLAUDE.md`.

## 4. Validation

- [ ] 4.1 Tests with and without the `gui` group, `mypy`, `black`, `flake8`.
- [ ] 4.2 A packaged app: its self-check passes and writes nothing into the per-user folder; a saved password lands there.
- [ ] 4.3 `openspec validate gui-user-folder --strict`.
