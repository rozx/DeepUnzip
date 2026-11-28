## Context

The engine is already separated from its output. The work pool, the 7-Zip engine and library code emit typed events (`modules/events.py`) to one module-level sink; `render.py` holds three renderers. Several facts shape what a window has to do itself:

- `main.run` owns what surrounds an extraction: it installs and removes the sink, drops paths that do not exist, checks that the 7-Zip engine can be found before anything is touched, turns an exception into a `RunFailed` event, and emits `RunStarted` and `RunFinished`. `main.extract_files` does none of that. Without the engine check, a missing engine is swallowed by the classification helpers and every archive is reported as "not a valid archive" after its name was already restored.
- `extract_files` reads everything per call: the password books, the rename rules and the deletion mode, and runs one work pool per input root.
- The password prompt is a callback of the pool. The interrupted-run question is not: `_maybe_recover_pending_renames` emits what it restored and the list of pending renames as notices, then reads stdin. When only moved volumes were restored it returns without asking anything.
- "Skip every further password question" is remembered per pool, so it ends with the root.
- Much of what the console shows exists only as `Notice` events: a path that does not exist, a file that could not be removed, a rename collision, a leftover work directory, "restored", "passwords saved", an invalid rules file.
- Events carry the live `WorkItem`, which the pool keeps changing. An item reported as unresolved can become pending again when a new volume arrives.
- A root is complete when `extract_files` returns, not at the `RootFinished` event: after the event, rename history is reconciled and kept sources get their disguised names back.
- A queued path that no longer exists is treated by `group_input_roots` as a file in its parent folder, which would make the parent the root.
- The work-directory owner marker only decides whether a leftover is reported as "in use" and left alone. A second process on the same root would still restore the first one's moved volumes and share its rename history.
- The system language on macOS is read from `LC_ALL`, `LC_MESSAGES` and `LANG`. A program started by double click has none of them, so it falls back to English.
- `i18n.set_language` can set the language at any time; importing `deepunzip.main` resolves it early because Typer help texts are built at import.

PySide6 6.12 publishes wheels for Windows x64, macOS (universal, macOS 14 or later), Linux x64 (glibc 2.34) and Linux ARM64 (glibc 2.39), for Python 3.10 to 3.15.

## Goals / Non-Goals

**Goals:**
- A window for the whole flow: add folders, review, start, watch, answer prompts, read the result.
- No behaviour of its own: everything the window shows comes from engine events and results, and everything it does goes through the same engine calls as the console.
- Logic that can be tested without a display.

**Non-Goals:**
- Replacing or changing the console program.
- Several roots extracting at the same time.
- A light theme, custom themes, or a system tray icon.
- Browsing inside archives, or extracting single files from one.
- Updating itself or checking for new versions (no network calls).

## Decisions

### D1. In-process, one worker thread
The window runs the engine in the same process on one worker thread and installs its own event sink for the length of a batch. Every engine event and every prompt callback happens on the worker thread. The bridge copies the fields it needs out of an event on the worker thread (item id, name, state, reason, counts) and sends that copy to the interface thread through a queued Qt signal; the interface thread never reads a live `WorkItem`. Prompt callbacks block on a condition until the interface thread delivers the answer.

Alternative considered: start `deepunzip --json` as a child process. Rejected: JSON mode is non-interactive by specification, so prompts would need a second protocol, and password-book and rule edits would have to be synchronised between two processes.

### D2. A Qt-free controller
`deepunzip/gui/controller.py` and `queue_model.py` hold every decision: queue contents and merging, entry states, which buttons are enabled, what a click does, how an event changes the view model. They import nothing from PySide6. Views only render the view model and forward user actions. `bridge.py` is the only module that knows both threads and Qt signals. No module under `deepunzip/gui` calls `t()` at import time.

### D3. One queue entry per input root
An entry is an input root with the list of paths the user added for it: a folder entry, or one or more files of one folder. The queue uses `work_pool.group_input_roots` to decide this. A new path merges into an existing entry only while that entry is waiting; a path that belongs to a root that is running or finished becomes a new waiting entry for that root, shown after it. An entry that absorbs another keeps its own chosen output folder.

Entry states: `waiting`, `running`, `needs answer`, `done`, `done with unresolved`, `cancelled`, `failed`. The batch has states of its own: `idle`, `running`, `pausing`, `paused`, `cancelling`.

### D4. Start is explicit, takes a snapshot, and checks first
Start takes the entries that are `waiting` at that moment, in queue order. Before the first engine call it checks every one of them:

- every path of the entry still exists; an entry with a missing path becomes `failed` with that reason and is not run, so a vanished folder can never turn its parent into the root;
- the output folders of all entries in the batch pass the engine's validator together (`add-output-location`), so one root's output cannot be another root or its output;
- no work directory in the root belongs to another running process; otherwise the entry becomes `failed` with "another instance is working on this folder".

