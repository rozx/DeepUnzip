## Context

`WorkPool.run()` adds the scanned sources, loops over rounds (open containers, assemble sets, prompt, fall back), and then calls `_fail_remaining()`, `_finalize()` (final and unresolved derived items move to the output folder, the work directory is removed) and `_cleanup_sources()`. There is no way to leave the loop early.

7-Zip is started in two ways. `archive_utils._stream_7z_cmd` uses `subprocess.Popen` through `seven_zip_progress.run_with_progress`, and is used for extraction only when a progress callback is given. `archive_utils._run_7z_cmd` uses `subprocess.run` and is used for everything else: classification (`is_valid_archive`, `_is_intact_zip_document`), header probes (`_list_archive_with7z`), and extraction when no progress callback is given. A `subprocess.run` call cannot be stopped from another thread, and neither path can notice a request while it waits for output: `7z l`, and extraction without `-bsp2`, print nothing until they end.

Errors from 7-Zip pass through several broad handlers: `is_valid_archive` and `_is_intact_zip_document` return `False` on any `Exception`; `_run_extract_cmd` rewraps unknown errors as `ArchiveError`; `SevenZipEngine.extract` and `probe` treat an unknown `ArchiveError` as "try the next password". An ordinary exception raised for a cancel would be swallowed there, and a half-classified file would be recorded as a regular file.

Intake is where files become items: the sources at the start of `run()`, and the files of an archive right after it was extracted (`_open_container`, set assembly). Each file is added and then classified, one 7-Zip listing per file. The parent archive is already marked consumed when its children are taken in.

The only interruption path today is `KeyboardInterrupt`, caught in `main.run`, which reports a fatal `cancelled` error and leaves cleanup to the next run's recovery.

## Goals / Non-Goals

**Goals:**
- A running 7-Zip process stops within about a second of a cancel request, also in the middle of a large archive.
- A cancelled root ends in the same kind of state as a finished root: no work directory, no moved volumes, nothing lost, renames of kept sources reverted.
- Pause without leaving a half-extracted archive.

**Non-Goals:**
- Interrupting the phases that do not run 7-Zip: the scan of the root, recovery, hashing of same-size volumes, moving results to the output folder, source cleanup. They are short or must not be half done; a cancel waits for the one in progress.
- Suspending the 7-Zip process in the middle of an archive. It is possible but needs separate code for Windows and for POSIX systems; this change pauses between archives instead (see Open Questions).
- Resuming a cancelled root where it stopped. The next run extracts the kept sources again; identical files already in the output are skipped.
- Changing what Ctrl+C does on the command line.

## Decisions

### D1. A small thread-safe control object
`run_control.RunControl` holds two flags (`cancel requested`, `pause requested`) behind a lock, with `request_cancel()`, `request_pause()`, `resume()`, and for the engine `cancelled` and `wait_if_paused()`. `WorkPool`, `SevenZipEngine` and `extract_files` take an optional control; without one they behave exactly as today. A control is used for one call of `extract_files`; a cancelled control is never reused.

### D2. Where the pool checks
Before each container is opened, before each assembly attempt, before each prompt, and again when a prompt returns (so the answer to a prompt that was open during a cancel is not tried). On a cancel the pool leaves the round loop and goes to the cancelled finalization (D4). `wait_if_paused()` blocks at the points before a container, an attempt and a prompt, and returns when resumed or cancelled.

### D3. Stopping 7-Zip
When a control is present, every 7-Zip call goes through one cancellable runner built on `subprocess.Popen`: extraction with or without a progress callback, classification and probes. Output is read on helper threads while the calling thread waits with a short timeout and checks the control, so a silent process is stopped as promptly as a talkative one. On cancel the runner terminates the process, kills it if it has not ended after a few seconds, waits for it, and raises `ExtractionCancelled` before the exit code is looked at (on Windows a terminated process reports exit code 1, which is also a 7-Zip warning code). It also raises when the cancel flag is set before the process is started, and when the flag is set by the time the process has ended on its own: such an archive counts as unfinished. The progress callback runs on the calling thread; the helper threads only move bytes, so the pool thread stays the only thread that emits events.

`ExtractionCancelled` derives from `BaseException`, like `KeyboardInterrupt`, so the handlers that catch `Exception` or `ArchiveError` cannot swallow or relabel it. It is caught in exactly one place, the pool's run loop. Without a control the two existing code paths are called exactly as today, which keeps the tests that replace them working.

The functions that pass the control down: `is_valid_archive`, `_is_intact_zip_document`, `_list_archive_with7z`, `extractArchiveWith7z`, `_run_extract_cmd` and `_extractWithSanitizedPaths`. The last one extracts into the system temporary folder and copies from there; its copy loop checks the control between files and removes its temporary folder on cancel.

### D4. End state of a cancelled root: finish what is done
Intake is atomic with respect to cancel: when a cancel arrives while the files of an archive, or the scanned sources, are being taken in, every file is still added as an item, and the ones not yet classified stay pending. No file exists in the work directory without an item.

Then the pool:

