## Context

`QueueModel._regroup` used `work_pool.group_input_roots`, which maps every path to a root (a folder, or a file's folder) and merges nested roots. Each queue entry becomes one `extract_files` call, run one after another; the engine groups that call's own paths again.

## Goals / Non-Goals

**Goals:**
- Never extract anything twice, and never merge what does not overlap.

**Non-Goals:**
- Changing the engine's grouping for the command line.

## Decisions

### D1. Overlap, not nesting of roots, decides
Two paths share an entry when one is a folder that holds the other, or when both are files of one folder. A file's folder holding a queued folder is not an overlap: the file's entry scans the file and its sibling volumes, never the folder. The root of a group is its outermost folder, or the folder of its files.

### D2. Two entries whose roots nest can run one after another
Each entry is its own engine call with its own work directory, rename history and output folder, and calls never run at the same time. The output folders are still checked together at Start; an output folder chosen inside another entry's root is refused as before.

### D3. A covered path is reported, not listed
A path inside a queued folder is dropped from the entry's list (the folder covers it) and reported once when it is added, so the user is not surprised.
