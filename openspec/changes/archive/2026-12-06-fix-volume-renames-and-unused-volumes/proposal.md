## Why

Three results on real folders (reported against 3.1.0, found while testing 3.1.1):

1. Extracted photos named `Zoo - Polar Bear Park (10).png` to `(99).png` were renamed to `Zoo - Polarar.r10` to `.r99` and then reported as unmatched volumes. The name repair searched the whole name for the letters of an archive extension, with anything between them, and built a part number from any digits after them.
2. A split zip (`1.z01` to `1.z05`, `1.zip删除`) did not extract. The `.zip` file of a split zip is its last volume and has no signature at its start, so the whole-archive repair, which asks for a signature, left the disguised name; the file was then "not a valid archive" and the other volumes were unmatched.
3. A file with the name of a volume (`Pack.7z.002` beside `PACK.7z.001`), when the real volume 2 was inside another archive, was reported as unresolved although the set extracted completely. Some uploads put such a file there; unpacking by hand overwrites it.

## What Changes

- The name repair reads an archive extension only right after a dot, with no letter or digit after it, and only with stray characters (no dot, no ASCII letter or digit) between its letters.
- The whole-archive repair accepts, for a name that ends at `.zip`, the zip end record at the end of the file as content evidence (`archive_extension_utils.has_zip_end_record`).
- **Behaviour change:** a continuation volume left pending is kept, with reason `unused volume` and a notice, and is not unresolved, when a set that extracted has a volume of the same key and index and one of its volumes is from the same folder. The exit code is then 0 if nothing else is unresolved.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `cloak-rule-store`: the requirement "Behaviour that no rule list can change" (name repair, whole-archive repair).
- `work-pool-extraction`: a new requirement, "Keep a volume that its set extracted without".

## Impact

- Code: `deepunzip/modules/archive_extension_utils.py`, `cloaked_file_detector.py`, `pool_assembly.py`, `pool_types.py`, `work_pool.py`, `render.py`, `i18n.py` (`notice.unused_volume`, five languages).
- Tests: `tests/test_cloaked_file_detector.py`, `tests/test_work_pool.py`, `tests/test_render.py`, `tests/test_work_pool_modules.py`.
- Documentation: `AGENTS.md`, `CLAUDE.md`.
- JSON output: `schema_version` stays 1. The unused volume is an `item` with action `kept` and is no longer in `unresolved`; the JSON stream carries no notices, as before.
