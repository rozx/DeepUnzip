## Why

Extracted files always go to `<input root>/unzipped/`. A user who wants results in a library folder, or on another drive, has to move them afterwards. The planned graphical interface lets the user pick the output folder for each queued folder, so the engine must accept one and must be able to say why a folder is not acceptable.

## What Changes

- The output folder of an input root can be chosen. The default stays `<root>/unzipped/`.
- New command-line option `--output DIR` (long form only). It is accepted only when the run has exactly one input root; with several roots the run ends with exit code 2, because one folder cannot be the output of several roots without mixing their files.
- A chosen output folder may be outside the input root or inside it. It is refused, with a reason and before anything is touched, when it is the root or contains it, is or contains an input path, lies in a `temp.deepunzip-*` folder of the root, belongs to another root of the same run, or cannot be written. Folders are compared by where they are on disk, not by spelling.
- One validator serves the command line and every other caller of the engine.
- A chosen output folder inside the input root is excluded from the input scan, like `unzipped/` today.
- The lineage tree and the summary show the real output location instead of the fixed word `unzipped`.
- A file is copied to another volume under a temporary name and renamed when complete, so a failed copy leaves no partial file.
- The work directory stays inside the input root: extraction needs free space there whatever the output folder is.

Dependency order: no prerequisite. `add-gui-app` depends on it.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `work-pool-extraction`: the requirement "One output folder and work directory per input root" allows a chosen output folder and states which folders are refused.

## Impact

- Code: new output-folder validator; `deepunzip/main.py` (`--output`, the checks inside `run`, `output_dirs` on `extract_files`); `deepunzip/modules/file_utils.py` (`read_dir` excludes the chosen folder by path); `deepunzip/modules/work_pool.py` (complete-or-absent moves to another volume); `deepunzip/modules/render.py` (locations relative to the real output folder, absolute `preserved_to` for an outside folder); `deepunzip/modules/i18n.py` (help text and one message per refusal, five languages).
- Documentation: Usage section of the five READMEs, `AGENTS.md`, `CLAUDE.md`.
- Tests: `tests/test_work_pool.py`, `tests/test_render.py`, `tests/test_main.py` (including the stub that replaces `run`), new validator tests.
- JSON output: `output_dirs` already carries the real folders. `preserved_to` becomes an absolute path only when the output folder is outside the input root; new `error` codes for a refused output folder. `schema_version` stays 1.
