## 0. Preconditions

- [x] 0.1 `add-gui-app` is implemented and archived; revalidate this change against the canonical specs if they changed.

## 1. Tests first (no Qt import)

- [x] 1.1 Settings store: defaults with no file; round trip; invalid JSON gives defaults; an unknown value gives that key's default; unknown keys survive a save; a failed save is reported and the value still applies in memory.
- [x] 1.2 Language precedence: environment variable, saved choice, system language, English; "follow the system" behaves like no saved choice.
- [x] 1.3 The console entry point never reads the settings file (language and deletion).
- [x] 1.4 Controller: permanent deletion needs confirmation; a running root keeps its deletion mode and the next root uses the new one.
- [x] 1.5 About view model: version, bundled 7-Zip version (and the fallback when the manifest cannot be read), and the program folder.
- [x] 1.6 The settings file in an input root that is the program folder is not scanned as input.

## 2. Implementation

- [x] 2.1 `gui/settings_store.py` using the program folder helper from `scope-password-books`; add `deepunzip-gui-settings.json` to the ignored input files in `const.py`.
- [x] 2.2 `i18n.resolve_language`: optional saved choice between the environment variable and the system language.
- [x] 2.3 `gui/app.py`: read the settings and call `i18n.set_language(resolve_language(saved))` before the first view is built.
- [x] 2.4 Controller and view for the settings page; the navigation entry.
- [x] 2.5 `i18n.py`: new `gui.` keys in five languages, including the restart note.
- [x] 2.6 `.gitignore`: `/deepunzip-gui-settings.json` (the settings file of a source run is at the repository root).

## 3. Documentation

- [x] 3.1 Language section of the five READMEs: the setting in the graphical program and its precedence.
- [x] 3.2 `AGENTS.md`: the settings file and what may be added to it.

## 4. Validation

- [x] 4.1 `poetry run pytest -q`, `flake8`, `mypy`, `black`.
- [ ] 4.2 Manual: change the language, restart, confirm; delete the settings file, confirm the defaults.
- [x] 4.3 `openspec validate add-gui-settings --strict`.
