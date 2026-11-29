## Context

`file_utils.create_cloaked_detector()` builds a `CloakedFileDetector` from `deepunzip/config/cloaked_file_rules.json`, resolved relative to the module. `main.extract_files` calls it once per call, before its loop over input roots. Two other places build their own detector from the same hardcoded path: `file_utils.read_dir`, which previews names to find the sibling volumes of a file passed as input, and `uncloak_file_extension_for_groups`, which has no caller.

`scripts/build.py` bundles the file as PyInstaller data in a one-file build, so a frozen program reads it from the temporary folder it unpacks itself into. The build silently leaves it out when the file is missing.

`CloakedFileDetector.load_rules` opens the file as UTF-8 (a byte order mark breaks it), requires the keys `name`, `filename_pattern`, `ext_pattern`, `priority`, `matching_type` and `type`, defaults `enabled` to true, drops every other key, and sorts by priority, highest first, ties in file order. Any error gives one warning and zero rules. Patterns are compiled only when used, so a broken pattern raises in the middle of a run. A rule with matching type `both` and an empty `ext_pattern` is valid and is used by one of the 8 built-in rules.

Renaming is decided by more than the rules:

- **Proper names are skipped first.** Before any rule is tried, a name that already is a multipart volume name, or ends in a known single-archive extension, is left alone.
- **The signature gate.** When the name carries `.7z`, `.rar` or `.zip`, the rename is trusted. Otherwise the gate asks `detect_archive_extension`, which looks at the file NAME before the file content: any name that contains an archive word such as `.iso`, `.tar` or `.gz` followed by other text passes without a real signature. With the built-in rules this is hard to hit; with a user's catch-all rule a photo named `photo.isolated.jpg` would be renamed to an archive name.
- **Embedded-cloak repair.** When no rule matches, a name with junk inside the extension or the part number (`12.7z.0删02`) is repaired by code and accepted when the result is a multipart volume name. It runs with any rule set, including an empty one.
- **Collision handling** gives the target a unique name when it already exists.

A rule's `type` becomes part of the new file name, and a rule of type `auto` that yields no part number can produce a name ending in `.auto`.

Renames of source files are recorded and reverted when the source is kept. Renames of files that came out of archives are not recorded and are final.

## Goals / Non-Goals

**Goals:**
- An edit to the rules survives a restart and an upgrade of the program.
- A broken user file can never stop extraction.
- No rule a user writes can rename a file that is not an archive.
- One click back to the shipped rules, and a way to learn that the shipped rules changed.

**Non-Goals:**
- Merging user rules with built-in rules.
- Making the proper-name skip, the signature gate or the embedded-cloak repair configurable.
- Per-folder rules.
- A command-line option to choose a rules file.
- Protecting against a regular expression that takes very long. Rules are trusted local configuration, as they are today for anyone who edits the JSON.

## Decisions

### D1. Location: the program folder
`cloaked_file_rules.json` in the program folder, resolved by the helper from `scope-password-books`. Users already look there for `passwords.txt`, and a portable copy of the program carries its rules with it. The file name is added to the ignored input files, so it is never scanned when the program folder is an input root.

Alternative considered: a per-user configuration folder. Rejected for now: the project has no per-user state anywhere, and two portable copies would share one rules file.

### D2. The user file replaces the built-ins, and remembers what it was based on
When the user file is valid, its list is the whole active rule set. An editor always saves the complete list, starting from a copy of the built-ins, so "what you see is what runs".

Every save records a fingerprint of the built-in set that is current at that moment (a hash of the rule list, so line endings and indentation do not matter). The store tells four states apart: no user file; a user file saved with the current built-ins; a user file saved with other built-ins; a user file that is not valid. The third is reported once per engine call as a notice, and a graphical editor can offer the reset; saving again makes the file current. A file without a fingerprint, such as one written by hand, is never reported as stale: there is nothing to compare.

Alternative considered: overlay by rule name. Rejected: deleting or disabling a built-in rule needs tombstones, and a rule added to the built-ins in a later release could silently change a user's tuned set.

### D3. Rules are JSON objects, validated all or nothing
The store keeps each rule as the JSON object it read and adds nothing and drops nothing: unknown keys of a rule, and unknown top-level keys, survive a load and save. The file is read as UTF-8 with or without a byte order mark.

A rule is valid when:

| Key | Rule |
| --- | --- |
| `name` | required, non-empty string, unique in the list |
| `priority` | required, integer (a boolean is not an integer) |
| `matching_type` | required, one of `both`, `filename`, `ext` |
| `type` | required, ASCII letters and digits only |
| `filename_pattern` | required string; non-empty and with at least one capturing group for `both` and `filename`; must compile |
| `ext_pattern` | required string; non-empty for `ext`; may be empty for `both`, which then means "the name has no extension"; must compile |
| `enabled` | optional boolean, default true |

`{"rules": []}` is valid and means no rule. One bad rule makes the whole file invalid. The built-in file must pass the same validation, which a test enforces, and the build fails when the built-in file is missing. If it still cannot be loaded at run time, the engine reports one warning and applies no rule; the name repair keeps working.

