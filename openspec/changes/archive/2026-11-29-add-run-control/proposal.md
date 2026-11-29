## Why

A run can only be stopped by killing it (Ctrl+C or closing the window). That leaves a work directory and renamed files for the next run to clean up, and keeps nothing of the work already done. The planned graphical interface has Pause and Cancel buttons, so the engine needs a way to stop in an orderly state.

## What Changes

- A caller can ask a running extraction to **cancel**. The system stops the 7-Zip process that is running, starts no further archive, puts moved volumes back, and then finishes the root the normal way: finished files go to the output folder, everything not finished is reported as unresolved with the new reason `cancelled`, and sources are deleted only by the existing lineage rule.
- Unfinished archives that came out of other archives are discarded on cancel instead of being copied to the output folder: their sources are kept, so the next run produces them again, and the output folder holds no stale archives. Items that failed for another reason before the cancel are preserved as today.
- A caller can **pause** and **resume**. Pause takes effect between archives: the archive being extracted finishes first, then nothing new starts until the run is resumed or cancelled. The end of an input root is also a pause point.
- After a cancel, input roots that have not started are not started, and leftover work directories of earlier runs are kept.
- Every 7-Zip call (extraction, classification, probe) can be stopped when a control is present.
- New events tell the output layer that a run has paused, has resumed, or was cancelled.
- The command line is unchanged: Ctrl+C still ends the run as a fatal `cancelled` error with exit code 2, and the next run recovers as today. Wiring Ctrl+C to an orderly cancel is out of scope.

Dependency order: no prerequisite. `add-gui-app` depends on it.

## Capabilities

### New Capabilities
- `run-control`: cancelling, pausing and resuming an extraction, and the state a cancelled input root is left in.

### Modified Capabilities
- `work-pool-extraction`: "Terminate when a round makes no progress" (a cancel ends the rounds before quiescence), "Preserve every unresolved item before work cleanup" (cancelled derived items are the one exception) and "Remove leftover work directories after a run" (kept after a cancelled run).
- `contained-multipart-preservation`: "Skipping recursion MUST NOT imply deletion" names the same exception.

`lineage-source-cleanup` is not modified: a cancelled root is finalized before any source is deleted, and a source with a cancelled descendant is unresolved and therefore kept.

## Impact

- Code: new `deepunzip/modules/run_control.py`; `deepunzip/modules/work_pool.py` (check points, atomic intake, cancelled marking and finalization, `cancelled` on `PoolResult`); `deepunzip/modules/seven_zip_progress.py` and `deepunzip/modules/archive_utils.py` (a cancellable way to run 7-Zip for extraction, classification and probes, and the control passed through six functions); `deepunzip/modules/pool_engine.py`; `deepunzip/modules/events.py` (control events); `deepunzip/main.py` (`extract_files` takes a control and the password prompt callable, stops before the next root, keeps leftovers after a cancel); `deepunzip/modules/render.py` and `deepunzip/modules/i18n.py` (reason text, five languages).
- Tests: `tests/test_work_pool.py`, `tests/test_seven_zip_progress.py`, `tests/test_archive_utils.py`, `tests/test_main.py`, new `tests/test_run_control.py`.
- JSON output: `unresolved` events may carry reason `cancelled`. No command-line run produces it in this change.
