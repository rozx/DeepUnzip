## Context

`WorkPool.__init__` already accepts `output_dir` and falls back to `<root>/unzipped`. It creates the folder only when the first file is moved there. Nothing outside the pool knows about a different folder:

- `main.extract_files` never passes `output_dir`. It computes and merges the input roots itself, so a caller cannot name a root's folder without the same grouping.
- `file_utils.read_dir` skips a directory only when its name is the constant `OUTPUT_FOLDER`, and only below the folder it walks, never the walked folder itself or a file passed explicitly.
- `render.py` builds the tree location of an unresolved item as `unzipped/<relative path>`. The JSON field `preserved_to` is a path relative to the input root.
- The work directory is `<root>/temp.deepunzip-<random>`, created inside `run()`; every `temp.deepunzip-*` folder in a root is treated as a leftover and removed after a run.
- Everything is extracted into the work directory first and moved to the output folder at the end. A move to another volume is a copy followed by a delete; a failed copy can leave a partial file at the destination.
- Roots are compared after `abspath` and `normcase` only. Symbolic links are not resolved, and on a case-insensitive file system two spellings of one folder are not recognised as equal.
- The number of input roots is known only inside `run()`, after missing paths are dropped and the rest are grouped, and after the `start` event of JSON output.

## Goals / Non-Goals

**Goals:**
- One chosen output folder per input root, checked before anything is touched, with one reason when it is refused.
- The same check for the command line and for any other caller.
- Unchanged behaviour when no folder is chosen.

**Non-Goals:**
- A shared output folder for several roots.
- Moving the work directory. It stays inside the input root, so extraction still needs free space on the input volume even when the output is elsewhere.
- Changing how output paths are flattened or how identical files are skipped.

## Decisions

### D1. One validator, a reason for every refusal
A pure function takes the input roots, the paths given for each root, and the chosen output folder per root, and returns either the resolved folders or one refusal with a machine-readable code. It compares folders with `os.path.samefile` where both exist and on resolved, case-folded paths otherwise. A chosen folder is refused when it:

- is the input root, or an ancestor of it (an archive whose top folder has the root's name would otherwise write into the root);
- equals or contains a path given as input;
- lies inside the root in a folder whose name starts with `temp.deepunzip-` (it would be removed as a leftover);
- is, or lies inside, another input root of the same call, or is the output folder of another root;
- cannot be used: its nearest existing ancestor is not a writable directory.

It does not create the folder. The pool creates it when the first file arrives, as today, so a run that extracts nothing leaves no empty folder.

### D2. `--output` only with one input root, checked inside the run
The option is long form only (`--output DIR`); a short `-o` would turn a mistyped path such as `-old.zip` into an option. The check runs in `main.run` after the `start` event and after the roots are known: more than one root, or a refusal from D1, emits a `RunFailed` event with its code and ends with exit code 2 before the engine check and before any input is touched. JSON output therefore still has `start`, `error` and `summary`.

Alternative considered: `<DIR>/<root folder name>/` per root. Rejected: two roots can share a folder name, and the rule is harder to explain than "one folder, one root".

### D3. Passing the folder to the engine
`extract_files` takes `output_dirs`, a mapping from an input path to the output folder of the root that path belongs to. After grouping, a root takes the folder of any of its paths; two different folders for one root is a refusal. The function runs the validator itself, so a caller cannot skip it.

### D4. Scan exclusion by path
`read_dir` receives the resolved output folder of the root and skips it wherever it meets it, including when it is the folder being walked. The name-based skip of `unzipped` stays. A folder chosen in an earlier run is an ordinary folder to a later run that does not choose it again; the README says so.

### D5. Locations in output
Human output shows an item's location as `<output folder name>/<relative path>` when the folder is inside the input root, and as the full path otherwise. JSON `preserved_to` stays relative to the root when the folder is inside the root and is an absolute path otherwise; `output_dirs` already carries the real folders.

### D6. Moves to another volume
When the destination is on another volume the pool copies to a temporary name in the destination folder and renames it into place, and removes the temporary file when the copy fails. A failed move never leaves a partial file under the final name, so the next run's "identical file" check cannot be fooled by one.

## Risks / Trade-offs

- [Users expect a chosen folder on another drive to relieve a full download drive] → it does not, because of the work directory; the README states the free-space need.
- [A chosen folder that already holds unrelated files] → existing collision and identical-file rules apply; nothing is overwritten.
- [Finalization to another volume takes as long as a full copy] → reported as the existing finalization phase; see `add-run-control` for what a cancel waits for.

## Migration Plan

No migration. Runs without `--output` behave as before.

## Open Questions

- None.
