## 1. Tests first

- [x] 1.1 `tests/test_multipart_assembly.py`: the spec scenarios on `parse_volume_name` (one key and one primary per set, order-independent; continuations never primary; 7z/tar base and family; a standalone `.7z` not merged into a spanned `.zip`).
- [x] 1.2 `tests/test_retired_grouping.py`: `deepunzip.classes.ArchiveGroup` cannot be imported, and the removed helpers are gone.

## 2. Implementation

- [x] 2.1 Remove `deepunzip/classes/ArchiveGroup.py` and its hidden import in `scripts/build.py`.
- [x] 2.2 Remove the grouping functions from `file_utils.py`, `first_part_regex` from `regex.py`, `MULTI_PART_PATTERNS` from `const.py` and `get_string_similarity` from `utils.py`.
- [x] 2.3 Remove the tests of the removed code from `tests/test_file_utils.py` and `tests/test_regex.py`.

## 3. Documentation

- [x] 3.1 `CLAUDE.md` (multipart invariant) and `openspec/project.md` (naming example, tree).

## 4. Validation

- [x] 4.1 `poetry run pytest -q`, `flake8`, `mypy`, `black`, `deepunzip --help`.
- [x] 4.2 `openspec validate retire-archive-group --strict` (the CLI was not available where this change was written).
