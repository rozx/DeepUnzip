## 1. Tests first (toolkit-free)

- [x] 1.1 Queue: a finished, failed or cancelled entry can be removed; a running entry and one waiting for an answer cannot; Clear removes all entries that are not running and reports how many.
- [x] 1.2 Default outputs: none (`<root>/unzipped`); a default folder gives `<folder>/<root name>`; repeated names get ` (2)`; a drive root gets `output`; a chosen folder wins; finished entries keep theirs; the check refuses a default the engine would refuse.
- [x] 1.3 Start passes each entry's folder, chosen or default, to `extract_files`.
- [x] 1.4 Settings: the choice and its folder are stored and read back; an unusable value gives the default; picking is cancelled leaves the choice; the controller is told when the default changes.

## 2. Implementation

- [x] 2.1 `queue_model.py`, `view_model.py`, `controller.py`.
- [x] 2.2 `settings_store.py`, `settings.py`.
- [x] 2.3 Views: × on every entry that is not running, Clear in the queue header, Remove on a finished entry, the Settings card; texts in five languages.

## 3. Documentation

- [x] 3.1 Five READMEs (the graphical program's queue and default output folder), `AGENTS.md`.

## 4. Validation

- [x] 4.1 Tests with and without the toolkit, `mypy`, `black`, `flake8`.
- [x] 4.2 `openspec validate gui-queue-and-output --strict`.
