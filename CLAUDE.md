# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Always use TDD

This repository follows **Test-Driven Development**. For every feature or bugfix:

1. Write a failing test first (regression test that reproduces the bug, or a test that specifies the new behavior).
2. Confirm it fails for the right reason (`poetry run pytest tests/<file>::<test> -q`).
3. Write the minimum code to make it pass.
4. Refactor with the test green.

Unit tests do **not** execute the real 7-Zip engine — the extraction engine's subprocess calls are mocked with `monkeypatch` and filesystem effects use the `tmp_path` fixture. Pure helpers (regex/grouping/uncloaking/path-normalization) are tested directly. Prefer this style: small, deterministic, no real archives.

## Commands

```powershell
poetry install                                  # install deps (Poetry, Python 3.13+)

poetry run pytest -q                            # run all tests
poetry run pytest tests/test_archive_utils.py -q          # one file
poetry run pytest tests/test_archive_utils.py::test_build_7z_extract_cmd -q   # one test
poetry run pytest -v                            # verbose

poetry run black deepunzip/ tests/              # format (line-length 88)
poetry run flake8 deepunzip/ tests/             # lint
poetry run mypy deepunzip/                      # type check (strict: disallow_untyped_defs)

poetry run deepunzip "C:\path\to\archives"      # run the tool (alias: poetry run dz)
poetry run deepunzip --help                     # CLI smoke test
poetry run build                                # build native standalone -> dist/
poetry run build --gui                          # graphical program -> dist/deepunzip-gui[.exe] (one file) or dist/DeepUnzip.app
poetry run bump-patch | bump-minor | bump-major # version bump (bump2version)

poetry install --with gui                       # optional: PySide6 for the graphical program
poetry run deepunzip-gui                        # the graphical program (paths as arguments are queued)
```

**Quality gates before committing:** `pytest -q` green, `flake8` clean, `mypy` clean, `black` applied, `--help` works. When `deepunzip/gui/` changed, run `pytest` and `mypy` both with and without the `gui` group: the graphical tests skip without PySide6, and the type check must pass in both.

Supported platforms: **Windows x64, macOS Intel/Apple Silicon, Linux x64/ARM64**. Native 7-Zip 26.03 engines are bundled; `modules/seven_zip_runtime.py` selects the correct one for source and frozen execution. See `7z/README.md` for paths, checksums, and licenses. Build on the target OS/architecture; Windows uses PowerShell and macOS/Linux use a native shell.

## Architecture

DeepUnzip (深度解压) is a CLI that extracts complex archives: password-protected, multipart, nested, and **cloaked** (disguised filenames). Built on Typer + Rich, driving the bundled 7-Zip binary via subprocess.

### Extraction flow: the work pool (the big picture)

