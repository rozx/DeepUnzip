## 1. Tests first

- [x] 1.1 `look_into`: counts, sets, disguised names, other files, the largest rows, a file entry, a missing path, nothing changed on disk.
- [x] 1.2 `Overviews`: looked into once per paths in the background, the plan's passwords and originals, only waiting entries, a failed look.
- [x] 1.3 The window shows the overview of a queued folder.

## 2. Implementation

- [x] 2.1 `gui/overview.py`, `Controller.recycle_bin_for_next_start`, texts in five languages.
- [x] 2.2 The waiting view's two cards; the Tasks page passes the overview.

## 3. Validation

- [x] 3.1 Tests with and without the toolkit, `mypy`, `black`, `flake8`.
- [x] 3.2 `openspec validate gui-waiting-overview --strict`.
