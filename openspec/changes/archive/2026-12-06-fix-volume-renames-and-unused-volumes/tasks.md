## 1. Tests first

- [x] 1.1 `tests/test_cloaked_file_detector.py`: ordinary names the name repair must leave alone; the extension read after a dot; the last volume of a split zip; `has_zip_end_record`.
- [x] 1.2 `tests/test_work_pool.py`: the unused volume beside the primary (source and derived); another folder and another number stay unmatched. `tests/test_render.py`: the line the plain output prints.

## 2. Implementation

- [x] 2.1 `archive_extension_utils._uncloakFilename`, `_flexibleArchiveMatch`, `_is_extension`; `has_zip_end_record`.
- [x] 2.2 `CloakedFileDetector._decide`: the zip end record as evidence for a `.zip` name.
- [x] 2.3 `SetAssembly._superseded`, `_keep_unused`, `WorkPool._extracted_sets`; `pool_types.UNUSED_VOLUME`; `render` kept line; `i18n` `notice.unused_volume`.

## 3. Documentation

- [x] 3.1 `AGENTS.md` (resolution flow steps 5 and 6, multipart sets), `CLAUDE.md` (multipart invariant).

## 4. Validation

- [x] 4.1 `pytest -q`, `flake8`, `black`; `mypy` (the 24 errors it reports are in code this change does not touch).
- [x] 4.2 A run on a copy of the reported folder: the split zip extracts, the photos keep their names, the unused volume is kept with a notice, exit code 0.
- [x] 4.3 `pytest` and `mypy` without the `gui` group.
- [ ] 4.4 `openspec validate fix-volume-renames-and-unused-volumes --strict` (the CLI was not available where this change was written).
