## Why

DeepUnzip is a console program. Users who do not work in a terminal ask for a window they can download and use (issue #28). Dragging a folder onto the executable already covers the simplest case; a graphical program adds what the console cannot offer comfortably: a queue of folders, a look at each folder's settings before anything is touched, progress that can be paused or cancelled, and a result list that says what to do about each item that was not extracted.

## What Changes

- New optional graphical program, started with `deepunzip-gui`. It is built on PySide6 (Qt for Python), an optional dependency that the console program does not need and never imports.
- A **queue with one entry per input root**. Folders and files are added by drag and drop, by a dialog, as program arguments, or on macOS by dropping them on the app icon. Adding never starts extraction.
- Extraction starts only when the user presses **Start**. Entries run one after another. An entry added while the queue is running waits until Start is pressed again.
- At Start every entry is checked before anything is touched: its paths still exist, no other instance works in its root, the output folders of the batch do not clash, and the 7-Zip engine is present.
- Before an entry starts, the user can choose its output folder.
- While an entry runs, the window shows the round, the count of finished and pending archives, the archive in progress with its percentage and bytes, one line per finished item, and the engine's warnings and notices.
- **Pause** and **Cancel** act on the batch through `run-control`. Closing the window during a run asks first, then cancels in order.
- Password prompts and the interrupted-run question appear as dialogs with the same answers as the console prompts. The password dialog adds a choice of where a working password is saved: the global book (default) or the root's folder book. "Skip all" holds for the whole batch.
- When an entry finishes, the window lists every unresolved item with its reason and where it is now, shows the lineage tree and the summary, opens the output folder, and can queue the root again.
- Dark theme. Links to the project page and to the issue form open in the system browser; the program makes no network request itself.
- Every text comes from the existing five-language message catalog. On macOS the system language is also found when the program is started by double click.
- Engine changes, none visible in the console: the interrupted-run question goes through a callable that receives its data instead of reading stdin.

Out of scope here, each in its own change: editing password books (`add-gui-password-books`), editing rename rules (`add-gui-rule-editor`), the settings page (`add-gui-settings`), and release packaging (`package-gui-release`).

Dependency order: after `scope-password-books`, `add-output-location` and `add-run-control`.

## Capabilities

### New Capabilities
- `gui-app`: the graphical program: how it is started, the queue of input roots, starting and its checks, progress and messages, pause and cancel, the prompt dialogs, and the result view.

### Modified Capabilities

None. Finding the macOS system language is an implementation fix of the existing "system UI language" rule in `output-localization`.

## Impact

- Dependencies: `pyside6-essentials` in an optional Poetry group `gui`. Justification: the project has no graphical toolkit; Qt has reliable folder drag and drop with full paths on all five targets and ready-made wheels for them.
- Code: new package `deepunzip/gui/` (Qt-free `controller.py` and `queue_model.py`, Qt `bridge.py`, `app.py`, `views/`, `theme.py`); `deepunzip/main.py` (the interrupted-run question behind a callable with its data); `deepunzip/modules/i18n.py` (new keys in five languages, macOS system language); `pyproject.toml` (optional group, `deepunzip-gui` script, mypy override).
- Tests: controller and queue tests that do not import Qt; one window smoke test that is skipped when PySide6 is not installed; recovery-callable tests in `tests/test_main.py`.
- CI: the fast checks install the `gui` group on one runner so the smoke test runs.
- Documentation: `AGENTS.md`, `CLAUDE.md`, `openspec/project.md` (architecture, dependency, commands).
