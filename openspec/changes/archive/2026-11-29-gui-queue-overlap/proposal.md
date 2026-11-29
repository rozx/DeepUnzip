## Why

Trying the graphical program, the owner queued `Downloads/BDNetdown`, then added a file of `Downloads`, and the BDNetdown entry turned into a `Downloads` entry. The queue grouped paths by input root the way the engine does: a file's root is its folder, and a root inside another root merges into it. That merge is needed only when contents overlap; a file next to a folder overlaps nothing.

## What Changes

- Paths share a queue entry only when their contents overlap (a file or folder inside a queued folder) or when they are files of one folder. A file in the parent folder of a queued folder gets an entry of its own.
- A path that a queued folder holds is not listed on its own, and the window says which queued folder it is extracted with.

## Capabilities

### New Capabilities

None.

### Modified Capabilities
- `gui-app`: "Queue of input roots".

## Impact

- Code: `gui/queue_model.py` (`group_overlapping` replaces the engine's root grouping for the queue; `AddResult.merged`), `gui/controller.py` (the notice), five-language text `gui.add.merged`.
- No engine change: each entry is still one `extract_files` call, whose own paths never nest.
- Dependency order: after `gui-queue-and-output`; ships in 3.0.0.