An entry added later stays `waiting` and Start becomes available again when the batch ends.

### D5. One engine call per root, with the window doing what `run` does
For each entry of the batch the worker thread:

1. waits if the batch is paused, and stops if it is cancelled;
2. checks that the 7-Zip engine can be found;
3. calls `extract_files` for that root's paths with: the shared book store (`scope-password-books`), `output_dirs`, the batch's `RunControl` and prompt callables (`add-run-control`), and a destination callable for typed passwords;
4. builds the entry's result when the call has returned, so kept sources are shown under the names they have on disk;
5. turns any exception into the `failed` state with the message.

Each call reads the deletion mode and the rename rules at that moment, which is what lets later changes promise "applies to folders started from now on". One `RunControl` is created per batch.

`extract_files` keeps its console behaviour: parameters that are not given mean what they mean today, and a prompt callable that is not given means the stdin prompt when the run is interactive.

### D6. The interrupted-run question gets its data
`_maybe_recover_pending_renames` takes a callable instead of reading stdin. It is called with what the dialog needs: how many moved volumes were restored, the pending renames, and whether the history was written for another folder. It is called when renames are pending, as today. When only volumes were restored there is no question; the window shows that as a message of the entry (D8). The console's callable prints and reads stdin exactly as before.

### D7. Dialogs mirror the console prompts
Password dialog: enter a password, skip this archive, skip all further prompts; plus the save destination. "Skip all" is kept by the controller for the rest of the batch: it answers later prompts itself, because the engine forgets the choice at the end of each root. Interrupted-run dialog: what was restored automatically, the list of renames (first ten and a count, like the console), default answer "keep the names". Closing either dialog is the default answer (skip, keep).

Dialogs belong to the window and do not block it: the queue, the entry's tabs, Cancel and the window's close button stay usable while a dialog is open. Cancel and closing the window answer an open dialog with its default.

### D8. Messages
Every `Notice` event is kept as a message of the entry that was running when it arrived, with its level, and shown in that entry's detail view. Messages that arrive outside a root (for example a notice about the rules file at the start of a call) belong to the entry being started.

### D9. Live marks are provisional
The running view marks an item as unresolved when the engine says so. The mark is cleared when a later event shows the item in progress or finished, and the entry's final result replaces the live list entirely.

### D10. Passwords on screen
The result view refers to a book password as `password #N` or "typed", like the console. The password dialog shows what is typed in plain text: the user asked for no masking, and the books are plain text files on the same machine.

### D11. Text and language
All strings are catalog keys under a `gui.` prefix with five languages, enforced by the existing completeness test. The program sets the language once, before the first view is built, with `i18n.set_language`. On macOS `i18n.system_language` also reads the user's preferred languages from the system when the environment variables are absent, so an app started by double click follows the system language. Texts that Qt draws itself (standard buttons, native dialogs) use Qt's translation for the same language where Qt ships one.

### D12. Look
One dark theme defined in `theme.py` (colours, spacing, fonts as constants, applied as a Qt style sheet). Layout: navigation rail on the left (Tasks, and entries the later changes add), queue list, detail pane with tabs.

### D13. Getting paths into the queue
Paths arrive by drag and drop on the window, from the folder and file dialogs, as program arguments, and on macOS as file-open events (which is how a drop on the app icon arrives). All four go through the same "add to queue" action and none starts extraction.

### D14. Missing PySide6 and type checking
`deepunzip-gui` from a source install without the `gui` group prints a one-line message naming the group and exits with code 2. The console entry points never import `deepunzip.gui`. `mypy` ignores missing imports for `PySide6.*` only, so the type check passes with and without the group; because `warn_return_any` then flags functions that return Qt values, the Qt layer is checked with the group installed and CI's fast check on the runner that has the group is the reference.

## Risks / Trade-offs

- [A slow event handler stalls the interface] → progress events are already throttled; the bridge coalesces progress per item before signalling.
- [A prompt callback blocks the worker forever when the window closes] → closing delivers the default answer to any waiting prompt, then cancels.
- [Qt adds a large dependency] → optional group; console builds exclude it (see `package-gui-release`).
- [macOS 14 and glibc minimums] → documented as requirements of the graphical package only; the console package keeps its wider support.
- [Two instances on the same folder] → refused at Start (D4). The check and the engine's own work-directory creation are not atomic, so two instances started in the same instant can still collide; the engine's recovery then applies.
- [The same root queued again in one process while its previous run's work directory was kept] → the engine treats a work directory owned by its own process as a leftover, which is correct with one worker.

## Migration Plan

Additive. The console program, its options and its output do not change.

## Open Questions

- None blocking.
