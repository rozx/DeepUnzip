## Why

Since the work pool redesign (2026-10-25), multipart sets are grouped by `multipart_assembly.parse_volume_name`: each volume has a key (base, family), an index and a primary flag. The older name-based grouping (`classes/ArchiveGroup.py`, `file_utils.create_groups_by_name` and its helpers) has no caller left outside its own tests, yet the `multipart-format-detection` spec still names it. Two parsers of the same names can drift apart, and the spec describes code that never runs.

## What Changes

- Remove `deepunzip/classes/ArchiveGroup.py` (`ArchiveGroup`, `_entry_point_priority`).
- Remove from `file_utils`: `create_groups_by_name`, `get_archive_base_name`, `_should_group_files`, `_are_multipart_related`, `_have_matching_multipart_pattern`.
- Remove what only they used: `regex.first_part_regex`, `const.MULTI_PART_PATTERNS`, `utils.get_string_similarity`.
- The `multipart-format-detection` scenarios are restated on `parse_volume_name`, the parser the work pool uses: a set is the volumes with one key, and its entry point is the volume with `is_primary`. The behaviour they require is unchanged.

No user-visible change: none of the removed code runs during extraction.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `multipart-format-detection`: requirements that named `ArchiveGroup`, `mainArchiveFile`, `create_groups_by_name` or `get_archive_base_name` now name the volume key and primary of `parse_volume_name`.

## Impact

- Code: `deepunzip/classes/ArchiveGroup.py` (removed), `deepunzip/modules/file_utils.py`, `regex.py`, `const.py`, `utils.py`, `scripts/build.py` (hidden import).
- Tests: `tests/test_file_utils.py` and `tests/test_regex.py` lose the tests of the removed code; `tests/test_multipart_assembly.py` gains the restated scenarios; `tests/test_retired_grouping.py` checks the code is gone.
- Documentation: `CLAUDE.md`, `openspec/project.md`.