1. moves relocated source volumes back (the existing `_restore` path, which already runs whatever the outcome);
2. marks what the cancel left undone, in a step of its own before the usual failure marking: every pending item, including the archive that was being extracted or classified and every source not yet classified, becomes unresolved with reason `cancelled`. An item that already has an outcome keeps it: a container that failed for a password got its reason when it failed. A multipart set is different: it has no reason until the final marking, only failure counts, so a set that was still waiting (also one whose passwords had all failed) becomes `cancelled`. One exception keeps a failed set together: the pending volumes of a set whose primary is already unresolved are left to the usual marking and are preserved with it;
3. moves final items to the output folder and preserves unresolved derived items there, except those whose reason is `cancelled`, which are removed with the work directory. Their sources are kept by step 4, so nothing is lost, and copying them would leave stale archives in the output folder that the next run never looks at. This is a deliberate exception, decided by the owner, to two shipped requirements ("Preserve every unresolved item before work cleanup" and "Skipping recursion MUST NOT imply deletion"); both are modified by this change to name it. The result still lists each discarded item with the sources that produce it again (`PoolResult.sources_of`), and the terminal tree says "not kept" with those names instead of "kept in place";
4. runs the normal source cleanup, which keeps every source with an unresolved descendant;
5. removes the work directory (kept only under the existing conditions) and returns a `PoolResult` whose `cancelled` flag means "the loop was left early because of a cancel". A request that arrives after the loop has ended changes nothing.

Rename history is reconciled as usual, so kept sources get their names back. Leftover work directories of earlier runs are not removed after a cancelled root: the reason for removing them is that this run extracted everything again, and a cancelled run did not.

Alternative considered: **discard everything** (remove the work directory, move nothing, delete no source). It is simpler to explain ("as if it never ran") but throws away hours of finished work on a large folder. Rejected, but see Open Questions.

### D5. Pause only between archives
A pause request is honoured at the next check point (D2). The archive in progress finishes, including the intake of its files. The end of a root is also a pause point: `extract_files` waits before it starts the next root, after the current root has been finalized. Cancel is honoured while pausing or paused.

### D6. Roots not yet started
`extract_files` checks the control before each root. After a cancel it returns the results so far; the remaining roots are untouched.

### D7. Prompts
A prompt callback blocks the pool thread, so the engine cannot end it. The contract is: a caller that requests a cancel also ends any prompt it is showing, by returning the "skip" answer. The pool checks the control when the prompt returns and does not try the answer. `extract_files` takes the password prompt callable as a parameter, with the stdin prompt as the default when the run is interactive, so a caller with its own prompt can honour this. A caller's own prompt is used whether or not stdin is a terminal. The interrupted-run question runs before the pool starts and is turned into a callable by `add-gui-app`.

### D8. Events
`RunPaused`, `RunResumed` and `RunCancelled` are emitted by the pool thread, the only thread that emits, when it reaches the state: paused at a check point, running again, and leaving the loop for a cancel. Each names the root; a pause that is reached between two roots names the root about to start, and a cancel between two roots emits nothing, because no loop is left. The time between a request and its event is the caller's "pausing" or "cancelling" state, which the caller knows because it made the request. Terminal, plain and JSON renderers ignore these events (they skip event classes they have no handler for), so `schema_version` stays 1.

## Risks / Trade-offs

- [A terminated 7-Zip leaves a partial file] → it is inside the work directory, or in the sanitized-path temporary folder that the runner removes.
- [The discard rule removes files the "nothing is lost" rule would have kept] → it applies only to items whose reason is `cancelled`; an item with any other outcome is preserved as before, and the lineage rule keeps every source of a discarded item. A test asserts both halves for each phase in which a cancel can arrive.
- [A discarded item whose source cleanup later fails] → source cleanup never deletes a source with a cancelled descendant, so there is no step after the discard that could remove the only copy.
- [Antivirus or the indexer holds a file for a moment after the kill on Windows, so a volume cannot be moved back or the work directory cannot be removed] → the existing rules apply: the relocation stays in the history, the work directory is kept and reported, and the next run restores both.
- [The user expects Pause to stop at once on a 50 GB archive] → the caller shows "pausing after the current archive"; Cancel is available meanwhile.
- [A cancel during finalization on another volume waits for a long copy] → stated as a non-goal; the caller shows "finishing".
- [A check point missed in a code path] → tests cancel in each phase: initial intake, classification of a nested archive, container extraction, child intake, assembly probe, assembly extraction, prompt.

## Migration Plan

Additive. No behaviour changes unless a control is passed.

## Open Questions

- Owner decision on D4, step 2: a set that was waiting after its passwords failed is reported as `cancelled` (specified here, because a set has no outcome until the final marking), not as a password failure. Reporting it as a password failure would need a rule for "known to have failed" and would preserve its derived volumes in the output.
- Owner decision on D4: keep finished results on cancel (specified here), or discard everything. Changing it later only touches the `run-control` end-state requirement and steps 2 to 4 above.
- Owner decision on D5: pause between archives (specified here), or suspend 7-Zip at once in the middle of an archive. The second needs per-platform process suspension and its own tests.
- How quickly `7zz` ends after `terminate()` on macOS and Linux, and whether a kill is ever needed, is measured in validation task 4.2.