### D4. One detector per engine call, from the store
`extract_files` asks the store for the detector once per call and hands it to `read_dir` as well (a keyword argument; without it `read_dir` loads the active rules when a preview is first needed), so the preview and the renames use the same rules and the user file is read once. `uncloak_file_extension_for_groups` is removed. An invalid user file gives one warning per engine call.

### D5. The store returns problems, the engine reports them
The store's functions return validation problems and save errors as values and never emit a notice themselves. Only the engine path turns "invalid user file" into the warning. A caller can therefore load, validate and test rules from another thread while an extraction runs, without writing into that run's output.

### D6. Saving and resetting
Save validates first, then writes through a temporary file that replaces the old one, so a run that starts during a save reads either the old file or the new one. Reset removes the user file; the caller chooses recycle bin or permanent removal, and a reset that fails is reported as a failure, distinct from "there was no user file".

### D7. What stays in code, and one fix to it
The proper-name skip, the signature gate and the embedded-cloak repair stay outside the rule set.

The signature gate applies to renames decided by a rule, and is tightened so that it does what its name says: when the name has no `.7z`, `.rar` or `.zip`, the file's content must carry an archive signature (`archive_extension_utils.detect_archive_signature`). A file name no longer counts as evidence. The embedded-cloak repair does not pass through the gate and never did: it accepts only a result that is a volume name, and it must keep working for later volumes, which carry no signature (`1.part2.r删ar`). Choosing the concrete type for a rule of type `auto` still looks at the name as before. This changes results for files without an archive signature whose names contain another archive word; such files keep their names. Whether any existing test or real-world disguise relies on the looser check has not been established: the gate's unit tests replace `detect_archive_extension` with a mock and have to be rewritten for a content-only check, and task 1.10 starts by running the existing suite against the tightened gate and listing every test whose expectation changes.

A rename never produces a name that ends in `.auto` and never a path outside the file's folder; the detector refuses such a result and goes on to the next rule. The same holds for a numbered volume zero. Numbered volumes start at 1, so a part number of zero means a pattern cut the number short: the built-in suffix rule took only the leading `00` of `11111.7z.00删1` and renamed the file to `11111.7z.000`, although the documentation promised `.001`. With the result refused, the name repair reads the number as `001`. RAR and ZIP continuation names such as `r00` are not plain numbers and are not affected.

A second form of the name repair restores a whole archive: `11111.7z删除` becomes `11111.7z`. The documentation listed this as an intended result, but no rule matched it and the embedded-cloak repair accepts only volume names, so the file kept its name (it was still opened, because archives are recognised by content). The repair takes the name up to the last `.7z`, `.rar` or `.zip` when what follows starts with a character that cannot continue the extension and holds no dot, so `photo.7zip`, `report.zip2`, `notes.zip.txt`, the volume form `x.7z.001` and a name that ends in a real extension such as `MyApp.zip_v2.apk` are not touched. The last case matters: such a file is kept as a document by its extension, and cutting its name back to `.zip` would have it opened as a container. It requires an archive signature in the content. That is stricter than for volumes on purpose: a later volume has no signature, a whole archive always has one, so here the name alone never has to be trusted.

Measured on the built-in rules with files that carry no signature: none of the disguises named in the documentation or the tests changes its result. What changes is a name that contains `tar`, `gz`, `bz2`, `xz`, `arj`, `cab`, `lzh`, `ace` or `iso` and ends in `.1` or `.01`: `backup.tar.1` was renamed to `backup.tar.7z.001` on its name alone and now keeps its name, unless its content really is a first volume.

### D8. Testing a file
The store can run a rule list against a real file and say what would happen: renamed by a named rule, renamed by the embedded-cloak repair, or not renamed. A rule list that is not valid gives a fourth answer, its problems, without looking at the file. The name it reports is the target before collision handling. It reads the file when the gate needs its content and changes nothing.

## Risks / Trade-offs

- [The program folder is read-only, for example under Program Files] → saving fails with a clear error and the active rules stay as they were. Same limitation as the global password book.
- [An over-broad user rule renames files that came out of archives, and those renames are not reverted] → the tightened gate limits this to real archives; an editor should warn when a rule's patterns contain no archive word.
- [A user file does not pick up rules added to the built-ins later] → the fingerprint and the notice (D2).
- [Users with an edited bundled file in a source checkout] → their edits keep working, because that file is the built-in set of a source run; it now has to pass validation.
- [The tightened gate changes a result someone relies on] → release notes name it; the affected names are ordinary files that were being renamed by accident.

## Migration Plan

No migration. With no user file, behaviour is unchanged except for the tightened gate. The README is updated to point at the new file.

## Open Questions

- `.zipx` is missing from the list of proper single-archive extensions, so `data.zipx` can be renamed by a broad rule. Adding it is a one-line change with a test; it is listed as a task here unless the owner prefers a separate change.
