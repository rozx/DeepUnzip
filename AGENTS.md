
# AI Agents Guide

This document defines how AI agents (and humans using them) should operate in this repository.

- Repo: `rozx/DeepUnzip`
- Primary language: Python (3.13; one version for the project, CI and every package)
- Package/Deps: Poetry (`pyproject.toml`, `poetry.lock`)
- Tests: `pytest` in `tests/`
- Bundling: scripts in `scripts/` and `7z/` binaries bundled for archive ops
- Supported platforms: Windows x64, macOS Intel/Apple Silicon, Linux x64/ARM64
- Dev shells: PowerShell on Windows; bash/zsh on macOS/Linux

## Project Summary
A command-line tool to unzip/extract various archive formats, including nested and password-protected archives, with cloaked file detection.
- Handles multiple archive types (zip, rar, 7z, tar, etc.)
- Supports nested archives
- Handles password-protected archives using a password book
- Detects cloaked files based on configurable rules
- Always extract single archive first to see if it contains other contained archives
- Supports extraction to a specified output directory
- Provides clear CLI feedback and logging
- Output in English, Simplified Chinese, Traditional Chinese, Japanese and Korean

## Goals
- Keep the app stable and easy to maintain.
- Prefer minimal, well-scoped changes with tests.
- Follow a clear workflow so changes are reproducible locally on each supported platform.
- **When making changes, ensure all existing behavior is preserved unless intentionally modified.**

## Ground Rules
- Do not exfiltrate secrets or make network calls unless explicitly required.
- Keep code portable across supported platforms; use PowerShell-compatible commands on Windows and native shell commands on macOS/Linux.
- Respect the existing structure under `deepunzip/` and `scripts/`.
- Use `pytest` for tests; add or update tests when changing behavior.
- Keep public APIs stable unless the change is intentional and documented.
- Use concise, focused commits/PRs with a clear description and checklist status.
- Always try to reuse existing utilities and patterns in the codebase.        

## Quickstart Commands

- Run in PowerShell:

```powershell
# From repo root
poetry run deepunzip
```

- Install dependencies (Poetry):

```powershell
# From repo root
poetry install
```

- Run tests:

```powershell
poetry run pytest -q                                        # all tests
poetry run pytest tests/test_archive_utils.py -q            # one file
poetry run pytest tests/test_archive_utils.py::test_build_7z_extract_cmd -q   # one test
```

- Lint / format / type-check:

```powershell
poetry run black deepunzip/ tests/   # format (line-length 88)
poetry run flake8 deepunzip/ tests/  # lint
poetry run mypy deepunzip/           # type check (strict)
```

- Smoke test the CLI:

```powershell
poetry run deepunzip --help
```

- Build (packaging helper):

```powershell
# Option A: via Poetry
poetry run build
```

- Graphical program (optional; needs the `gui` dependency group):

```powershell
poetry install --with gui        # adds PySide6 (pyside6-essentials)
poetry run deepunzip-gui         # folders and files given as arguments are queued, nothing starts
poetry run build --gui           # the graphical program: dist/deepunzip-gui[.exe] (one file) or dist/DeepUnzip.app
```

The project bundles 7-Zip 26.03 for each supported platform. Use `modules/seven_zip_runtime.py` for engine selection; see `7z/README.md` for paths, checksums, and licenses. Build on the target OS/architecture with `poetry run build`.

## Repository Facts
- Entry points: `deepunzip/__main__.py`, `deepunzip/main.py`; the optional graphical program starts at `deepunzip/gui/app.py` (`deepunzip-gui`).
- Core modules:
  - `modules/archive_utils.py`, `modules/archive_extension_utils.py`
  - `modules/file_utils.py`, `modules/password_util.py`
  - `modules/cloaked_file_detector.py` (rule validation, the detector, the signature gate)
  - `modules/cloak_rule_store.py` (built-in rules in `config/cloaked_file_rules.json`, the user rules file in the program folder, save / reset / state / test a file)
- Domain classes under `classes/`: archive types, groups, password book.
- Icons for packaging: `icons/`.
- Tests in `tests/` cover archives, cloaked file detection, file utilities.

## Typical Agent Roles
- Feature/Code Agent: implement small features/bug fixes with tests.
- Test Agent: expand coverage, add regression tests, ensure edge cases.
- Docs Agent: update `README.md` and inline docs for changed behavior.
- Build/Release Agent: keep packaging scripts working; no secret leakage.

## Change Workflow
1) Branch and plan a minimal change set.
2) **TDD: write a failing test first** under `tests/` (regression test for a bug, or a spec test for new behavior); confirm it fails for the right reason.
3) Implement the minimum change in `deepunzip/` to make it pass (keep diffs small and focused), then refactor with the test green.
4) Run quality gates locally:
   - Build: ensure code runs (smoke test CLI)
   - Tests: `poetry run pytest -q`
   - Lint/Typecheck: if configured in `pyproject.toml`
5) Update docs (`README.md`) if user-facing behavior changes.
6) Commit with a clear message and open a PR with a short checklist. Release work is the exception: commit it directly on `release/vX.Y.Z`; the `release-ready` skill opens the single release PR (see "CI and releases").

## Spec-driven development (OpenSpec)
This repo uses **OpenSpec**. Active specs live in `openspec/specs/`, proposed changes in `openspec/changes/`, and project conventions in `openspec/project.md`. For non-trivial features or behavior changes, create/advance an OpenSpec change (via the `openspec-*` skills) instead of ad-hoc edits, then archive it once implemented. Small bugfixes can skip this, but still follow TDD.

## CI and releases

- `.github/workflows/ci.yml` runs fast checks (version/engine verification, compile, full `pytest`) on Ubuntu and Windows for every push and PR. The Ubuntu runner also installs the optional `gui` group (and the system libraries Qt needs there), so the graphical program's tests run on Qt's offscreen platform; the Windows runner stays without the toolkit, which is what shows that the console program does not need it. Every job of both workflows uses Python 3.13, the project's one Python. Each job that installs the toolkit imports it right away, so a run that could not install it fails instead of skipping the graphical tests. The five-target build (Windows x64, macOS x64/ARM64, Linux x64/ARM64, on Python 3.13) with `scripts/smoke_test.py` native source/standalone extraction, and the graphical package of each target, runs only when the release workflow calls it, or on manual dispatch with `full_build`.
- Prepare releases with the `release-ready` skill (`.claude/skills/release-ready/SKILL.md`; `.agents/skills/release-ready` is a symlink to it). All of a release's commits go directly on `release/vX.Y.Z`, and the release merges as exactly one PR (`release: vX.Y.Z`, `release` label) into `main`. Do not open feature branches or extra PRs for release work. The skill archives the release's implemented OpenSpec changes before it writes the notes, regenerates the README screenshots after the version bump (`scripts/generate_screenshots.py`: the terminal, and `window` with the `gui` group), runs the checks with and without the `gui` group, and opens the PR only after the CI run of its push passed.
- `.github/workflows/release.yml` triggers on the merged `pull_request`. It publishes only for a same-repository `release/*` branch carrying the `release` label, whose version-like suffix equals the project version (`scripts.release verify-branch`). Build and tag the exact merge commit. Release runs are serialized and never cancelled.
- Versions in `pyproject.toml`, package `__version__`, and `.bumpversion.cfg` must match and be bumped before release, in a separate `chore: bump version to X.Y.Z` commit. `scripts/release.py` validates versions and branches, and packages assets/checksums.
- Release bodies come verbatim from `docs/releaseNotes/vX.Y.Z.md` (bilingual, `release-ready` template) in the merge commit. Missing or empty notes block publication; do not fall back to generated GitHub notes or another version.
- Only the publication job has write permissions. Never move an existing version tag or overwrite a published release; `scripts/publish_release.cjs` can resume a matching draft.

## Quality Gates (Definition of Done)
- Build/Run: CLI `--help` works without errors.
- Tests: all tests pass locally; new behavior is covered by tests.
- No syntax/type errors; imports resolved.
- No unnecessary refactors or churn; only relevant lines changed.
- Docs updated when behavior or usage changes.

## Testing Guidelines
- **Always use TDD**: write the failing test before the implementation (see Change Workflow).
- Put tests in `tests/`, named `test_*.py`.
- Cover happy path and at least one edge case (e.g., missing password, invalid archive, cloaked file detection).
- Prefer small, deterministic examples; avoid large fixtures unless needed.
- Unit tests do **not** execute the real 7-Zip engine: mock the subprocess/extraction calls with `monkeypatch` and use the `tmp_path` fixture for filesystem effects. Pure helpers (regex / grouping / uncloaking / path normalization) are tested directly. See `tests/test_archive_utils.py` for the mocking pattern. The one exception is the cancellable runner, which is tested by stopping a real but harmless child process (the Python interpreter), never 7-Zip.

## Coding Conventions
- Keep functions small; prefer pure helpers in `modules/` when feasible.
- Error handling: raise domain exceptions under `classes/ArchiveExceptions.py` when appropriate.
- Paths: prefer using `pathlib` and utilities in `modules/file_utils.py`.
- Archive ops: centralize in `archive_utils.py` and `archive_extension_utils.py`.
- Config-driven behavior ships its defaults in `config/` (the built-in cloaked rules). A file the user owns and edits lives in the program folder, never in `config/`: a release package unpacks `config/` to a temporary folder on every start.

## Passwords handling
- Two scopes, both files named `passwords.txt`:
  1) Global book: in the program folder. Tried on every input root.
  2) Folder book: in an input root's folder (a passed file uses its own folder). Tried on that root only. A root has exactly one folder book, `<root>/passwords.txt`; when a folder and a folder inside it are passed together they merge into one root and the inner folder's book is not read. A root that is the program folder has no separate folder book.