[main.py](deepunzip/main.py) `run()` picks the renderer, checks the paths, the `--output` folder and the engine, calls `extract_files()` and returns the exit code (see "Output" below). `extract_files()` opens the password books once ([password_util.py](deepunzip/modules/password_util.py) → [PasswordBooks](deepunzip/classes/PasswordBook.py), one object per `passwords.txt`; a caller may pass its own `books`). Then, for each **input root** (a folder passed on the command line, or a file's folder; nested roots merge: `work_pool.group_input_roots`), it takes that root's view (`books.for_root`: the global book in the program folder, then the root's own `<root>/passwords.txt`, which no other root is tried with), builds the root's engine on it, and:

1. recovers what an interrupted run left behind (`_maybe_recover_pending_renames`): it reports `temp.deepunzip-*` work directories (removed after step 4, see below), restores `relocation` history entries automatically, and prompts (default "no") for `uncloak` entries;
2. scans the root with [file_utils.py](deepunzip/modules/file_utils.py) `read_dir`, which skips `unzipped/`, the root's chosen output folder and work directories, and adds the sibling volumes of a selected file;
3. runs a [WorkPool](deepunzip/modules/work_pool.py) (with its data types in [pool_types.py](deepunzip/modules/pool_types.py), its multipart-set half in [pool_assembly.py](deepunzip/modules/pool_assembly.py), work directories in [work_dirs.py](deepunzip/modules/work_dirs.py) and output moves in [output_move.py](deepunzip/modules/output_move.py); `work_pool` re-exports their public names) over the scanned sources with a [SevenZipEngine](deepunzip/modules/pool_engine.py);
4. reconciles rename history from the result (clears the entries of deleted sources, reverts the rest);
5. removes the work directories found in step 1 (`_remove_leftover_work_dirs`, Recycle Bin unless `--permanent-delete`), unless this run kept its own work directory or was cancelled, a history entry still points into one, or its owner is still running (`work_pool.work_dir_in_use` reads the `.owner` marker each run writes into its work directory).

A typed password that worked is saved at once (`SevenZipEngine(on_learn=...)`), so an interruption cannot lose it, when a book was chosen and saving there is possible; it goes to the global book unless the engine's `save_destination` says `folder`, or `run` (tried for the rest of the run, saved to no book). A save merges with the file on disk and replaces it in one step. The pool is given the books' growth counter (`WorkPool(password_growth=...)`), so a password that enters the list while a root runs is tried from then on. After each root it saves any other password changes, and finally returns the results; the renderer prints each root's lineage tree and summary from the `RootFinished` event.

The pool runs in **rounds until a round changes nothing**. Every file, scanned or extracted at any depth, becomes a `WorkItem` with a lineage (the set of sources it descends from), and goes through the same cycle:

- **Uncloak** ([cloaked_file_detector.py](deepunzip/modules/cloaked_file_detector.py)), with the one detector `extract_files` builds per call from the active rules. Only renames of sources are recorded in [RenameHistory](deepunzip/modules/rename_history.py).
- **Classify**: first by multipart name ([multipart_assembly.py](deepunzip/modules/multipart_assembly.py) `parse_volume_name`), then with `engine.classify` (container / regular / broken).
- **Containers** are opened **one level per round** into `<root>/temp.deepunzip-<run>/…`, and their contents re-enter the pool. A consumed derived archive is cleaned up at once.
- **Multipart sets** are assembled only when no container is pending, and only from pool items. The search widens scope (`iter_combinations`): the primary's folder, then its subtree, then each ancestor's subtree, never above the input root. Each combination goes through size and 7z-header prefilters, then a header-only probe, then extraction in an isolated `.assemble/<n>/` folder. Source volumes moved there are recorded as `relocation` entries and always moved back. A failed set waits for new volumes with its key, or for a newly learned password. At quiescence it prompts at most once, then fails.
- **Finalization**: final and unresolved derived items move to the root's output folder (`<root>/unzipped/`, or the chosen one), and the work directory is removed. A source is deleted only if it was consumed, has descendants, and none of them is unresolved.

Requirements: `openspec/specs/work-pool-extraction/` and related specs; design: `openspec/changes/archive/2026-10-25-redesign-work-pool-extraction/design.md`.

### Run control: cancel, pause, resume

A caller can pass a [RunControl](deepunzip/modules/run_control.py) to `extract_files(control=...)` and call `request_cancel()`, `request_pause()` and `resume()` from any thread. The command line passes none: Ctrl+C is still a fatal `cancelled` error (exit code 2) that the next run recovers from. Without a control nothing changes. Details: "Run control" in [AGENTS.md](AGENTS.md).

- **Pause is between archives.** The pool checks before a container, before a set attempt and before a prompt (`WorkPool._checkpoint`); the archive in progress finishes, with the intake of its files. `extract_files` also waits before the next root (`_root_may_start`).
- **Cancel stops 7-Zip.** With a control, every 7-Zip call (extraction, classification, probe) goes through `seven_zip_progress.run_cancellable`: helper threads move the pipes' bytes, the calling thread polls the control, terminates the process (kills it after a few seconds) and raises `ExtractionCancelled` before the exit code is looked at. Without a control `_run_7z_cmd(cmd)` and `run_with_progress(cmd, on_progress)` are called exactly as before, and helpers get `control=` only when there is one: the tests' fakes have fixed signatures.
- **`ExtractionCancelled` is a `BaseException`**, so the broad handlers around 7-Zip (`is_valid_archive`, `_is_intact_zip_document`, `_run_extract_cmd`, `SevenZipEngine.extract` / `probe`) cannot turn a cancel into "regular file", "broken" or "next password". It is caught in one place only, `WorkPool.run`.
- **A cancelled root is finalized in an orderly state.** Intake is atomic (`_take_in`: every file gets an item, the ones not reached stay pending); moved volumes are back; `_mark_cancelled` makes every pending item unresolved `cancelled`; final files go to the output; sources are deleted by the usual lineage rule; the work directory is removed; `PoolResult.cancelled` is set. Rename history is reconciled as usual, leftover work directories of earlier runs are kept, and roots that have not started are not started.
- **A cancel waits for** scanning the root, recovery, hashing volumes, moving results to the output and source cleanup: they finish the step in progress.
- **Events:** `RunPaused`, `RunResumed`, `RunCancelled`, from the pool thread; the three renderers ignore them (`schema_version` stays 1).

### Callers other than the command line

`main.extract_files` takes everything a caller needs as parameters: `books`, `save_destination`, `output_dirs`, `control`, `prompt`, `recover` and `on_root_books` (told the books view each root runs with, when it starts; the graphical prompt describes that view). `recover` answers the interrupted-run question: it gets a `main.RecoveryQuestion` (restored-volume count, pending renames, the other folder if the history was written for one) and returns `True` to revert; it is called only when renames are pending. The command line's own callable (`_console_recovery_question`) prints the list and reads stdin exactly as before. `extract_files` installs no sink and does not check the 7-Zip engine: `main.run` does, and so must any other caller. On macOS `i18n.system_language` falls back to the user's preferred languages when no locale variable is set (an app started by double click). Details: "Engine entry point for other callers" in [AGENTS.md](AGENTS.md).

### Graphical program (`deepunzip/gui/`, toolkit-free half)

The optional graphical program's decisions live in modules that import no graphical toolkit: [controller.py](deepunzip/gui/controller.py) (`Controller`: queue actions, Start and its checks, one `extract_files` call per entry, pause / resume / cancel through one `RunControl` per batch, the password and interrupted-run prompts, the result), [queue_model.py](deepunzip/gui/queue_model.py) (one entry per group of overlapping paths), [view_model.py](deepunzip/gui/view_model.py) (plain data the views render), [updates.py](deepunzip/gui/updates.py), [result_view.py](deepunzip/gui/result_view.py) and [threads.py](deepunzip/gui/threads.py). **Thread rule:** the interface thread calls the controller and alone changes the view model; the worker runs the engine call, copies each event into a frozen update (`updates.snapshot`) and posts it, and blocks on an `AnswerSlot` for a prompt. Tests drive it with `InlineThreads` (no threads). No module there calls `t()` at import time, and the command line never imports the package. Details: "Graphical program: controller and queue" in [AGENTS.md](AGENTS.md).

### Graphical program: the toolkit layer (PySide6, optional)

PySide6 (`pyside6-essentials`) is in the optional Poetry group `gui`. The project, CI and every package use one Python, 3.13 (`tests/test_release.py::test_one_python_everywhere`); the toolkit could not go below 3.12 anyway, because on 3.11 its Linux packages lose references to `True` and `None` and the interpreter dies (`tests/test_gui_refcounts.py`). `app.main` refuses an older Python before it loads the toolkit. The console program never imports it. Everything that imports it is in [app.py](deepunzip/gui/app.py) (the `deepunzip-gui` command: sets the language once, queues its arguments and macOS file-open events, and without the toolkit prints one line and returns 2), [bridge.py](deepunzip/gui/bridge.py) (`QtThreads`, the only module that knows both threads and Qt signals: `post` crosses to the interface thread through a queued signal and merges progress), [theme.py](deepunzip/gui/theme.py) (the one dark theme: constants and a style sheet) and [views/](deepunzip/gui/views/) (main window, rail, Tasks page, queue cards, detail pane, dialogs). **Views decide nothing:** they render the view model and call the controller; a rule that seems to be needed in a view belongs in the controller, with a toolkit-free test. The engine's two questions are dialogs that do not block the window. Tests need no display (`QT_QPA_PLATFORM=offscreen`, set by `tests/qt_support.py`) and skip without PySide6. Details: "Graphical program: toolkit layer" in [AGENTS.md](AGENTS.md).

### Graphical program: packages

`poetry run build --gui` builds the windowed program, one file on Windows and Linux and `DeepUnzip.app` on macOS, beside the one-file console program, which contains no toolkit; `licenses/pyside6/` holds the toolkit's notices. `deepunzip-gui --self-check [--self-check-report PATH]` checks a package without showing anything (exit 0 and `ok`, or 2 and the reason); without it an error before the window exists is a native message box and exit 2. On Windows every 7-Zip process gets the no-window flag (`seven_zip_runtime.child_process_options`). The scan never touches the program's own installation (`program_folder.installation_paths`: the package folder or app bundle, or a one-file program's executable and the folder it unpacked itself into). A release has ten assets (console and graphical, five targets each). Details: "Graphical program: packages and the program's own installation" in [AGENTS.md](AGENTS.md).

### Graphical program: the other pages

Each page has a toolkit-free module with every decision and a view that renders it; pages are added with `MainWindow.add_page(title, page, rail.ORDER_*)`, and a page with `before_leave(proceed)` is asked before the user leaves it or closes the window.

- **Password books:** [password_books.py](deepunzip/gui/password_books.py) (`BookEditors`) on the one store the engine shares (`Controller.books`): the "Folder passwords" tab of the selected entry (`views/detail.py` `EntryTabs`) and the Global passwords page. Passwords are shown in plain text; each edit is saved at once, and a save that fails is taken back (never a reload, which would drop a password the engine learned and could not save).
- **Rename rules:** [rule_editor.py](deepunzip/gui/rule_editor.py) (`RuleEditor`: a working copy of the rules, saved only through `cloak_rule_store`); "try a file" runs through `bridge.QtBackground`. Saved rules apply to folders started afterwards.
- **Settings:** [settings_store.py](deepunzip/gui/settings_store.py) (`deepunzip-gui-settings.json` in the program folder, never read by the console program), [file_associations.py](deepunzip/gui/file_associations.py) (macOS Launch Services, Windows per-user `HKCU`, Linux `.desktop` + `mimeapps.list` default-archiver registration for the 7 everyday archive formats; read-only in source runs), and [settings.py](deepunzip/gui/settings.py) (`SettingsController`: language, deletion mode, default output folder, quick-open auto-extract/auto-close toggles, default-archiver management, About data). [instance.py](deepunzip/gui/instance.py) (`SingleInstance`) forwards paths from subsequent launches to the running window for the same user data folder. [app.py](deepunzip/gui/app.py) creates settings before the language is set and adds the Rename rules and Settings pages; the window itself brings Tasks and Global passwords.

Details: the three "Graphical program: …" sections after the toolkit layer in [AGENTS.md](AGENTS.md).

### Multipart: primary vs. continuation (cross-cutting invariant)

7-Zip must be invoked on the **primary** volume, never a continuation part. This distinction exists in two places and must stay consistent:

- [multipart_assembly.py](deepunzip/modules/multipart_assembly.py) `parse_volume_name`: the work pool's single source of truth. It returns base, family, index (1 is the entry point; continuations count up), primary, and *ambiguous*. `.rar`/`.zip`/`.zipx`/`.arj`/`.ace` are ambiguous: they are set primaries only while a matching continuation is in the pool, and otherwise single containers. A continuation is never opened as a container. It waits in the pool, joins a set, or is preserved to the output. One that the set beside it extracted without (same number, same folder as one of the set's volumes) is kept and reported with a notice, not as unresolved.
- [regex.py](deepunzip/modules/regex.py) `multipart_regex`: used by `read_dir`'s sibling-volume discovery and by the cloaked-file detector.

Primary/continuation rules per format: `.7z.001` primary / `.7z.002+` cont; `.tar.{gz,bz2,xz}.001` primary / `.002+` cont; **generic 7-Zip split `name.<ext>.001` primary / `name.<ext>.002+` cont** (any `<ext>` — covers `.zip.001`, `.rar.001`, `.iso.001`, …; 3+ zero-padded digits); `.rar` or `.part1.rar` primary / `.r00+`,`.part2+.rar` cont; `.zip` primary / `.z01+` cont; `.zipx` primary / `.zx01+` cont; `.arj` primary / `.a01+` cont; `.ace` primary / `.c00+` cont (ACE is grouped/classified only — the bundled 7-Zip cannot extract ACE, so such sets fail extraction and parts are retained).

### Cloaked-file detection + signature gate

[CloakedFileDetector](deepunzip/modules/cloaked_file_detector.py) normalizes disguised names (e.g. `11111.7z.00删1` → `11111.7z.001`; a whole archive such as `11111.7z删除` → `11111.7z`, only when its content is an archive) using priority-ordered JSON rules. Safety gate in `_verify_with_signature()`: if the name carries an explicit archive token (`.7z`/`.rar`/`.zip`, via `ARCHIVE_TOKEN_RE`) the rename is trusted (continuation parts legitimately have no signature); otherwise the type was only *guessed* and the file's **content** must carry a magic-byte signature (`archive_extension_utils.detect_archive_signature`) — the file name is not evidence (`photo.isolated.jpg` is not an `.iso`), which prevents renaming ordinary files into fake parts. Also outside the rules, and not configurable: proper archive names are never renamed, a name with junk inside its extension or part number is repaired (`12.7z.0删02`), and no result may end in `.auto` or leave the file's folder.

Rules come from [cloak_rule_store.py](deepunzip/modules/cloak_rule_store.py): the **built-in rules** ([config/cloaked_file_rules.json](deepunzip/config/cloaked_file_rules.json), read-only, bundled) are replaced as a whole by the **user rules file**, `cloaked_file_rules.json` in the program folder, when it exists and passes `validate_rules`. An invalid user file is left untouched: the run uses the built-ins and `extract_files` emits one warning per call. The store returns problems as values and never emits a notice (it may be called while an extraction runs); it also saves (validated, atomic, with the built-in fingerprint), resets, reports the state and previews a rule list against a real file. `extract_files` loads the rules once per call and passes the detector to `read_dir`. Editing the defaults = edit the bundled JSON, not the code.

### Rename-history revert-on-failure

[RenameHistory](deepunzip/modules/rename_history.py) keeps one file per input root, `<input_root>/.unzip-rename-history.tmp.json`, persisted eagerly (atomic temp+replace). It records renames of **source** files only, in two kinds:

- `uncloak`: a cloaked-name normalization;
- `relocation`: a source volume moved into an assembly folder (via `RelocationLog`). These are cleared as soon as the volume is moved back.

After a root finishes, `main._reconcile_history` clears the entries of deleted sources and reverts the rest, so kept originals get their recognizable names back. At startup, leftover `relocation` entries are restored without asking; leftover `uncloak` entries are offered for revert (`_maybe_recover_pending_renames`).

### Other invariants

- **Sources are deleted by lineage, at the end of the run only.** `WorkPool._cleanup_sources` deletes a source only if it was consumed, has at least one descendant, and no descendant is unresolved (password failure, missing volume, error, empty archive, failed move). Regular files in the input root are `kept` and never touched. Deletion defaults to the Recycle Bin (`send2trash`); `--permanent-delete` overrides.
- **Nothing is lost.** Before the work directory is removed, every unresolved derived item (orphan volume, failed set, password-failed archive, …) is moved to the output, with a failed set's volumes kept together. If a move fails, the work directory is kept. A file is never placed through a link below the output folder that leads out of it, or into a work directory, and never replaces a file already there; name collisions, identical copies (empty files are never deduplicated) and links at the destination name follow the one rule in the `work_pool.move_file` paragraph of [AGENTS.md](AGENTS.md). **One deliberate exception (owner's decision):** when a root is cancelled, a derived item left unfinished only by the cancel (reason `cancelled`) is removed with the work directory and not copied to the output; its sources are kept, so the next run produces it again. Items that failed for another reason before the cancel are preserved as usual.
- **One output folder per root, checked in one place.** A root writes to `<root>/unzipped/` or to the folder chosen for it: `--output DIR` (long form only, one input root per run) or `extract_files(output_dirs=...)`, a mapping from an input path to the folder of its root. [output_location.py](deepunzip/modules/output_location.py) `resolve_output_dirs` is the only check; `extract_files` runs it for every root before touching any, and `run` before the engine check. It raises `OutputRefused` with a `code` (`output_is_root`, `output_contains_root`, `output_in_other_root`, `output_contains_input`, `output_in_work_dir`, `output_shared`, `output_conflict`, `output_not_writable`; `run` adds `output_multiple_roots`), which becomes the JSON `error` code and exit code 2. Folders are compared by place on disk (`samefile`), never by spelling, and the check creates nothing. A chosen folder inside the root is skipped by `read_dir(output_dir=...)` by path. The work directory stays inside the input root.
- **An output file is complete or absent.** `work_pool.move_file` renames on the same volume; to another volume it copies under a `.deepunzip-part-*` name in the destination folder, renames when complete, and removes the copy on failure. Neither replaces a file already under that name (another run may have published one): `_move_to_output` then reuses an identical non-empty numbered copy or takes the next numbered name (the full rule: the `work_pool.move_file` paragraph of [AGENTS.md](AGENTS.md)).
- Domain errors live in [ArchiveExceptions.py](deepunzip/classes/ArchiveExceptions.py) / [ArchiveTypes.py](deepunzip/classes/ArchiveTypes.py); `_raise_for_7z_error()` maps 7-Zip output to them (notably "not an archive" → `ArchiveUnsupportedError`, **not** corruption, so regular files like `.mp4` aren't flagged as corrupt during nested scans).

### Output

- **Events, then exactly one renderer.** The work pool, the engine and library code never print: they emit typed events from [events.py](deepunzip/modules/events.py) (`events.emit`, or `events.notice(level, key, **params)` for warnings and info). [render.py](deepunzip/modules/render.py) turns them into output: `TreeRenderer` when stdout is a terminal (live progress, then the lineage tree), `PlainRenderer` when it is redirected, `JsonRenderer` with `--json` (JSON lines only on stdout, `schema_version` 1, `summary` last). File names are printed as `rich.text.Text`, never as markup. A failed write (closed pipe) silences the renderer; it never stops the run.
- **Message catalog, one language per run.** Every user-facing string, including Typer help, is a key in [i18n.py](deepunzip/modules/i18n.py) `CATALOG` with text in all five languages, `en`, `zh`, `zh-TW`, `ja` and `ko` (the same as the READMEs), using the same placeholders (`tests/test_i18n.py` enforces it). Code calls `t(key, **params)`; never write inline user-facing strings, and never bilingual ones. The language is `DEEPUNZIP_LANG`, else the system UI language (`i18n.normalize_language` / `language_from_langid`), else English; the graphical program puts the language saved in its settings between the first two (`resolve_language(saved=...)`). Tests pin English in `tests/conftest.py`.
- **Passwords are never output**, only their position in the input root's list (`password #N`, `password_index`: global passwords first, then that root's folder passwords, as the list was when the archive opened) or "entered".
- **The program folder** (global `passwords.txt` and other user-owned files) comes from [program_folder.py](deepunzip/modules/program_folder.py) only: the console program's folder (the repository root from source), and for the graphical program a folder of the user (`~/Library/Application Support/DeepUnzip`, `%APPDATA%\DeepUnzip`, `~/.config/deepunzip`), selected by `use_user_folder()` at its start; the first save creates it. Tests get a temporary one from the autouse `program_dir` fixture in `tests/conftest.py`.
- **Exit codes:** `0` everything resolved, `1` something unresolved, `2` fatal or usage error (engine missing, no existing path, refused output folder, unexpected exception). A run is non-interactive with `--json` or when stdin is not a console (`main._stdin_is_terminal`; Windows reports `< NUL` as a TTY): no password prompt, recovery takes its default, no exit pause.
- **Progress:** extraction with a sink runs `7z x … -bsp2`; [seven_zip_progress.py](deepunzip/modules/seven_zip_progress.py) parses the percentages from stderr and keeps the remaining lines as error text for `_raise_for_7z_error()`.

## Conventions & workflow

- Detailed conventions live in [AGENTS.md](AGENTS.md) (operating guide, passwords, uncloaking rules, nested handling) and [openspec/project.md](openspec/project.md). Read those before larger changes; if anything conflicts with [README.md](README.md), README wins.
- This project uses **OpenSpec** for spec-driven development. Specs are in `openspec/specs/`, proposed changes in `openspec/changes/`. For non-trivial features/changes, follow the OpenSpec workflow (the `openspec-*` skills) rather than ad-hoc edits.
- Keep PRs atomic (~<300 lines; a release is one PR from `release/vX.Y.Z`, so keep its commits atomic instead), reuse existing utilities, don't add dependencies without justification, and never modify bundled binaries under `7z/`.
