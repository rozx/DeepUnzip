## 0. Preconditions

- [x] 0.1 `scope-password-books`, `add-output-location` and `add-run-control` are implemented and archived. If any of them changed after this change was written, revalidate this change against the canonical specs before starting.

## 1. Engine entry point (tests first)

- [x] 1.1 Test: `extract_files` called as today behaves as today; tests that patch `builtins.input` and pass no prompt still pass (a prompt that is not given is the stdin prompt when the run is interactive).
- [x] 1.2 Test: the recovery callable receives the restored-volume count, the pending renames and the other-folder flag, and its answer decides the revert; it is not called when only volumes were restored.
- [x] 1.3 Test: the book store, `output_dirs`, the control, both prompt callables and the destination callable reach the pool, the engine and the recovery step.
- [x] 1.4 Test: on macOS without `LANG`, `system_language` reads the user's preferred languages (the reader is injected in the test).
- [x] 1.5 Implement: `_maybe_recover_pending_renames` takes the callable; the console's callable keeps today's output and stdin behaviour; `i18n.system_language` macOS fallback.

## 2. Controller and queue (tests first, no Qt import)

- [x] 2.1 Test: one entry per root listing its paths; folders, several files of one folder, nested paths; adding changes no file.
- [x] 2.2 Test: a path merges only into a waiting entry and the entry keeps its chosen output folder; a path for a running or finished root becomes a new waiting entry.
- [x] 2.3 Test: remove is allowed only for a waiting entry.
- [x] 2.4 Test: Start takes the waiting entries in order; an entry added during a batch stays waiting; Start is available again after the batch.
- [x] 2.5 Test: checks at Start: a missing path fails the entry and its parent folder is untouched; a root with another process's work directory fails; output folders are validated across the whole batch with the engine's validator.
- [x] 2.6 Test: before each entry the engine is checked; a missing engine fails the entry with no rename; an exception during the call fails the entry with its text and the next entry runs.
- [x] 2.7 Test: one engine call per entry; the deletion mode and the rename rules are read when each entry starts.
- [x] 2.8 Test: each engine event updates the view model from a copied snapshot (round, counts, current item, finished line, entry state); a live unresolved mark is cleared when the item is worked on again; the final result replaces the live list.
- [x] 2.9 Test: notices become messages of the running or starting entry.
- [x] 2.10 Test: pause, resume and cancel map to one `RunControl` per batch; batch states `pausing`, `paused`, `cancelling`; a pause reached between entries offers Resume; waiting entries stay waiting after a cancel; a new batch after a cancel runs.
- [x] 2.11 Test: password answers (typed, skip, closed) and the save destination; skip-all is answered by the controller for the rest of the batch; interrupted-run answers (keep, revert, closed).
- [x] 2.12 Test: Cancel and closing during a prompt answer it with its default; the controller reports when it is safe to exit.
- [x] 2.13 Test: the result is built after the call returned: status, unresolved items with reason and on-disk name and place, lineage with original names, counts by the entry's deletion mode.
- [x] 2.14 Implement `queue_model.py` and `controller.py`.

## 3. Qt layer

- [ ] 3.1 `pyproject.toml`: optional group `gui` with `pyside6-essentials`; script `deepunzip-gui`; mypy override that ignores missing imports for `PySide6.*` only. Run `poetry lock` and confirm the group resolves for the whole supported Python range.
- [ ] 3.2 `app.py`: start, language set before the first view, program arguments and macOS file-open events into the queue, missing-toolkit message with exit code 2.
- [ ] 3.3 `bridge.py`: worker thread, sink installed per batch, event snapshots taken on the worker thread and sent as queued signals with progress coalescing, blocking prompt hand-off.
- [ ] 3.4 `theme.py` and the views: navigation rail, queue list, empty state, ready, running, messages, result, password dialog, interrupted-run dialog (both window-modal, not application-modal), close confirmation.
- [ ] 3.5 Drag and drop of folders and files; folder and file dialogs; Qt's own translations for the chosen language.
- [ ] 3.6 Open the output folder in the file manager; project and issue links in the system browser.
- [ ] 3.7 Smoke test (skipped without PySide6): build the main window on the offscreen platform, add a folder, check the queue shows it.
- [ ] 3.8 `.github/workflows/ci.yml` fast checks: install the `gui` group on the Ubuntu runner (with the system libraries Qt needs there) and run the suite with `QT_QPA_PLATFORM=offscreen`; the Windows runner keeps running without it, which covers "console program unaffected".

## 4. Text

- [ ] 4.1 All `gui.` keys in `i18n.py` in five languages; catalog completeness test green; no `t()` call at import time under `deepunzip/gui`.

## 5. Documentation

- [ ] 5.1 `AGENTS.md`, `CLAUDE.md`, `openspec/project.md`: the graphical package, its layers and thread rule, the optional dependency, how to run it from source.

## 6. Validation

- [ ] 6.1 `poetry run pytest -q` with and without the `gui` group installed; `flake8`, `black`, `deepunzip --help`; `mypy deepunzip/` in both environments.
- [ ] 6.2 Manual, real engine, on Windows and macOS: queue two folders, start, answer a password dialog, add a file while it runs, pause, resume, cancel, read the result, open the output folder; start with `DEEPUNZIP_LANG=ja` and check Qt's own buttons; on macOS drop a folder on the app icon.
- [ ] 6.3 `openspec validate add-gui-app --strict`.