- Try order per root: the empty password, the global passwords in file order, then the folder passwords in file order; a password in both books is tried once, at its global position. `password #N` is the position in that list at the time the archive opened, so it can shift when the global book grows.
- The program folder is resolved by `modules/program_folder.py` and nowhere else. The console program: the executable's folder in a release package, the repository root (next to `AGENTS.md`) in source runs. The graphical program, packaged or from source: a folder of the user (`resolve_user_folder`: `~/Library/Application Support/DeepUnzip` on macOS, `%APPDATA%\DeepUnzip` on Windows, `$XDG_CONFIG_HOME/deepunzip` or `~/.config/deepunzip` elsewhere), because a graphical program often sits where the user cannot write (`/Applications`, `Program Files`, a quarantined app's read-only copy). `app.main` selects it first with `program_folder.use_user_folder()`, before any file is read; the console program never does. Starting creates nothing: the first save creates the folder (`BookFile.save`, `cloak_rule_store.save`, `SettingsStore.save`). So the console program and the graphical program keep separate global books (openspec `gui-user-folder`). Never use CWD or `_MEIPASS`. Tests get a temporary program folder from the autouse `program_dir` fixture, which also undoes the switch.
- Objects (`classes/PasswordBook.py`): `BookFile` is one file; `PasswordBooks` hands out exactly one `BookFile` per path; `PasswordBook` is the view of one root (global file + folder file). `extract_files(books=...)` lets a caller share its books with a run. These classes never print or emit; `main._save_passwords` reports what a save did.

- File format: one password per line; blank lines and lines starting with `#` (after trimming) are ignored. A password that starts with `#` is escaped with a leading backslash (`\#abc` → `#abc`): loading removes one leading backslash before `#`, saving adds one, so learned passwords round-trip.

- Encoding support when reading `passwords.txt`:
  - Tries multiple encodings automatically: `utf-8-sig`, `utf-8`, `gbk`, `gb2312`, `big5`, `utf-16`, `utf-16-le`, `utf-16-be`.
  - Falls back to UTF-8 with errors ignored if necessary.
  - Byte Order Marks (BOM) are handled/stripped.
  - Known limitation: `gbk` is tried before `big5` and accepts most Big5 bytes, so a Big5 book can be read wrongly.

- Saving behavior:
  - A password typed during a run is saved in UTF-8 as soon as it works (not at the end), so an interrupted run cannot lose it, when a book was chosen and saving there is possible. It goes to the global book unless the engine's `save_destination` callable says `folder` (the CLI never does) or `run`: tried for the rest of the run and saved to no book (`PasswordBook.use_for_run`; the window's "Use for this run only", offered in every prompt). A folder-only password for a root whose folder book is unavailable is not saved either (see below).
  - Both books can be written: add and remove on either, and move a folder password to the global book (`PasswordBook.move_to_global` saves the global file first, so a failure never leaves the password in neither).
  - A save merges with the file on disk: it re-reads the file, drops only the passwords removed through the tool, appends the ones added through it, and keeps every other line (comments, blanks, order, lines someone added by hand meanwhile). It replaces the file in one step (`utils.write_text_atomic`: each save stages its own exclusive `.deepunzip-staging-<random>.tmp`, one reserved name whatever the target, never broader than the file it replaces from its creation: on POSIX owner-only by its mode; on Windows a new file is owner-only, while a replacement is created (`CreateFileW`) with a protected copy of every entry of the replaced file's access list, explicit and inherited, which may grant other users what the book granted them. Accepted trade-off: that copy is frozen, so later permission changes on the book's folder no longer reach it, but nothing the folder grants is ever added to it. A save whose access list cannot be copied, or whose OWNER RIGHTS entries would apply to another owner (the replacement created by another user), is refused, and a replace blocked by a reader's sharing violation is tried again for about two seconds, a lasting denial at once). The legacy `.bak` backup is created owner-only (`utils.create_private`), never with the book's list. Separate programs saving one book take turns: each save holds an exclusive OS lock on `.deepunzip-lock-<book name>` beside the book for its whole read, merge and replace (`PasswordBook._BookLock`, `LOCK_TIMEOUT` seconds, then the save fails and keeps its changes); the lock file is never removed, a link at its name is refused, and scans skip it. A save refuses a book that links to a file outside its own folder, a book larger than `MAX_BOOK_BYTES` (it loads as empty), and a book it cannot read; a folder book that is the global book (a link) is no separate folder book. A root whose `passwords.txt` links out of the root has no folder book either (`PasswordBook.folder_unavailable`), and it is not the data folder: a password for that folder alone is never saved to the global book; it is tried for the rest of the run and `summary.folder_book_linked_out` says it was not saved. That is any link whose target is not directly in the root (a target in a subfolder too). The window's prompt selects "Use for this run only" there (the engine's `run` destination, which saves nowhere and warns of nothing), and its folder tab names the link.
  - Save only occurs when there are actual changes. A folder book is created on the first add, never just by reading.
  - Before the first rewrite of a book that was decoded with a legacy code page, the original is copied to `passwords.txt.bak` (never overwritten, never scanned as input).
  - If saving raises `OSError`, warn without interrupting rename-history finalization or CLI completion; the pending password stays in the in-memory list and is still tried. Builds must not embed `passwords.txt`.
- A password that enters a running root's list by any means (typed, or added by a caller that shares the books) is used from then on: the work pool compares the books' growth counter at each round, before each prompt and after a skipped prompt, and retries password-failed sets and the skipped archive.

## Single-file multipart inputs
- `file_utils.read_dir` includes matching sibling volumes when a file is selected, using the same directory, exact archive name, and split convention. It must not pull in unrelated archives, subdirectories, or another split convention with the same base name.
- Discovery previews the active uncloaking rules without renaming files: `extract_files` hands `read_dir` the detector it renames with (`read_dir(paths, detector=...)`), so the preview and the renames use the same rules and the user rules file is read once per call. The work pool's intake still owns all renames and recovery history. If sibling scanning raises `OSError`, retain explicitly selected inputs.
- The work pool deletes all discovered parts after the set extracts successfully, and retains them all on extraction or password failure.
- Regression coverage: `tests/test_multipart_file_input.py`; real source/frozen coverage: `scripts/smoke_test.py`.

## Output folder
- Each input root has one output folder: `<root>/unzipped/` by default, or the folder chosen for it. The command line chooses with `--output DIR` (long form only, one input root per run). Other callers pass `extract_files(output_dirs=...)`, a mapping from an input path to the folder of the root that path belongs to. The work directory always stays inside the input root, so extraction needs free space there wherever the output goes.
- `modules/output_location.py` `resolve_output_dirs` is the only check of a chosen folder. `extract_files` runs it for every root before it touches any root, and `run` runs it before the engine check. It raises `OutputRefused` with a machine-readable `code`, which is the `code` of the JSON `error` event; the text is the catalog entry `error.<code>`. Codes: `output_is_root`, `output_contains_root`, `output_in_other_root`, `output_contains_input`, `output_in_work_dir`, `output_shared` (two roots, one folder), `output_conflict` (one merged root, two folders), `output_not_writable`, and from `run` `output_multiple_roots` (`--output` with several roots). A refusal ends the run with exit code 2.
- Folders are compared by their place on disk (`os.path.samefile`), never by spelling: a symbolic link to the root, or another letter case of it, is the root. The check creates nothing: it asks `os.access` about the nearest existing ancestor. The pool creates the folder when the first file arrives, so a run that extracts nothing leaves no folder.
- A chosen folder inside the root is returned spelled below the root. `read_dir(output_dir=...)` skips it by path, also when it is the walked folder; the name-based skip of `unzipped/` and `temp.deepunzip-*` stays. A later run that does not choose the folder again scans it like any folder.
- Output names the real folder (`render.output_location`): `<folder name>/<path>` when the folder is inside the root, the full path otherwise. JSON `preserved_to` is relative to the root in the first case and absolute in the second.
- `work_pool.move_file` (defined in `output_move.py`) moves a file to the output. On the same volume it renames. To another volume it copies under a `.deepunzip-part-*` name in the destination folder, renames when the copy is complete, and removes the copy when it fails, so no file is ever half-written under its final name. Neither way replaces a file already under the destination name (`FileExistsError`; on POSIX a hard link publishes it, or, where hard links are not possible, an exclusively created empty placeholder reserves the name first and only this writer replaces it; on Windows the rename refuses): another run may have published one after the name was found free, and `_move_to_output` then tries the next numbered name. A destination folder whose real path (links and junctions followed, compared by place on disk) leaves the output folder, or lies in a work directory, is not used: the file stays unresolved ("move failed") and its archive is kept. An existing file counts as an identical copy only when it is not empty and has the same size and MD5: an empty file may be another run's placeholder, so empty files are never deduplicated and a run tried again can add a numbered copy of an empty file. An existing file of the destination name that is a link out of the output folder (or into a work directory) is different: it is only never taken as an identical copy; an existing numbered copy that is safe and identical may be reused instead, otherwise the file is published under the next numbered name. The output folder itself may be a link.
- Tests: `tests/test_output_location.py`.

## User-facing text and output
- Every user-facing string lives in `deepunzip/modules/i18n.py` `CATALOG` with an entry in each of the five output languages (`en`, `zh`, `zh-TW`, `ja`, `ko`, matching the five READMEs) that use the same placeholders; code calls `t(key, **params)`. Add new keys in all five languages. Never write inline user-facing strings, and never inline bilingual ones (`"Wrong password 密码错误"`). Each run uses one language: `DEEPUNZIP_LANG` (`en`, `zh`, `zh-TW`, `ja`, `ko`), else the system UI language, else English.
- Library code does not print. It emits events (`modules/events.py`); warnings use `events.notice("warning", key, **params)`. Exactly one renderer (`modules/render.py`) writes the output: terminal view, plain lines when redirected, or JSON lines with `--json`.
- `--json` writes only JSON lines to stdout and never prompts or pauses. Exit codes: `0` all resolved, `1` something unresolved, `2` fatal or usage error.
- Passwords never appear in any output; refer to them as `password #N`.

## Redirected Windows output
- Configure redirected stdout/stderr as UTF-8 before the first Rich output (`render.configure_redirected_output`). Preserve interactive terminal streams and wrappers without `reconfigure`.
- Keep the PyInstaller `X utf8` option. The frozen CLI pauses only when both stdin and stdout are interactive Windows terminals.
- Smoke tests deliberately use legacy GBK Python stream settings on Windows and validate UTF-8 output bytes.

## Renaming/Uncloaking rules
The tool normalizes “cloaked” filenames before classifying and grouping them. The work pool's intake uncloaks every new item, both scanned sources and files extracted at any depth. Only renames of sources are recorded in rename history.

