## Context

`QueueEntry.output_dir` is the chosen folder or `<root>/unzipped`. `queue_model.refused_outputs` checks the chosen folders of all waiting entries together with the engine's validator (`output_location.resolve_output_dirs`), which refuses, among others, two roots sharing one output folder and an output folder inside another root. At Start the chosen folder of each entry becomes `extract_files(output_dirs=...)`. `QueueModel.remove` removes a waiting entry only; the batch skips an entry that is no longer in the queue.

## Goals / Non-Goals

**Goals:**
- Empty the queue of everything that is not running.
- One place for "put everything here".

**Non-Goals:**
- An engine change: the default becomes a folder per entry before the engine sees it.
- Changing the console program's `--output`.

## Decisions

### D1. A default folder is a parent; each root gets a folder in it
The engine refuses two roots with one output folder, so "one folder for everything" means `<folder>/<root name>`. Names are made unique among the waiting entries in queue order: `mods`, `mods (2)`, ... A root whose name is empty (a drive root) uses `output`. The names are worked out again whenever the queue or the default changes, so what the window shows is what Start uses. A finished or running entry keeps the folder it had.

### D2. The default is a folder of each waiting entry, checked like a chosen one
`QueueEntry.default_output` holds it; `output_dir` is the chosen folder, else the default, else `<root>/unzipped`. The check of all outputs together uses each entry's folder, chosen or default, so a default that the engine would refuse (inside another queued root, for example) is refused with the reason before the entry starts, as a chosen folder is.

### D3. Removing is a queue action, never a file action
Any entry that is not running (waiting, finished, failed, cancelled) can be removed; Clear removes all of them. The running entry, and one that waits for an answer, cannot be removed. An entry of the running batch that has not started yet is waiting, so removing it takes it out of the batch, as today.

## Risks / Trade-offs

- [Two runs of different roots with the same name, one after another, both get `<folder>/<name>`] → the second writes into the first one's folder; nothing is overwritten (the engine moves a file under a new name when its name is taken). Unique names are kept only among the entries waiting together.
