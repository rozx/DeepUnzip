## 1. Tests first

- [x] 1.1 A file next to a queued folder, and files of different folders, get entries of their own.
- [x] 1.2 A file or folder inside a queued folder joins it, is not listed, and is reported; a folder added around queued paths takes them in.
- [x] 1.3 The controller turns the reports into lines for the window.

## 2. Implementation

- [x] 2.1 `queue_model.group_overlapping`, `_regroup`, `AddResult.merged`.
- [x] 2.2 `controller.add_paths` and the text `gui.add.merged`.

## 3. Validation

- [x] 3.1 Tests with and without the toolkit, `mypy`, `black`, `flake8`.
- [x] 3.2 `openspec validate gui-queue-overlap --strict`.