- Engine: `CloakedFileDetector`, built by `cloak_rule_store` from the active rule set.
- Active rule set: the user rules file when it exists and is valid, otherwise the built-in rules.
  - Built-in rules: `deepunzip/config/cloaked_file_rules.json`. Read-only, bundled into a release package (the build fails when the file is missing), and must pass the same validation as a user file (a test enforces it).
  - User rules file: `cloaked_file_rules.json` in the program folder (see "Passwords handling" for where that is). It is the complete rule list and replaces the built-ins; nothing is merged. `{"rules": []}` is valid and means no rule.
  - A user file that cannot be read or is not valid is never changed: the run uses the built-in rules and `extract_files` reports one warning per call that names the file and the first problem.
  - A file saved by the program records the fingerprint of the built-in rules it was saved with (`based_on_builtin`). When the built-ins differ later, `extract_files` says so once per call as a notice and still uses the user rules. A file written by hand records nothing and is not called outdated.
  - The name `cloaked_file_rules.json` (and the staging files `.deepunzip-staging-<random>.tmp` left by an interrupted save; `const.is_ignored_file`) is never scanned as input.
- Goal: Convert disguised names (with trailing junk/suffixes) into proper archive names, including multipart suffixes.

Safety guards (never rename these):
- Files that already have a proper multipart format are left as-is, e.g.:
  - `.7z.001`, `.7z.002`, ...
  - `.<ext>.001`, `.<ext>.002`, ... (7-Zip generic numbered split of any extension, e.g. `.zip.001`, `.rar.001`, `.iso.001`; 3+ zero-padded digits)
  - `.r00`, `.r01`, ... (RAR continuation)
  - `.z01`, `.z02`, ... (ZIP continuation)
  - `.zx01`, `.zx02`, ... (ZIPX continuation)
  - `.a01`, `.a02`, ... (ARJ continuation)
  - `.c00`, `.c01`, ... (ACE continuation)
  - `.tar.gz.001`, `.tar.bz2.001`, `.tar.xz.001`
  - `.part1.rar`, `.part2.rar`
- Files that already end with a proper single archive extension are left as-is, e.g.:
  - `.7z`, `.rar`, `.zip`, `.zipx`, `.tar`, `.tgz`, `.tbz2`, `.txz`, `.gz`, `.bz2`, `.xz`, `.arj`, `.cab`, `.lzh`, `.lha`, `.ace`, `.iso`, `.img`, `.bin`.
- No rule result may end in `.auto` (a rule of type `auto` that found no archive type), leave the file's folder, or be a numbered volume zero (volumes start at 1; a zero means a pattern cut the number short, as with `11111.7z.00删1`); the detector refuses such a result and tries the next rule, then the name repair.
- These guards, the signature gate and the name repair (see the resolution flow) are code, not rules: no rule list can turn them off.

Rule schema (JSON):
- `name`: identifier for the rule.
- `matching_type`: one of `both`, `filename`, `ext`.
  - `both`: `filename_pattern` matches the name, and `ext_pattern` matches the extension part (can be empty string to mean “no extension”).
  - `filename`: only `filename_pattern` is used; can capture archive type and part number.
  - `ext`: only `ext_pattern` is used (works on the last extension token).
- `filename_pattern` / `ext_pattern`: regexes; capture groups feed the new name.
- `priority`: larger values run first.
- `type`: archive type hint (`7z`, `rar`, `zip`, `auto`, etc.).
- `enabled`: toggle rule on/off (optional, default `true`).

A rule list is valid as a whole or not at all (`cloaked_file_detector.validate_rules`):
- `name`: non-empty string, unique in the list.
- `priority`: an integer (a boolean is not an integer). Rules of equal priority apply in file order.
- `matching_type`: `both`, `filename` or `ext`.
- `type`: ASCII letters and digits only (it becomes part of the new file name).
- `filename_pattern` and `ext_pattern`: both keys are required and must compile. `filename_pattern` must be non-empty and have at least one capturing group for `both` and `filename`; `ext_pattern` must be non-empty for `ext` and may be empty for `both`.
- `enabled`, when present: a boolean.
- The file is UTF-8, with or without a byte order mark, and holds a JSON object with a `rules` list. Keys the program does not know, in a rule or at the top level, are allowed and survive a save.

Resolution flow:
1) Skip if filename is already proper (see “Safety guards”).
2) Iterate rules by `priority` (desc). If a rule matches, build the new filename:
   - Multipart part numbers are normalized to 3 digits (e.g., `1` -> `001`).
   - If `type` is `auto`, we try to detect via `archive_extension_utils.detect_archive_extension`.
   - A result that ends in `.auto`, is not a plain file name, or has the volume number zero is refused, and the next rule is tried.
3) Signature gate (`_verify_with_signature`): if the filename carries an explicit archive token — `.7z` / `.rar` / `.zip` (matched by `ARCHIVE_TOKEN_RE`) — the rename is trusted, because continuation parts (e.g. `name.7z.002删除`) legitimately carry no magic-byte signature. If there is NO such token, the type was only *guessed*, so the file's CONTENT must carry an archive signature (`archive_extension_utils.detect_archive_signature`) before renaming. The file name is not evidence: `photo.isolated.jpg` contains `iso` and `backup.tar_old` contains `tar`, and neither is renamed, whatever the rules say.
4) Apply rename only if the new filename differs and passes the signature gate.
5) Name repair: when no rule decided, a name with stray characters inside its archive extension or part number (`12.7z.0删02`, `1.part2.r删ar`) is rebuilt by `archive_extension_utils.uncloak_archive_filename` and accepted when the result is a multipart volume name. The extension must be one: right after a dot, with no letter or digit going on after it, and with nothing but stray characters (no dot, no ASCII letter or digit) between its letters. The letters of `rar` in `Polar Bear Park (10).png`, `tar` in `guitar` and `.rar` in `.rare` are words, and such a file is never renamed. It runs with any rule list, including an empty one.
6) Whole-archive repair: when nothing above decided, a name that goes on after `.7z` / `.rar` / `.zip` with junk (`11111.7z删除`, `movie.7z (1)`, `pack.zip_bak`; `WHOLE_ARCHIVE_WITH_JUNK_RE`) is cut back to the extension, but only if the file's content carries an archive signature. A whole archive always has one, so here the name alone is never trusted. For a name that ends in `.zip` the zip end record at the end of the file (`archive_extension_utils.has_zip_end_record`) is such evidence as well: the `.zip` file of a split zip (`1.z01` … `1.z05`, `1.zip删除`) is its last volume and has no signature at its start. Junk that continues the extension (`.7zip`, `.zip2`) or holds a dot, and so another extension (`.zip.txt`, `.7z.001`, `MyApp.zip_v2.apk`), is not this case.

Examples (intended outcomes):
- `11111.7z删除` -> `11111.7z` (when the content is an archive)
- `11111.7z.00删1` -> `11111.7z.001`
- `archive.zip.z0隐藏1` -> `archive.zip.z01`
- `file.rar.r00删除` -> `file.rar.r00`

Where to change rules:
- A user: copy the built-in file to `cloaked_file_rules.json` in the program folder and edit the copy (the README FAQ says how).
- The project's defaults: edit `deepunzip/config/cloaked_file_rules.json`. A changed built-in set changes its fingerprint, so users with a saved rules file are told once per run.
- Code (and the Rename rules page of the graphical program) goes through `modules/cloak_rule_store.py`: `load_active()`, `validate()`, `save()`, `reset()`, `state()`, `preview_file()`. These return problems and errors as values and never emit a notice, so they can run while an extraction does; only `main.extract_files` reports. `save()` validates first and replaces the file in one step; `reset()` removes the user file (recycle bin or permanently) and tells a failed removal from "there was no file"; `preview_file()` says what a rule list would do with a real file (renamed by a named rule, renamed by the name repair, or not renamed) and changes nothing.
- Use `priority` to order more specific rules above generic ones.
- Set `enabled: false` to disable a rule without removing it.

Testing:
- See `tests/test_cloaked_file_detector.py` for unit tests covering rule matching, rule validation and safety guards, and `tests/test_cloak_rule_store.py` for the user rules file. The autouse `program_dir` fixture keeps tests away from a real user rules file.
- Run tests with `poetry run pytest -q`.

## Rename history (revert-on-failure)
Uncloaking renames source files *in place*. If a file is kept, the user must still be able to recognize it. `RenameHistory` (`deepunzip/modules/rename_history.py`) makes those renames reversible.

- There is one history file per input root: `<input_root>/.unzip-rename-history.tmp.json`. It is persisted eagerly via atomic temp+replace, so a crash mid-run still leaves a recoverable record.
- It records renames of **source** files only, in two kinds:
  - `uncloak`: a cloaked-name normalization;
  - `relocation`: a source volume moved into an assembly folder for a multipart attempt (through `RelocationLog`). This entry is cleared as soon as the volume is moved back.

  Renames of tool-extracted files are not recorded; their source is the recovery point. Files written by 1.3.x have no `kind` and load as `uncloak`.
- After each root, `_reconcile_history()` in `main.py`:
  - clears the entries of deleted sources (`clear_for`);
  - reverts every remaining entry, so kept originals get their cloaked names back;
  - deletes the file on a clean run (`finalize`).
- On startup (`_maybe_recover_pending_renames`), leftover `relocation` entries are restored automatically, without a prompt, because they would otherwise strand a source volume in a work directory. Leftover `uncloak` entries are offered for revert (default "no"). Leftover `temp.deepunzip-*` work directories are reported, and removed after the root's run (`_remove_leftover_work_dirs`, Recycle Bin unless `--permanent-delete`) unless that run kept its own work directory or was cancelled, a remaining history entry points into one, or the run that owns it is still going (`.owner` marker with PID and host; `work_pool.work_dir_in_use`; never `os.kill(pid, 0)` on Windows, which terminates the process).
- Tests: `tests/test_rename_history.py`, `tests/test_main.py`.

## Cleanup safety guards (do not break these)
- **Sources are deleted by lineage, only at the end of a root's run.** `WorkPool._cleanup_sources` deletes a source only if:
  - it was consumed;
  - it has at least one descendant;
  - no descendant is unresolved (password failure, missing volume, error, empty archive, failed move).

  Regular files in the input root are `kept` and never touched. Deletion defaults to the Recycle Bin (`send2trash`); `--permanent-delete` overrides.
- **Nothing is lost.** Before the work directory is removed, every unresolved derived item is moved to the root's output folder (`<root>/unzipped/`, or the chosen one), and a failed set's volumes are kept together. A failed move keeps the work directory and its sources.
  - **The one exception (decided by the owner): a cancelled root.** A file that came out of an archive and was left unfinished only because of the cancel (reason `cancelled`) is removed with the work directory and is not copied to the output. Every source it descends from is kept, so the next run produces it again; a copy in the output would be a stale archive that no later run looks at. An item that failed for another reason before the cancel is preserved as usual. See "Run control".
