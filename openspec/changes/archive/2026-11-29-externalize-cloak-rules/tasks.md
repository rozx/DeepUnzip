## 0. Preconditions

- [x] 0.1 `scope-password-books` is implemented and archived (it provides the program folder helper and its test fixture); revalidate this change against the canonical specs if they changed.

## 1. Tests first

- [x] 1.1 With no user file the detector uses the built-in rules; existing detector tests stay green.
- [x] 1.2 A valid user file replaces the built-ins completely; an empty list means no rule and the name repair still works.
- [x] 1.3 The built-in file passes the validator.
- [x] 1.4 One test per invalid case, each falling back to the built-ins with one warning per engine call and an untouched file: unreadable, not JSON, no `rules` list, missing or empty name, duplicate name, boolean or non-integer priority, unknown matching type, `type` with a separator, missing pattern key, pattern that does not compile, empty `filename_pattern` for `both` / `filename`, no capturing group, empty `ext_pattern` for `ext`, `enabled` that is not a boolean.
- [x] 1.5 A file with a byte order mark loads; unknown rule keys and top-level keys survive load and save.
- [x] 1.6 Save validates first; writes through a temporary file; a refused list names the rule and the reason; a read-only folder returns an error and keeps the active rules.
- [x] 1.7 Reset removes the user file (recycle bin or permanent as asked); a failed removal is a failure; no file is a success.
- [x] 1.8 The saved file records the built-in fingerprint; the store reports "no user file", "based on current built-ins" and "built-ins changed"; the engine notice appears once per call.
- [x] 1.9 Store functions emit no notice: validating, saving and testing while a sink is installed writes nothing to it.
- [x] 1.10 Signature gate: first run the existing suite against the content-only gate and list every test whose expectation changes (the tests that mock `detect_archive_extension` are rewritten); stop and ask the owner if a documented disguise stops working. Then: with a catch-all rule, a JPEG named `photo.isolated.jpg` and a text file named `backup.tar_old` keep their names; a real archive without an archive word in its name is still renamed.
- [x] 1.11 A proper archive name is never renamed by any rule shape; a rule result ending in `.auto`, or outside the file's folder, is refused; `data.zipx` keeps its name.
- [x] 1.12 `read_dir` uses the detector it is given: a file input finds its sibling volume through a user rule; the user file is read once per `extract_files` call.
- [x] 1.13 Testing a file returns one of the three outcomes with the deciding rule, reports the name before collision handling, and never changes the file.
- [x] 1.14 `cloaked_file_rules.json` in an input root that is the program folder is not scanned as input.
- [x] 1.15 Update the two tests in `tests/test_main.py` that replace `create_cloaked_detector`, and their fake detector, for the new call.

- [x] 1.16 No rename produces a numbered volume zero: `11111.7z.00删1` becomes `.001` through the name repair, a name that only yields zero keeps its name, other volume numbers and `r00` / `z01` names are unchanged, and no rule list can produce volume zero.
- [x] 1.17 A whole archive with junk after `.7z` / `.rar` / `.zip` is renamed to end at the extension when its content is an archive, with any rule list; the same name on other content, a further extension (`.zip.txt`), and letters or digits that continue the extension are left alone.

## 2. Implementation

- [x] 2.1 `cloaked_file_detector.py`: rule validation; build a detector from a rule list as well as from a file; tightened signature gate (content only); refuse `.auto` and out-of-folder results; add `.zipx` to the proper extensions.
- [x] 2.2 `cloak_rule_store.py`: active rules, load with fallback, save (atomic, with fingerprint), reset, state report, test a file; problems returned as values.
- [x] 2.3 `file_utils`: `create_cloaked_detector` uses the store; `read_dir` takes the detector; remove `uncloak_file_extension_for_groups`.
- [x] 2.4 `main.extract_files`: one detector per call, passed to `read_dir`; emit the invalid-file warning and the built-ins-changed notice.
- [x] 2.5 `const.py`: add `cloaked_file_rules.json` to the ignored files.
- [x] 2.6 `scripts/build.py`: fail when the built-in rules file is missing. `scripts/generate_screenshots.py`: use the built-in rules.
- [x] 2.7 `i18n.py`: the invalid-file warning, the built-ins-changed notice and the save errors, five languages.
- [x] 2.8 `.gitignore`: `/cloaked_file_rules.json`.

## 3. Documentation

- [x] 3.1 Five READMEs: the Features line that names `config/cloaked_file_rules.json`, and the FAQ entry "a file name was changed in a way the rules do not cover".
- [x] 3.2 `AGENTS.md`: every place that names the bundled path or describes the gate (architecture list, configuration files, the uncloaking section and its resolution flow, the quick reference).
- [x] 3.3 `openspec/project.md` (architecture, configuration files, quick reference) and `CLAUDE.md`.
- [ ] 3.4 Release notes: the user rules file, and the tightened signature gate.

## 4. Validation

- [x] 4.1 `poetry run pytest -q`, `flake8`, `mypy`, `black`, `deepunzip --help`.
- [ ] 4.2 Standalone build on Windows and macOS: save a rule list, restart, confirm it is active; break the file by hand, confirm the warning and the fallback; run from a read-only folder and confirm the save error.
- [x] 4.3 `openspec validate externalize-cloak-rules --strict`.
