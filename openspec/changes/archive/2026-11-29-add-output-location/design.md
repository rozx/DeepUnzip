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
A function without side effects (`output_location.resolve_output_dirs`) takes the input roots, the paths given for each root, and the chosen output folder per root. It returns the folder to use for each root, or raises `OutputRefused`, which carries a machine-readable code, the folder, the root and, where there is one, the other root or path involved. An exception rather than a return value keeps the caller's happy path simple; `main.run` catches it before its general handler.

Two folders are the same place when `os.path.samefile` says so, if both exist; when neither exists, when their resolved, case-folded paths are equal; and never when only one of them exists (otherwise an existing `/data/Movies` and a not yet existing `/data/movies` would be called the same folder on a case-sensitive file system). A chosen folder inside the root is returned spelled below the root, whatever link or letter case named it, so the scan and the output can tell that it is inside.

A chosen folder is refused, with the first code that applies in this order, when it:

- is the input root (`output_is_root`), or an ancestor of it (`output_contains_root`; an archive whose top folder has the root's name would otherwise write into the root);
- is, or lies inside, another input root of the same call (`output_in_other_root`);
- equals or contains a path given as input (`output_contains_input`);
- is, or lies inside, a folder under the root whose name starts with `temp.deepunzip-`, at any depth and in any letter case (`output_in_work_dir`; it would be removed as a leftover);
- is the output folder of another root (`output_shared`);
- cannot be used: its name is empty, or its nearest existing ancestor is not a writable directory (`output_not_writable`).

Two more codes come from the callers: `output_conflict` when two paths of one merged root name different folders, and `output_multiple_roots` when the command line gives `--output` for more than one root. These nine codes are the `code` of the JSON `error` event and are part of the output contract.

It does not create the folder. The pool creates it when the first file arrives, as today, so a run that extracts nothing leaves no empty folder.

### D2. `--output` only with one input root, checked inside the run
The option is long form only (`--output DIR`); a short `-o` would turn a mistyped path such as `-old.zip` into an option. The check runs in `main.run` after the `start` event and after the roots are known: more than one root, or a refusal from D1, emits a `RunFailed` event with its code and ends with exit code 2 before the engine check and before any input is touched. JSON output therefore still has `start`, `error` and `summary`.

Alternative considered: `<DIR>/<root folder name>/` per root. Rejected: two roots can share a folder name, and the rule is harder to explain than "one folder, one root".

### D3. Passing the folder to the engine
`extract_files` takes `output_dirs`, a mapping from an input path, spelled as in `paths`, to the output folder of the root that path belongs to. After grouping, a root takes the folder of any of its paths; two different folders for one root is a refusal. A key that is not one of the given paths is a programming error and raises `ValueError`. The function runs the validator itself, so a caller cannot skip it.

### D4. Scan exclusion by path
`read_dir` receives the resolved output folder of the root and skips it wherever it meets it, including when it is the folder being walked. The name-based skip of `unzipped` stays. A folder chosen in an earlier run is an ordinary folder to a later run that does not choose it again; the README says so.

### D5. Locations in output
Human output shows an item's location as `<output folder name>/<relative path>` when the folder is inside the input root, and as the full path otherwise. The name is the folder's own name, so a nested `<root>/a/done` is shown as `done/...`. JSON `preserved_to` stays relative to the root when the folder is inside the root and is an absolute path otherwise; `output_dirs` already carries the real folders.

### D6. Moves to another volume
The pool first tries to rename, which is what happens on one volume. Only when that fails, which is how another volume shows itself, it copies to a temporary name (`.deepunzip-part-<random>`) in the destination folder, renames the copy into place, and removes the temporary file when the copy fails. A failed move never leaves a partial file under the final name, so the next run's "identical file" check cannot be fooled by one.

## Risks / Trade-offs

- [Users expect a chosen folder on another drive to relieve a full download drive] → it does not, because of the work directory; the README states the free-space need.
- [A chosen folder that already holds unrelated files] → existing collision and identical-file rules apply; nothing is overwritten.
- [After a copy to another volume succeeded, the file in the work directory cannot be removed] → the item is still reported as "move failed" although the output file is complete, as before this change.
- [A killed process can leave a `.deepunzip-part-*` file in the output folder] → it never has a final name; the user can delete it.
- [Finalization to another volume takes as long as a full copy] → reported as the existing finalization phase; see `add-run-control` for what a cancel waits for.

## Migration Plan

No migration. Runs without `--output` behave as before.

## Open Questions

- None.