- **Multipart retention on failure.** A failed set never deletes or moves away source volumes. Volumes moved for an attempt always return home, also when the attempt is cancelled.

## Run control (cancel, pause, resume)
A caller (the planned graphical interface) can pause a run and cancel it. The command line passes no control: Ctrl+C still ends the run as a fatal `cancelled` error with exit code 2, and the next run recovers as before.

- Object: `RunControl` in `deepunzip/modules/run_control.py`. The caller calls `request_cancel()`, `request_pause()` and `resume()` from any thread and passes the control to `extract_files(control=...)`, which gives it to each root's `SevenZipEngine` and `WorkPool`. One control serves one call of `extract_files`; a cancelled control is never reused. Without a control nothing changes.
- **Pause takes effect between archives.** The pool checks before it opens a container, before it attempts a set and before a prompt (`WorkPool._checkpoint`). The archive in progress finishes first, including the intake of its files. The end of a root is a pause point too: `extract_files` waits before the next root (`main._root_may_start`), after the current root is finalized. A cancel is honoured while pausing or paused.
- **Cancel stops 7-Zip.** With a control, every 7-Zip call (extraction with or without progress, classification, header probe) runs through `seven_zip_progress.run_cancellable`. Helper threads only move the pipes' bytes; the calling thread waits with a short timeout, looks at the control, and reports progress, so a silent 7-Zip is stopped as promptly as a talkative one. On a cancel it terminates the process, kills it after `KILL_AFTER_SECONDS`, and raises `ExtractionCancelled` before the exit code is looked at (a terminated process reports 1 on Windows, which is also a 7-Zip warning).
- **Without a control the two old runners are called exactly as before** (`_run_7z_cmd(cmd)`, `run_with_progress(cmd, on_progress)`), and a helper is given `control=` only when there is one (`archive_utils._with_control`). Many tests replace these helpers with fakes of a fixed signature.
- **`ExtractionCancelled` is a `BaseException`**, like `KeyboardInterrupt`, because the handlers around 7-Zip calls catch `Exception` or `ArchiveError` to mean "not an archive", "broken" or "try the next password". It is caught in exactly one place, `WorkPool.run`. Do not catch it anywhere else (use `finally` for cleanup), and do not add `except BaseException` around a 7-Zip call.
- **A cancelled root is finalized, not abandoned** (`WorkPool.run`):
  - intake is atomic (`_take_in`): when the cancel arrives while sources or an archive's files are taken in, the files not reached yet are still tracked as pending items, so no file is in the work directory without an item;
  - moved source volumes are back (the `finally` in `_try_volumes`);
  - `_mark_cancelled` turns every pending item into unresolved `cancelled`, including the archive that was being extracted or classified. An item that already has a reason keeps it. A set has no reason until the final marking, so a pending set is `cancelled` even if its last attempt failed for a password;
  - final files move to the output; unresolved derived items are preserved there, except the `cancelled` ones (the exception above);
  - sources are deleted by the usual lineage rule, so a source with a cancelled descendant is kept;
  - the result says `PoolResult.cancelled`, meaning "the loop was left early". A request that arrives after the loop has ended changes nothing. `PoolResult.sources_of(item)` names the sources that produce a discarded item again.
- After a cancelled root, `extract_files` reconciles rename history as usual (kept sources get their names back), keeps the leftover work directories of earlier runs, and starts no further root: such a root is not scanned, renamed or given a work directory.
- **A cancel waits for the phases that do not run 7-Zip:** scanning the root, recovery, hashing same-size volumes, moving results to the output, and source cleanup finish the step in progress.
- **Prompts.** A prompt blocks the pool thread, so the engine cannot end it. A caller that cancels also ends the prompt it is showing (by returning `None`); the pool does not try whatever the prompt returned and shows no further prompt. `extract_files(prompt=...)` takes the caller's prompt; the default is the stdin prompt when `interactive`.
- **Events.** `RunPaused`, `RunResumed` and `RunCancelled` name the input root and are emitted by the pool thread, the only thread that emits. The terminal, plain and JSON renderers ignore them, so `schema_version` stays 1. `unresolved` may carry the reason `cancelled`.
- Tests: `tests/test_run_control.py` (control, 7-Zip helpers, engine), `tests/test_run_control_pool.py` (pool), `tests/test_run_control_main.py` (`extract_files`, renderers), and the runner in `tests/test_seven_zip_progress.py`, which stops a real but harmless child process (the Python interpreter), never 7-Zip.

## Engine entry point for other callers
`main.extract_files` is what a caller other than the command line uses (the graphical program, `openspec/changes/archive/2026-11-29-add-gui-app/`). Every parameter that is not given means what it means on the command line.

- A caller passes its own `books`, `save_destination`, `output_dirs`, `control`, `prompt`, `recover` and `on_root_books` (called with each root and the password-book view it runs with, as the root starts). With `prompt` and `recover` given nothing reads stdin, whatever `interactive` says.
- **The interrupted-run question is a callable.** `_maybe_recover_pending_renames(root, interactive, ask)` calls `ask(RecoveryQuestion)` only when renames are pending. The question carries the input root, how many moved volumes were restored without asking, the pending renames as (current path, original path), and the folder the history was written for when it is another one. `True` reverts, `False` keeps the names. When only volumes were restored nothing is asked; the `recovery.restored` notice says it.
- The command line's callable (`main._console_recovery_question`) emits the same notices as before (count, other folder, the first ten renames, "and N more") and reads stdin when the run is interactive; without a terminal it prints the list and answers "keep". A caller's callable shows the list itself, so those notices are not emitted for it; `recovery.restored`, `recovery.skipped` and `recovery.reverted` always are.
- `extract_files` does not do what `main.run` does around it: it installs no event sink, does not drop paths that do not exist, and does not check that the 7-Zip engine can be found (a missing engine would be reported as "not a valid archive" for every file, after names were restored). A caller does these itself.
- **macOS system language.** `i18n.system_language` reads `LC_ALL`, `LC_MESSAGES` and `LANG` first. On macOS, when none is set (an app started by double click), it takes the first of the user's preferred languages that the catalog has, from `~/Library/Preferences/.GlobalPreferences.plist` (`i18n.macos_preferred_languages`, a file read, no program is started). The platform, the environment and the reader are parameters, so tests inject them.
- Tests: `tests/test_recovery_prompt.py`, `tests/test_system_language.py`.

## Graphical program: controller and queue (`deepunzip/gui/`)
The graphical program is optional (`openspec/changes/archive/2026-11-29-add-gui-app/`). This section is its toolkit-free half, which holds every decision; the PySide6 layer (see "Graphical program: toolkit layer" below) only renders the view model and forwards what the user does.

