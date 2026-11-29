## Why

The rules that restore disguised file names live in `deepunzip/config/cloaked_file_rules.json`. The README tells users to edit that file, but in a release package it is bundled inside the program and unpacked to a temporary folder on every start, so an edit cannot survive. The planned graphical interface has a rule editor, which needs a rules file the user owns, a safe way back to the shipped rules, and a guarantee that a rule written by a user cannot rename ordinary files.

## What Changes

- The shipped rules become the **built-in rules**: read-only, always available.
- A **user rules file**, `cloaked_file_rules.json` in the program folder (the same place as the global `passwords.txt`), replaces the built-in rules when it exists and is valid.
- A rule list has a written definition of "valid". An invalid user file is reported as a warning naming the problem; the run uses the built-in rules and leaves the file untouched. Today a broken file means no rules at all, and a broken pattern fails in the middle of a run.
- An API to read the active rules, validate and save a rule list, restore the built-in rules, and test a rule list against a real file. It returns problems to its caller and writes nothing into a running extraction's output.
- A saved user file remembers which built-in set it came from, so the program can say when the built-in rules have changed after an upgrade.
- Every part of an extraction uses the same rules, including the preview that finds the sibling volumes of a file passed as input, which today always reads the bundled file.
- **Behaviour change**: the signature gate now requires an archive signature in the file's content. Today a file name that merely contains a word like `.iso` or `.tar` is accepted as evidence, which a broad user rule could exploit to rename ordinary files.
- A rename can no longer produce a name ending in `.auto` or a path outside the file's folder.
- No new command-line option.

Dependency order: after `scope-password-books` (program folder helper). `add-gui-rule-editor` depends on this change.

## Capabilities

### New Capabilities
- `cloak-rule-store`: where uncloaking rules are loaded from, what a valid rule list is, how a user rules file is saved and reset, how a rule list is tested, and what no rule list can change.

### Modified Capabilities
- `nested-uncloaking`: "Uncloak files surfaced by extraction" names the active rule set instead of the bundled file.

## Impact

- Code: `deepunzip/modules/cloaked_file_detector.py` (validation, loading from a list, the tightened gate, refused results), new `deepunzip/modules/cloak_rule_store.py`, `deepunzip/modules/file_utils.py` (`create_cloaked_detector`, `read_dir` takes the detector, one unused function removed), `deepunzip/main.py`, `deepunzip/modules/const.py` (ignored file), `deepunzip/modules/i18n.py`, `scripts/build.py`, `scripts/generate_screenshots.py`.
- Repository: add `/cloaked_file_rules.json` to `.gitignore` (the user file of a source run is at the repository root).
- Documentation: the five READMEs (Features and FAQ), `AGENTS.md`, `openspec/project.md`, `CLAUDE.md`, release notes.
- Tests: `tests/test_cloaked_file_detector.py`, `tests/test_main.py`, new `tests/test_cloak_rule_store.py`.
- Build: the built-in file is still bundled; the build now fails when it is missing.
