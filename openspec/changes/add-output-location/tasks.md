## 1. Tests first

- [ ] 1.1 Validator, one test per refusal code: equal to the root; an ancestor of the root; equals or contains an input path; inside a `temp.deepunzip-*` folder of the root; inside another root; two roots with one output folder; two folders for one merged root; nearest existing ancestor not writable.
- [ ] 1.2 Validator compares by identity: a symbolic link to the root, and a different letter case on a case-insensitive file system, are "equal to the root".
- [ ] 1.3 Validator creates nothing; a run that extracts nothing leaves no output folder.
- [ ] 1.4 A pool with a chosen output folder outside the root writes there and does not create `<root>/unzipped/`.
- [ ] 1.5 `read_dir` skips the chosen output folder by path, also when it is the walked folder, and still skips `unzipped/`.
- [ ] 1.6 `--output` with two input roots, and each refusal, exits 2 before the engine check and touches no input (no rename, no work directory).
- [ ] 1.7 The same cases under `--json`: `start`, an `error` with the code, `summary` with exit 2.
- [ ] 1.8 The tree and summary name the real output folder (inside the root: folder name plus relative path; outside: full path); JSON `output_dirs` holds it; JSON `preserved_to` is absolute for an outside folder.
- [ ] 1.9 `--output` is accepted before and after the paths; there is no `-o`; `-old.zip` is still treated as today.
- [ ] 1.10 A failed copy to another volume leaves no file under the final name and no temporary file; the item is "move failed"; a second run does not write a numbered copy next to a partial file.
- [ ] 1.11 Update the CLI test stub that replaces `run` so it accepts the new keyword.

## 2. Implementation

- [ ] 2.1 Output-folder validator (design D1) with refusal codes.
- [ ] 2.2 `main.run`: `--output` option, the root-count rule and the validator after the `start` event, `RunFailed` with the code.
- [ ] 2.3 `main.extract_files`: `output_dirs` parameter, validation, `output_dir` per root to `WorkPool`.
- [ ] 2.4 `file_utils.read_dir`: skip the root's resolved output folder by path.
- [ ] 2.5 `work_pool`: copy to a temporary name and rename when the destination is on another volume; remove the temporary file on failure.
- [ ] 2.6 `render.py`: tree locations from `result.output_dir`; `preserved_to` absolute for an outside folder.
- [ ] 2.7 `i18n.py`: option help and one message per refusal code, five languages.

## 3. Documentation

- [ ] 3.1 Usage section of the five READMEs: `--output`, its one-root limit, that extraction still needs free space in the input folder, and that a folder chosen once is an ordinary folder to a later run without the option.
- [ ] 3.2 `AGENTS.md`, `CLAUDE.md`: output folder per root, the validator.

## 4. Validation

- [ ] 4.1 `poetry run pytest -q`, `flake8`, `mypy`, `black`, `deepunzip --help`.
- [ ] 4.2 Real engine: one folder extracted to a folder on another drive or volume; sources recycled, work directory removed.
- [ ] 4.3 `openspec validate add-output-location --strict`.