- **Import rules.** Nothing under `deepunzip/gui/` listed here imports a graphical toolkit; no module of the package calls `t()` at import time (the language is set before the first view is built); the command line never imports `deepunzip.gui`. `tests/test_gui_imports.py` enforces all three.
- **Modules.** `view_model.py` (plain dataclasses the views render: `QueueEntry`, `LiveView`, `ResultView`, the two prompt views, `BatchView`, `Change`), `queue_model.py` (the queue and the pure checks), `updates.py` (engine event → frozen update), `result_view.py` (pool result → `ResultView`), `threads.py` (the threading seam), `controller.py` (`Controller`).
- **Thread rule.** The interface thread calls every public method of `Controller` and `Controller.apply`, and is the only thread that changes the view model. The worker runs one engine call per job (`Controller._run`): its event sink copies the shown fields of each event into an update on the thread the event arrives on (`updates.snapshot`: id, name, reason, counts, text already written) and posts it; the interface thread never reads a live `WorkItem`. The seam is three methods (`threads.Threads`): `run_on_worker(job)`, `post(update)`, `wait(slot)`. `InlineThreads` does all three on the calling thread (tests, no threads); `WorkerThreads` uses a real thread and is what the toolkit bridge wraps (it may override `post` to merge `ItemProgress` updates).
- **Queue (D3).** Paths share an entry only when their contents overlap (a file or folder inside a queued folder) or when they are files of one folder: `queue_model.group_overlapping`, not the engine's `group_input_roots`, so a file in the parent folder of a queued folder gets an entry of its own (openspec `gui-queue-overlap`). A path a queued folder holds is not listed; `AddResult.merged` reports it and the controller turns that into a line for the window. A path merges into an entry only while that entry waits; the entry that takes others in keeps its own chosen output folder. A path for a root that is running or finished becomes a new waiting entry placed after the last entry of that root. Adding only asks "does the path exist"; a path that does not exist is not queued and is reported in `AddResult`. Only a waiting entry can be given an output folder; any entry that is not running can be removed (see "Removing and Clear"). Grouping looks at the disk as it is now, and a path that is gone counts as a file of its parent folder, so a waiting entry whose own paths vanished or changed kind is left out of every regrouping (`QueueModel._groupable`): it keeps its root, takes nothing in, and fails at Start. `Controller.start` regroups once more, so no two entries of a batch overlap; their roots may nest (a file's folder around another entry's folder), which is safe because each entry is its own engine call and calls never run at the same time.
- **Output folder.** `Controller.set_output` checks with `output_location.resolve_output_dirs` against every other waiting entry and returns the refusal text (`error.<code>`), or None. The whole batch is checked together again at Start (`queue_model.refused_outputs`).
- **Start (D4).** `Controller.start` takes the entries that wait now, in queue order, and checks each before anything is touched: every path still exists and is still the kind of item that was added (`queue_model.missing_path`, so a vanished folder never makes its parent the root), no other running process has a work directory in the root (`queue_model.root_in_use`), and the output folders pass together. A failed check makes the entry `failed` with the reason. The path and in-use checks run again right before each entry starts. These checks run on the interface thread.
- **One engine call per entry (D5).** The interface thread starts the next entry when it applies the end of the previous one (`Controller._advance`); the worker job checks the engine (`archive_utils.resolve_seven_zip_path`), calls `main.extract_files` for that entry's paths with the shared `PasswordBooks`, the batch's one `RunControl`, the chosen output folder, both prompt callables and the destination callable, and turns any exception into `failed` with its text. The deletion mode comes from the `recycle_bin` callable given to `Controller`, asked when each entry starts. The entry's state comes from the call's return value: no result means the root never started (the entry waits again), `PoolResult.cancelled` means cancelled, otherwise done or done with unresolved.
- **Event sink.** Installed with `events.set_sink` at Start and removed when the batch ends. Every `Notice` becomes a message of the entry whose call is under way, also one that arrives before `RootStarted`.
- **Live view (D9).** An `ItemUnresolved` mark is provisional: it goes when a later event shows the item in progress (`ItemStarted`) or finished (`ItemOpened`, `SetAssembled`, which also settles the set's volumes). The entry's result replaces the live list (`entry.live` becomes None).
- **Pause, resume, cancel.** One `RunControl` per batch. `pause` → `pausing`; the engine's `RunPaused` → `paused`, but only while the pause is still wanted (late news after a resume or a cancel is ignored). A pause that is still requested when an entry ends is reached between two entries: the batch is `paused`, the next entry stays `waiting`, and `resume` starts it. `cancel` → `cancelling`; entries that did not start stay waiting; a cancel while paused between entries ends the batch at once. A new batch gets a new control.
- **Prompts (D7).** `Controller._ask_password` and `_ask_recovery` are the engine's callables. They post the question with an `AnswerSlot` and block the worker until `answer_password`, `skip_password`, `skip_all_passwords`, `answer_recovery` or `close_prompt` (the default: skip, keep) is called on the interface thread. "Skip all" is kept in the batch and answered by the controller for later roots. `cancel` requests the cancel first and then gives an open prompt its default, and a question that arrives after the cancel is answered with its default without being shown. A typed password goes from the answer to the engine and is kept nowhere; the slot drops it when it is taken.
- **Closing the window.** `request_exit` returns True when no batch runs; otherwise it cancels as above and listeners get the change `exit` when the batch has ended.
- **Result (after the call has returned).** `result_view.build_result` runs when `extract_files` is back, not at `RootFinished`, so a kept source that was uncloaked is listed under the disguised name it has on disk again. It uses the console's helpers and texts (`render.output_location`, `render.was_discarded`, `render.summary_lines`, `render.password_text`, `render.reason_text`): unresolved items with reason and place (input folder, output folder, not kept after a cancel with the sources that produce it again, kept work directory), the lineage tree of archives and sets with original names, and the summary by the entry's deletion mode. `Controller.requeue` queues a finished entry's still existing paths again.
- **What the views are given, so they compute nothing.** `BatchView` says which buttons work (`can_start`, `can_pause`, `can_resume`, `can_cancel`), whether the window may close (`safe_to_exit`), the batch's text, and `waiting`, the number of entries Start would take. `LiveView.overall_percent` is the entry's progress from 0 to 100: the finished archives plus the share of the one in work, of all that are known now (it can go back when an archive turns out to hold more archives). Texts are already written in the language of the run.
- **Text.** Keys of the graphical program start with `gui.`; where the console already has the text (finished lines, reasons, summary, recovery list) the same key is used.
- **Tests** (no toolkit, no real 7-Zip): `tests/test_gui_queue.py`, `test_gui_controller.py`, `test_gui_progress.py`, `test_gui_run_control.py`, `test_gui_prompts.py`, `test_gui_result.py` drive the controller on `InlineThreads` with plain calls; a test acts "while the batch runs" from a listener (`tests/gui_support.py`). `test_gui_threads.py` runs the same controller on real worker threads, with the test thread as the interface thread.
- **Overview of a waiting entry** (openspec `gui-waiting-overview`). `gui/overview.py` (toolkit-free): `look_into(paths, output_dir)` counts what a run would scan, using `file_utils.read_dir` and the detector's `explain` (both read only): archives (a multipart set once), sets, names that look disguised, other files, the largest rows; at most 20000 files. `Overviews` reads each entry's folder once per paths and output folder through `rule_editor.Background` (`bridge.QtBackground` in the window) and builds `OverviewView` with the plan (passwords the root's list would try, and `Controller.recycle_bin_for_next_start`). The Tasks page passes it to `WaitingView.render_overview`.
- **Removing and Clear** (openspec `gui-queue-and-output`). Every entry that is not running and not waiting for an answer can be removed (`QueueEntry.removable`, `QueueModel.remove`), and `Controller.clear()` removes all of them; `BatchView.can_clear` says whether there is something to clear. Removing is a queue action and never touches a file.
- **The default output folder.** The Settings page may name one folder for extracted files (`settings_store.Settings.output_folder`; None keeps each root's `unzipped`). The controller asks it through `default_output_folder` (wired in `app._controller_for`, which also subscribes `refresh_outputs` to the settings) and `QueueModel.set_default_folder` gives each waiting entry without a chosen folder `<folder>/<root name>` (`default_output_name`), numbered ` (2)`, ` (3)`... against the names of the entries before it and of the ones that have started. `QueueEntry.given_output` (chosen, else default) is what `refused_outputs` checks and what Start hands to `extract_files(output_dirs=...)`; a started entry keeps its folder.

## Graphical program: toolkit layer (PySide6)
Everything that imports PySide6. It renders the view model and forwards what the user does; it decides nothing.

- **Optional dependency.** `pyside6-essentials` is in the Poetry group `gui`, which is optional: `poetry install --with gui`. The console program never imports `deepunzip.gui`, and `deepunzip/gui/__init__.py` and the controller layer import without PySide6 (`tests/test_gui_imports.py`). PySide6 6.12 has wheels for Windows x64 and ARM64, macOS 14 or later (universal), Linux x64 (glibc 2.34) and Linux ARM64 (glibc 2.39); these limits are the graphical program's only. `mypy` ignores missing imports for `PySide6.*` only, so the type check passes with and without the group; run it both ways when this layer changes. Without PySide6 every Qt value is `Any`: a function that returns one says `str(...)`, `int(...)` or `bool(...)`, or `warn_return_any` fails there.
- **Run from source.** `poetry run deepunzip-gui [folders and files]`, or `python -m deepunzip.gui.app`. Packages: see "Graphical program: packages and the program's own installation".
- **Modules.**
  - `app.py`: `main()`. It refuses a Python older than the project's (3.13) first, then imports no toolkit until it knows PySide6 loads; in a source run without it, it prints one line (`gui.missing_toolkit`, naming the `gui` group) to stderr and returns 2. Other errors before the window exists, and `--self-check`, are described in "Graphical program: packages"; the window is built in `_build_window`. It sets the language once (`i18n.set_language(i18n.resolve_language(saved=...))`, with the language saved in the settings, see "Graphical program: settings") before the first view is built, puts the program's arguments in the queue, and joins the worker after the event loop has ended. A PySide6 that is installed but fails to load is not reported as missing: the import error says why.
  - `bridge.py`: `QtThreads(WorkerThreads)`, the only module that knows both threads and Qt signals.
  - `theme.py`: the one dark theme: colours, sizes and font families as constants, and `style_sheet()`. Views name what a widget is with Qt properties (`role`, `tone`, `mono`, `status`, `selected`); no colour or size is written in a view.
  - `views/application.py`: the `QApplication` (theme, window icon, Qt's own translation, macOS file-open events). `views/main_window.py`: rail, pages, drag and drop, the questions as dialogs, closing. `views/tasks_page.py`: top bar, queue column, detail pane, the empty state. `views/queue_list.py`, `views/detail.py`, `views/dialogs.py`, `views/rail.py`, `views/widgets.py` (building blocks), `views/services.py` (what the window asks of the system).
- **Views decide nothing.** A view reads `Controller.entries`, `entry(id)`, `batch_view()` and `prompt`, redraws on `subscribe` changes (`queue`, `entry`, `batch`, `prompt`, `exit`, `attention`), and calls the controller's methods for clicks. If a view seems to need a rule (when a button works, what a click means, how a number is computed), add it to the controller or the view model with a toolkit-free test. A view imports only modules of `deepunzip.gui` (the view model, the controller, the toolkit-free module of its page, the theme, the bridge) and `i18n`: no engine module and no threads (`tests/test_gui_imports.py`). Pages are added with `MainWindow.add_page`: the window itself brings Tasks and Global passwords, and `app._run` adds Rename rules (`add_rules_page`) and Settings (`add_settings_page`); the rail orders them by `rail.ORDER_*`. A page with a method `before_leave(proceed)` is asked before another page's button takes the user away from it, and before the window closes while it is shown. What the views do keep for themselves, so that it is known and does not grow:
  - what exists only on screen: the selected entry (the entry just added or queued again; the first one when the selected one is gone), what was typed, the last refusal of an output folder, and the note that a folder could not be opened;
  - how things look: the colour of each entry state and message level (`queue_list.STATE_TONES`), the paths of an entry shown relative to its root, at most `queue_list.FILES_SHOWN` of them on a card, a middle ellipsis for a path that does not fit, and "Open output folder" disabled when the result names no folder;
  - two input rules: "Use this password" does nothing while the field is empty (the engine already tried no password), and an output folder chosen for an entry that has started meanwhile is dropped (`Controller.set_output` raises for an entry that does not wait).
- **Thread rule (the bridge).** `QtThreads.post` runs on the worker: it puts the update in a queue under a lock and emits a signal that is connected with an explicit queued connection, so the slot runs on the thread that created the `QtThreads` object, the interface thread. The slot hands the queued updates to `Controller.apply` one by one, oldest first. A progress update replaces the newest queued update when that one is progress of the same entry; nothing else is ever replaced or reordered, so a percentage cannot land on the next archive. `wait` is `WorkerThreads.wait`: the worker blocks on the `AnswerSlot` until the interface thread answers. No view touches a thread or a lock. **A Qt object is destroyed on its own thread only.** Python's garbage collector runs on whichever thread allocates, also on the worker, and PySide6 defers the deletion to the interface thread for widgets only, not for a plain `QObject`. So a plain `QObject` in this package is never Python's to destroy: it has a Qt parent (the bridge's `_Wake` is a child of the application object, refers to its bridge weakly, and is handed to `deleteLater` when the bridge is dropped: `bridge._wake_for`; `tests/test_gui_bridge.py` collects on another thread and checks where the object dies).
- **Language.** Every label, button, tooltip and dialog text is a `gui.` key with all five languages (or an existing console key where the text is the same). Views call `t()` when they are built or refreshed, never at import time. Qt's own texts (its file dialog, the menu of a text field) get Qt's translation for the same language where Qt ships one (`application.install_qt_translation`: `zh` → `zh_CN`, `zh-TW` → `zh_TW`, `ja`, `ko`). Texts are always shown as plain text: a file name is never read as markup.
- **Paths into the queue (D13).** A drop on the window, the folder and file choosers, the program's arguments and macOS file-open events (`Application.event`, which is how a drop on the app icon arrives; paths that come before the window listens are kept) all end in `MainWindow.add_paths` → `Controller.add_paths`. None starts extraction. Paths that do not exist are shown in a notice.
- **Questions do not block the window (D7).** The password dialog and the interrupted-run dialog are dialogs of the window with `Qt.NonModal`, never application-modal. Qt's window modality is not used for them: it stops all input to the window, so Cancel and the close button would be dead, which the spec forbids. `MainWindow._sync_question` shows the dialog of `Controller.prompt` and no other; a dialog is bound to its prompt and reports each answer once, so a late close cannot answer the next archive's question. Closing a question (close button, Escape) is its default answer (`Controller.close_prompt`). The password field is plain text on purpose (D10), and it is cleared when the answer is given.
- **While the window is not looked at.** The controller sends the change `attention` when a question opens and when a batch ends (not when it ends because the user is closing the window); the window answers with `QApplication.alert`, which flashes the taskbar button on Windows and bounces the Dock icon on macOS until the window is activated. The window's title is `BatchView.title`: the product, `"<done>/<total> – <product>"` for the archives of the running folder, `"Answer needed – <product>"` while a question waits, `"Paused – <product>"`. It ends with the product name, which Qt then does not append again on Windows and Linux. `apply_look` asks for the dark colour scheme, so the title bar the system draws matches the theme in light mode too.
- **Closing.** Without a batch the window closes at once. During a batch `closeEvent` is refused and a confirmation is shown (this one is window-modal); on confirm the window calls `Controller.request_exit` and closes only when that returns True or the change `exit` arrives.
- **System services are injected.** `views/services.Services` holds four callables: choose a folder, choose files, open a web address, open a folder. Tests and screenshot runs pass their own, so no test opens a system dialog, a browser or a file manager. The two links are `services.PROJECT_URL` and `services.ISSUE_URL`; the program makes no network request itself.
- **App icon.** `icons/app_icon.png` is read from the source tree next to the package (`services.app_icon_path`) and scaled without smoothing (pixel art); when it is not there the window simply shows none. Shipping it in a package belongs to `package-gui-release`.
- **Tests never open a window.** `tests/qt_support.py` sets `QT_QPA_PLATFORM=offscreen` before the one application object of the test process is created, whatever the environment says, and offers `process_until(condition)`; tests do not sleep and do not depend on timing. Test modules that need the toolkit start with `pytest.importorskip("PySide6")`, so the suite passes without the group. `tests/test_gui_app.py` (no toolkit needed: the missing-toolkit line and exit code, the declared command and group), `tests/test_gui_bridge.py` (order, interface thread, merged progress, a prompt blocks the worker), `tests/test_gui_window.py` (the window on the fake 7-Zip: queue, a whole batch, the dialogs, closing, language, arguments).

## Graphical program: password book editors
The folder passwords of the selected entry and the Global passwords page (`openspec/changes/archive/2026-11-29-add-gui-password-books/`). Every decision is in `gui/password_books.py`, which imports no toolkit; the views are `gui/views/password_views.py` and the tabs in `gui/views/detail.py`.

- **One store, shared with the engine.** `password_books.BookEditors` edits `Controller.books`, the `PasswordBooks` that every engine call of the window gets, so an editor and a running extraction hold the same `BookFile` objects. Never open a second store for a view: two objects for one file lose updates. Nothing in the engine was changed for the editors. A password added while an entry runs is tried on what that run opens or retries afterwards (the growth counter of "Passwords handling": at each round, before a prompt, and after a skipped prompt), a removed one is not tried on attempts that start later, and neither interrupts the attempt in progress. An archive that is already unresolved for a password stays unresolved in that run; "Queue again" retries it.
- **Save on every edit.** Add, remove and move-to-global each save at once, and only the file that was edited (`BookFile.save`; the move is `PasswordBook.move_to_global`, global file first). After a save the list is what the store reports, which is the file on disk, including lines someone added by hand. There is no Save button and nothing is left pending.
- **A save that fails is undone, edit by edit.** `BookFile.save` raises before it clears its pending changes, so the editors take their own edit back (`remove` after a failed add, `add` after a failed remove; for a move, whichever of the two files failed). The list then is the one on disk, the engine's end-of-root save does not write the edit later, and the view model carries the error (`summary.passwords_failed` with the reason only). Do not use `BookFile.reload` for this: it would also drop a learned password whose own save failed, which must stay in memory. A move whose folder save fails leaves the password in both books, never in neither. The undone edit has still bumped the growth counter, so a running entry retries its password-failed sets once more for nothing.
- **Numbers.** A row shows the password's place in the root's list now (`PasswordBook.get_passwords`, the list `SevenZipEngine._ref` numbers from): folder rows continue after the global count, and a folder password that is also global is listed once, with its global number and the note "also in the global book". The global page numbers the global book from 1. A result keeps the number a password had when its archive opened. The editors keep each finished entry's list from the moment it finished (taken on the controller's `entry` change) and the folder view says that the numbers may no longer match when the list is different now, in any way.
- **The program folder as a root** has no folder book (`PasswordBook.folder_file is None`): the view says that its `passwords.txt` is the global book and leads to the global page; the three folder edits are refused.
- **Removing a global password asks first.** The question is state of the editors (`ask_remove_global`, then `confirm_remove_global` or `cancel_remove_global`), shown on the row; it is not a dialog.
- **What is a password.** The typed text without the blanks around it (the file stores one trimmed password per line); empty text and text with a line break are not added. A password that is already in the book is not added again and the view model says so. A global password may also be put in a folder book.
- **Views.** `password_views.BookPanel` (field, last error or note, rows) is used by `FolderPasswordsTab` and `GlobalPasswordsPage`; both redraw on `BookEditors.subscribe` and rebuild rows only when the view model differs, so the field is never recreated. `detail.EntryTabs` puts the unchanged `DetailPane` (still `TasksPage.detail`) and the folder tab on two tabs; the open tab stays open from one entry to the next. `MainWindow` creates the one `BookEditors`, adds the page with `rail.ORDER_PASSWORDS` and binds the tab. Passwords are shown and typed as plain text on purpose (D2). What these views keep for themselves: the open tab, and what was typed and not yet added (kept when the editors did not take it, dropped when another entry is shown).
- **Tests:** `tests/test_gui_password_books.py` (no toolkit: view models, edits, failed saves, the confirmation, the shared store, edits during a run on the fake 7-Zip, the numbers note), `tests/test_gui_password_views.py` (offscreen: the tabs, both editors, the link, an edit behind an open password dialog on a real worker thread).

## Graphical program: settings (`deepunzip-gui-settings.json`)
The Settings page holds the two choices the engine already has, remembered between starts, and the About block (`openspec/changes/archive/2026-11-29-add-gui-settings/`).

- **What may be added.** Only a choice the engine already has. The page offers exactly two: the language (follow the system, or one of the five) and what happens to extracted originals (recycle bin, the default, or permanent deletion). No new engine option, no default output folder, no theme, and nothing for the console program. A new key in the file needs a default that changes nothing, and a value this version does not know must give that default.
- **The file.** `deepunzip-gui-settings.json` in the program folder (`modules/program_folder.py`), next to `passwords.txt` and the user rules file: `{"version": 1, "language": "system" | "en" | "zh" | "zh-TW" | "ja" | "ko", "permanent_delete": false}`. `gui/settings_store.py` (`SettingsStore`) is the only code that reads or writes it. Loading never raises and never writes: a missing file, a file that is not a JSON object, or an unknown value for a key gives the default for that key (`permanent_delete` must be a real `true`; the language must be one of the listed values exactly). A save reads the file as it is now, changes the keys it knows, keeps every other key, and replaces the file in one step (`utils.write_text_atomic`). The name is in `const.IGNORED_FILES` and the staging files (`.deepunzip-staging-<random>.tmp`) are skipped by `const.is_ignored_file` (as literals: `const.py` must not import the graphical package) and the name is in `.gitignore`, because the program folder of a source run is the repository root.
- **The console program never reads it.** `--permanent-delete` and `DEEPUNZIP_LANG` are its only sources. Outside `deepunzip/gui/` the file name appears in `const.IGNORED_FILES` and nowhere else (`tests/test_gui_settings_language.py` checks that, and that a console run opens no such file).
- **Language.** `i18n.resolve_language(saved=...)`: `DEEPUNZIP_LANG`, then the saved choice, then the system language, then English. Only `gui/app.py` passes `saved`; "system" (or any value that names no language) is like none. `app.main` creates the `SettingsController` first, which reads the file once and asks for no text, then sets the language, then builds the first view. A change on the page is saved and applies at the next start: the texts of the running program do not change. The page says so in the language of the run and, once the choice differs from the one this start was made with, also in the newly chosen language; when `DEEPUNZIP_LANG` names a language it adds that the variable comes first.
- **Deletion mode.** `SettingsController.recycle_bin` is the `recycle_bin` callable of the queue's `Controller`, asked when each entry starts, so a running entry keeps the mode it started with and the next one uses the new choice. Permanent deletion is not stored when it is pressed: `choose_deletion(True)` opens the question (`SettingsView.confirming`), and only `confirm_permanent_delete` stores it. Closing the question is "no". Going back to the recycle bin asks nothing, and withdraws an open question. The question's dialog is not modal (`dialogs.QUESTION_MODALITY`, shown with `show()`, never `open()`), like the engine's questions: Pause, Cancel and the close button must stay usable while a batch runs. So anything can be pressed while it is open, and the controller takes it: a question that is never answered stores nothing.
- **A save that fails** (`OSError`, a read-only program folder) is reported on the page (`SettingsView.save_error`) and the choice still applies until the program closes.
- **About.** Product name and version (`deepunzip.__version__`), the bundled 7-Zip version, the program folder with a button that opens it, and four links (`gui/links.py`: project page, issue form, release notes, licence). `settings.bundled_seven_zip_version` reads `7z/manifest.json` from the repository in a source run and from the bundled data of a packaged program (`sys._MEIPASS`); the package does not ship it there yet (`package-gui-release`), and when it cannot be read the page shows the program version alone. The program makes no network request: links and the folder open through the injected `Services`.
- **Modules.** Toolkit-free, with every decision: `gui/settings_store.py`, `gui/settings.py` (`SettingsController`, its view dataclasses), `gui/file_associations.py` (format catalog, macOS Launch Services / Windows HKCU / Linux XDG backends, `Info.plist` archive types), `gui/links.py`. Toolkit: `gui/instance.py` (`SingleInstance` local socket / named pipe forwarding scoped to `program_folder()`), `gui/views/settings_page.py` (`SettingsPage`, `ConfirmDeletionDialog`, and `add_settings_page(window, settings, services)`, which `app._run` calls; the page stands at `rail.ORDER_SETTINGS`). The page renders `SettingsController.view()` on every change and calls its methods for clicks; it sets the checked choices from the view each time, because Qt checks a pressed choice before the controller has agreed.
- **Quick-open and default archiver** (`openspec/changes/archive/2026-12-13-add-default-archiver-and-quick-open/`). `Settings` adds `auto_extract_on_open` and `auto_close_after_extract` (both `False` by default, strict `bool`), plus `previous_default_handlers` (written only when non-empty). `Controller.open_external_paths(paths, launched=...)` starts extraction automatically when `auto_extract_on_open` is on, chains newly arrived external paths if a batch is running, and emits `exit` (closing `MainWindow`) only when `launched=True`, `auto_close_after_extract` is on, every entry resolved cleanly (`EntryState.DONE`), nothing is waiting, and no manual interaction or missing path disarmed it. Manual drops/choosers (`add_paths`) still only queue. `SingleInstance` forwards subsequent launches (`--open` or paths) to the running window for the same user data folder (`--self-check` skips it). The Settings card offers the 7 everyday archive format groups (`.zip`, `.7z`, `.rar`, `.tar`, `.gz / .tgz`, `.bz2 / .tbz2`, `.xz / .txz`; excluding `.iso`/`.img`/`.bin`) with per-format live status, Set as default, and Unset/Restore default on macOS, Windows (per-user `HKCU` + `ms-settings:defaultapps?registeredAppUser=DeepUnzip` for `UserChoice`-protected types), and Linux (`.desktop` + `mimeapps.list`); source runs stay read-only. `scripts/build.py` declares archive document types (`LSHandlerRank: Alternate`) and `UTImportedTypeDeclarations` in `DeepUnzip.app/Contents/Info.plist`.
- **Tests.** Without the toolkit: `tests/test_gui_settings_store.py` (the file), `tests/test_gui_settings.py` (the controller: choices, notes, confirmation, a running root keeps its mode, a failed save, About, quick-open, default archiver), `tests/test_gui_settings_language.py` (precedence, the start of the program, the console program), `tests/test_file_associations.py` (macOS/Windows/Linux backends and source-run guard), `tests/test_gui_quick_open.py` (controller auto-start/auto-close state machine). With it: `tests/test_gui_settings_views.py` (the page, the dialog, the page in the window, and the real program started with saved choices), `tests/test_gui_instance.py` (single-instance forwarding), `tests/test_gui_window.py` (quick-open through the window), `tests/test_gui_fit.py` (five-language button fit). A script that builds the window outside pytest must point `program_folder.program_folder` at a temporary folder first, or it reads and writes the settings file of the repository.

## Graphical program: Rename rules page
The page that edits the uncloaking rules (`openspec/changes/archive/2026-11-29-add-gui-rule-editor/`). It is split like the rest of the graphical program: `deepunzip/gui/rule_editor.py` (`RuleEditor`) holds every decision and imports no toolkit; `views/rules_page.py` and `views/rule_form.py` render `RuleEditor.view()` (a `PageView` of plain data and finished texts), redraw when the editor's `subscribe` listener is called, and call the editor's methods for clicks and keys. The rules themselves, their validation and their file are `modules/cloak_rule_store.py`, used as it is (see "Renaming/Uncloaking rules").

- **Working copy (the rule of this page).** The editor loads the rules in effect into a working copy and every edit changes only that copy. Nothing reaches an extraction until `save()` writes the whole list with `store.save`. `extract_files` loads the rules once per call, so a folder that is running keeps the rules it started with and the next folder that starts uses the saved list; the page says so. A rule in the working copy is the JSON object the store read: the editor changes only the keys it knows and never drops one, so unknown keys of a rule (and, in the store, of the file) survive a save. The working copy stays in file order; each rule has an editor id that is never written into the rule, so a problem the store reports by position finds its rule.
- **Order is priority (D2).** The list shown is sorted by priority, highest first, ties in file order, which is the order the detector tries the rules. There is no other way to reorder. While the priority field holds something that is not a whole number, the rule keeps the place its last whole number gave it. Only the plain form of a number counts (`7`, `-5`, not `007` or `+7`), so the field always shows what the rule holds.
- **Problems (D3).** `view()` runs `store.validate` on the working copy and `map_problems` puts each problem at its rule and JSON key, with the store's own text (`RuleProblem.message()`). The store reports a duplicate name at the later rule only; the editor shows it at every rule that carries the name, because the rule being edited may be the earlier one. `can_save` is False while there is any problem.
- **When Save is available.** The list is valid and there is something to save: edits, a user file that is not valid (the save replaces it), or a user file saved with other built-in rules (the save is "keep my list" and ends the note, D7). A clean page on the built-in rules offers no Save, so nobody pins the built-in rules into a user file by accident. A save the store refuses or cannot write puts the store's text in `PageView.error`; the working copy stays.
- **Restore (D8).** `request_restore` asks, `confirm_restore` calls `store.reset(use_recycle_bin=True)`, always the recycle bin, whatever the deletion setting for sources is. A failed removal shows the store's text and keeps the list. Without a user file, Restore only takes back unsaved edits.
- **An invalid user file.** The page lists the built-in rules as the working copy, shows the store's problem, and leaves the file as it is until the user saves or restores. When the page is shown again without unsaved edits it reads the file anew (`RuleEditor.shown`).
- **Fields by matching type (D6).** `RuleForm` says for each field its label, its JSON key, a help text for the rule's way of matching (`both`, `both` with an empty extension pattern, `filename`, `ext`) and whether it is open. A pattern the matching type does not use is closed, except while it has a problem: the store checks both patterns whatever the matching type, so a closed field with a broken pattern would block Save with no way to fix it.
- **Broad-rule hint (D9).** `is_broad`: an enabled rule none of whose patterns in use contains `7z`, `rar` or `zip`. A hint in the form, never a problem.
- **New rule.** Valid, switched off, named `new_rule` (`new_rule_2`, ...), with a priority above every other rule: it does not block Save and changes no extraction until it is switched on.
- **Try a file (D4).** `try_file(path)` runs `store.preview_file` on a deep copy of the working copy through the editor's `Background` (`InlineBackground` in tests, `bridge.QtBackground` in a window: a daemon thread, the answer back on the interface thread through a queued signal). An answer is dropped when the rules were edited or another file was chosen meanwhile (a token), and an edit takes the shown answer away, because it was about other rules. While the working copy is not valid its problems are shown instead and nothing runs. The rule that decided is selected. Known limit: Python's `re` holds the interpreter lock for a whole match, so a pattern that takes very long still freezes the window; the thread only helps with a slow file.
- **Questions.** Restore and "leave with unsaved edits" are `PageView.question`; the page shows the dialog of that question and no other (`RulesPage._sync_question`), window-modal and opened with `open()`, never `exec()`. Closing a dialog changes nothing.
- **Leaving the page.** `MainWindow._leave_for` runs when a page button is pressed: if the page that is shown has a method `before_leave(proceed)` and it returns False, the page stays (its button is checked again) and calls `proceed` once it may be left. `RulesPage.before_leave` asks `RuleEditor.request_leave`; "save" leaves only when the save worked. `MainWindow.show_page` from code asks nobody. Closing the window does not ask about unsaved rules.
- **Registration.** `rules_page.add_rules_page(window)` builds the editor and the page and calls `MainWindow.add_page(..., rail.ORDER_RULES)`; `app._build_window` calls it. A bare `MainWindow` has the Tasks and Global passwords pages.
- **What the views keep for themselves.** How things look: a rule name wraps after an underscore, the colour of a trial's answer (`rule_form.OUTCOME_TONES`), the switch (`rule_form.Switch`, painted with the theme's constants). A field's text is written only when it differs from what the field holds, and the views forward `textEdited` and `clicked`, so typing never moves the cursor and rendering never loops. Of the files chosen in the chooser the first one is tried (`Services` has no single-file chooser).
- **Text.** Keys `gui.nav.rules` and `gui.rules.*`, one block at the end of the `gui.` keys.
- **Tests.** `tests/test_gui_rule_editor.py` (no toolkit: the working copy, order, problems, saving, restoring, trying, leaving, a root that runs while rules are saved) and `tests/test_gui_rule_views.py` (offscreen: the page, the dialogs, the window's hook, `QtBackground`, the page in the program). A test that restores replaces `store.send2trash`, so nothing reaches the real recycle bin.

## Graphical program: packages and the program's own installation (`package-gui-release`)
The graphical program ships as its own download beside the console one: ten release assets.

- **One Python, 3.13.** The project (`pyproject.toml`), the type check, the start check of the graphical program (`app.MINIMUM_PYTHON`) and every job of both workflows use Python 3.13; `tests/test_release.py::test_one_python_everywhere` holds them together. Why the graphical program could not use 3.11 even before that: on Python 3.11 PySide6's Linux packages give back references to `True` and `None` they do not hold (one per signal, per slot Qt calls, per `property()` of a name that is not set), and the interpreter stops with a fatal `bool_dealloc` / `none_dealloc` after some thousand calls, often only at exit. From 3.12 on those objects are immortal. `app.main` refuses an older Python before it tries the toolkit (`gui.start.python_too_old`), and `tests/test_gui_refcounts.py` counts the references directly, so a toolkit and Python that do not go together fail by name.
- **Two build targets** (`scripts/build.py`). `poetry run build`: the console program, one file, `dist/deepunzip[.exe]`, with PySide6 and shiboken6 in the spec's `excludes`. `poetry run build --gui`: windowed; one file, `dist/deepunzip-gui[.exe]`, on Windows and Linux (it unpacks itself into `sys._MEIPASS` in the temporary folder at each start; owner's decision 2026-12-06, openspec `gui-one-file-package`), or `dist/DeepUnzip.app` on macOS, a folder in a bundle (entry `scripts/standalone_gui.py`, icon `icons/app_icon.icns` / `.ico`, no UPX). Required assets are checked before anything is removed, and each target removes only its own output and work folder. The graphical program carries the engine, its licence, the built-in rules, `7z/manifest.json` (the Settings page reads the 7-Zip version from it), `icons/app_icon.png` and `licenses/pyside6/`; on macOS the data root is `Contents/Frameworks`.
- **Toolkit notices.** `licenses/pyside6/NOTICE.txt` (toolkit, version, licence, where its source is) and the LGPLv3 and GPLv3 texts. The PySide6 wheels carry no licence file; the texts were copied byte for byte from an installed copy of the standard texts, never typed. On macOS the toolkit's libraries stay separate files in the bundle; on Windows and Linux the notice tells the user to rebuild the program from the published source with a modified toolkit (LGPL-3.0 section 4(d)(0)). Keep that paragraph true when the build changes.
- **Self-check.** `deepunzip-gui --self-check [--self-check-report PATH]` does all of the start except showing the window, on the offscreen platform whatever the environment says, and never opens a message box; it exits 0 with the report `ok`, or 2 with the reason. The engine check is the controller's own (`controller.engine_problem`). Without `--self-check`, an error before the window exists goes to stderr when there is one and into a native message box (Windows `MessageBoxW`, macOS `osascript`, elsewhere Qt's box when a display exists), exit code 2; a source run without the `gui` group keeps its one line and no box. Tests replace `app.message_box` (autouse fixture in `tests/conftest.py`) and run the start as on a supported Python (`_supported_python`); a windowed Windows program has no standard streams, which `tests/test_gui_no_streams.py` covers.
- **No console windows.** `seven_zip_runtime.child_process_options()` gives every 7-Zip process the Windows "no window" creation flag, and nothing elsewhere (never `creationflags=0`); `tests/test_no_console_window.py` checks every `subprocess` call of the package. With the flag 7-Zip no longer shares the console program's console, so `run_with_progress` terminates its process when it is interrupted.
- **The program never scans its own installation.** `program_folder.installation_paths()` is the program's own places: `installation_folder()` (the folder of a frozen one-folder package or the `.app` bundle) when there is one, else for a frozen one-file program, the console program too, its executable and `sys._MEIPASS`, the folder it unpacked itself into; empty for a source run. `file_utils.read_dir` skips them by place on disk wherever they lie under the root, folders and files alike (`tests/test_installation_scan.py`); a file passed by itself is still taken. The self-check requires the executable and `sys._MEIPASS` to be inside these places. The program folder for the user's files is another folder: the graphical program's is a folder of the user (see "Passwords handling").
- **Release packaging** (`scripts/release.py`). `package <target>`: the console archive, unchanged. `package <target> --gui`: `deepunzip-gui-vX.Y.Z-<target>.zip` (Windows) or `.tar.gz`, the one-file `deepunzip-gui[.exe]` at the top with the notices beside it, as in the console archive, or on macOS `DeepUnzip.app` with the notices beside it; the bundle is packed with symbolic links kept as links (a link that leaves the package is refused) and file modes kept. `verify-assets` and `publish_release.cjs` require exactly ten archives. `scripts/smoke_test.py --gui-executable PATH` and `--gui-package TARGET` run the self-check on a copy and read only the exit code and the report file. Because the self-check runs offscreen, `--gui-package` first requires the package to hold the desktop's window plug-in under a `platforms` folder (`qwindows.dll`, `libqcocoa.dylib`, `libqxcb.so`): in the app bundle on macOS, in the one-file program's table of contents elsewhere (`smoke_test.embedded_files`, PyInstaller's `CArchiveReader`); only Linux also starts a real window in CI.
- **CI build job order** per target: console build, smoke test, package; graphical build, self-check, package, self-check of the unpacked archive; on Linux x64 `scripts/gui_window_check.sh` starts the package in a fresh `ubuntu:24.04` container under Xvfb with the real `xcb` plug-in and requires the main window, seen from outside with `xdotool`; then the artifacts `package-<target>` and `package-gui-<target>`. The Linux build machine installs the display plug-in's libraries so that PyInstaller packs them; the window check deliberately does not install them.

## Multipart sets across containers
Multipart volumes may come from the input root or from any container, at any depth. The work pool (`deepunzip/modules/work_pool.py`, its set assembly in `pool_assembly.py`, with pure helpers in `multipart_assembly.py`) treats them uniformly.

- Primary vs continuation identification (`multipart_assembly.parse_volume_name`):
  - 7z volumes: primary is `.7z.001`; continuations are `.7z.002+`.
  - TAR multipart: primary is `.tar.gz/.tar.bz2/.tar.xz.001`; continuations are `.002+`.
  - Generic 7-Zip split (any extension): primary is `name.<ext>.001`; continuations are `name.<ext>.002+` (3+ zero-padded digits; covers `.zip.001`, `.rar.001`, `.iso.001`, ...).
  - RAR volumes: primary is `.rar` or `.part1.rar`; continuations are `.r00`, `.r01`, ... and `.part2+.rar`.
  - ZIP spanned: primary is `.zip`; continuations are `.z01`, `.z02`, ...
  - ZIPX spanned: primary is `.zipx`; continuations are `.zx01`, `.zx02`, ...
  - ARJ volumes: primary is `.arj`; continuations are `.a01`, `.a02`, ...
  - ACE volumes: primary is `.ace`; continuations are `.c00`, `.c01`, ... (classification only: the bundled 7-Zip cannot extract ACE, so such sets fail and their parts are retained).

- Behavior:
  - Continuations are never opened as containers. They wait in the pool until a set uses them, or they are preserved to the output.
  - `.rar`/`.zip`/`.zipx`/`.arj`/`.ace` are set primaries only while a matching continuation exists. One that already failed as a single container becomes a primary when a continuation appears later. One whose set fails, and that was never opened as a container, falls back to being opened as a container.
  - Assembly runs only when no container is pending. It uses pool items only, and widens scope: the primary's folder, then its subtree, then each ancestor's subtree, never above the input root.
  - Each combination goes through, in order:
    - prefilters: equal sizes for 7z / numbered splits, and the 7z start-header total;
    - a header-only probe;
    - extraction in an isolated `<work>/.assemble/<n>/` folder.
  - When 7-Zip reports using fewer volumes than chosen, the unused ones are not consumed.
  - A failed set retries when new volumes with its key arrive, or after a password is learned. At quiescence it prompts at most once, then fails.
  - The search is capped at `MAX_ASSEMBLY_ATTEMPTS` (64) probes per set.
  - Byte-identical duplicate volumes count as used.
  - A volume that its set extracted without is no failure (`SetAssembly._superseded`, reason `unused volume`): a continuation left pending whose number a set that extracted also has, in the folder of one of that set's volumes (`X.7z.002` beside `X.7z.001`, when the real volume 2 came out of another archive). A source is `kept` in place and never deleted, a derived one goes to the output, and the run reports it with the notice `notice.unused_volume`. A volume in another folder, or with a number the set does not have, is still `unmatched volume`.

- Validation:
  - Unit tests: `tests/test_multipart_assembly.py`, `tests/test_work_pool.py` (fake engine), `tests/test_pool_engine.py`.
  - CLI-level tests with mocked 7-Zip: `tests/test_main.py`, `tests/test_multipart_file_input.py`, `tests/test_multipart_retention.py`.
  - Real engine: `poetry run python -m scripts.smoke_test`. The end-to-end reproduction is recorded in `openspec/changes/archive/2026-10-25-redesign-work-pool-extraction/validation.md`.

## Non-archive handling during nested scan
The tool treats every file as a potential archive by default. During nested extraction, we probe files with 7‑Zip but avoid flagging regular files (e.g., .mp4) as corrupted by mapping 7‑Zip output appropriately and parsing list output robustly.

- Behavior:
  - All files are candidates for probing via 7‑Zip.
  - If 7‑Zip prints messages like “Can not open file as archive”, “cannot open file as archive”, or “is not archive”, we treat this as unsupported/non‑archive (not corruption) and skip it.
  - Regular files encountered during nested scanning therefore do not produce spurious corruption errors.

- Implementation:
  - `deepunzip/modules/archive_utils.py` → `_raise_for_7z_error()` maps the above messages to `ArchiveUnsupportedError` (non‑archive/unsupported), not `ArchiveCorruptedError`.
  - `_parse7zListOutput()` begins parsing after the dashed separator to remain compatible with varying 7‑Zip outputs.
  - `is_valid_archive()` uses 7‑Zip listing plus the mapping above to determine if a file is an archive.

- Validation:
  - Unit tests: `poetry run pytest -q` should pass.
  - Smoke: running against directories containing non‑archive files (e.g., .mp4) should not produce “corrupted archive” messages for those files.

## Common Local Paths
- 7-Zip: `./7z/windows-x64/7z.exe` + `7z.dll` (Windows), `./7z/macos/7zz`, `./7z/linux-x64/7zzs`, or `./7z/linux-arm64/7zzs`; each platform directory also contains its `License.txt`.
- Built-in uncloaking rules: `deepunzip/config/cloaked_file_rules.json`
- User uncloaking rules: `cloaked_file_rules.json` in the program folder (the repository root in a source run; ignored by git)
- CLI Entrypoint: `deepunzip/__main__.py`

## PR Template (suggested)
- Summary: what changed and why
- Tests: added/updated tests and results (`pytest -q` passes)
- Impact: user-facing behavior changes? update `README.md`
- Risks: edge cases considered; rollback plan if needed

## Troubleshooting
- Poetry not found: install Poetry or run via system Python if necessary.
- Windows path issues: use raw strings or `pathlib` to avoid backslash escapes.
- 7-Zip missing: restore the bundled engine for the host platform (and the DLL on Windows). Unix engines require executable permissions. The CLI validates the engine before extraction changes input files.

## Scope for Agents
- Keep PRs atomic and under ~300 lines of changes when possible.
- Avoid introducing new dependencies unless clearly justified and added to `pyproject.toml`.
- Do not modify bundled binaries under `7z/` except for an explicitly requested upstream upgrade. Preserve official bytes and licenses, and update `7z/manifest.json`.

---

If anything here conflicts with `README.md`, prefer the README and update this file accordingly in the same change.
