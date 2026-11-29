## Why

The owner opened a waiting entry and found its "Overview" tab nearly empty: the root, "waiting", the output folder. Before Start the window read nothing of the folder, so there was nothing to give an overview of.

## What Changes

- The overview of a waiting entry shows what is in its folder, read without changing anything: how many archives (a multipart set counts once), how many multipart sets and their total size, how many file names look disguised, how many other files, and the largest archives with their size and what they are.
- It also says what will happen when the entry runs: how many passwords will be tried (global and of this folder) or that a locked archive will ask for one, and what happens to the originals.
- The folder is read away from the interface thread; until then the overview says that it is looking.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `gui-app`: a new requirement "Overview of a waiting entry".

## Impact

- Code: `gui/overview.py` (new, toolkit-free: `look_into`, `Overviews`), `gui/controller.py` (`recycle_bin_for_next_start`), the waiting view and the Tasks page, five-language texts.
- No engine change: the overview uses `file_utils.read_dir` and the detector's `explain`, which rename nothing.
- Dependency order: after `gui-queue-overlap`; ships in 3.0.0.
