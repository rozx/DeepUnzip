## 1. Tests first

- [x] 1.1 `RunControl`: flags, `wait_if_paused()` returns on resume and on cancel, safe from two threads.
- [x] 1.2 A pool without a control produces the same result as today, and `_run_7z_cmd` / `run_with_progress` are called with today's arguments (existing tests and their fakes stay unchanged).
- [x] 1.3 Cancellable runner with a real child process that prints nothing: cancel ends it within the timeout; a process that ignores terminate is killed; `ExtractionCancelled` is raised before the exit code is mapped.
- [x] 1.4 `ExtractionCancelled` passes through `is_valid_archive`, `_is_intact_zip_document`, `_run_extract_cmd`, `SevenZipEngine.extract` and `probe` untouched: no "regular", no "broken", no next password.
- [x] 1.5 Cancel before the second container: the first container's files are in the output, its source is deleted, the second is unresolved `cancelled` and kept, the work directory is gone.
- [x] 1.6 Cancel during extraction, with a progress callback and without one.
- [x] 1.7 Cancel during the initial intake of sources: the run finalizes, renames are reverted, nothing is reported as "not a valid archive".
- [x] 1.8 Cancel during the intake of an extracted archive's files: every file is tracked, the parent's source is kept, nothing is lost.
- [x] 1.9 Cancel while a nested archive is classified: it is `cancelled`, not a regular file; its source is kept.
- [x] 1.10 Cancel during set assembly (probe and extraction): moved source volumes are back, all volumes kept.
- [x] 1.11 Cancelled derived items are not copied to the output and are listed in the result with their source; every source of a discarded item is kept; an item that already failed for a password keeps that reason and is preserved. Covered for a cancel in each phase.
- [x] 1.11a A second, uninterrupted run after a cancel leaves the output with the extracted files and no copy of the inner archive.
- [x] 1.12 Cancel during a prompt: the returned answer is not tried, and no further prompt is shown.
- [x] 1.13 Cancel during the sanitized-path fallback: its temporary folder is removed.
- [x] 1.14 An uncloaked source that is kept after a cancel gets its original name back.
- [x] 1.15 Leftover work directories of earlier runs are kept after a cancelled root.
- [x] 1.16 `extract_files` with three roots, cancel in the second: the third is not scanned and has no work directory.
- [x] 1.17 Pause mid-archive: the archive and its intake finish, the next does not start; resume continues; the final result equals an uninterrupted run.
- [x] 1.18 Pause during the last archive of a root: the root is finalized and the next root does not start until resume.
- [x] 1.19 Cancel while paused finishes the root as cancelled; a cancel after the loop ended leaves `cancelled` false.
- [x] 1.20 Control events come from the pool thread in order and are ignored by the three renderers; JSON `schema_version` is still 1; reason `cancelled` has text in all five languages.

## 2. Implementation

- [x] 2.1 `run_control.py`: `RunControl` and `ExtractionCancelled` (a `BaseException`).
- [x] 2.2 `seven_zip_progress.py` / `archive_utils.py`: one cancellable runner (reader threads, timed wait, terminate then kill) used by `_run_7z_cmd` and `_stream_7z_cmd` when a control is present; pass the control through `is_valid_archive`, `_is_intact_zip_document`, `_list_archive_with7z`, `extractArchiveWith7z`, `_run_extract_cmd` and `_extractWithSanitizedPaths`.
- [x] 2.3 `pool_engine.SevenZipEngine`: pass the control to `classify`, `probe` and `extract`.
- [x] 2.4 `work_pool.WorkPool`: check points (design D2), atomic intake, the cancelled marking step, cancelled finalization (design D4), `cancelled` on `PoolResult`.
- [x] 2.5 `events.py`: `RunPaused`, `RunResumed`, `RunCancelled`.
- [x] 2.6 `main.extract_files`: optional `control` parameter, pause and cancel points before each root, the password prompt callable as a parameter with the stdin prompt as the default; skip leftover removal for a cancelled result.
- [x] 2.7 `render.py`, `i18n.py`: reason `cancelled`.

## 3. Documentation

- [x] 3.1 `AGENTS.md`, `CLAUDE.md`: run control, the cancelled end state, the phases a cancel waits for, and the one exception to "nothing is lost" (cancelled derived items are discarded, their sources kept).

## 4. Validation

- [x] 4.1 `poetry run pytest -q`, `flake8`, `mypy`, `black`, `deepunzip --help`.
- [ ] 4.2 Real engine on Windows, macOS and Linux, driven from a small script: cancel during a multi-gigabyte archive; record the time until 7-Zip has ended and whether a kill was needed; no work directory remains, moved volumes are home; a following normal run extracts the rest.
  - macOS done (arm64, macOS 26.7, bundled `7z/macos/7zz` 26.03, 3 GB stored archive, cancel at 20–40 %, once as a single `.7z` and once as a two-volume set with its volumes in two folders): 7-Zip had ended 0.11 s after the request (0.1 s is the poll interval; 1–4 ms after `terminate`), it ended by itself with exit code 255, no kill was needed; no work directory and no history file remained, both volumes were back in their folders, and a following normal run extracted everything. Windows and Linux are still open.
- [x] 4.3 `openspec validate add-run-control --strict`.
